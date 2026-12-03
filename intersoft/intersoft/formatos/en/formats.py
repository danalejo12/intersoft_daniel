"""Inglés con números al estilo colombiano.

Los precios son pesos colombianos (COP) en cualquier idioma: $1.250.000 y $12.500,50. Con los formatos de fábrica
de Django, floatformat:"0g" cambiaría a $1,250,000 en inglés. Aquí se conservan las fechas y horas del inglés y
solo se cambian los separadores de números, para que sean los mismos de es-co."""
from django.conf.locale.en.formats import *  # noqa: F403 (fechas, horas y formatos de entrada del inglés)

DECIMAL_SEPARATOR = ","
THOUSAND_SEPARATOR = "."
NUMBER_GROUPING = 3
