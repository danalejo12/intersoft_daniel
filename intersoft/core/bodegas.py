"""Stock por bodega. ÚNICO lugar que cambia Existencia, y siempre junto con Producto.stock.

Invariante: Producto.stock == suma de sus existencias en todas las bodegas.

Orden de bloqueo (evita bloqueos cruzados): primero el Producto (select_for_update, lo hacen quienes
llaman), después su Existencia. Todas las rutas que mueven stock bloquean el producto primero.
"""
import logging

from django.db import IntegrityError, transaction
from django.db.models import F, Sum

from . import limites
from .models import Bodega, Existencia, Producto

logger = logging.getLogger(__name__)


def bodega_principal(empresa):
    """La Principal del negocio; se crea si falta (negocios registrados después de la migración)."""
    bodega = Bodega.objects.filter(empresa=empresa, es_principal=True).first()
    if bodega is not None:
        return bodega
    try:
        with transaction.atomic():
            return Bodega.objects.create(
                empresa=empresa, nombre="Principal", es_principal=True,
                vende_en_linea=not Bodega.objects.filter(empresa=empresa, vende_en_linea=True).exists(),
            )
    except IntegrityError:  # otra petición la creó al mismo tiempo
        return Bodega.objects.get(empresa=empresa, es_principal=True)


def bodega_en_linea(empresa):
    """De dónde reserva stock el marketplace."""
    return Bodega.objects.filter(empresa=empresa, vende_en_linea=True, activa=True).first() or bodega_principal(empresa)


def validar_bodega(empresa, bodega):
    """Devuelve la bodega a usar (la Principal si no se indica) y falla si es de otro negocio o está inactiva."""
    if bodega is None:
        return bodega_principal(empresa)
    if bodega.empresa_id != empresa.pk:
        raise ValueError("La bodega no pertenece a este negocio.")
    if not bodega.activa:
        raise ValueError(f"La bodega {bodega.nombre} está inactiva.")
    return bodega


def cuadrar(producto):
    """Si Producto.stock no coincide con la suma de existencias (producto creado con stock inicial,
    o editado desde /admin/), asigna la diferencia a la Principal. El producto debe estar bloqueado."""
    total = Existencia.objects.filter(producto=producto).aggregate(t=Sum("cantidad"))["t"] or 0
    # De la base, no del objeto: otro movimiento de esta misma transacción pudo cambiarlo con F()
    stock = Producto.objects.filter(pk=producto.pk).values_list("stock", flat=True).get()
    diferencia = stock - total
    if diferencia == 0:
        return
    principal = bodega_principal(producto.empresa)
    if diferencia > 0:
        fila, _ = Existencia.objects.get_or_create(
            empresa_id=producto.empresa_id, bodega=principal, producto=producto, defaults={"cantidad": 0})
        Existencia.objects.filter(pk=fila.pk).update(cantidad=F("cantidad") + diferencia)
        return
    # Hay menos stock total que en las bodegas: se descuenta empezando por la Principal
    logger.warning("Stock de %s menor que sus existencias; se ajustan las bodegas (%s)", producto.pk, diferencia)
    faltante = -diferencia
    for fila in (Existencia.objects.select_for_update().filter(producto=producto, cantidad__gt=0)
                 .order_by("-bodega__es_principal", "bodega__nombre")):
        quitar = min(fila.cantidad, faltante)
        Existencia.objects.filter(pk=fila.pk).update(cantidad=F("cantidad") - quitar)
        faltante -= quitar
        if not faltante:
            break


def _sin_asignar(productos):
    """{producto_id: unidades del total que todavía no están en ninguna bodega} (se cuentan en la Principal)."""
    asignado = dict(
        Existencia.objects.filter(producto__in=productos).values("producto_id")
        .annotate(t=Sum("cantidad")).values_list("producto_id", "t")
    )
    return {p.pk: max(p.stock - asignado.get(p.pk, 0), 0) for p in productos}


