"""Límites de los datos numéricos según la lógica del negocio (26 de noviembre de 2026).

Un número gigante (por ejemplo al reponer un producto) desbordaba la base de datos y la página se caía con
error 500. Estos límites se validan en los formularios, en los modelos y en los servicios, y
`ErrorDeDatosMiddleware` es la última red: si algo se escapa, muestra un mensaje en vez de caerse.

Están pensados para un comercio pequeño o mediano en Colombia (pesos colombianos, sin decimales de unidades).
Para cambiar un límite basta con cambiarlo aquí."""
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.utils.translation import gettext

# ---------- Unidades ----------
# Unidades en una sola operación: reponer, ajustar, trasladar, vender, comprar a proveedor, producir.
CANTIDAD_MAXIMA = 1_000_000
# Existencias de un producto en una bodega (y en total). La base de datos admite hasta 2.147.483.647.
STOCK_MAXIMO = 10_000_000
# Líneas distintas en una venta de caja o en una factura.
LINEAS_MAXIMAS = 200
# Peso de una unidad de producto: hasta una tonelada.
PESO_MAXIMO_GRAMOS = 1_000_000
# Contenido de una presentación (1 L, 500 g, 30 unidades): hasta un millón de su unidad, con tres decimales.
CONTENIDO_MAXIMO = Decimal("1000000")
CONTENIDO_MINIMO = Decimal("0.001")
# Duración de un servicio en la agenda: hasta un día completo.
DURACION_MAXIMA_MINUTOS = 24 * 60

# ---------- Dinero (pesos colombianos) ----------
# Precio o costo de una unidad: hasta mil millones de pesos.
PRECIO_MAXIMO = Decimal("1000000000")
# Total de un documento (factura, pedido, compra) o de un movimiento de dinero: lo que cabe en la base de
# datos (14 dígitos con 2 decimales).
TOTAL_MAXIMO = Decimal("999999999999.99")


def formato(valor):
    """Número con puntos de miles, como se escribe en Colombia: 1.000.000."""
    return f"{valor:,.0f}".replace(",", ".")


# Validadores listos para los modelos y formularios
validadores_cantidad = [MinValueValidator(1), MaxValueValidator(CANTIDAD_MAXIMA)]
validadores_stock = [MinValueValidator(0), MaxValueValidator(STOCK_MAXIMO)]
validadores_precio = [MinValueValidator(Decimal("0")), MaxValueValidator(PRECIO_MAXIMO)]


class LimiteExcedido(ValueError):
    """Un valor supera el límite del negocio. Es ValueError para que las pantallas muestren el mensaje."""

    @property
    def messages(self):
        """Igual que ValidationError, para las vistas que leen error.messages."""
        return [str(self)]


def verificar_cantidad(cantidad, *, minimo=1, maximo=None, nombre=None):
    """Valida unidades de una operación. Devuelve el entero o lanza LimiteExcedido con un mensaje claro."""
    tope = CANTIDAD_MAXIMA if maximo is None else maximo
    nombre = nombre or gettext("La cantidad")  # aquí y no en la firma: se traduce en el idioma de la petición
    try:
        cantidad = int(cantidad)
    except (TypeError, ValueError):
        raise LimiteExcedido(gettext("%(nombre)s debe ser un número entero.") % {"nombre": nombre}) from None
    if cantidad < minimo:
        raise LimiteExcedido(gettext("%(nombre)s debe ser al menos %(minimo)s.") % {"nombre": nombre, "minimo": formato(minimo)})
    if cantidad > tope:
        raise LimiteExcedido(gettext("%(nombre)s no puede superar %(tope)s unidades por operación.")
                             % {"nombre": nombre, "tope": formato(tope)})
    return cantidad


def verificar_stock_resultante(nuevo, nombre_producto):
    """El stock que quedaría después de un movimiento no puede superar STOCK_MAXIMO."""
    if nuevo > STOCK_MAXIMO:
        raise LimiteExcedido(
            gettext("El stock de %(producto)s quedaría en %(nuevo)s; el máximo por bodega es %(maximo)s unidades.")
            % {"producto": nombre_producto, "nuevo": formato(nuevo), "maximo": formato(STOCK_MAXIMO)}
        )


def verificar_total(total, documento=None):
    """El total de un documento debe caber en la base de datos."""
    if total > TOTAL_MAXIMO:
        raise LimiteExcedido(
            gettext("%(documento)s supera el máximo permitido ($ %(maximo)s). Divide la operación en varias.")
            % {"documento": documento or gettext("El total"), "maximo": formato(TOTAL_MAXIMO)}
        )
