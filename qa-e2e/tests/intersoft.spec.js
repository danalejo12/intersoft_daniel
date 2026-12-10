const crypto = require('crypto');
const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

const BASE = 'http://127.0.0.1:8000';
const EMAIL_PANEL = process.env.INTERSOFT_EMAIL || '';
const PASSWORD_PANEL = process.env.INTERSOFT_PASSWORD || '';
const CORREO_RECORDATORIO = process.env.INTERSOFT_REMINDER_EMAIL || '';
const EMAIL_ADMIN = process.env.INTERSOFT_ADMIN_EMAIL || EMAIL_PANEL;
const PASSWORD_ADMIN = process.env.INTERSOFT_ADMIN_PASSWORD || PASSWORD_PANEL;
const TOTP_SECRET_ADMIN = (process.env.INTERSOFT_ADMIN_TOTP_SECRET || '').trim();

const ALFABETO_BASE32 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';

function decodificarBase32(secreto) {
  const limpio = (secreto || '').toUpperCase().replace(/[^A-Z2-7]/g, '');
  let bits = '';
  for (const ch of limpio) {
    const idx = ALFABETO_BASE32.indexOf(ch);
    if (idx !== -1) bits += idx.toString(2).padStart(5, '0');
  }
  const bytes = [];
  for (let i = 0; i + 8 <= bits.length; i += 8) {
    bytes.push(parseInt(bits.slice(i, i + 8), 2));
  }
  return Buffer.from(bytes);
}

function generarCodigoTotp(secreto, paso = 30) {
  const clave = decodificarBase32(secreto);
  const contador = Math.floor(Date.now() / 1000 / paso);
  const msg = Buffer.alloc(8);
  msg.writeBigUInt64BE(BigInt(contador));
  const digest = crypto.createHmac('sha1', clave).update(msg).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  const bin =
    ((digest[offset] & 0x7f) << 24) |
    ((digest[offset + 1] & 0xff) << 16) |
    ((digest[offset + 2] & 0xff) << 8) |
    (digest[offset + 3] & 0xff);
  return String(bin % 1_000_000).padStart(6, '0');
}

function capturarErrores(page) {
  const errores = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') errores.push(`console: ${msg.text()}`);
  });
  page.on('pageerror', (err) => errores.push(`pageerror: ${err.message}`));
  return errores;
}

async function aplicarTema(page, tema) {
  await page.emulateMedia({ colorScheme: tema === 'oscuro' ? 'dark' : 'light' });
  await page.evaluate((valor) => {
    localStorage.setItem('intersoft-tema', valor);
    document.documentElement.setAttribute('data-tema', valor);
  }, tema);
  await page.reload({ waitUntil: 'domcontentloaded' });
}

