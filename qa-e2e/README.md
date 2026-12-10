# QA E2E y Carga — InterSoft

Suite determinista de pruebas en navegador real (**Playwright** + **axe-core** WCAG 2 AA claro/oscuro, escritorio y móvil `390×844`) y prueba de carga (**k6**) contra un entorno local o *staging*.

> Nunca apuntar estas pruebas a producción ni usar credenciales reales.

## 1. Requisitos e instalación

```powershell
Set-Location qa-e2e
npm install
npx playwright install chromium
```

## 2. Levantar InterSoft en otra terminal

```powershell
Set-Location intersoft
python manage.py runserver 127.0.0.1:8000
```

## 3. Ejecutar pruebas E2E + Accesibilidad (`Playwright + axe-core`)

La suite incluye **14 pruebas** que cubren Marketplace, Login, Dashboard, Productos (Catálogo PDF), ERP (Cartera, Compras, Bodegas/Traslados, Nómina y Agenda/Citas + CSV), POS (ticket PDF), Facturación (PDF + anulación), Checkout Marketplace, PQRS, Consola interna `/plataforma/` (con 2FA TOTP) y diseño responsive móvil (`390×844`).

```powershell
Set-Location qa-e2e
$env:INTERSOFT_EMAIL = "usuario_prueba_panel@ejemplo.com"
$env:INTERSOFT_PASSWORD = "password_prueba_local"
# Opcional para probar envío real de recordatorio de cartera:
# $env:INTERSOFT_REMINDER_EMAIL = "destino_prueba@ejemplo.com"
# Opcionales para auditar la consola interna /plataforma/ (si difiere del usuario de panel o ya tiene TOTP activo):
# $env:INTERSOFT_ADMIN_EMAIL = "admin_plataforma@ejemplo.com"
# $env:INTERSOFT_ADMIN_PASSWORD = "password_admin_local"
# $env:INTERSOFT_ADMIN_TOTP_SECRET = "SECRETO_BASE32_TOTP_LOCAL"

npm run test:e2e
npm run report
```

## 4. Ejecutar prueba de carga (`k6`, hasta 50 usuarios simultáneos)

```powershell
k6 run carga.js
```

## 5. Ejecución en GitHub Actions (CI)

El workflow [`.github/workflows/pruebas.yml`](../.github/workflows/pruebas.yml) incluye el job opcional `e2e_playwright`, que corre automáticamente en:

- `push` a las ramas `main` o `figma-intersoft`.
- `pull_request` que tenga la etiqueta **`e2e`**.
- Ejecución manual (**Actions → Pruebas → Run workflow**) con la opción `ejecutar_e2e` activa.

El job usa PostgreSQL temporal y [`seed_ci.py`](./seed_ci.py) para crear datos desechables de prueba, ejecuta las 14 pruebas de Playwright + `axe-core` y guarda el resultado como artefacto descargable **`playwright-report`** (retención de 7 días).
