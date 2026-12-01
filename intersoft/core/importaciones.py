"""Importación masiva de productos y stock inicial desde Excel (.xlsx con openpyxl)."""
from decimal import Decimal, InvalidOperation

import openpyxl
from django.core.exceptions import ValidationError
from django.db import transaction

from . import limites
from .bodegas import bodega_principal, validar_bodega
from .models import Categoria, MovimientoInventario, Producto
from .services import registrar_movimiento


def _limpiar_texto(valor) -> str:
    return str(valor).strip().replace("\x00", "") if valor is not None else ""


def _parsear_decimal(valor, *, defecto=None, maximo=None, decimales=2, campo: str) -> Decimal:
    """Convierte una celda en Decimal finito y no negativo; usa el valor por defecto si está vacía."""
    if valor in (None, "") or isinstance(valor, bool):
        if valor is None or valor == "":
            if defecto is not None:
                return defecto
            raise ValueError(f"El campo '{campo}' es obligatorio.")
        raise ValueError(f"Valor numérico inválido en '{campo}': {valor}")
    try:
        dec = Decimal(str(valor).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Valor numérico inválido en '{campo}': {valor}") from exc
    if not dec.is_finite():
        raise ValueError(f"Valor numérico inválido en '{campo}': {valor}")
    if dec < Decimal("0"):
        raise ValueError(f"El campo '{campo}' no puede ser negativo.")
    if dec.as_tuple().exponent < -decimales:
        raise ValueError(f"El campo '{campo}' admite hasta {decimales} decimales.")
    if maximo is not None and dec > maximo:
        raise ValueError(f"El campo '{campo}' no puede superar {limites.formato(maximo)}.")
    return dec


def _parsear_entero(valor, *, defecto=0, maximo=None, campo: str) -> int:
    """Convierte una celda en entero finito no negativo; usa el valor por defecto si está vacía."""
    if valor in (None, ""):
        return defecto
    if isinstance(valor, bool):
        raise ValueError(f"Valor entero inválido en '{campo}': {valor}")
    try:
        dec = Decimal(str(valor).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Valor entero inválido en '{campo}': {valor}") from exc
    if not dec.is_finite() or dec != int(dec):
        raise ValueError(f"Valor entero inválido en '{campo}': {valor}")
    num = int(dec)
    if num < 0:
        raise ValueError(f"El campo '{campo}' no puede ser negativo.")
    if maximo is not None and num > maximo:
        raise ValueError(f"El campo '{campo}' no puede superar {limites.formato(maximo)}.")
    return num


def importar_productos_excel(*, empresa, archivo, usuario, bodega=None) -> dict:
    """Valida e importa productos y stock inicial desde un archivo .xlsx.

    Columnas soportadas en la fila 1 (encabezados):
    `codigo`, `nombre`, `categoria` (opcional), `precio`, `costo` (opcional),
    `iva_porcentaje` (opcional), `stock_minimo` (opcional), `stock_inicial` (opcional).

    Si alguna fila tiene errores, no crea productos y devuelve `{"creados": 0, "errores": [...]}`.
    """
    try:
        wb = openpyxl.load_workbook(archivo, data_only=True, read_only=True)
    except Exception:
        return {"creados": 0, "errores": [{"fila": 1, "error": "El archivo Excel (.xlsx) no es válido o está dañado."}]}

    ws = wb.active
    filas = list(ws.iter_rows(values_only=True))
    wb.close()

    if not filas:
        return {"creados": 0, "errores": [{"fila": 1, "error": "El archivo Excel está vacío."}]}

    encabezados = [_limpiar_texto(h).lower() for h in filas[0]]
    indice = {nombre: idx for idx, nombre in enumerate(encabezados) if nombre}
    for obligatorio in ("codigo", "nombre", "precio"):
        if obligatorio not in indice:
            return {
                "creados": 0,
                "errores": [{"fila": 1, "error": f"Falta la columna obligatoria '{obligatorio}'."}],
            }

    existentes = {
        c.upper() for c in Producto.objects.filter(empresa=empresa).values_list("codigo", flat=True)
    }
    vistos_archivo = set()
    errores = []
    validados = []

    def _celda(fila, col):
        """Valor de la columna indicada en la fila (None si la columna no existe)."""
        pos = indice.get(col)
        if pos is None or pos >= len(fila):
            return None
        return fila[pos]

    for num_fila, fila in enumerate(filas[1:], start=2):
        if all(c is None or _limpiar_texto(c) == "" for c in fila):
            continue
        codigo = _limpiar_texto(_celda(fila, "codigo"))
        nombre = _limpiar_texto(_celda(fila, "nombre"))
        categoria_nombre = _limpiar_texto(_celda(fila, "categoria")) or "General"
        codigo_clave = codigo.upper()

        errores_fila = []
        if not codigo:
            errores_fila.append("El código es obligatorio.")
        elif len(codigo) > 30:
            errores_fila.append("El código no puede superar 30 caracteres.")
        elif codigo_clave in existentes:
            errores_fila.append(f"El código '{codigo}' ya existe en el catálogo.")
        elif codigo_clave in vistos_archivo:
            errores_fila.append(f"El código '{codigo}' está duplicado en el archivo.")
        # Mismas reglas que el formulario (pruebas CP-13 y CP-14): el Excel no se las salta
        for modelo_val, campo, valor in (
            (Producto, "codigo", codigo),
            (Producto, "nombre", nombre),
            (Categoria, "nombre", categoria_nombre),
        ):
            if not valor:
                continue
            try:
                for validador in modelo_val._meta.get_field(campo).validators:
                    validador(valor)
            except ValidationError as error:
                etiqueta = "Categoría" if modelo_val is Categoria else campo.capitalize()
                errores_fila.append(f"{etiqueta} «{valor}»: {' '.join(error.messages)}")

        if not nombre:
            errores_fila.append("El nombre es obligatorio.")
        elif len(nombre) > 150:
            errores_fila.append("El nombre no puede superar 150 caracteres.")
        if len(categoria_nombre) > 80:
            errores_fila.append("La categoría no puede superar 80 caracteres.")

        try:
            precio = _parsear_decimal(_celda(fila, "precio"), maximo=limites.PRECIO_MAXIMO, campo="precio")
        except ValueError as exc:
            errores_fila.append(str(exc))
            precio = Decimal("0")

        try:
            costo = _parsear_decimal(
                _celda(fila, "costo"), defecto=Decimal("0"), maximo=limites.PRECIO_MAXIMO, campo="costo"
            )
        except ValueError as exc:
            errores_fila.append(str(exc))
            costo = Decimal("0")

        try:
            iva = _parsear_decimal(_celda(fila, "iva_porcentaje"), defecto=Decimal("0"), campo="iva_porcentaje")
            if iva > Decimal("100"):
                errores_fila.append("El IVA no puede superar 100%.")
        except ValueError as exc:
            errores_fila.append(str(exc))
            iva = Decimal("0")

        try:
            stock_minimo = _parsear_entero(
                _celda(fila, "stock_minimo"), defecto=0, maximo=limites.CANTIDAD_MAXIMA, campo="stock_minimo"
            )
        except ValueError as exc:
            errores_fila.append(str(exc))
            stock_minimo = 0

        try:
            stock_inicial = _parsear_entero(
                _celda(fila, "stock_inicial"), defecto=0, maximo=limites.CANTIDAD_MAXIMA, campo="stock_inicial"
            )
        except ValueError as exc:
            errores_fila.append(str(exc))
            stock_inicial = 0

        if errores_fila:
            errores.append({"fila": num_fila, "error": " ".join(errores_fila)})
            continue

        vistos_archivo.add(codigo_clave)
        validados.append(
            {
                "codigo": codigo,
                "nombre": nombre,
                "categoria": categoria_nombre,
                "precio": precio,
                "costo": costo,
                "iva_porcentaje": iva,
                "stock_minimo": stock_minimo,
                "stock_inicial": stock_inicial,
            }
        )

    if errores:
        return {"creados": 0, "errores": errores}

    if validados:
        from suscripciones.services import crear_suscripcion_inicial, uso_actual

        sub = crear_suscripcion_inicial(empresa)
        tope_productos = (sub.plan.limites or {}).get("productos")
        if tope_productos is not None and uso_actual(empresa)["productos"] + len(validados) > int(tope_productos):
            return {
                "creados": 0,
                "errores": [
                    {
                        "fila": 1,
                        "error": (
                            f"Tu plan actual ({sub.plan.nombre}) admite hasta {tope_productos} productos activos "
                            f"y esta importación ({len(validados)}) superaría el cupo disponible."
                        ),
                    }
                ],
            }

    bodega_destino = validar_bodega(empresa, bodega) if bodega else bodega_principal(empresa)
    creados = 0
    with transaction.atomic():
        for item in validados:
            categoria = Categoria.objects.filter(empresa=empresa, nombre__iexact=item["categoria"]).first()
            if categoria is None:
                categoria = Categoria.objects.create(
                    empresa=empresa,
                    nombre=item["categoria"],
                    activa=True,
                )
            prod = Producto.objects.create(
                empresa=empresa,
                categoria=categoria,
                codigo=item["codigo"],
                nombre=item["nombre"],
                precio=item["precio"],
                iva_porcentaje=item["iva_porcentaje"],
                stock_minimo=item["stock_minimo"],
                activo=True,
            )
            if item["stock_inicial"] > 0:
                registrar_movimiento(
                    empresa=empresa,
                    producto=prod,
                    tipo=MovimientoInventario.Tipo.ENTRADA,
                    cantidad=item["stock_inicial"],
                    usuario=usuario,
                    referencia="Stock inicial Excel",
                    bodega=bodega_destino,
                )
            creados += 1

    return {"creados": creados, "errores": []}
