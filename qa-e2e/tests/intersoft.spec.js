const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

const BASE = 'http://127.0.0.1:8000';
const EMAIL_PANEL = process.env.INTERSOFT_EMAIL || '';
const PASSWORD_PANEL = process.env.INTERSOFT_PASSWORD || '';
const CORREO_RECORDATORIO = process.env.INTERSOFT_REMINDER_EMAIL || '';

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

async function iniciarSesionPanel(page) {
  await page.goto(`${BASE}/login/`, { waitUntil: 'domcontentloaded' });
  await page.fill('#id_username', EMAIL_PANEL);
  await page.fill('#id_password', PASSWORD_PANEL);
  await Promise.all([
    page.waitForURL((url) => !url.pathname.startsWith('/login/')),
    page.getByRole('button', { name: 'Ingresar' }).click(),
  ]);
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
});
