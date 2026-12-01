"""Migración de DATOS de la tarea 7 (plan de validación): se ejecuta ANTES de reducir columnas.

1. Corrige solo lo que tiene una única respuesta: los NIT de 6 a 9 dígitos sin dígito de verificación lo reciben
   (módulo 11 de la DIAN), si eso no choca con otro NIT ya guardado. Los de 10 dígitos sin guion son ambiguos
   (pueden traer el dígito pegado) y solo se reportan.
2. Reporta todo registro que no cumple las reglas (modelo, id, campo, longitud), sin recortar nada.
3. Se detiene si algún dato impediría la migración de columnas que sigue (un texto más largo que su nueva
   columna o más corto que un mínimo protegido en la base de datos). Para revisar antes: scripts/auditoria_limites.sql.

Las reglas están congeladas aquí (foto de LIMITES del 1 de diciembre de 2026) para que esta migración se comporte
igual aunque LIMITES cambie después. reverse_code es noop: el dígito agregado a un NIT es válido y no se quita."""
import re

from django.db import migrations

# (app, modelo, campo, tipo, mínimo, máximo, bloquea_si_excede)
REGLAS = [   ('core', 'Empresa', 'nombre', 'nombre_negocio', 2, 50, True),
    ('core', 'Empresa', 'nit', 'documento', 3, 20, True),
    ('core', 'Empresa', 'slug', 'slug', 1, 80, True),
    ('core', 'Empresa', 'email', 'correo', 6, 80, True),
    ('core', 'Empresa', 'telefono', 'telefono', 7, 20, True),
    ('core', 'Empresa', 'direccion', 'direccion', 6, 50, True),
    ('core', 'Empresa', 'descripcion', 'texto', 3, 250, False),
    ('core', 'Usuario', 'first_name', 'nombre_persona', 2, 25, True),
    ('core', 'Usuario', 'last_name', 'nombre_persona', 2, 25, True),
    ('core', 'Usuario', 'email', 'correo', 6, 80, True),
    ('core', 'Usuario', 'telefono', 'telefono', 7, 20, True),
    ('core', 'Usuario', 'cargo', 'nombre_general', 2, 40, True),
    ('core', 'Usuario', 'descripcion', 'texto', 3, 250, False),
    ('core', 'Rol', 'nombre', 'nombre_general', 2, 40, True),
    ('core', 'Rol', 'descripcion', 'texto', 3, 250, True),
    ('core', 'Cliente', 'numero_documento', 'documento', 3, 20, True),
    ('core', 'Cliente', 'email', 'correo', 6, 80, True),
    ('core', 'Cliente', 'telefono', 'telefono', 7, 20, True),
    ('core', 'Cliente', 'direccion', 'direccion', 6, 50, True),
    ('core', 'Categoria', 'nombre', 'nombre_general', 2, 40, True),
    ('core', 'Producto', 'codigo', 'codigo', 1, 40, True),
    ('core', 'Producto', 'nombre', 'nombre_producto', 3, 80, True),
    ('core', 'Producto', 'descripcion', 'texto_largo', 10, 500, False),
    ('core', 'Producto', 'imagen_credito', 'texto', 3, 250, True),
    ('core', 'MovimientoInventario', 'referencia', 'referencia', 2, 60, True),
    ('core', 'Bodega', 'nombre', 'nombre_general', 2, 40, True),
    ('core', 'Bodega', 'direccion', 'direccion', 6, 50, True),
    ('core', 'ConteoFisico', 'observaciones', 'texto', 3, 250, True),
    ('core', 'Factura', 'observaciones', 'texto_largo', 10, 500, False),
    ('core', 'CuponTienda', 'codigo', 'codigo', 1, 40, True),
    ('core', 'Pedido', 'cupon_codigo', 'codigo', 1, 40, True),
    ('core', 'Pedido', 'transportadora', 'nombre_negocio', 2, 50, True),
    ('core', 'Pedido', 'numero_guia', 'guia', 6, 40, True),
    ('core', 'Pedido', 'reembolso_nota', 'texto', 3, 250, True),
    ('core', 'Pedido', 'numero_documento', 'documento', 3, 20, True),
    ('core', 'Pedido', 'nombre', 'nombre_completo', 5, 60, True),
    ('core', 'Pedido', 'email', 'correo', 6, 80, True),
    ('core', 'Pedido', 'telefono', 'telefono', 7, 20, True),
    ('core', 'Pedido', 'ciudad', 'ciudad', 3, 30, True),
    ('core', 'Pedido', 'direccion', 'direccion', 6, 50, True),
    ('core', 'Pedido', 'indicaciones', 'texto', 3, 250, True),
    ('core', 'Comentario', 'texto', 'texto', 3, 250, False),
    ('core', 'AvisoStock', 'email', 'correo', 6, 80, True),
    ('core', 'TurnoCaja', 'observaciones', 'texto_largo', 10, 500, False),
    ('core', 'PagoCaja', 'referencia', 'referencia', 2, 60, True),
    ('core', 'Proveedor', 'nombre', 'nombre_negocio', 2, 50, True),
    ('core', 'Proveedor', 'documento', 'documento', 3, 20, True),
    ('core', 'Proveedor', 'email', 'correo', 6, 80, True),
    ('core', 'Proveedor', 'telefono', 'telefono', 7, 20, True),
    ('core', 'Proveedor', 'direccion', 'direccion', 6, 50, True),
    ('core', 'Compra', 'referencia', 'referencia', 2, 60, True),
    ('core', 'Compra', 'observaciones', 'texto_largo', 10, 500, False),
    ('core', 'CuentaTesoreria', 'nombre', 'nombre_general', 2, 40, True),
    ('core', 'CuentaCartera', 'tercero', 'nombre_negocio', 2, 50, True),
    ('core', 'CuentaCartera', 'concepto', 'texto', 3, 250, True),
    ('core', 'MovimientoTesoreria', 'concepto', 'texto', 3, 250, True),
    ('core', 'MovimientoTesoreria', 'referencia', 'referencia', 2, 60, True),
    ('core', 'CuentaContable', 'codigo', 'codigo', 1, 40, True),
    ('core', 'CuentaContable', 'nombre', 'nombre_general', 2, 40, True),
    ('core', 'AsientoContable', 'concepto', 'texto', 3, 250, True),
    ('core', 'AsientoContable', 'referencia', 'referencia', 2, 60, True),
    ('core', 'Empleado', 'nombre', 'nombre_completo', 5, 60, True),
    ('core', 'Empleado', 'documento', 'documento', 3, 20, True),
    ('core', 'Empleado', 'cargo', 'nombre_general', 2, 40, True),
    ('core', 'LiquidacionNomina', 'observaciones', 'texto_largo', 10, 500, False),
    ('core', 'OrdenProduccion', 'observaciones', 'texto_largo', 10, 500, False),
    ('core', 'Servicio', 'nombre', 'nombre_general', 2, 40, True),
    ('core', 'Cita', 'observaciones', 'texto_largo', 10, 500, False),
    ('suscripciones', 'Plan', 'codigo', 'slug', 1, 40, True),
    ('suscripciones', 'Plan', 'nombre', 'nombre_general', 2, 40, True),
    ('suscripciones', 'HistorialSuscripcion', 'motivo', 'texto', 3, 250, True),
    ('suscripciones', 'CuponPlan', 'codigo', 'codigo', 1, 40, True),
    ('plataforma', 'AnuncioGlobal', 'titulo', 'texto', 3, 250, True),
    ('plataforma', 'AnuncioGlobal', 'mensaje', 'texto_largo', 10, 500, False),
    ('pqrs', 'PQRS', 'asunto', 'texto', 3, 250, True),
    ('pqrs', 'PQRS', 'descripcion', 'texto_legal', 20, 2000, False),
    ('pqrs', 'PQRS', 'comentario_satisfaccion', 'texto', 3, 250, True),
    ('pqrs', 'MensajePQRS', 'texto', 'texto_legal', 20, 2000, False),
    ('soporte', 'ReporteProblema', 'descripcion', 'texto_largo', 10, 500, False),
    ('soporte', 'ComentarioWidget', 'comentario', 'texto', 3, 250, False),
    ('soporte', 'EncuestaNPS', 'comentario', 'texto', 3, 250, False),
    ('soporte', 'Idea', 'titulo', 'texto', 3, 250, True),
    ('soporte', 'Idea', 'descripcion', 'texto_largo', 10, 500, False),
    ('datos_personales', 'SolicitudDatos', 'detalle', 'texto_legal', 20, 2000, False),
    ('datos_personales', 'SolicitudDatos', 'respuesta', 'texto_legal', 20, 2000, False)]