def existencias_por_producto(bodega, productos):
    """{producto_id: unidades disponibles en la bodega}, sin escribir nada. Útil para mostrar."""
    productos = list(productos)
    datos = dict(
        Existencia.objects.filter(bodega=bodega, producto__in=productos).values_list("producto_id", "cantidad")
    )
    if bodega.es_principal:
        for pk, extra in _sin_asignar(productos).items():
            datos[pk] = datos.get(pk, 0) + extra
    return {p.pk: datos.get(p.pk, 0) for p in productos}


def existencia(producto, bodega) -> int:
    """Devuelve las unidades disponibles de un producto específico en la bodega indicada."""
    return existencias_por_producto(bodega, [producto])[producto.pk]


def mover(*, producto, bodega, variacion, error=None):
    """Suma (o resta) unidades del producto en la bodega y en su total.
    El producto ya debe estar bloqueado por quien llama. Lanza `error` si quedaría negativo."""
    from .services import StockInsuficiente

    if variacion == 0:
        return
    # Reconcilia diferencias previas antes de bloquear y actualizar la fila de Existencia
    cuadrar(producto)
    fila, _ = Existencia.objects.get_or_create(
        empresa_id=producto.empresa_id, bodega=bodega, producto=producto, defaults={"cantidad": 0}
    )
    fila = Existencia.objects.select_for_update().get(pk=fila.pk)
    # Límite del negocio: el stock no puede crecer sin control y desbordar la base de datos
    limites.verificar_stock_resultante(fila.cantidad + variacion, producto.nombre)
    if fila.cantidad + variacion < 0:
        raise (error or StockInsuficiente)(
            f"Stock insuficiente de {producto.nombre} en {bodega.nombre}: hay {fila.cantidad}, "
            f"se piden {-variacion}."
        )
    # Actualización atómica en BD para mantener la invariante entre Existencia y Producto.stock
    Existencia.objects.filter(pk=fila.pk).update(cantidad=F("cantidad") + variacion)
    Producto.objects.filter(pk=producto.pk).update(stock=F("stock") + variacion)


@transaction.atomic
def trasladar(*, empresa, producto, origen, destino, cantidad, usuario):
    """Pasa unidades de una bodega a otra. El total del producto no cambia; el kardex registra
    la salida del origen y la entrada al destino con la misma referencia."""
    from .models import MovimientoInventario

    cantidad = limites.verificar_cantidad(cantidad)
    origen = validar_bodega(empresa, origen)
    destino = validar_bodega(empresa, destino)
    if origen.pk == destino.pk:
        raise ValueError("El origen y el destino deben ser bodegas distintas.")
    # Bloquea el producto primero respetando la jerarquía de locks del módulo
    producto = Producto.objects.select_for_update().get(pk=producto.pk, empresa=empresa)
    referencia = f"Traslado {origen.nombre} → {destino.nombre}"[:60]
    mover(producto=producto, bodega=origen, variacion=-cantidad)
    mover(producto=producto, bodega=destino, variacion=cantidad)
    # Registra ambos movimientos en el kardex con la misma referencia trazable
    for bodega, tipo in ((origen, MovimientoInventario.Tipo.SALIDA), (destino, MovimientoInventario.Tipo.ENTRADA)):
        MovimientoInventario.objects.create(
            empresa=empresa, producto=producto, bodega=bodega, tipo=tipo, cantidad=cantidad,
            referencia=referencia, usuario=usuario,
        )


# ---------- Administración de bodegas ----------
FUNCION_MULTISEDE = "multisede"


class OperacionBodega(Exception):
    """El mensaje se le muestra al usuario del panel."""


def permite_varias_bodegas(empresa) -> bool:
    """Indica si el plan del negocio permite tener más de una bodega (función multisede)."""
    from suscripciones.services import crear_suscripcion_inicial

    return crear_suscripcion_inicial(empresa).puede(FUNCION_MULTISEDE)


def _asignar_roles(bodega, *, es_principal, vende_en_linea):
    """Mueve las marcas Principal / Vende en línea a esta bodega (quitándolas de la otra)."""
    otras = Bodega.objects.filter(empresa_id=bodega.empresa_id).exclude(pk=bodega.pk)
    if es_principal:
        otras.filter(es_principal=True).update(es_principal=False)
        bodega.es_principal = True
    if vende_en_linea:
        otras.filter(vende_en_linea=True).update(vende_en_linea=False)
        bodega.vende_en_linea = True


