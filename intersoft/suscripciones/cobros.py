"""Cobro de los planes con la cuenta de Wompi de Intersoft.

Flujo: el administrador elige un plan pago -> se crea un CobroSuscripcion con monto congelado ->
paga en el checkout de Wompi -> el plan se activa SOLO cuando el servidor confirma con Wompi el pago
(al volver, por el webhook firmado o por la conciliación periódica). Reutiliza la firma, la consulta
y la verificación de eventos de core.pagos: la misma lógica ya probada con los pedidos.
"""
import logging
import uuid
from collections import Counter
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from core import reloj
from core.pagos import (
    WompiNoResponde,
    buscar_transaccion_por_referencia,
    calcular_firma_integridad,
    consultar_transaccion,
    es_direccion_local,
)
from core.pasarelas import CredencialesWompi

from .models import CobroSuscripcion, CuponPlan, Plan, Suscripcion
from .services import (
    DESCUENTO_FUNDADOR,
    DowngradeNoPermitido,
    _obtener_plan,
    cambiar_plan,
    crear_suscripcion_inicial,
    cupos_fundador_actuales,
    validar_limites,
)

logger = logging.getLogger(__name__)

Estado = CobroSuscripcion.Estado
ESPERA_ENTRE_CONSULTAS = timedelta(seconds=10)
# Un cobro sin transacción en Wompi después de este tiempo se anula (la persona no pagó)
VIGENCIA_COBRO_PENDIENTE = timedelta(hours=48)
ESTADOS_RECHAZO = {"DECLINED", "ERROR", "VOIDED"}


class CobroNoDisponible(Exception):
    """El mensaje se le muestra al administrador del negocio."""


def credenciales_intersoft() -> CredencialesWompi:
    """Llaves de Wompi de Intersoft: primero las de la consola; si no, las del .env."""
    from django.db import OperationalError, ProgrammingError
    from plataforma.models import ConfiguracionCobroPlataforma

    # Prioriza credenciales configuradas en consola; si faltan, usa variables de entorno
    try:
        config = ConfiguracionCobroPlataforma.objects.filter(clave_unica=1, activa=True).first()
    except (OperationalError, ProgrammingError):
        config = None

    if config is not None and config.llave_publica and config.secreto_integridad_cifrado:
        return CredencialesWompi(
            publica=config.llave_publica,
            modo=config.modo,
            privada=config.llave_privada,
            integridad=config.secreto_integridad,
            eventos=config.secreto_eventos,
        )

    publica = settings.SUSCRIPCIONES_WOMPI_PUBLIC_KEY
    integridad = settings.SUSCRIPCIONES_WOMPI_INTEGRITY_SECRET
    if not publica or not integridad:
        raise CobroNoDisponible(
            "El pago de planes en línea todavía no está habilitado. Escríbenos y activamos tu plan."
        )
    return CredencialesWompi(
        publica=publica,
        modo="pruebas" if publica.startswith("pub_test_") else "produccion",
        privada=settings.SUSCRIPCIONES_WOMPI_PRIVATE_KEY,
        integridad=integridad,
        eventos=settings.SUSCRIPCIONES_WOMPI_EVENTS_SECRET,
    )


def es_plan_pago(plan: Plan) -> bool:
    """Indica si el plan tiene costo mensual o anual mayor a cero."""
    return plan.precio_mensual > 0 or plan.precio_anual > 0


def _normalizar_ciclo(ciclo) -> str:
    """Normaliza el ciclo (MENSUAL o ANUAL) o lanza ValidationError."""
    ciclo = str(ciclo or Suscripcion.Ciclo.MENSUAL).strip().upper()
    if ciclo not in Suscripcion.Ciclo.values:
        raise ValidationError(f"Ciclo de cobro no válido: '{ciclo}'. Usa MENSUAL o ANUAL.")
    return ciclo


