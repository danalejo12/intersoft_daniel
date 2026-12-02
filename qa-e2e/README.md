# QA E2E y Carga — InterSoft

Suite determinista de pruebas en navegador real (**Playwright** + **axe-core** WCAG 2 AA claro/oscuro) y prueba de carga (**k6**) contra un entorno local o *staging*.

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

```powershell
Set-Location qa-e2e
$env:INTERSOFT_EMAIL = "usuario_prueba_panel@ejemplo.com"
$env:INTERSOFT_PASSWORD = "password_prueba_local"
# Opcional para probar envío real de recordatorio de cartera:
# $env:INTERSOFT_REMINDER_EMAIL = "destino_prueba@ejemplo.com"

npm run test:e2e
npm run report
```

## 4. Ejecutar prueba de carga (`k6`, hasta 50 usuarios simultáneos)

```powershell
k6 run carga.js
```
