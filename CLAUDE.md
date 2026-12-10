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
python intersoft/manage.py test --noinput                      # suite completa: 1017 pruebas, unos 12 minutos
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
- **Cada computador tiene su propia base local.** Las migraciones son solo para cambios de estructura o transformaciones que apliquen a cualquier base; **nunca para corregir registros puntuales de un equipo**. Esos datos se corrigen a mano en la base donde están.
- **No toques `docs/aprendizaje/`.** Son archivos personales del autor que no están en git.
- No subas a git `*.log`, `test_*.txt`, respaldos (`*.dump`) ni `.env`.

## Idiomas (español e inglés)

El español es el idioma original. El inglés se traduce con el sistema estándar de Django (`gettext`).

- **Marcar textos:** `{% translate %}` y `{% blocktranslate %}` en plantillas; `gettext` en vistas; **`gettext_lazy`** en `validadores.py`, modelos, formularios y constantes de módulo; `gettext()` del catálogo `/jsi18n/` en JavaScript (llamado así, no con un alias, o `makemessages` no lo encuentra).
- **Precios en pesos colombianos en cualquier idioma:** `FORMAT_MODULE_PATH` usa `intersoft/formatos/en/formats.py`, que conserva las fechas del inglés pero deja los separadores de `es-co` (`$1.250.000` y `$12.500,50`). No se cambia sin preguntar.
- **Una palabra con dos sentidos** se separa con contexto: `{% translate "Por pagar" context "pedido" %}` / `pgettext_lazy("pedido", ...)` («Awaiting payment» para el comprador, «Payable» en el ERP).
- **Sin f-strings en textos traducibles:** se usan marcadores con nombre, `_("Mínimo %(n)s caracteres") % {"n": n}`. Un `%` literal se escribe `%%`.
- **Generar y traducir:** `python manage.py makemessages -l en` y `makemessages -d djangojs -l en` (con `--ignore=staticfiles --ignore=media --ignore=qa-e2e`). Las traducciones viejas de la rama `feat/idiomas-ingles` están en `scripts/i18n/compendio_en.po`: se reutilizan con `msgmerge`. **Toda entrada fuzzy se revisa a mano** antes de quitarle la marca (`msgmerge` empareja por letras, no por significado).
- **Compilar:** `python manage.py compilemessages`. Los `.mo` **no se suben a git**; el Dockerfile y el CI (`pruebas.yml`) los compilan. En Windows se necesita gettext (`winget install mlocati.GetText`).
- `core.tests_idiomas` falla si un `.po` tiene frases vacías o fuzzy.
- La traducción avanza por fases, con un PR cada una: marketplace, registro, pago, correos, panel y consola.
- En los textos de la Ley 1581, la versión en inglés indica que **prevalece la versión en español** (`core/tienda/legal/aviso_traduccion.html`). La prueba de la autorización (`AutorizacionDatos.finalidades`) se guarda siempre en español.
- **Idioma del usuario:** `Usuario.idioma` se guarda al registrarse y al cambiar de idioma con sesión (`views_idiomas.cambiar_idioma`, ruta `set_language`). Los correos se envían dentro de `translation.override(usuario.idioma)` (ejemplo: `RecuperarContrasenaForm`).

## Migrar una base con datos

Las migraciones `core 0040_validacion_datos` y `0041`, y las de `columnas_con_limites` de las demás apps, aplican los límites de texto.

1. Haz un respaldo: `pg_dump -Fc -f respaldo.dump <base>`.
2. Corre la auditoría de solo lectura `scripts/auditoria_limites.sql`. Se regenera con `scripts/generar_auditoria_limites.py`. Si la base va por debajo de `core 0039`, la auditoría falla por tablas que faltan; en ese caso basta con migrar.
3. Corrige a mano lo que la auditoría marque y luego ejecuta `python intersoft/manage.py migrate`.

Si algún dato no cabe, la 0040 se detiene sin recortar y lo lista con `[BLOQUEA]`. En ese caso, corrige esos datos **en esa misma base** y vuelve a ejecutar `migrate`. No se modifica la 0040 ni se crean migraciones para esos registros.