def cotizar(
    suscripcion: Suscripcion,
    plan: Plan,
    ciclo: str,
    cupon: CuponPlan | None = None,
) -> tuple[Decimal, Decimal, Decimal]:
    """(precio de lista, % de descuento efectivo, monto a cobrar).

    El descuento de fundador aplica a quien ya lo tiene y a quien todavía alcanza cupo;
    si se pasa un cupón vigente, se aplica sobre el monto resultante (mínimo $1 COP).
    """
    precio = plan.precio_anual if ciclo == Suscripcion.Ciclo.ANUAL else plan.precio_mensual
    if suscripcion.es_fundador:
        descuento = suscripcion.descuento_porcentaje
    elif Suscripcion.objects.filter(es_fundador=True).count() < cupos_fundador_actuales():
        descuento = DESCUENTO_FUNDADOR
    else:
        descuento = Decimal("0.00")
    monto = (precio * (Decimal("100") - descuento) / Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    if cupon is not None:
        if not cupon.esta_vigente():
            raise ValidationError(f"El cupón '{cupon.codigo}' no está vigente o agotó sus usos.")
        if cupon.tipo == CuponPlan.Tipo.PORCENTAJE:
            pct = min(cupon.valor, Decimal("100.00"))
            monto = (monto * (Decimal("100") - pct) / Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        else:
            monto = monto - cupon.valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        # Mantiene un monto mínimo cobrable de $1 COP y recalcula el descuento efectivo
        if monto < Decimal("1"):
            monto = Decimal("1")
        if precio > Decimal("0"):
            descuento = (((precio - monto) * Decimal("100")) / precio).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

    return precio, descuento, monto


def iniciar_cobro(*, empresa, plan, ciclo, usuario, cupon_codigo: str = "") -> CobroSuscripcion:
    """Crea el cobro de un plan pago. No cambia la suscripción: eso pasa al confirmarse el pago."""
    plan = _obtener_plan(plan)
    ciclo = _normalizar_ciclo(ciclo)
    precio_ciclo = plan.precio_anual if ciclo == Suscripcion.Ciclo.ANUAL else plan.precio_mensual
    if precio_ciclo <= 0:
        raise ValidationError(f"El plan {plan.nombre} no tiene precio para el ciclo {ciclo.lower()}.")
    validar_limites(empresa, plan)  # antes de cobrar: no se cobra un plan al que no se puede pasar
    credenciales_intersoft()  # sin llaves no se crea un cobro que nadie podría pagar

    cupon = None
    codigo_limpio = (cupon_codigo or "").strip().upper()
    if codigo_limpio:
        cupon = CuponPlan.objects.filter(codigo=codigo_limpio).first()
        if cupon is None or not cupon.esta_vigente():
            raise ValidationError(f"El cupón '{codigo_limpio}' no existe, expiró o alcanzó su límite de usos.")

    suscripcion = crear_suscripcion_inicial(empresa)
    precio, descuento, monto = cotizar(suscripcion, plan, ciclo, cupon=cupon)
    return CobroSuscripcion.objects.create(
        empresa=empresa,
        plan=plan,
        ciclo=ciclo,
        referencia=f"SUS-{uuid.uuid4().hex}",
        precio_lista=precio,
        descuento_porcentaje=descuento,
        monto=monto,
        creado_por=usuario,
        cupon=cupon,
    )


def url_pago(cobro: CobroSuscripcion, *, redirect_url: str) -> str:
    """URL del checkout de Wompi para pagar un plan, firmada con el secreto de integridad."""
    llaves = credenciales_intersoft()
    parametros = {
        "public-key": llaves.publica,
        "currency": cobro.moneda,
        "amount-in-cents": cobro.monto_centavos,
        "reference": cobro.referencia,
        "signature:integrity": calcular_firma_integridad(
            referencia=cobro.referencia, monto_centavos=cobro.monto_centavos,
            moneda=cobro.moneda, secreto=llaves.integridad,
        ),
    }
    if not es_direccion_local(redirect_url):
        parametros["redirect-url"] = redirect_url
    return f"{settings.WOMPI_CHECKOUT_URL}?{urlencode(parametros)}"


@transaction.atomic
def aplicar_transaccion(transaccion: dict, *, forzar_revision: bool = False) -> CobroSuscripcion | None:
    """Aplica lo que Wompi dice de una transacción (ya consultada desde el servidor). Idempotente."""
    referencia = transaccion.get("reference")
    if not isinstance(referencia, str):
        return None
    cobro = (CobroSuscripcion.objects.select_for_update().select_related("empresa", "plan")
             .filter(referencia=referencia).first())
    if cobro is None or cobro.estado == Estado.APROBADO:
        return cobro
    if cobro.estado == Estado.REQUIERE_REVISION and not forzar_revision:
        return cobro

    estado_wompi = transaccion.get("status")
    ahora = reloj.ahora()  # de aquí sale el nuevo vencimiento del plan pagado
    if estado_wompi == "APPROVED":
        cobro.transaccion_id = str(transaccion.get("id") or "")[:60]
        cobro.metodo_pago = str(transaccion.get("payment_method_type") or "")[:30]
        cobro.resuelto_en = ahora
        # Verifica integridad de monto y moneda antes de activar el plan pagado
        if transaccion.get("amount_in_cents") != cobro.monto_centavos or transaccion.get("currency") != cobro.moneda:
            cobro.estado = Estado.REQUIERE_REVISION
            cobro.detalle = "Monto o moneda distintos a los del cobro"
            logger.critical("Cobro de plan %s: monto o moneda no coinciden; requiere revisión", cobro.referencia)
        else:
            # Savepoint atómico: si falla el cambio de plan, se registra el cobro para revisión manual
            try:
                with transaction.atomic():
                    cambiar_plan(
                        cobro.empresa, cobro.plan, cobro.ciclo,
                        motivo=f"Pago Wompi {cobro.referencia} ({cobro.get_ciclo_display()})",
                        forzar_fundador=(cobro.cupon_id is None and cobro.descuento_porcentaje > 0),
                    )
                    if cobro.cupon_id:
                        CuponPlan.objects.filter(pk=cobro.cupon_id).update(
                            usos_actuales=F("usos_actuales") + 1
                        )
            except (DowngradeNoPermitido, ValidationError) as error:
                cobro.estado = Estado.REQUIERE_REVISION
                cobro.detalle = f"Pago recibido sin activar: {error.messages[0] if error.messages else error}"[:255]
                logger.critical("Cobro de plan %s pagado pero no se pudo activar: %s", cobro.referencia, cobro.detalle)
            else:
                cobro.estado = Estado.APROBADO
                cobro.detalle = "Plan activado"
    elif estado_wompi in ESTADOS_RECHAZO:
        cobro.estado = Estado.RECHAZADO
        cobro.transaccion_id = str(transaccion.get("id") or "")[:60]
        cobro.detalle = str(transaccion.get("status_message") or estado_wompi)[:255]
        cobro.resuelto_en = ahora
    else:
        return cobro  # PENDING: Wompi todavía no decide
    cobro.save()
    return cobro


def sincronizar_cobro(cobro: CobroSuscripcion, *, transaccion_id: str = "", forzar: bool = False):
    """Le pregunta a Wompi por el cobro. Como mucho una consulta cada 10 s, salvo forzar."""
    if cobro.estado == Estado.APROBADO:
        return cobro
    if cobro.estado == Estado.REQUIERE_REVISION and not forzar:
        return cobro
    ahora = timezone.now()
    # Limita la frecuencia de consultas a Wompi y registra el timestamp antes de llamar la API
    if not forzar and cobro.ultima_consulta_en and ahora - cobro.ultima_consulta_en < ESPERA_ENTRE_CONSULTAS:
        return cobro
    CobroSuscripcion.objects.filter(pk=cobro.pk).update(ultima_consulta_en=ahora)
    try:
        llaves = credenciales_intersoft()
    except CobroNoDisponible:
        return cobro
    transaccion = None
    if transaccion_id:
        transaccion = consultar_transaccion(transaccion_id, llaves=llaves)
        if transaccion and transaccion.get("reference") != cobro.referencia:
            transaccion = None  # un id de otra transacción no aprueba este cobro
    if transaccion is None:
        try:
            transaccion = buscar_transaccion_por_referencia(cobro.referencia, llaves=llaves)
        except WompiNoResponde:
            return cobro
    if transaccion:
        return aplicar_transaccion(transaccion, forzar_revision=forzar) or cobro
    return cobro


def conciliar_pendientes() -> Counter:
    """Para la tarea periódica: consulta los cobros pendientes y anula los abandonados."""
    resultados = Counter()
    limite = timezone.now() - VIGENCIA_COBRO_PENDIENTE
    for cobro in CobroSuscripcion.objects.filter(estado=Estado.PENDIENTE).order_by("creado_en"):
        cobro = sincronizar_cobro(cobro, forzar=True)
        if cobro.estado == Estado.PENDIENTE and cobro.creado_en <= limite:
            CobroSuscripcion.objects.filter(pk=cobro.pk, estado=Estado.PENDIENTE).update(
                estado=Estado.ANULADO, resuelto_en=timezone.now(), detalle="Sin pago en Wompi")
            resultados["anulado"] += 1
        else:
            resultados[cobro.estado] += 1
    return resultados
