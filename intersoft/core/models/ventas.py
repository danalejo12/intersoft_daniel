"""Ventas: facturas y su detalle."""
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from ..impuestos import calcular_iva
from .base import ModeloTenant


class Factura(ModeloTenant):
    """Factura de venta con instantánea de los datos del emisor y del cliente; nunca se borra, se anula."""
    class Estado(models.TextChoices):
        """Valores posibles de estado de factura: «Emitida», «Anulada»."""
        EMITIDA = "emitida", "Emitida"
        ANULADA = "anulada", "Anulada"

    class EstadoDian(models.TextChoices):
        """Valores posibles de estadodian de factura: «Interna (sin envío DIAN)», «Pendiente de envío», «Aceptada
        por DIAN», «Rechazada por DIAN».
        """
        NO_APLICA = "no_aplica", "Interna (sin envío DIAN)"
        PENDIENTE = "pendiente", "Pendiente de envío"
        ACEPTADA = "aceptada", "Aceptada por DIAN"
        RECHAZADA = "rechazada", "Rechazada por DIAN"

    numero = models.PositiveIntegerField()  # Consecutivo por empresa (lo asigna el servicio de ventas).
    cliente = models.ForeignKey("Cliente", on_delete=models.PROTECT, related_name="facturas")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.EMITIDA)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    iva = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    observaciones = models.TextField(blank=True, max_length=2000)
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="facturas_creadas"
    )
    anulada_en = models.DateTimeField(null=True, blank=True)
    # Solo las ventas del punto de venta: el turno de caja donde se cobraron
    turno = models.ForeignKey(
        "TurnoCaja", on_delete=models.PROTECT, related_name="facturas", null=True, blank=True
    )
    operacion_pos = models.UUIDField(null=True, blank=True, editable=False)
    # De dónde salió la mercancía; al anular, vuelve ahí. Vacía en facturas anteriores a las bodegas
    bodega = models.ForeignKey("Bodega", on_delete=models.PROTECT, related_name="facturas", null=True, blank=True)
    # Instantánea descriptiva congelada al emitir la factura (para reimpresión fiel del ticket)
    cliente_nombre = models.CharField(max_length=150, blank=True)
    cliente_documento = models.CharField(max_length=30, blank=True)
    empresa_nombre = models.CharField(max_length=150, blank=True)
    empresa_nit = models.CharField(max_length=30, blank=True)
    empresa_direccion = models.CharField(max_length=250, blank=True)
    empresa_telefono = models.CharField(max_length=30, blank=True)
    # Facturación electrónica DIAN (opcional / desacoplada por proveedor tecnológico)
    estado_dian = models.CharField(
        max_length=15, choices=EstadoDian.choices, default=EstadoDian.NO_APLICA
    )
    cufe = models.CharField("CUFE", max_length=120, blank=True)
    cude_nota_credito = models.CharField("CUDE Nota Crédito", max_length=120, blank=True)
    dian_xml_url = models.URLField(blank=True)
    dian_pdf_url = models.URLField(blank=True)
    dian_respuesta = models.CharField(max_length=250, blank=True)
    dian_emitida_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "factura"
        verbose_name_plural = "facturas"
        ordering = ["-numero"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "numero"], name="uq_factura_numero_por_empresa"),
            models.UniqueConstraint(
                fields=["empresa", "operacion_pos"],
                condition=Q(operacion_pos__isnull=False),
                name="uq_factura_operacion_pos_por_empresa",
            ),
            models.CheckConstraint(condition=Q(total__gte=0), name="ck_factura_total_no_negativo"),
        ]
        indexes = [
            models.Index(fields=["empresa", "-creado_en"], name="ix_factura_empresa_fecha"),
            models.Index(fields=["empresa", "estado"], name="ix_factura_empresa_estado"),
        ]

    def __str__(self):
        """Representación legible de la factura por su número consecutivo."""
        return f"Factura {self.numero}"

    @property
    def esta_pagada(self):
        """Indica si la factura está pagada: por Wompi, en caja, como pedido pagado o con la cartera saldada."""
        if self.pagos.filter(estado="aprobado").exists():
            return True
        # Venta de mostrador: se registra solo cuando los pagos cubren el total
        if self.pagos_caja.exists():
            return True
        # La factura del marketplace nace ya pagada: su pago pertenece al pedido
        pedido = getattr(self, "pedido", None)
        if pedido is not None and pedido.estado == "pagado":
            return True
        cartera = getattr(self, "cuentacartera", None)
        return cartera is not None and cartera.saldo == 0


class DetalleFactura(ModeloTenant):
    """Línea de factura con el nombre, precio e IVA del producto congelados al vender."""
    factura = models.ForeignKey(Factura, on_delete=models.CASCADE, related_name="detalles")
    producto = models.ForeignKey("Producto", on_delete=models.PROTECT, related_name="detalles_factura")
    nombre_producto = models.CharField(max_length=150, blank=True)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # Precio e IVA se CONGELAN al vender: si mañana cambia el precio, la factura no cambia.
    precio_unitario = models.DecimalField(max_digits=12, decimal_places=2)
    iva_porcentaje = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        verbose_name = "detalle de factura"
        verbose_name_plural = "detalles de factura"
        constraints = [
            models.CheckConstraint(condition=Q(cantidad__gt=0), name="ck_detalle_cantidad_positiva"),
        ]

    def __str__(self):
        """Representación legible de la línea de factura con cantidad y producto."""
        return f"{self.cantidad} × {self.producto}"

    @property
    def subtotal(self):
        """Importe base de la línea sin IVA (precio unitario por cantidad)."""
        return self.precio_unitario * self.cantidad

    @property
    def valor_iva(self):
        """Valor del IVA calculado sobre el subtotal de la línea."""
        return calcular_iva(self.subtotal, self.iva_porcentaje)
