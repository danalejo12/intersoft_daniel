# CLAUDE.md — guía para Claude Code en InterSoft

Este archivo lo lee Claude Code al abrir el repositorio. Dice cómo trabajar en el proyecto, qué reglas no se cambian sin preguntar y en qué punto va el trabajo. **Actualiza la sección «Estado actual» al terminar cada tarea.**

## Idioma

Responde siempre en **español**. Los commits, la documentación y los comentarios del código también van en español.

## Proyecto

- Plataforma web multiempresa: SaaS, marketplace, punto de venta (POS) y ERP.
- Django 6.1, Python 3.14, PostgreSQL 16+ y plantillas de Django (sin framework de frontend).
- Repositorio: `github.com/danalejo12/intersoft_daniel`, rama principal `main`.
- Código en `intersoft/`. Apps: `core`, `suscripciones`, `plataforma`, `pqrs`, `soporte` y `datos_personales`.
- Las credenciales de la base van en `intersoft/.env`, que no se sube a git (plantilla en `intersoft/.env.example`).

## Comandos

Desde la raíz del repositorio, con el entorno virtual activo (`.venv`):

```bash
python intersoft/manage.py check
python intersoft/manage.py makemigrations --check --dry-run   # no debe generar nada
ruff check intersoft                                           # usa intersoft/ruff.toml
python intersoft/manage.py test --noinput                      # suite completa: 978 pruebas, unos 20 minutos
python intersoft/manage.py test core.tests_tipos_limites --noinput   # solo los límites de texto
```

Para una corrida larga, guarda la salida en un archivo y lee solo el resumen final.

## Forma de trabajo

1. Trabaja una tarea a la vez.
2. Antes de cada commit, la suite completa debe estar en verde, ruff limpio y `makemigrations --check` sin cambios.
3. Si cambias pruebas existentes, informa cuáles cambiaron y si fue solo el dato de prueba o también el valor esperado.
4. Los commits siguen el formato `tipo: descripción` (feat, fix, refactor, docs, test, chore, perf o ci).
5. Al terminar una tarea, actualiza el `README.md`, `docs/calidad/` y la sección «Estado actual» de este archivo.
6. Haz commit y push solo cuando el usuario lo pida.

## Reglas que no se cambian sin preguntar

- **`LIMITES` en `intersoft/core/validadores.py` es la única fuente de los límites de texto** (16 tipos). Ningún largo de texto se escribe a mano en modelos, formularios o plantillas.
- Los campos de texto se declaran con **`campo(tipo)`** (`core/campos.py`). Así se aplica el mismo límite en el HTML (`minlength`/`maxlength`), en el validador y en la columna de la base.
- El **NIT siempre se guarda con su dígito de verificación** (módulo 11 de la DIAN). Ejemplo: `900123456` se guarda como `900123456-8`.
- **Campos excluidos a propósito de `LIMITES`:** pagos y llaves, copias de facturas DIAN, registros técnicos, `Permiso.codigo` y `FeatureFlag.codigo`.
- En el navegador **no se usa el atributo `pattern`** (decisión de la tarea 9, explicada en `docs/calidad/limites-de-datos.md`).
- Los cambios de cantidades y dinero van en `core/limites.py`.
- La cadena de migraciones es una sola: nunca se crean dos migraciones hoja en la misma app.
- **No toques `docs/aprendizaje/`.** Son archivos personales del autor que no están en git.
- No subas a git `*.log`, `test_*.txt`, respaldos (`*.dump`) ni `.env`.

## Migrar una base con datos

Las migraciones `core 0040_validacion_datos` y `0041`, y las de `columnas_con_limites` de las demás apps, aplican los límites de texto.

1. Haz un respaldo: `pg_dump -Fc -f respaldo.dump <base>`.
2. Corre la auditoría de solo lectura `scripts/auditoria_limites.sql`. Se regenera con `scripts/generar_auditoria_limites.py`. Si la base va por debajo de `core 0039`, la auditoría falla por tablas que faltan; en ese caso basta con migrar.
3. Corrige a mano lo que la auditoría marque y luego ejecuta `python intersoft/manage.py migrate`.

Si algún dato no cabe, la 0040 se detiene sin recortar y lo lista con `[BLOQUEA]`.

## Estado actual (2 de diciembre de 2026)

**Plan de validación de datos (9 tareas): terminado en el código.** Último commit en `main`: `2f5a3e6`. Suite: 978 pruebas OK (1 omitida). Ruff limpio.

| Tarea | Estado |
|---|---|
| 1–6 | Validadores, `campo(tipo)`, NIT y restricciones en la base: hechas |
| 7: migraciones de límites | Código listo (0040, 0041 y `columnas_con_limites`). Aplicadas en la base local de Laragon. **Faltan los cambios manuales en la base original** (ver «Pendientes») |
| 8: pruebas por tipo | `core/tests_tipos_limites.py` (commit `7f602a8`) |
| 9: `pattern` en el navegador | Descartada a propósito; decisión documentada |
| Unión con `figma-intersoft` (Miguel) | Hecha en `c56dfd0` |

## Pendientes

1. **Base original del PC del autor (PostgreSQL 18):** primero `git pull`, respaldo y auditoría. Luego aplica estos 6 cambios aprobados **antes** de `migrate`:
   - Empresa `25b42049`: nombre «Prueba Nombre Largo QA», slug `prueba-nombre-largo-qa`, NIT `900123456-7` → `900000101-0`.
   - Categoría `74366c8a`: nombre «Categoría límite QA».
   - CuentaContable `71c8cbe7` (2408): nombre «Impuesto sobre las ventas por pagar».
   - «Prueba NIT Cero SAS»: NIT `0` → `900000103-5` (no borrarla).
   - «Prueba NIT 20 Nueves»: NIT → `900000102-8`.
   - «Prueba NIT Guiones SAS»: NIT `---1---` → `900000104-2`.

   Corrige también estos dígitos de verificación cuando no choquen con otro NIT: Empresa `901777666-5` → `-8`, «Empresa Limite QA» `901888777-1` → `-3`, Proveedor `800123456-7` → `-5` y Cliente `900123456-7` → `-8`.

   Solo reporta, sin tocar: el Cliente `9001234567`, los textos largos, el pedido #16 con dirección «a» y el código «dup-case».

   Después: `migrate`, `showmigrations` y la suite completa.
2. **Miguel:** debe correr `scripts/auditoria_limites.sql` en su base antes de migrar.
3. **Rama `feat/idiomas-ingles`** (traducción al inglés, commit `0ca9968`): nunca se unió a `main`. Pregunta al usuario antes de unirla.
4. **Opcional, solo si el usuario lo pide:** `inputmode="tel"` en los campos de teléfono.

## Documentos de referencia

- `README.md`: instalación, pruebas, despliegue y estructura.
- `docs/calidad/limites-de-datos.md`: los límites de cantidades, dinero y texto, las migraciones y las pruebas.
- `docs/calidad/`: informes de pruebas, ISO 25010 y Ley 1581.
- `docs/estado-erp.md`: estado de los módulos del ERP.
