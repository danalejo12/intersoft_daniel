"""Documentos operativos del ERP. Los efectos se aplican mediante erp_services."""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .. import limites
from ..validadores import (
    validar_nit,
)
from ..campos import campo
from .base import ModeloTenant


def importe(validators=None, **kwargs):
    """Campo decimal no negativo para montos monetarios (14 dígitos, 2 decimales); `validators`
    reemplaza el mínimo por defecto (por ejemplo, para agregar un máximo)."""
    return models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"),
                               validators=validators or [MinValueValidator(0)], **kwargs)


class RegistroERP(ModeloTenant):
    """Base de los documentos del ERP: pertenecen a una empresa y se ordenan del más reciente al más antiguo."""
    class Meta:
        abstract = True
        ordering = ["-creado_en"]

    def clean(self):
        """Valida que todas las relaciones del documento pertenezcan a la misma empresa."""
        super().clean()
        # Evita cruzar registros de distintos negocios mediante claves foráneas.
        for campo_modelo in self._meta.fields:
            if campo_modelo.is_relation and campo_modelo.name != "empresa" and getattr(self, campo_modelo.attname):
                relacionado = getattr(self, campo_modelo.name)
                if hasattr(relacionado, "empresa_id") and relacionado.empresa_id != self.empresa_id:
                    raise ValidationError({campo_modelo.name: "El registro no pertenece a esta empresa."})


class Proveedor(RegistroERP):
    """Proveedor al que el negocio le compra mercancía."""
    nombre = campo("nombre_negocio")
    documento = campo("documento", validators=[validar_nit])
    email = campo("correo", blank=True)
    telefono = campo("telefono", blank=True)
    direccion = campo("direccion", blank=True)
    activo = models.BooleanField(default=True)

    class Meta(RegistroERP.Meta):
        ordering = ["nombre"]
        constraints = [models.UniqueConstraint(fields=["empresa", "documento"], name="uq_proveedor_documento")]

    def __str__(self):
        """Representación legible del proveedor por su nombre."""
        return self.nombre


class Compra(RegistroERP):
    """Compra a un proveedor; al recibirla entra la mercancía al kardex y se genera la cuenta por pagar."""
    proveedor = models.ForeignKey(Proveedor, on_delete=models.PROTECT)
    referencia = campo("referencia", "Factura del proveedor")
    bodega = models.ForeignKey(
        "Bodega",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="compras",
        verbose_name="bodega destino",
    )
    fecha = models.DateField(default=timezone.localdate)
    vencimiento = models.DateField()
    recibida = models.BooleanField(default=False, editable=False)
    subtotal = importe(editable=False)
    iva = importe(editable=False)
    total = importe(editable=False)
    observaciones = campo("texto_largo", blank=True)

    class Meta(RegistroERP.Meta):
        constraints = [models.UniqueConstraint(fields=["empresa", "proveedor", "referencia"], name="uq_compra_referencia")]

    def clean(self):
        """Valida que la fecha de vencimiento de la compra no sea anterior a la fecha de compra."""
        super().clean()
        if self.fecha and self.vencimiento and self.vencimiento < self.fecha:
            raise ValidationError({"vencimiento": "La fecha de vencimiento no puede ser anterior a la fecha de compra."})

    def __str__(self):
        """Representación legible de la compra con referencia y proveedor."""
        return f"Compra {self.referencia} · {self.proveedor}"


class LineaCompra(RegistroERP):
    """Línea de una compra: producto, cantidad, costo e IVA."""
    compra = models.ForeignKey(Compra, on_delete=models.PROTECT, related_name="lineas")
    producto = models.ForeignKey("Producto", on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(validators=limites.validadores_cantidad)
    costo = importe(validators=limites.validadores_precio)
    iva_porcentaje = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )

    class Meta(RegistroERP.Meta):
        constraints = [models.CheckConstraint(condition=Q(cantidad__gt=0) & Q(costo__gte=0) & Q(iva_porcentaje__gte=0) & Q(iva_porcentaje__lte=100), name="ck_linea_compra_valores")]