# (app, modelo, campo, mínimo) protegidos con CheckConstraint
MINIMOS_DB = [('core', 'Empresa', 'nombre', 2),
 ('core', 'Empresa', 'nit', 3),
 ('core', 'Usuario', 'first_name', 2),
 ('core', 'Usuario', 'last_name', 2),
 ('core', 'Cliente', 'numero_documento', 3),
 ('core', 'Producto', 'nombre', 3)]

PESOS_NIT_DIAN = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)


def _digito(numero):
    """Dígito de verificación DIAN (copia congelada de core.validadores.digito_verificacion_nit)."""
    suma = sum(int(d) * p for d, p in zip(reversed(numero), PESOS_NIT_DIAN, strict=False))
    residuo = suma % 11
    return residuo if residuo in (0, 1) else 11 - residuo


def _completar_nits(apps, reporte):
    """Agrega el dígito a los NIT de 6 a 10 dígitos que no lo tienen; reporta los que no se pueden corregir."""
    objetivos = [("core", "Empresa", "nit", None), ("core", "Proveedor", "documento", None),
                 ("core", "Cliente", "numero_documento", "NIT")]
    for app, nombre_modelo, campo, tipo in objetivos:
        modelo = apps.get_model(app, nombre_modelo)
        filas = modelo.objects.all()
        if tipo:
            filas = filas.filter(tipo_documento=tipo)
        for fila in filas:
            valor = (getattr(fila, campo) or "").replace(".", "").replace(" ", "")
            if re.fullmatch(r"\d{10}", valor):
                # Ambiguo: NIT de 10 dígitos o NIT de 9 con el dígito de verificación pegado. No se adivina.
                reporte.append((nombre_modelo, fila.pk, campo, valor,
                                "ambiguo: 10 dígitos sin guion (¿NIT de 10 o de 9 + verificador?)", False))
            elif re.fullmatch(r"\d{6,9}", valor):
                nuevo = f"{valor}-{_digito(valor)}"
                hermanos = modelo.objects.filter(**{campo: nuevo}).exclude(pk=fila.pk)
                if nombre_modelo == "Cliente":
                    hermanos = hermanos.filter(empresa_id=fila.empresa_id)
                if nombre_modelo == "Proveedor":
                    hermanos = hermanos.filter(empresa_id=fila.empresa_id)
                if hermanos.exists():
                    reporte.append((nombre_modelo, fila.pk, campo, valor, "NIT duplicado al agregar el dígito", False))
                    continue
                modelo.objects.filter(pk=fila.pk).update(**{campo: nuevo})
                reporte.append((nombre_modelo, fila.pk, campo, f"{valor} -> {nuevo}", "corregido: dígito agregado", False))
            elif re.fullmatch(r"\d{6,10}-\d", valor):
                numero, digito = valor.split("-")
                if int(digito) != _digito(numero):
                    reporte.append((nombre_modelo, fila.pk, campo, valor,
                                    f"dígito de verificación incorrecto (debería ser {_digito(numero)})", False))
            elif valor:
                reporte.append((nombre_modelo, fila.pk, campo, valor, "no es un NIT válido", False))


