# Límites de los datos de entrada — InterSoft

**Fecha:** 26 de noviembre de 2026 · **Código:** `intersoft/core/limites.py` · **Pruebas:** `core/tests_limites.py`, `core/tests_caja_negra.py`, `core/tests_validacion_entradas.py`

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
| Peso de una unidad | **0 a 1.000.000 g** (1 tonelada) | Lo más pesado que envía un comercio pequeño. |
| Duración de un servicio en la agenda | **1 a 1.440 minutos** (un día) | Una cita no dura más de un día. |
| Días gratis de un plan (consola) | **1 a 3.650** (10 años) | Un número enorme desbordaba la fecha de vencimiento. |
| Límite de productos de un plan | **0 a 1.000.000** | |
| Límite de usuarios de un plan | **0 a 10.000** | |
| Cupos de fundador | **0 a 1.000.000** | |

## 4. Textos

| Dato | Límite |
|---|---|
| Nombres, códigos, NIT, direcciones, correos y teléfonos | El largo de cada campo (por ejemplo, nombre 150, código 30, NIT 20, dirección 200, correo 150) y las reglas de formato de `core/validadores.py`. |
| Descripción de producto, PQRS y reportes de soporte | 5.000 caracteres |
| Observaciones, anuncios y respuestas | 2.000 a 4.000 caracteres |
| Comentarios | 1.000 caracteres |

El navegador corta lo que se pega por encima del límite, así que no se congela. El servidor también lo valida.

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