class CuentaTesoreria(RegistroERP):
    """Caja o cuenta bancaria del negocio donde entra y sale dinero (tesorería)."""
    nombre = campo("nombre_general")
    tipo = models.CharField(max_length=10, choices=[("caja", "Caja"), ("banco", "Banco")])
    activa = models.BooleanField(default=True)

    class Meta(RegistroERP.Meta):
        ordering = ["nombre"]
        constraints = [models.UniqueConstraint(fields=["empresa", "nombre"], name="uq_tesoreria_nombre")]

    def __str__(self):
        """Representación legible de la cuenta de tesorería por su nombre."""
        return self.nombre


class CuentaCartera(RegistroERP):
    """Cuenta por cobrar o por pagar (cartera) con su total, abonos y vencimiento."""
    tipo = models.CharField(max_length=10, choices=[("cobrar", "Por cobrar"), ("pagar", "Por pagar")])
    tercero = campo("nombre_negocio")
    concepto = campo("texto")
    fecha = models.DateField(default=timezone.localdate)
    vencimiento = models.DateField()
    total = importe()
    abonado = importe(editable=False)
    compra = models.OneToOneField(Compra, on_delete=models.PROTECT, null=True, blank=True)
    factura = models.OneToOneField("Factura", on_delete=models.PROTECT, null=True, blank=True)

    class Meta(RegistroERP.Meta):
        constraints = [models.CheckConstraint(condition=Q(total__gt=0) & Q(abonado__gte=0) & Q(abonado__lte=models.F("total")), name="ck_cartera_saldo")]

    def clean(self):
        """Valida montos y fechas de la cuenta por cobrar o pagar antes de guardar."""
        super().clean()
        if self.total is not None and self.total <= 0:
            raise ValidationError({"total": "El total debe ser mayor que cero."})
        if self.fecha and self.vencimiento and self.vencimiento < self.fecha:
            raise ValidationError({"vencimiento": "La fecha de vencimiento no puede ser anterior a la fecha de la cuenta."})
        if self.abonado is not None and self.total is not None and self.abonado > self.total:
            raise ValidationError({"abonado": "El valor abonado no puede superar el total."})

    @property
    def saldo(self):
        """Saldo pendiente de la cuenta por cobrar o por pagar."""
        return self.total - self.abonado

    @property
    def estado(self):
        """Estado de la cuenta de cartera: Pagada, Vencida o Pendiente."""
        if not self.saldo:
            return "Pagada"
        return "Vencida" if self.vencimiento < timezone.localdate() else "Pendiente"

    def __str__(self):
        """Representación legible de la cuenta de cartera con tercero y concepto."""
        return f"{self.tercero} · {self.concepto}"


class MovimientoTesoreria(RegistroERP):
    """Ingreso o egreso de dinero en una cuenta de tesorería; idempotente por su clave de operación."""
    cuenta = models.ForeignKey(CuentaTesoreria, on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=10, choices=[("ingreso", "Ingreso"), ("egreso", "Egreso")])
    fecha = models.DateField(default=timezone.localdate)
    concepto = campo("texto")
    monto = importe()
    cartera = models.ForeignKey(CuentaCartera, on_delete=models.PROTECT, null=True, blank=True, related_name="abonos")
    referencia = campo("referencia", blank=True)
    conciliado = models.BooleanField(default=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    operacion = models.UUIDField(unique=True, editable=False)

    class Meta(RegistroERP.Meta):
        constraints = [models.CheckConstraint(condition=Q(monto__gt=0), name="ck_tesoreria_monto")]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.concepto}"


class CuentaContable(RegistroERP):
    """Cuenta del plan de cuentas contable (PUC) del negocio."""
    codigo = campo("codigo")
    nombre = campo("nombre_general")
    naturaleza = models.CharField(max_length=10, choices=[("debito", "Débito"), ("credito", "Crédito")])

    class Meta(RegistroERP.Meta):
        ordering = ["codigo"]
        constraints = [models.UniqueConstraint(fields=["empresa", "codigo"], name="uq_contable_codigo")]

    def __str__(self):
        """Representación legible de la cuenta contable con código y nombre."""
        return f"{self.codigo} · {self.nombre}"


