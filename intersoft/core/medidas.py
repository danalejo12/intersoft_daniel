"""Unidades de medida de los productos: la presentación que ve el comprador y el peso para el envío.

- Presentación (contenido): cuánto trae el producto. Unidades, peso (g, kg, lb, oz) o volumen (ml, L, gal).
  Solo se muestra: «Aceite de oliva · 1 L», «Arroz · 5 lb», «Huevos · 30 unidades».
- Peso para el envío: se puede escribir en g, kg, lb u oz, pero siempre se guarda en gramos
  (Producto.peso_gramos), que es lo que usa el cálculo del envío por kilo (compras.calcular_costo_envio).
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext


class UnidadContenido(models.TextChoices):
    """Unidades más usadas en el mundo para presentar un producto. El código es lo que se guarda."""
    UNIDAD = "und", _("Unidades")
    GRAMO = "g", _("Gramos (g)")
    KILOGRAMO = "kg", _("Kilogramos (kg)")
    LIBRA = "lb", _("Libras (lb)")
    ONZA = "oz", _("Onzas (oz)")
    MILILITRO = "ml", _("Mililitros (ml)")
    LITRO = "l", _("Litros (L)")
    GALON = "gal", _("Galones (gal)")


class UnidadPeso(models.TextChoices):
    """Unidades en que se puede escribir el peso para el envío."""
    GRAMO = "g", _("Gramos (g)")
    KILOGRAMO = "kg", _("Kilogramos (kg)")
    LIBRA = "lb", _("Libras (lb)")
    ONZA = "oz", _("Onzas (oz)")


# Gramos que tiene cada unidad de peso (libra y onza internacionales, definición exacta de 1959)
GRAMOS_POR_UNIDAD = {
    UnidadPeso.GRAMO: Decimal("1"),
    UnidadPeso.KILOGRAMO: Decimal("1000"),
    UnidadPeso.LIBRA: Decimal("453.59237"),
    UnidadPeso.ONZA: Decimal("28.349523125"),
}

# Símbolo con que se muestra la presentación. Es igual en español y en inglés.
SIMBOLOS = {"g": "g", "kg": "kg", "lb": "lb", "oz": "oz", "ml": "ml", "l": "L", "gal": "gal"}


def a_gramos(valor, unidad):
    """Convierte un peso escrito en `unidad` a gramos enteros (redondeando al gramo más cercano)."""
    gramos = Decimal(valor) * GRAMOS_POR_UNIDAD[unidad]
    return int(gramos.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def peso_para_mostrar(gramos):
    """(valor, unidad) para mostrar al editar un peso guardado en gramos: kilos si es un número exacto de kilos."""
    gramos = int(gramos or 0)
    if gramos >= 1000 and gramos % 1000 == 0:
        return gramos // 1000, UnidadPeso.KILOGRAMO
    return gramos, UnidadPeso.GRAMO


def numero(valor):
    """Cantidad sin ceros sobrantes y con coma decimal, como se escribe en Colombia: 1, 1,5, 0,25."""
    texto = format(Decimal(valor).normalize(), "f")
    return texto.replace(".", ",")


def presentacion(cantidad, unidad):
    """Texto de la presentación: «1 L», «500 g», «1 unidad», «30 unidades». Vacío si falta alguno de los dos."""
    if cantidad is None or not unidad:
        return ""
    if unidad == UnidadContenido.UNIDAD:
        n = numero(cantidad)
        return ngettext("%(n)s unidad", "%(n)s unidades", 1 if Decimal(cantidad) == 1 else 2) % {"n": n}
    return f"{numero(cantidad)} {SIMBOLOS[unidad]}"
