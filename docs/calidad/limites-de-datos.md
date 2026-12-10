# Límites de los datos de entrada — InterSoft

**Fecha:** 26 de noviembre de 2026 · **Actualizado:** 1 de diciembre de 2026 (textos) · **Código:** `intersoft/core/limites.py` (cantidades y dinero), `intersoft/core/validadores.py` y `intersoft/core/campos.py` (textos) · **Pruebas:** `core/tests_limites.py`, `core/tests_tipos_limites.py`, `core/tests_caja_negra.py`, `core/tests_validacion_entradas.py`

## Por qué

Al reponer un producto con un número enorme, el stock superaba lo que cabe en la base de datos (2.147.483.647) y la página se caía con error 500.

Ahora cada campo tiene un límite pensado para la operación de un comercio pequeño o mediano en Colombia. El límite se valida en tres capas:

1. **Formulario:** el error aparece junto al campo.
2. **Modelo:** aplica en todas las pantallas, el admin y las importaciones.
3. **Servicio:** aplica en el único punto por donde cambia el stock o se calcula un total.

Si algo se escapara, una red de seguridad (`ErrorDeDatosMiddleware`) muestra un mensaje en vez de caerse.

Para cambiar un límite basta con editar `core/limites.py`.

---

## 1. Cantidades (unidades)

| Dato | Límite | Razón |
|---|---|---|
| Unidades por operación: reponer, ajustar (±), trasladar, vender en factura, comprar a proveedor, producir, insumos | **1 a 1.000.000** | Ningún comercio pequeño mueve más de un millón de unidades en una sola operación; un número mayor es casi siempre un error de digitación. |
| Stock de un producto en una bodega | **0 a 10.000.000** | Diez veces el máximo por operación; muy por debajo del tope técnico de la base de datos. Si una entrada lo superaría, se rechaza con un mensaje. |
| Stock inicial al crear el producto | **0 a 1.000.000** | Es una entrada más. |
| Stock mínimo (producto y bodega) | **0 a 1.000.000** | No tiene sentido alertar por encima del máximo de una operación. |
| Conteo físico | **0 a 10.000.000** | Lo mismo que el stock máximo. |
| Venta en caja (POS) por producto | **1 a 9.999** | Ya existía: en el mostrador nunca se venden más unidades de un producto a la vez. |
| Productos distintos en una venta de caja | **hasta 200** | Una venta real no tiene más líneas; evita peticiones gigantes. |
| Carrito del marketplace por producto | **hasta 99** (y lo disponible) | Ya existía. |

## 2. Dinero (pesos colombianos)

| Dato | Límite | Razón |
|---|---|---|
| Precio de un producto o servicio, costo de compra | **$ 0 a $ 1.000.000.000** | Mil millones por unidad cubre desde un dulce hasta maquinaria. |
| Total de una factura, pedido o compra | **hasta $ 999.999.999.999,99** | Es lo que cabe en la base de datos. Si una operación lo supera, se pide dividirla. |
| Pagos y base de caja del POS | **hasta $ 999.999.999.999,99** | Ya existía. |
| Montos del ERP (tesorería, cartera, nómina, asientos) | **hasta $ 999.999.999.999,99** | Lo controla el número de dígitos del campo. |
| IVA y porcentajes | **0 a 100** | Ya existía. |

## 3. Otros datos

| Dato | Límite | Razón |
|---|---|---|
| Peso de una unidad | **0 a 1.000.000 g** (1 tonelada) | Lo más pesado que envía un comercio pequeño. Se puede escribir en g (entero), kg, lb u oz; se convierte a gramos y el tope es el mismo en cualquier unidad. |
| Contenido de la presentación (`contenido_cantidad`) | **0,001 a 1.000.000** de su unidad, con 3 decimales | Cantidad y unidad van juntas o ninguna (`ck_producto_contenido_completo`); las «unidades» se cuentan enteras. |
| Duración de un servicio en la agenda | **1 a 1.440 minutos** (un día) | Una cita no dura más de un día. |
| Días gratis de un plan (consola) | **1 a 3.650** (10 años) | Un número enorme desbordaba la fecha de vencimiento. |
| Límite de productos de un plan | **0 a 1.000.000** | |
| Límite de usuarios de un plan | **0 a 10.000** | |
| Cupos de fundador | **0 a 1.000.000** | |

## 4. Textos

Los límites de los textos salen de un solo lugar: `LIMITES` en `intersoft/core/validadores.py`. Cada número se aplica en tres capas a la vez:

1. **Navegador:** `campo(tipo)` (`core/campos.py`) pone `minlength` y `maxlength` en el HTML del formulario.
2. **Servidor:** el validador del tipo normaliza el texto (espacios, mayúsculas) y revisa largo y formato.
3. **Base de datos:** el largo de la columna es el máximo del tipo. En los campos críticos, una `CheckConstraint` (`longitud_minima`) exige además el mínimo, aunque alguien escriba sin pasar por Django.

Los largos se miden sobre el texto ya normalizado. El vacío lo decide cada campo (`blank`), no el validador.