def _revisar_longitudes(apps, reporte):
    """Reporta los textos fuera de su regla; marca como bloqueo los que no cabrían en la columna nueva."""
    for app, nombre_modelo, campo, tipo, minimo, maximo, bloquea in REGLAS:
        modelo = apps.get_model(app, nombre_modelo)
        for pk, valor in modelo.objects.values_list("pk", campo):
            largo = len(valor or "")
            if largo > maximo:
                reporte.append((nombre_modelo, pk, campo, f"{largo} caracteres", f"{tipo}: máximo {maximo}", bloquea))
            elif 0 < len((valor or "").strip()) < minimo:
                reporte.append((nombre_modelo, pk, campo, f"{largo} caracteres", f"{tipo}: mínimo {minimo}", False))
    for app, nombre_modelo, campo, minimo in MINIMOS_DB:
        modelo = apps.get_model(app, nombre_modelo)
        for pk, valor in modelo.objects.values_list("pk", campo):
            if len(valor or "") < minimo:
                reporte.append((nombre_modelo, pk, campo, f"{len(valor or '')} caracteres",
                                f"mínimo {minimo} protegido en la base de datos", True))


def revisar_y_corregir(apps, schema_editor):
    """Corrige los NIT, reporta lo que no cumple y se detiene si algo bloquea la migración de columnas."""
    reporte = []
    _completar_nits(apps, reporte)
    _revisar_longitudes(apps, reporte)
    if reporte:
        print("\n  Validación de datos (tarea 7): modelo | id | campo | valor | regla")
        for modelo, pk, campo, valor, regla, bloquea in reporte:
            marca = "BLOQUEA" if bloquea else "reporte"
            print(f"  [{marca}] {modelo} | {pk} | {campo} | {valor} | {regla}")
    bloqueos = [fila for fila in reporte if fila[5]]
    if bloqueos:
        raise RuntimeError(
            f"{len(bloqueos)} registro(s) no caben en las columnas nuevas (ver [BLOQUEA] arriba). Corrígelos a mano "
            "y vuelve a migrar: esta migración nunca recorta datos. Consulta de apoyo: scripts/auditoria_limites.sql."
        )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0039_validaciones_y_limites"),
        # Revisa también modelos de estas aplicaciones: deben existir en su estado anterior a reducir columnas
        ("suscripciones", "0006_nombres_validados"),
        ("plataforma", "0005_merge_20261130_1248"),
        ("pqrs", "0002_alter_mensajepqrs_texto_alter_pqrs_descripcion"),
        ("soporte", "0002_alter_comentariowidget_comentario_and_more"),
        ("datos_personales", "0002_alter_solicituddatos_respuesta"),
    ]

    operations = [
        migrations.RunPython(revisar_y_corregir, reverse_code=migrations.RunPython.noop),
    ]
