# Checklist y Reporte de Auditoría de Seguridad QA — InterSoft

- **Proyecto:** InterSoft (SaaS Multiempresa + Marketplace + POS + ERP + PQRS)
- **Rama auditada:** `figma-intersoft` (base de verificación: commit `7b987f8`)
- **Estándar de referencia:** OWASP Top 10 + Ley 1581 de 2012 (Colombia) + Ley 1480 de 2011
- **Resultado global:** **8 / 8 secciones PASS** (`0` errores HTTP 500, `0` XSS ejecutados, `0` fugas multiempresa, `0` violaciones CSP)

---

## Resumen Ejecutivo

| # | Sección de Seguridad | Estado | Verificación aplicada |
|---|---|---|---|
| 1 | Autenticación, Contraseñas y Sesiones | **PASS** | Navegador en vivo + `core.tests_seguridad_sesiones` + `settings.py` |
| 2 | Control de Acceso (RBAC) y Aislamiento Multiempresa (IDOR) | **PASS** | Navegador en vivo (Empresa A vs Empresa B) + `core.tests_qa_adversario` |
| 3 | Validación de Entradas, XSS, SQLi e Inyección de Fórmulas | **PASS** | Navegador en vivo (7 módulos + 8 validadores) + `core.tests_qa_adversario` |
| 4 | Seguridad de Archivos Subidos (Imágenes y PDFs) | **PASS** | Navegador en vivo (9 casos: falsos, >5 MB, EXIF) + `core.tests_archivos_seguros` |
| 5 | Pagos (Wompi), Cupones y Lógica de Negocio | **PASS** | Navegador en vivo + `core.tests_cupones`, `core.tests_pagos_negocio` |
| 6 | Rate Limiting y Anti-Abuso (`HTTP 429`) | **PASS** | Navegador en vivo (`/login/`) + `core.tests_rate_limit` + `core.tests_calidad_e2e` |
| 7 | Cabeceras HTTP, CSRF y CSP | **PASS** | Verificación HTTP directa (`enforce_csrf_checks=True`) + HUD sin errores CSP |
| 8 | Infraestructura, Secretos y Producción | **PASS** | `manage.py check --deploy`, auditoría `.env`/Git, Bandit y pip-audit en CI |

---

## 1. Autenticación, Contraseñas y Sesiones — **PASS**

- [x] **Registro (`/registro/`)**:
  - Rechaza contraseñas puramente numéricas (`12345678`), comunes, menores a 8 caracteres (`Ab12`) y mayores a 64 (`LIMITE_CONTRASENA`, `core/tests_contrasena.py`).
  - Rechaza correos duplicados sin distinguir mayúsculas/minúsculas (`QA.ROMPER.2026@EJEMPLO.CO`).
  - Checkboxes de Ley 1581 (`acepta_datos`, `mayor_edad`) desmarcados por defecto y obligatorios en servidor.
  - Envía correo HTML + texto de bienvenida al crear la cuenta.
- [x] **Fuerza bruta en `/login/` (`django-axes`)**:
  - Bloquea tras 5 intentos fallidos consecutivos devolviendo **HTTP `429 Too Many Requests`** durante 15 minutos sin bloquear otros correos.
- [x] **2FA en `/plataforma/`**:
  - Rutas `/plataforma/` y `/plataforma/2fa/` devuelven **HTTP `403 Forbidden`** a cuentas sin rol de plataforma.
  - TOTP con límite `5 intentos / 15 min`, 8 códigos de respaldo hasheados de un solo uso y expiración de sesión 2FA por inactividad de 30 minutos.
- [x] **Cierre de otras sesiones (`/perfil/cerrar-otras-sesiones/`)**:
  - Invalida sesiones en otros dispositivos manteniendo activa la sesión actual.
- [x] **Recuperación de contraseña (`/recuperar-contrasena/`)**:
  - Nunca revela si un correo existe o no en producción (`DEBUG=False`).
  - Envía correo con plantilla HTML (`password_reset_email.html`) + texto plano y enlace de un solo uso con expiración.
- [x] **Cookies en producción (`DEBUG=False`)**:
  - `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE = True`, `CSRF_COOKIE_SECURE = True`, `SECURE_SSL_REDIRECT = True`, `SECURE_HSTS_SECONDS = 31536000`.

---