| Tipo | Mín.–máx. | Regla | Ejemplos |
|---|---|---|---|
| `nombre_persona` | 2–25 | Solo letras y un espacio entre palabras | Nombres y apellidos del usuario |
| `nombre_completo` | 5–60 | Como persona, con al menos dos palabras | Cliente, quien recibe, empleado |
| `nombre_negocio` | 2–50 | Letras, números y `. , & - '`; al menos una letra | Razón social |
| `nombre_general` | 2–40 | Letras, números y `. , & - ' ( ) / % +`; al menos una letra | Categorías, bodegas, roles, cuentas |
| `nombre_producto` | 3–80 | Como nombre general | Productos del marketplace |
| `ciudad` | 3–30 | Letras, espacios, punto y guion | Bogotá D.C. |
| `direccion` | 6–50 | Nomenclatura colombiana; letras y al menos un número | Calle 10 # 5-20 |
| `telefono` | 7–20 | Dígitos, espacios, guiones y `+` al inicio; de 7 a 15 dígitos reales | +57 300 123 4567 |
| `correo` | 6–80 | En minúsculas; máx. 64 antes de la @; dominio real | ana@correo.co |
| `documento` | 3–20 | Según el tipo: CC 3–10 dígitos, CE 6–12, PP 5–20 (sin guiones, en mayúsculas), NIT con dígito de verificación | 900123456-8 |
| `codigo` | 1–40 | Mayúsculas, números y `. - _ /` | SKU-001, TUBO-1/2 |
| `guia` | 6–40 | Letras, números y guiones | ABC-123456 |
| `referencia` | 2–60 | Al menos una letra o un número | Factura proveedor 4521 |
| `texto` | 3–250 | Contenido real (no relleno ni un carácter repetido) | Observaciones, comentarios |
| `texto_largo` | 10–500 | Igual que texto | Descripción de producto, ideas |
| `texto_legal` | 20–2000 | Igual que texto | PQRS y solicitudes de datos personales |

Los textos libres (`texto`, `texto_largo`, `texto_legal`) solo se recortan en los extremos: conservan los saltos de línea y los espacios internos. Los demás tipos dejan un solo espacio entre palabras.

**NIT.** Siempre se guarda con el dígito de verificación (módulo 11 de la DIAN). Si se escribe, se comprueba; si falta, se calcula (`900123456` → `900123456-8`). Los duplicados se buscan por el número base, sin el dígito.

**Campos excluidos a propósito:** pagos y llaves, copias de facturas DIAN, registros técnicos, `Permiso.codigo` y `FeatureFlag.codigo`.

**Contraseña.** No es un tipo de `LIMITES` porque no se guarda: la columna `password` guarda el hash (unos 90 caracteres) y conserva su `max_length=128`. Lo que escribe el usuario va de 8 a 64 caracteres (`LIMITE_CONTRASENA` en `validadores.py`), sin normalizar espacios. Lo aplica `LongitudContrasenaValidator` en `AUTH_PASSWORD_VALIDATORS` (reemplaza a `MinimumLengthValidator`) y `atributos_contrasena()` pone `minlength` y `maxlength` en el HTML.

### Migraciones de los límites (tarea 7)

| Migración | Qué hace |
|---|---|
| `core 0040_validacion_datos` | Revisa los datos existentes: completa el dígito de los NIT de 6 a 9 dígitos y reporta lo que no cumple. Si algo no cabe en las columnas nuevas, **se detiene sin recortar** y lista los registros con `[BLOQUEA]`. No se revierte: sus correcciones son de datos. |
| `core 0041` y las `columnas_con_limites` de `suscripciones`, `plataforma`, `pqrs`, `soporte` y `datos_personales` | Cambian el largo de las columnas y agregan las restricciones de longitud mínima. Dependen de la 0040. |

Antes de migrar una base con datos:

1. Haz un respaldo con `pg_dump -Fc`.
2. Corre la auditoría de solo lectura `scripts/auditoria_limites.sql`. Se regenera con `scripts/generar_auditoria_limites.py` cuando cambia `LIMITES`. Supone que la base ya tiene aplicadas las migraciones anteriores a la 0040: en una base más vieja falla por tablas que aún no existen, y en ese caso basta con migrar, porque la 0040 hace la misma revisión.
3. Corrige a mano lo que se marque y luego ejecuta `python manage.py migrate`.

### Pruebas

`core/tests_tipos_limites.py` tiene un `TestCase` por cada tipo de `LIMITES`: vacío, mínimo − 1, mínimo, máximo, máximo + 1, espacios dobles, números, símbolos, tildes y ñ. También prueba `campo(tipo)`: la normalización con `full_clean()`, `minlength` y `maxlength` en el HTML, y que saltarse Django con `update()` choca con la `CheckConstraint` (`IntegrityError`). Si se agrega un tipo a `LIMITES` sin su `TestCase`, una prueba falla.

### Reglas en el navegador (tarea 9)

En el navegador solo se ponen `minlength` y `maxlength`. No se usa el atributo `pattern`:
- El servidor normaliza antes de validar (por ejemplo, `sku-001` → `SKU-001`). Un `pattern` rechazaría en el navegador valores que el servidor sí acepta.
- La regla útil del teléfono (de 7 a 15 dígitos reales) no se puede expresar con `pattern`.
- Cada `pattern` sería una copia de una regex de `validadores.py` que puede desincronizarse. Además, los navegadores actuales evalúan `pattern` con el modo `v` de las expresiones regulares: ahí clases como `[0-9\s-]` son inválidas y el navegador las ignora sin avisar.

## 5. Tamaño de las peticiones

Lo controla Django con sus valores por defecto:
- máximo 2,5 MB de datos por formulario (sin contar archivos);
- máximo 1.000 campos por petición;
- imágenes de hasta 5 MB, revisadas por su contenido real.

---

## Red de seguridad

`core.middleware.ErrorDeDatosMiddleware` atrapa dos errores: el de la base de datos cuando un valor no cabe (`DataError`) y el de un límite del negocio (`LimiteExcedido`).
- En una pantalla normal, vuelve a la misma página con el mensaje.
- En la caja POS, que funciona con JSON, responde con el error en JSON.
- Deja una advertencia en el registro para corregir la validación que faltó.
- Cualquier otro error sigue su curso normal: no se esconden fallos reales.