@transaction.atomic
def guardar_bodega(*, empresa, bodega=None, nombre, direccion="", es_principal=False, vende_en_linea=False):
    """Crea o edita una bodega. Quitar una marca se hace asignándola a otra bodega, nunca dejándola sin dueña."""
    from .models import Empresa

    Empresa.objects.select_for_update().filter(pk=empresa.pk).first()  # serializa cambios de marcas
    nueva = bodega is None
    if nueva:
        if Bodega.objects.filter(empresa=empresa, activa=True).exists() and not permite_varias_bodegas(empresa):
            raise OperacionBodega("Tu plan permite una sola bodega. Cambia al plan Pro para gestionar varias sedes.")
        bodega = Bodega(empresa=empresa)
    elif bodega.empresa_id != empresa.pk:
        raise OperacionBodega("La bodega no pertenece a este negocio.")
    # Valida que no exista duplicado de nombre ni se deje el negocio sin roles críticos
    if Bodega.objects.filter(empresa=empresa, nombre__iexact=nombre.strip()).exclude(pk=bodega.pk).exists():
        raise OperacionBodega(f"Ya existe una bodega llamada {nombre.strip()}.")
    if not nueva and bodega.es_principal and not es_principal:
        raise OperacionBodega("Para cambiar la Principal, márcala en la bodega que la reemplaza.")
    if not nueva and bodega.vende_en_linea and not vende_en_linea:
        raise OperacionBodega("Para cambiar la bodega de venta en línea, márcala en la que la reemplaza.")
    bodega.nombre = nombre.strip()
    bodega.direccion = (direccion or "").strip()
    bodega.activa = True
    if nueva:
        bodega.save()
        # La primera bodega de un negocio siempre es la Principal y la de venta en línea
        es_principal = es_principal or not Bodega.objects.filter(empresa=empresa, es_principal=True).exists()
        vende_en_linea = vende_en_linea or not Bodega.objects.filter(empresa=empresa, vende_en_linea=True).exists()
    _asignar_roles(bodega, es_principal=es_principal, vende_en_linea=vende_en_linea)
    bodega.save()
    return bodega


@transaction.atomic
def desactivar_bodega(*, empresa, bodega):
    """Desactiva una bodega si no es Principal ni de venta en línea, no tiene mercancía ni una caja abierta."""
    from .models import TurnoCaja

    bodega = Bodega.objects.select_for_update().get(pk=bodega.pk, empresa=empresa)
    # Impide desactivar sedes operativas clave, con stock o con turnos POS abiertos
    if bodega.es_principal or bodega.vende_en_linea:
        raise OperacionBodega("La bodega Principal y la de venta en línea no se pueden desactivar.")
    if Existencia.objects.filter(bodega=bodega, cantidad__gt=0).exists():
        raise OperacionBodega(f"{bodega.nombre} todavía tiene mercancía. Trasládala antes de desactivarla.")
    if TurnoCaja.objects.filter(bodega=bodega, cerrado_en__isnull=True).exists():
        raise OperacionBodega(f"Hay una caja abierta vendiendo desde {bodega.nombre}.")
    bodega.activa = False
    bodega.save(update_fields=["activa", "actualizado_en"])
    return bodega


@transaction.atomic
def enviar_traslado(*, empresa, producto, origen, destino, cantidad, usuario):
    """Descuenta en la bodega origen y deja el traslado en tránsito (estado='enviado')."""
    from .models import MovimientoInventario, TrasladoBodega
    from .services import StockInsuficiente

    if cantidad <= 0:
        raise ValueError("La cantidad a trasladar debe ser mayor a 0.")
    origen = validar_bodega(empresa, origen)
    destino = validar_bodega(empresa, destino)
    if origen.pk == destino.pk:
        raise ValueError("La bodega origen y destino deben ser distintas.")

    mover(
        producto=producto,
        bodega=origen,
        variacion=-cantidad,
        error=StockInsuficiente(f"No hay {cantidad} unidad(es) de {producto.nombre} en {origen.nombre}."),
    )
    MovimientoInventario.objects.create(
        empresa=empresa,
        producto=producto,
        bodega=origen,
        tipo=MovimientoInventario.Tipo.SALIDA,
        cantidad=cantidad,
        referencia=f"Envío en tránsito a {destino.nombre}"[:60],
        usuario=usuario,
    )
    return TrasladoBodega.objects.create(
        empresa=empresa,
        producto=producto,
        origen=origen,
        destino=destino,
        cantidad=cantidad,
        estado=TrasladoBodega.Estado.ENVIADO,
        enviado_por=usuario,
    )