## 2. Control de Acceso (RBAC) y Aislamiento Multiempresa (IDOR) — **PASS**

- [x] **Comprador sin negocio**: `/panel/`, `/panel/productos/`, `/panel/pos/`, `/panel/clientes/` y `/panel/facturas/` redirigen limpiamente a `/negocio/registrar/`.
- [x] **Escalada a `/plataforma/`**: tanto compradores como administradores de empresa reciben **HTTP `403 Forbidden`** con plantilla personalizada (`403.html`).
- [x] **Aislamiento Multiempresa (IDOR)**:
  - Admin de Empresa B intentando acceder al UUID de un producto de Empresa A (`/panel/productos/<uuid>/`, `/editar/`, `/movimiento/`) recibe **HTTP `404`**.
  - Listados de productos, clientes, facturas, pedidos y cupones de una empresa nueva muestran exactamente `0` registros ajenos.
- [x] **UUIDs malformados e inyección en parámetros**:
  - `?pedido=no-es-uuid`, `?pedido=' OR 1=1 --`, `/panel/productos/no-es-uuid/`, `/panel/clientes/no-es-uuid/editar/` y `/tienda/producto/no-es-uuid/` devuelven `200` (ignorado de forma segura) o `404`, **nunca HTTP `500`**.

---

## 3. Validación de Entradas, XSS, SQLi e Inyección de Fórmulas — **PASS**

- [x] **Validadores de mundo real centralizados (`intersoft/core/validadores.py`)**:
  - Nombres de persona (`validar_nombre_persona`): solo letras (incl. tildes, `ñ`, `ü`), espacios, `-`, `'` y `.` (rechaza números, `<script>`, `!!!`).
  - Nombres de negocio/clientes/categorías/bodegas/cargo (`validar_nombre_negocio`): letras, números y signos comerciales (`-`, `.`, `&`, `'`, `,`).
  - Documento por tipo (`validar_documento_por_tipo`): `CC`/`CE` solo dígitos, `NIT` solo dígitos con guion opcional, `PP` alfanumérico.
  - Códigos SKU y cupones (`validar_codigo_comercial`): solo `A-Z`, `0-9`, `.`, `-`, `_` sin espacios ni símbolos; tope de 30 caracteres también en importación Excel (`importaciones.py`).
  - Ciudad y dirección colombiana (`validar_ciudad`, `validar_direccion`): rechaza números en ciudad y código/relleno (`###---`) en direcciones.
  - Guías de envío (`validar_numero_guia`) y URLs (`validar_url_segura`): solo `http://` o `https://`.
  - Anti-basura (`validar_texto_util`): rechaza relleno repetitivo (`.....`, `aaaaaaaaaa`) en comentarios y PQRS.
  - Correos en registro y aviso de stock (`validar_correo_registro`): bloquea dominios locales/inválidos (`@test.local`) y detecta typos frecuentes (`@gmial.com`, `@hotmial.com`).
- [x] **XSS**: payloads `<script>`, `<img onerror>` y `"'<>` rechazados por validadores o escapados en HTML y correos electrónicos.
- [x] **Límites numéricos y paginación**: precios negativos, IVA `> 100%`, `stock_minimo < 0`, PQRS `> 2000` chars y paginación extrema (`?page=999999`, `?page=-5`) manejados sin `500` ni `404` indebido.
- [x] **Exportaciones CSV y Excel (*Formula Injection*)**: `sanitizar_celda_hoja` prefija con `'` cualquier celda que empiece por `=`, `+`, `-`, `@`, `\t` o `\r`.

---

## 4. Seguridad de Archivos Subidos (Imágenes y PDFs) — **PASS**

- [x] **Validación por firma real (*magic bytes*) en `intersoft/core/archivos_seguros.py`**:
  - HTML con `<script>` renombrado a `.jpg` rechazado en `/perfil/`, `/panel/productos/nuevo/` y `/pqrs/nueva/`.
  - Binario `MZ` renombrado a `.pdf` rechazado en `/pqrs/nueva/`.
- [x] **Tamaño máximo (`5 MB`)**: archivos de `5.2 MB` rechazados limpiamente sin HTTP `500`.
- [x] **Limpieza automática de metadatos EXIF/GPS**: verificado en disco (`EXIF count: 0` tras subir JPEG con etiquetas EXIF).
- [x] **Archivos reales válidos**: JPEG real y PDF `%PDF-1.4` aceptados y servidos en HTTP `200`.