**No restaures ningún respaldo anterior al 1 de diciembre de 2026:** son de antes de las correcciones de datos y de las migraciones de límites. El respaldo de referencia de la base del autor es `respaldos/intersoft_pg18_2026-12-02.dump` (no está en git).

## Estado actual (8 de diciembre de 2026)

**Inglés por fases.** Fase 1 (marketplace): PR #6. Fase 2 (registro, legales, `Usuario.idioma` con la migración `core 0042`): PR #7; la 0042 está aplicada en la base del autor desde el 3 de diciembre de 2026 (respaldo previo: `intersoft_pg18_2026-12-03_antes_0042.dump`). Fase 3 (pago: compra, pedidos, cupones y formato de pesos): rama `feat/i18n-pago`. Faltan: correos, panel y consola.


**Cambios del 8 de diciembre de 2026 (en `feat/i18n-pago`):**
- **Contraseña de 8 a 64 caracteres:** `LIMITE_CONTRASENA` y `LongitudContrasenaValidator` en `validadores.py` (reemplaza a `MinimumLengthValidator`). No va en `LIMITES` porque la columna `password` guarda el hash y conserva sus 128.
- **Prueba gratis y fecha del equipo** (hallazgo de la exposición): `Suscripcion.esta_vigente` revisa `vence_en` sin esperar a la tarea periódica, y las suscripciones usan la hora universal de internet (`core/reloj.py`: NTP con respaldo HTTP, avanzada con `time.monotonic()`; `python manage.py reloj` la muestra). Sin internet, `Suscripcion.reloj_visto` (migración `suscripciones 0008`) impide que atrasar el reloj devuelva días. Las tareas con última ejecución en el futuro ya no se congelan. Solo las suscripciones usan la hora universal; pedidos, facturas y caja siguen con la del equipo.
- **Unidades de medida del producto** (`core/medidas.py`, migración `core 0043`): presentación (unidades, g, kg, lb, oz, ml, L, gal) y peso de envío escrito en g, kg, lb u oz, guardado en gramos.
- Las migraciones `suscripciones 0008` y `core 0043` faltan por aplicar en la base del autor y en la de Miguel.

**Plan de validación de datos (9 tareas): terminado en el código.** Suite: 1047 pruebas OK (1 omitida). Ruff limpio (instalado en `env` el 10 de diciembre de 2026). La suite se corre desde `intersoft/` (desde la raíz no encuentra pruebas).

| Tarea | Estado |
|---|---|
| 1–6 | Validadores, `campo(tipo)`, NIT y restricciones en la base: hechas |
| 7: migraciones de límites | Hecha. 0040, 0041 y `columnas_con_limites` aplicadas en la base del autor (PostgreSQL 18) el 1 de diciembre de 2026, después de corregir a mano sus datos de QA. Respaldo de referencia: `intersoft_pg18_2026-12-02.dump` |
| 8: pruebas por tipo | `core/tests_tipos_limites.py` (commit `7f602a8`) |
| 9: `pattern` en el navegador | Descartada a propósito; decisión documentada |
| Unión con `figma-intersoft` (Miguel) | Hecha en `c56dfd0` |

## Pendientes

1. **Miguel:** debe correr `scripts/auditoria_limites.sql` en su base antes de migrar. Si la 0040 se detiene, corrige sus datos en su base y vuelve a migrar.
2. **Inglés, fases 4 a 6:** correos, panel y consola (incluye `pagos/resultado` y `pagos/simulador`, que son del panel). La rama vieja `feat/idiomas-ingles` no se une: sus traducciones se reutilizan desde `scripts/i18n/compendio_en.po`.
3. **Opcional, solo si el usuario lo pide:** `inputmode="tel"` en los campos de teléfono.

Datos de QA de la base del autor: corregidos el 1 de diciembre de 2026. No queda ningún cambio manual pendiente.

## Documentos de referencia

- `README.md`: instalación, pruebas, despliegue y estructura.
- `docs/calidad/limites-de-datos.md`: los límites de cantidades, dinero y texto, las migraciones y las pruebas.
- `docs/calidad/`: informes de pruebas, ISO 25010 y Ley 1581.
- `docs/estado-erp.md`: estado de los módulos del ERP.
