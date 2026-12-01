"""Genera scripts/auditoria_limites.sql: consultas de SOLO LECTURA que encuentran los registros que no caben en las
reglas de LIMITES (intersoft/core/validadores.py) antes de aplicar las migraciones que reducen las columnas.

Uso, desde la carpeta intersoft/:
    python manage.py shell -c "exec(open('../scripts/generar_auditoria_limites.py', encoding='utf-8').read())"

Luego, en psql o pgAdmin, ejecutar scripts/auditoria_limites.sql. Si devuelve filas, la migración de datos
(core 0040) las reporta y, si alguna impide reducir una columna, se detiene sin recortar nada."""
from pathlib import Path

from django.apps import apps
from django.db import models

from core.campos import CampoCorreo, CampoTexto, CampoTextoLargo, Departamento
from core.validadores import LIMITES

APPS = {"core", "suscripciones", "plataforma", "pqrs", "soporte", "datos_personales"}
consultas = []
for modelo in apps.get_models():
    if modelo._meta.app_label not in APPS:
        continue
    tabla = modelo._meta.db_table
    for campo in modelo._meta.concrete_fields:
        etiqueta = f"{modelo._meta.label}.{campo.name}"
        col = campo.column
        if isinstance(campo, (CampoTexto, CampoTextoLargo, CampoCorreo)):
            # Campos con tipo de LIMITES: mínimo y máximo de la regla
            minimo, maximo = LIMITES[campo.tipo]
            consultas.append(
                f"SELECT '{etiqueta}' AS campo, id::text AS id, length({col}) AS largo, "
                f"'{campo.tipo} {minimo}-{maximo}' AS regla FROM {tabla} "
                f"WHERE length({col}) > {maximo} OR ({col} <> '' AND length(trim({col})) < {minimo})"
            )
        elif isinstance(campo, (models.CharField, models.SlugField)) and campo.max_length:
            # Resto de campos de texto con tamaño fijo (ej.: slug): solo el máximo de la columna
            consultas.append(
                f"SELECT '{etiqueta}' AS campo, id::text AS id, length({col}) AS largo, "
                f"'máximo {campo.max_length}' AS regla FROM {tabla} WHERE length({col}) > {campo.max_length}"
            )
        if campo.name == "departamento" and campo.choices:
            lista = ", ".join("'" + valor.replace("'", "''") + "'" for valor in Departamento.values)
            consultas.append(
                f"SELECT '{etiqueta}' AS campo, id::text AS id, length({col}) AS largo, "
                f"'fuera de la lista: ' || {col} AS regla FROM {tabla} WHERE {col} NOT IN ({lista})"
            )

# Reglas de formato. El dígito de verificación del NIT (módulo 11) no se calcula en SQL: lo revisa la migración.
consultas.append("SELECT 'core.Producto.codigo' AS campo, id::text AS id, length(codigo) AS largo, "
                 "'con espacios o minúsculas: ' || codigo AS regla FROM core_producto "
                 "WHERE codigo ~ '\\s' OR codigo <> upper(codigo)")
consultas.append("SELECT 'core.Empresa.nit' AS campo, id::text AS id, length(nit) AS largo, "
                 "'sin dígito de verificación: ' || nit AS regla FROM core_empresa WHERE nit !~ '^[0-9]{6,10}-[0-9]$'")

encabezado = ("-- Generado por scripts/generar_auditoria_limites.py a partir de LIMITES. SOLO LECTURA.\n"
              "-- Cada fila es un registro que no cumple las reglas nuevas: campo, id, largo y regla.\n")
destino = Path("..") / "scripts" / "auditoria_limites.sql"
destino.write_text(encabezado + "\nUNION ALL\n".join(consultas) + "\nORDER BY campo, largo DESC;\n", encoding="utf-8")
print(f"{len(consultas)} consultas escritas en {destino}")