@transaction.atomic
def confirmar_traslado(*, empresa, pk, usuario):
    """Confirma la recepción de un traslado en tránsito en la bodega destino (idempotente)."""
    from django.utils import timezone

    from .models import MovimientoInventario, TrasladoBodega

    traslado = (
        TrasladoBodega.objects.select_for_update()
        .select_related("producto", "origen", "destino")
        .get(pk=pk, empresa=empresa)
    )
    # Idempotencia: si ya fue recibido, retorna sin duplicar entradas
    if traslado.estado == TrasladoBodega.Estado.RECIBIDO:
        return traslado
    if traslado.estado != TrasladoBodega.Estado.ENVIADO:
        raise OperacionBodega("Solo se pueden confirmar traslados en estado enviado.")

    mover(producto=traslado.producto, bodega=traslado.destino, variacion=traslado.cantidad)
    MovimientoInventario.objects.create(
        empresa=empresa,
        producto=traslado.producto,
        bodega=traslado.destino,
        tipo=MovimientoInventario.Tipo.ENTRADA,
        cantidad=traslado.cantidad,
        referencia=f"Recepción desde {traslado.origen.nombre}"[:60],
        usuario=usuario,
    )
    traslado.estado = TrasladoBodega.Estado.RECIBIDO
    traslado.recibido_por = usuario
    traslado.recibido_en = timezone.now()
    traslado.save(update_fields=["estado", "recibido_por", "recibido_en", "actualizado_en"])
    return traslado


@transaction.atomic
def aplicar_conteo_fisico(*, empresa, bodega, conteos: dict, usuario, observaciones: str = ""):
    """Registra un ConteoFisico y aplica ajustes masivos auditados en MovimientoInventario."""
    from django.utils import timezone

    from .models import ConteoFisico, LineaConteoFisico, MovimientoInventario
    from .services import registrar_movimiento

    bodega = validar_bodega(empresa, bodega)
    conteos_str = {str(k): int(v) for k, v in conteos.items()}
    for contado in conteos_str.values():
        if not 0 <= contado <= limites.STOCK_MAXIMO:
            raise limites.LimiteExcedido(f"Cada conteo debe estar entre 0 y {limites.formato(limites.STOCK_MAXIMO)}.")
    conteo = ConteoFisico.objects.create(
        empresa=empresa,
        bodega=bodega,
        usuario=usuario,
        observaciones=(observaciones or "").strip()[:255],
        aplicado=True,
        aplicado_en=timezone.now(),
    )

    # Orden determinista por PK para evitar deadlocks cuando hay conteos concurrentes
    productos = list(
        Producto.objects.filter(empresa=empresa, activo=True, pk__in=list(conteos_str.keys())).order_by("pk")
    )
    for prod in productos:
        stock_contado = conteos_str[str(prod.pk)]
        if stock_contado < 0:
            raise ValueError(f"El conteo de {prod.nombre} no puede ser negativo.")
        stock_sistema = existencia(prod, bodega)
        diferencia = stock_contado - stock_sistema
        LineaConteoFisico.objects.create(
            conteo=conteo,
            producto=prod,
            stock_sistema=stock_sistema,
            stock_contado=stock_contado,
            diferencia=diferencia,
        )
        # Solo genera ajuste en kardex cuando el conteo físico difiere del sistema
        if diferencia != 0:
            registrar_movimiento(
                empresa=empresa,
                producto=prod,
                tipo=MovimientoInventario.Tipo.AJUSTE,
                cantidad=diferencia,
                usuario=usuario,
                referencia=f"Conteo físico {bodega.nombre}"[:60],
                bodega=bodega,
                maximo_operacion=limites.STOCK_MAXIMO,
            )

    return conteo