class AsientoContable(RegistroERP):
    """Comprobante contable; al confirmarlo sus débitos y créditos deben cuadrar (partida doble)."""
    fecha = models.DateField(default=timezone.localdate)
    concepto = campo("texto")
    referencia = campo("referencia", blank=True)
    confirmado = models.BooleanField(default=False, editable=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    def __str__(self):
        """Representación legible del asiento contable por su concepto."""
        return self.concepto


class LineaAsiento(RegistroERP):
    """Línea de un comprobante contable: cuenta y valor débito o crédito (solo uno de los dos)."""
    asiento = models.ForeignKey(AsientoContable, on_delete=models.PROTECT, related_name="lineas")
    cuenta = models.ForeignKey(CuentaContable, on_delete=models.PROTECT)
    debito = importe()
    credito = importe()

    class Meta(RegistroERP.Meta):
        constraints = [models.CheckConstraint(condition=(Q(debito__gt=0) & Q(credito=0)) | (Q(credito__gt=0) & Q(debito=0)), name="ck_asiento_un_lado")]

    def clean(self):
        """Exige que la línea tenga valor positivo exclusivamente en débito o en crédito."""
        super().clean()
        debito = self.debito or Decimal("0")
        credito = self.credito or Decimal("0")
        # Regla contable de partida doble por línea: nunca ambos positivos ni ambos en cero.
        if (debito > 0 and credito > 0) or (debito <= 0 and credito <= 0):
            raise ValidationError("Cada línea debe tener un valor mayor que cero en débito o en crédito, pero no en ambos.")


class Empleado(RegistroERP):
    """Empleado o profesional del negocio (nómina y agenda de servicios)."""
    nombre = campo("nombre_completo")
    documento = campo("documento")
    cargo = campo("nombre_general")
    salario_base = importe()
    fecha_ingreso = models.DateField(default=timezone.localdate)
    activo = models.BooleanField(default=True)

    class Meta(RegistroERP.Meta):
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "documento"], name="uq_empleado_documento"),
            models.CheckConstraint(condition=models.Q(nombre__regex=r"\S"), name="ck_empleado_nombre_no_vacio"),
        ]

    def __str__(self):
        """Representación legible del empleado por su nombre."""
        return self.nombre


class LiquidacionNomina(RegistroERP):
    """Liquidación de nómina de un período: base, adicionales salariales, auxilio de transporte y deducciones."""
    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT)
    desde = models.DateField()
    hasta = models.DateField()
    base = importe()
    # Salariales: horas extra, recargos, comisiones, bonificaciones. Aportan a salud y pensión (IBC).
    adicionales = importe(verbose_name="adicionales salariales",
                          help_text="Horas extra, recargos, comisiones o bonificaciones. Aportan a salud y pensión.")
    # No salarial por ley: se paga, pero no hace parte de la base de aportes (QA-03).
    auxilio_transporte = importe(verbose_name="auxilio de transporte", blank=True,
                                 help_text="Opcional. Se paga al empleado pero no aporta a salud ni pensión.")
    deducciones = importe()
    neto = importe(editable=False)
    observaciones = campo("texto_largo", blank=True)
    aprobada = models.BooleanField(default=False, editable=False)
    cartera = models.OneToOneField(CuentaCartera, on_delete=models.PROTECT, null=True, blank=True, editable=False)

    class Meta(RegistroERP.Meta):
        constraints = [models.CheckConstraint(condition=Q(hasta__gte=models.F("desde")) & Q(neto__gte=0), name="ck_nomina_periodo_neto")]

    def clean(self):
        """Valida las fechas del período y calcula el neto a pagar verificando que sea positivo."""
        super().clean()
        if self.desde and self.hasta and self.hasta < self.desde:
            raise ValidationError({"hasta": "La fecha final del período no puede ser anterior a la inicial."})
        base = self.base if self.base is not None else Decimal("0")
        adicionales = self.adicionales if self.adicionales is not None else Decimal("0")
        if self.auxilio_transporte is None:          # campo opcional: vacío equivale a cero
            self.auxilio_transporte = Decimal("0")
        auxilio = self.auxilio_transporte
        deducciones = self.deducciones if self.deducciones is not None else Decimal("0")
        # El neto consolidado se recalcula aquí para mantener coherencia antes de guardar.
        self.neto = base + adicionales + auxilio - deducciones
        if self.neto <= 0:
            raise ValidationError(
                "El neto a pagar (base + adicionales + auxilio de transporte − deducciones) debe ser mayor que cero.")

    def __str__(self):
        """Representación legible de la liquidación con empleado y período."""
        return f"{self.empleado} · {self.desde} / {self.hasta}"