---

## 5. Pagos (Wompi), Cupones y Lógica de Negocio — **PASS**

- [x] **Webhook Wompi**: validación de firma criptográfica y verificación estricta de monto y moneda (alerta `CRITICAL` si difieren).
- [x] **Cupones (`/panel/cupones/` y checkout)**:
  - Rechaza duplicados (insensible a mayúsculas, HTTP `400`), porcentajes `> 100%`, montos `<= 0`, códigos con espacios/símbolos y fechas vencidas.
  - Garantiza mínimo cobrable de `$1.500 COP` en Wompi (`MINIMO_COBRABLE_WOMPI`).
  - Libera stock y cupón atómicamente al cancelar o vencer un pedido.
- [x] **Prueba gratis y fecha del equipo** (hallazgo de la exposición, diciembre de 2026): adelantar el reloj ya no deja usar el plan Negocio vencido (`Suscripcion.esta_vigente` revisa `vence_en` sin esperar a la tarea periódica) y la vigencia se mide con la hora universal de internet (`core/reloj.py`, NTP + `time.monotonic()`), así que adelantar o atrasar la fecha del equipo no la mueve. Sin internet, `Suscripcion.reloj_visto` (solo avanza) impide que atrasar el reloj devuelva días. Pruebas: `suscripciones/tests_reloj.py` y `core/tests_reloj.py`.
- [x] **Anti-acaparamiento**: máximo `5` pedidos pendientes simultáneos por comprador (`PEDIDO_MAX_PENDIENTES_POR_COMPRADOR`).
- [x] **Enlaces externos**: `sitio_web` y `url_rastreo` rechazan `javascript:` y `data:`.

---

## 6. Rate Limiting y Anti-Abuso — **PASS**

- [x] Respuesta **`HTTP 429 Too Many Requests`** + **`Retry-After`** verificada en:
  - `/login/` (`django-axes`)
  - `/registro/`
  - `/recuperar-contrasena/`
  - `/negocio/registrar/`
  - `/pqrs/nueva/`
  - `/soporte/reportar/`
  - `/tienda/producto/<uuid>/avisar-stock/`
  - `/webhooks/wompi/`

---

## 7. Cabeceras HTTP, CSRF y CSP — **PASS**

- [x] **Host Header (`ALLOWED_HOSTS`)**: hosts no autorizados devuelven **HTTP `400`** (`DisallowedHost`).
- [x] **CSRF**: `POST` sin token válido devuelve **HTTP `403 Forbidden`**.
- [x] **`Content-Security-Policy`**: activa sin `'unsafe-inline'` en `script-src`, con `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'self'` y `0` violaciones en consola.
- [x] **`Permissions-Policy`**: `camera=()` en todo el sitio salvo `/panel/pos/` (`camera=(self)` para escáner de códigos de barras).
- [x] **`Referrer-Policy`**: `strict-origin-when-cross-origin`.
- [x] **`Cross-Origin-Opener-Policy`**: `same-origin-allow-popups`.
- [x] **`X-Content-Type-Options`**: `nosniff` y **`X-Frame-Options`**: `DENY`.

---

## 8. Infraestructura, Secretos y Producción — **PASS**

- [x] **Secretos fuera del repositorio**: `.env` en `.gitignore` y no rastreado en Git; detector de secretos activo en GitHub Actions (`.github/workflows/pruebas.yml`).
- [x] **CI de seguridad**: `bandit` (SAST) y `pip-audit` (vulnerabilidades de dependencias) configurados en CI.
- [x] **Plantillas de error personalizadas**: `404.html`, `403.html` y `500.html` autónomas listas para `DEBUG=False`.
- [x] **Checklist obligatoria al desplegar en servidor de producción (`.env`):**
  1. `DEBUG=False`
  2. `SECRET_KEY` aleatorio de 50+ caracteres
  3. `ALLOWED_HOSTS` con el dominio real de producción
  4. `PAGOS_CLAVES_CIFRADO` con clave Fernet dedicada (`Fernet.generate_key()`)
  5. Variables SMTP reales (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS=True`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`)
  6. Opcional (si todos los subdominios usan HTTPS): `SECURE_HSTS_INCLUDE_SUBDOMAINS=True` y `SECURE_HSTS_PRELOAD=True`