async function auditarAccesibilidad(page, ruta, tema) {
  await page.goto(`${BASE}${ruta}`, { waitUntil: 'domcontentloaded' });
  await aplicarTema(page, tema);

  const resultado = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .analyze();

  const criticas = resultado.violations.filter(
    (v) => v.impact === 'critical' || v.impact === 'serious'
  );
  if (criticas.length) {
    console.log(
      `${ruta} [${tema}] -> violaciones:`,
      criticas.map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(',')).join(' | ')}`)
    );
  }
  expect(criticas, `Fallos WCAG AA en ${ruta} (${tema})`).toEqual([]);
}

async function verificarSinDesbordamientoHorizontal(page, ruta, tema) {
  const medidas = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }));
  expect(
    medidas.scrollWidth,
    `Desbordamiento horizontal en ${ruta} (${tema}): scrollWidth=${medidas.scrollWidth} > innerWidth=${medidas.innerWidth}`
  ).toBeLessThanOrEqual(medidas.innerWidth + 2);
}

test.beforeEach(async ({ context }) => {
  await context.route('https://fonts.googleapis.com/**', (route) =>
    route.fulfill({ status: 200, contentType: 'text/css', body: '' })
  );
  await context.route('https://fonts.gstatic.com/**', (route) =>
    route.fulfill({ status: 204, body: '' })
  );
});

async function iniciarSesionConCredenciales(page, email, password) {
  await page.goto(`${BASE}/login/`, { waitUntil: 'domcontentloaded' });
  await page.fill('#id_username', email);
  await page.fill('#id_password', password);
  await Promise.all([
    page.waitForURL((url) => !url.pathname.startsWith('/login/'), { waitUntil: 'domcontentloaded' }),
    page.getByRole('button', { name: 'Ingresar' }).click(),
  ]);
}

async function iniciarSesionPanel(page) {
  await iniciarSesionConCredenciales(page, EMAIL_PANEL, PASSWORD_PANEL);
}

async function autenticarPlataforma(page) {
  await iniciarSesionConCredenciales(page, EMAIL_ADMIN, PASSWORD_ADMIN);
  const resp = await page.goto(`${BASE}/plataforma/`, { waitUntil: 'domcontentloaded' });
  if (resp && resp.status() === 403) {
    return { permitido: false, motivo: 'Usuario sin rol interno de /plataforma/' };
  }

  if (new URL(page.url()).pathname.startsWith('/plataforma/2fa')) {
    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, '/plataforma/2fa/', tema);
    }

    let secreto = TOTP_SECRET_ADMIN;
    if (!secreto) {
      const secretoDom = page.locator('code.totp-secreto').first();
      if (await secretoDom.count()) {
        secreto = (await secretoDom.textContent() || '').trim();
      }
    }

    if (!secreto) {
      return { permitido: true, totpCompletado: false };
    }

    const codigo = generarCodigoTotp(secreto);
    await page.fill('#id_codigo', codigo);
    await page.locator('form.formulario button[type="submit"]').click();
    await page.waitForLoadState('domcontentloaded');

    const linkEntrar = page.getByRole('link', { name: /Ya los guardé, entrar a la consola/i });
    if (await linkEntrar.count()) {
      await Promise.all([
        page.waitForURL(/\/plataforma\/$/),
        linkEntrar.click(),
      ]);
    }
  }

  await expect(page).toHaveURL(/\/plataforma\/(?!2fa)/);
  return { permitido: true, totpCompletado: true };
}

async function obtenerCsrfToken(page) {
  const oculto = page.locator('input[name="csrfmiddlewaretoken"]').first();
  if (await oculto.count()) {
    return (await oculto.inputValue()) || '';
  }
  const cookies = await page.context().cookies(BASE);
  const csrfCookie = cookies.find((c) => c.name === 'csrftoken');
  return csrfCookie ? csrfCookie.value : '';
}

test('Marketplace: filtros, ficha de producto y 0 errores de consola', async ({ page }) => {
  const errores = capturarErrores(page);

  await page.goto(`${BASE}/?disponible=1`, { waitUntil: 'domcontentloaded' });
  await expect(page).toHaveTitle(/Intersoft/i);

  const primerProducto = page.locator('a[href*="/tienda/producto/"]').first();
  if (await primerProducto.count()) {
    await primerProducto.click();
    await expect(page).toHaveURL(/\/tienda\/producto\//);
  }

  expect(errores).toEqual([]);
});

test('Accesibilidad (axe-core) en Marketplace y Login (claro y oscuro)', async ({ page }) => {
  for (const ruta of ['/', '/login/']) {
    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, ruta, tema);
    }
  }
});

test.describe('Panel autenticado y flujos completos E2E', () => {
  test.skip(
    !EMAIL_PANEL || !PASSWORD_PANEL,
    'Define $env:INTERSOFT_EMAIL y $env:INTERSOFT_PASSWORD para correr las pruebas autenticadas.'
  );

  test('Dashboard /panel/: campana de notificaciones, consola limpia y accesibilidad claro/oscuro', async ({ page }) => {
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);

    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, '/panel/', tema);
    }

    const campana = page.locator('details.notificaciones-menu');
    await expect(campana).toBeVisible();
    await campana.locator('summary').click();
    await expect(campana).toHaveAttribute('open', '');

    expect(errores).toEqual([]);
  });

  test('Productos /panel/productos/: enlace y descarga real de Catálogo PDF + accesibilidad claro/oscuro', async ({ page }) => {
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);

    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, '/panel/productos/', tema);
    }

    const botonPdf = page.locator('a[href*="/panel/productos/catalogo.pdf"]');
    await expect(botonPdf).toBeVisible();

    const respuestaPdf = await page.request.get(`${BASE}/panel/productos/catalogo.pdf`);
    expect(respuestaPdf.status()).toBe(200);
    expect(respuestaPdf.headers()['content-type']).toContain('application/pdf');
    const cuerpo = await respuestaPdf.body();
    expect(cuerpo.subarray(0, 4).toString('ascii')).toBe('%PDF');

    expect(errores).toEqual([]);
  });

  test('ERP Cartera /panel/erp/cartera/: listado, detalle, recordatorio por correo y accesibilidad claro/oscuro', async ({ page }) => {
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);

    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, '/panel/erp/cartera/', tema);
    }

    const filaPorCobrar = page
      .locator('main table tbody tr')
      .filter({ hasText: 'Por cobrar' })
      .filter({ hasNotText: 'Pagada' })
      .first();

    const enlaceDetalle = (await filaPorCobrar.count())
      ? filaPorCobrar.locator('a[href*="/panel/erp/cartera/"]').first()
      : page.locator('main table a[href*="/panel/erp/cartera/"]').first();

    if (await enlaceDetalle.count()) {
      await enlaceDetalle.click();
      await expect(page).toHaveURL(/\/panel\/erp\/cartera\/[0-9a-f-]+\//i);

      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, new URL(page.url()).pathname, tema);
      }

      const formRecordatorio = page.locator('form:has(input[name="accion"][value="recordar_correo"])');
      if (await formRecordatorio.count()) {
        await expect(formRecordatorio.getByRole('button', { name: /Enviar recordatorio/i })).toBeVisible();

        // Rechazo de correo inválido vía POST directo para no disparar correo real ni validar solo HTML5
        const csrf = await obtenerCsrfToken(page);
        const respInvalida = await page.request.post(page.url(), {
          form: {
            csrfmiddlewaretoken: csrf,
            accion: 'recordar_correo',
            correo: 'correo-invalido',
          },
        });
        expect(respInvalida.status()).toBe(200);
        const cuerpoInvalido = await respInvalida.text();
        expect(cuerpoInvalido).not.toContain('Recordatorio enviado a');

        if (CORREO_RECORDATORIO) {
          await formRecordatorio.locator('input[name="correo"]').fill(CORREO_RECORDATORIO);
          await formRecordatorio.getByRole('button', { name: /Enviar recordatorio/i }).click();
          await expect(page.locator('body')).toContainText('Recordatorio enviado');
        }
      }
    }

    expect(errores).toEqual([]);
  });

  test('POS /panel/pos/: abrir caja si hace falta, registrar venta, ticket PDF y accesibilidad claro/oscuro', async ({ page }) => {
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);
    await page.goto(`${BASE}/panel/pos/`, { waitUntil: 'domcontentloaded' });

    const formAbrir = page.locator('form.pos-abrir');
    if (await formAbrir.count()) {
      await page.fill('#base', '100000');
      await formAbrir.getByRole('button', { name: /Abrir caja/i }).click();
      await expect(page.locator('[data-pos]')).toBeVisible();
    }

    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, '/panel/pos/', tema);
    }

    const productoPos = page.locator('button.pos-producto:not([aria-disabled="true"])').first();
    await expect(productoPos).toBeVisible();
    await productoPos.click();

    await expect(page.locator('#pos-lineas li')).toHaveCount(1);
    await expect(page.locator('#pos-cobrar')).toBeEnabled();

    await page.click('#pos-cobrar');
    await expect(page.locator('#pos-cobro')).toBeVisible();
    await page.locator('#pos-rapidos button').first().click();
    await expect(page.locator('#pos-confirmar')).toBeEnabled();
    await page.click('#pos-confirmar');

    await expect(page.locator('#pos-listo')).toBeVisible();
    await expect(page.locator('#pos-listo-titulo')).toContainText(/Venta N\.º/);

    const ticketHref = await page.locator('#pos-imprimir').getAttribute('href');
    expect(ticketHref).toMatch(/\/panel\/pos\/ticket\/[0-9a-f-]+\//i);

    const ticketPath = new URL(ticketHref, BASE).pathname;
    const respTicketPdf = await page.request.get(`${BASE}${ticketPath}pdf/`);
    expect(respTicketPdf.status()).toBe(200);
    expect(respTicketPdf.headers()['content-type']).toContain('application/pdf');
    expect((await respTicketPdf.body()).subarray(0, 4).toString('ascii')).toBe('%PDF');

    expect(errores).toEqual([]);
  });

  test('Facturas /panel/facturas/nueva/: crear factura, descargar PDF, anular y accesibilidad claro/oscuro', async ({ page }) => {
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);

    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, '/panel/facturas/nueva/', tema);
    }

    const primerCliente = await page
      .locator('#id_cliente option')
      .evaluateAll((opts) => opts.find((o) => o.value)?.value || '');
    const primerProducto = await page
      .locator('select[name$="-producto"]')
      .first()
      .locator('option')
      .evaluateAll((opts) => opts.find((o) => o.value)?.value || '');

    expect(primerCliente, 'Debe existir al menos un cliente activo').toBeTruthy();
    expect(primerProducto, 'Debe existir al menos un producto con stock').toBeTruthy();

    await page.selectOption('#id_cliente', primerCliente);
    await page.locator('select[name$="-producto"]').first().selectOption(primerProducto);
    await page.locator('input[name$="-cantidad"]').first().fill('1');

    await Promise.all([
      page.waitForURL(/\/panel\/facturas\/[0-9a-f-]+\//i),
      page.getByRole('button', { name: 'Facturar' }).click(),
    ]);

    const urlDetalle = page.url();
    const matchUuid = urlDetalle.match(/\/panel\/facturas\/([0-9a-f-]+)\//i);
    expect(matchUuid).not.toBeNull();
    const facturaId = matchUuid[1];

    await expect(page.locator('h1')).toContainText(/Factura N\.º/);
    const linkPdf = page.locator(`a[href*="/panel/facturas/${facturaId}/pdf/"]`);
    await expect(linkPdf).toBeVisible();

    const respPdf = await page.request.get(`${BASE}/panel/facturas/${facturaId}/pdf/`);
    expect(respPdf.status()).toBe(200);
    expect(respPdf.headers()['content-type']).toContain('application/pdf');
    expect((await respPdf.body()).subarray(0, 4).toString('ascii')).toBe('%PDF');

    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, new URL(urlDetalle).pathname, tema);
    }

    // Limpiar dejando el inventario restaurado (POST anular si tiene permiso facturas.anular)
    const csrf = await obtenerCsrfToken(page);
    const respAnular = await page.request.post(`${BASE}/panel/facturas/${facturaId}/anular/`, {
      form: { csrfmiddlewaretoken: csrf },
    });
    expect([200, 302, 403]).toContain(respAnular.status());

    expect(errores).toEqual([]);
  });

  test('Checkout Marketplace: carrito, datos de envío, reserva de pedido, accesibilidad y cancelación', async ({ page }) => {
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);

    await page.goto(`${BASE}/?disponible=1`, { waitUntil: 'domcontentloaded' });
    const botonAgregar = page.locator('article button.boton-carrito').first();
    await expect(botonAgregar).toBeVisible();

    await Promise.all([
      page.waitForResponse((resp) => resp.url().includes('/carrito/agregar/') && resp.status() < 500),
      botonAgregar.click(),
    ]);

    await page.goto(`${BASE}/carrito/`, { waitUntil: 'domcontentloaded' });
    const linkComprar = page.locator('main a[href*="/comprar/"]').first();
    await expect(linkComprar).toBeVisible();
    await linkComprar.click();

    await expect(page).toHaveURL(/\/comprar\/[^/]+\//);
    const rutaCheckout = new URL(page.url()).pathname;
    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, rutaCheckout, tema);
    }

    await page.fill('#id_nombre', 'Ana Prueba QA');
    await page.selectOption('#id_tipo_documento', 'CC');
    await page.fill('#id_numero_documento', '1020304050');
    await page.fill('#id_email', EMAIL_PANEL);
    await page.fill('#id_telefono', '3001234567');
    await page.selectOption('#id_departamento', 'Antioquia');
    await page.fill('#id_ciudad', 'Medellín');
    await page.fill('#id_direccion', 'Calle 10 # 20-30');

    await Promise.all([
      page.waitForURL(/\/pedidos\/[0-9a-f-]+\//i),
      page.getByRole('button', { name: 'Continuar al pago' }).click(),
    ]);

    await expect(page.locator('h1')).toContainText(/¡Ya casi!|Estamos confirmando/);
    await expect(page.getByRole('button', { name: /Pagar con Wompi|Abrir Wompi/i })).toBeVisible();

    const rutaPedido = new URL(page.url()).pathname;
    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, rutaPedido, tema);
    }

    page.once('dialog', (dialog) => dialog.accept());
    await page.getByRole('button', { name: 'Cancelar pedido' }).click();
    await expect(page.locator('h1')).toContainText('Este pedido fue cancelado');

    expect(errores).toEqual([]);
  });

  test('PQRS comprador (/pqrs/) y panel (/panel/pqrs/): radicar, conversación, calificación y accesibilidad claro/oscuro', async ({ page }) => {
    test.setTimeout(90_000);
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);

    for (const ruta of ['/pqrs/', '/pqrs/nueva/']) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
      }
    }

    await page.selectOption('#id_tipo', 'peticion');
    const primeraEmpresa = await page
      .locator('#id_empresa option')
      .evaluateAll((opts) => opts.find((o) => o.value)?.value || '');
    expect(primeraEmpresa, 'Debe existir al menos un negocio activo para PQRS').toBeTruthy();
    await page.selectOption('#id_empresa', primeraEmpresa);
    await page.fill('#id_asunto', 'Prueba E2E PQRS');
    await page.fill(
      '#id_descripcion',
      'Solicitud automática E2E para validar radicado, hilo de conversación y encuesta.'
    );

    await Promise.all([
      page.waitForURL(/\/pqrs\/[0-9a-f-]+\//i),
      page.getByRole('button', { name: 'Radicar PQRS' }).click(),
    ]);

    const rutaDetallePqrs = new URL(page.url()).pathname;
    await expect(page.locator('h1')).toContainText(/PQRS-/);
    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, rutaDetallePqrs, tema);
    }

    const textoMensaje = 'Mensaje de seguimiento E2E para verificar hilo de conversación.';
    await page.locator('textarea[name="texto"]').fill(textoMensaje);
    await Promise.all([
      page.waitForLoadState('domcontentloaded'),
      page.getByRole('button', { name: 'Enviar mensaje' }).click(),
    ]);
    await expect(page.locator('main')).toContainText(textoMensaje);

    await page.selectOption('select[name="calificacion"]', '5');
    await page.fill('input[name="comentario_satisfaccion"]', 'Atención verificada en E2E');
    await Promise.all([
      page.waitForLoadState('domcontentloaded'),
      page.getByRole('button', { name: 'Calificar y cerrar PQRS' }).click(),
    ]);
    await expect(page.locator('main')).toContainText('5 / 5');

    for (const ruta of ['/panel/pqrs/', '/panel/pqrs/nueva/']) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
      }
    }

    expect(errores).toEqual([]);
  });

  test('ERP Compras y Bodegas: tablero ERP, listado, CSV, formularios, traslados y accesibilidad claro/oscuro', async ({ page }) => {
    test.setTimeout(90_000);
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);

    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, '/panel/erp/', tema);
    }

    const buscadorErp = page.locator('#erp-buscar-modulos');
    if (await buscadorErp.count()) {
      await buscadorErp.fill('Compras');
      await expect(page.locator('#erp-grid a[href="/panel/erp/compras/"]')).toBeVisible();
      await buscadorErp.fill('');
    }

    for (const ruta of ['/panel/erp/compras/', '/panel/erp/compras/nuevo/']) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
      }
    }

    const respCsv = await page.request.get(`${BASE}/panel/erp/compras/?exportar=csv`);
    expect(respCsv.status()).toBe(200);
    expect(respCsv.headers()['content-type']).toContain('text/csv');

    await page.goto(`${BASE}/panel/erp/compras/`, { waitUntil: 'domcontentloaded' });
    const linkDetalleCompra = page.locator('main table a[href*="/panel/erp/compras/"]').first();
    if (await linkDetalleCompra.count()) {
      const rutaDetalleCompra = new URL(await linkDetalleCompra.getAttribute('href'), BASE).pathname;
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, rutaDetalleCompra, tema);
      }
    }

    for (const ruta of ['/panel/bodegas/', '/panel/bodegas/traslados/']) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
      }
    }

    await page.goto(`${BASE}/panel/bodegas/`, { waitUntil: 'domcontentloaded' });
    const linkEditarBodega = page.locator('main table a:has-text("Editar")').first();
    if (await linkEditarBodega.count()) {
      const rutaEditarBodega = new URL(await linkEditarBodega.getAttribute('href'), BASE).pathname;
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, rutaEditarBodega, tema);
      }
    }

    expect(errores).toEqual([]);
  });

  test('ERP Nómina y Agenda (Citas): cálculo 8% de ley, listados, CSV, formularios y accesibilidad claro/oscuro', async ({ page }) => {
    test.setTimeout(90_000);
    const errores = capturarErrores(page);
    await iniciarSesionPanel(page);

    for (const ruta of ['/panel/erp/empleados/', '/panel/erp/nomina/', '/panel/erp/nomina/nuevo/']) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
      }
    }

    await page.goto(`${BASE}/panel/erp/nomina/nuevo/`, { waitUntil: 'domcontentloaded' });
    await page.fill('#id_base', '2000000');
    await page.fill('#id_adicionales', '500000');
    await page.locator('[data-calcular-deducciones]').click();
    await expect(page.locator('#id_deducciones')).toHaveValue(/^200000(\.00)?$/);

    for (const ruta of ['/panel/erp/servicios/', '/panel/erp/agenda/', '/panel/erp/agenda/nuevo/']) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
      }
    }

    for (const modulo of ['nomina', 'agenda']) {
      const respCsv = await page.request.get(`${BASE}/panel/erp/${modulo}/?exportar=csv`);
      expect(respCsv.status()).toBe(200);
      expect(respCsv.headers()['content-type']).toContain('text/csv');
    }

    expect(errores).toEqual([]);
  });

  test('Responsive móvil (390×844) panel: Dashboard, Productos, ERP, Bodegas y PQRS (claro/oscuro sin overflow)', async ({ page }) => {
    test.setTimeout(150_000);
    const errores = capturarErrores(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await iniciarSesionPanel(page);

    const rutas = [
      '/panel/',
      '/panel/productos/',
      '/panel/erp/',
      '/panel/erp/compras/',
      '/panel/erp/nomina/',
      '/panel/erp/agenda/',
      '/panel/erp/reportes/',
      '/panel/bodegas/',
      '/panel/pqrs/',
      '/soporte/ideas/',
      '/soporte/reportar/',
      '/pqrs/',
      '/pqrs/nueva/',
      '/mis-datos/',
    ];

    for (const ruta of rutas) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
        await verificarSinDesbordamientoHorizontal(page, ruta, tema);
      }
    }

    expect(errores).toEqual([]);
  });
});

test('Responsive móvil (390×844) público: Marketplace, Login y Carrito (claro/oscuro sin overflow)', async ({ page }) => {
  const errores = capturarErrores(page);
  await page.setViewportSize({ width: 390, height: 844 });

  for (const ruta of ['/', '/login/', '/carrito/', '/privacidad/']) {
    for (const tema of ['claro', 'oscuro']) {
      await auditarAccesibilidad(page, ruta, tema);
      await verificarSinDesbordamientoHorizontal(page, ruta, tema);
    }
  }

  expect(errores).toEqual([]);
});

test.describe('Consola interna /plataforma/', () => {
  test.skip(
    !EMAIL_ADMIN || !PASSWORD_ADMIN,
    'Define credenciales de plataforma o panel para auditar /plataforma/.'
  );

  test('Consola /plataforma/: 2FA TOTP, secciones administrativas, responsive móvil (390×844) y accesibilidad claro/oscuro', async ({ page }) => {
    test.setTimeout(120_000);
    const errores = capturarErrores(page);
    const auth = await autenticarPlataforma(page);
    if (!auth.permitido) {
      test.skip(true, auth.motivo);
    }
    if (!auth.totpCompletado) {
      console.log('TOTP ya activo: define INTERSOFT_ADMIN_TOTP_SECRET para auditar las vistas internas.');
      expect(errores).toEqual([]);
      return;
    }

    const rutasDesktop = [
      '/plataforma/',
      '/plataforma/negocios/',
      '/plataforma/planes-cobros/',
      '/plataforma/pqrs/',
      '/plataforma/errores/',
      '/plataforma/comentarios/',
      '/plataforma/ideas/',
      '/plataforma/datos-personales/',
      '/plataforma/operacion/',
      '/plataforma/auditoria/',
    ];

    for (const ruta of rutasDesktop) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
      }
    }

    await page.setViewportSize({ width: 390, height: 844 });
    const rutasMovil = [
      '/plataforma/',
      '/plataforma/negocios/',
      '/plataforma/pqrs/',
      '/plataforma/operacion/',
      '/plataforma/auditoria/',
    ];

    for (const ruta of rutasMovil) {
      for (const tema of ['claro', 'oscuro']) {
        await auditarAccesibilidad(page, ruta, tema);
        await verificarSinDesbordamientoHorizontal(page, ruta, tema);
      }
    }

    expect(errores).toEqual([]);
  });
});