class OrdenProduccion(RegistroERP):
    """Orden de producción: consume insumos del kardex y produce un producto terminado."""
    producto = models.ForeignKey("Producto", on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(validators=limites.validadores_cantidad)
    fecha = models.DateField(default=timezone.localdate)
    completada = models.BooleanField(default=False, editable=False)
    observaciones = campo("texto_largo", blank=True)

    class Meta(RegistroERP.Meta):
        constraints = [models.CheckConstraint(condition=Q(cantidad__gt=0), name="ck_produccion_cantidad")]

    def __str__(self):
        """Representación legible de la orden de producción con producto y cantidad."""
        return f"{self.producto} × {self.cantidad}"


class InsumoProduccion(RegistroERP):
    """Insumo (producto y cantidad) que consume una orden de producción."""
    orden = models.ForeignKey(OrdenProduccion, on_delete=models.PROTECT, related_name="insumos")
    producto = models.ForeignKey("Producto", on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField("Cantidad total a consumir", validators=limites.validadores_cantidad)

    class Meta(RegistroERP.Meta):
        constraints = [models.UniqueConstraint(fields=["orden", "producto"], name="uq_produccion_insumo"), models.CheckConstraint(condition=Q(cantidad__gt=0), name="ck_insumo_cantidad")]

    def clean(self):
        """Impide que el producto terminado figure como insumo de su propia orden."""
        super().clean()
        if self.orden_id and self.producto_id and self.orden.producto_id == self.producto_id:
            raise ValidationError("El producto terminado no puede ser su propio insumo.")


class Servicio(RegistroERP):
    """Servicio que ofrece el negocio, con precio, IVA y duración (para la agenda)."""
    nombre = campo("nombre_general")
    precio = importe(validators=limites.validadores_precio)
    iva_porcentaje = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    duracion_minutos = models.PositiveIntegerField(default=30, validators=[
        MinValueValidator(1), MaxValueValidator(limites.DURACION_MAXIMA_MINUTOS)])
    activo = models.BooleanField(default=True)

    class Meta(RegistroERP.Meta):
        constraints = [models.CheckConstraint(condition=Q(precio__gte=0) & Q(duracion_minutos__gt=0) & Q(iva_porcentaje__gte=0) & Q(iva_porcentaje__lte=100), name="ck_servicio_valores")]

    def __str__(self):
        """Representación legible del servicio por su nombre."""
        return self.nombre


class Cita(RegistroERP):
    """Cita de un cliente con un profesional; al atenderla se genera la cuenta por cobrar."""
    cliente = models.ForeignKey("Cliente", on_delete=models.PROTECT)
    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT)
    servicio = models.ForeignKey(Servicio, on_delete=models.PROTECT)
    inicio = models.DateTimeField()
    fin = models.DateTimeField(editable=False)
    estado = models.CharField(max_length=12, choices=[("pendiente", "Pendiente"), ("atendida", "Atendida"), ("cancelada", "Cancelada")], default="pendiente", editable=False)
    total = importe(editable=False)
    cartera = models.OneToOneField(CuentaCartera, on_delete=models.PROTECT, null=True, blank=True, editable=False)
    observaciones = campo("texto_largo", blank=True)

    class Meta(RegistroERP.Meta):
        ordering = ["inicio"]
        constraints = [models.CheckConstraint(condition=Q(fin__gt=models.F("inicio")), name="ck_cita_horario")]

    def __str__(self):
        """Representación legible de la cita con cliente y servicio."""
        return f"{self.cliente} · {self.servicio}"
