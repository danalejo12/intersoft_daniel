"""Inventario: categorías, productos, bodegas con sus existencias y kardex de movimientos."""
import os
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .. import limites
from ..impuestos import calcular_iva
from ..medidas import UnidadContenido, presentacion
from ..tarifas import cargo_pasarela
from ..campos import campo, longitud_minima
from .base import ModeloBase, ModeloTenant


class Categoria(ModeloTenant):
    """Categoría de productos de un negocio (el nombre es único dentro del negocio)."""
    nombre = campo("nombre_general")
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "categoría"
        verbose_name_plural = "categorías"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "nombre"], name="uq_categoria_nombre_por_empresa"),
        ]

    def __str__(self):
        """Representación legible de la categoría por su nombre."""
        return self.nombre


def ruta_imagen_producto(producto, nombre_original):
    """Ruta de la imagen del producto con nombre aleatorio (no se confía en el nombre del archivo)."""
    # El nombre lo pone el servidor: el que trae el archivo no es confiable y podría repetirse
    extension = os.path.splitext(nombre_original)[1].lower()
    return f"productos/{producto.empresa_id}/{uuid.uuid4().hex}{extension}"


class Producto(ModeloTenant):
    """Producto del catálogo: precio, IVA, stock total (suma de bodegas), peso y publicación en el marketplace."""
    categoria = models.ForeignKey(
        Categoria, on_delete=models.SET_NULL, null=True, blank=True, related_name="productos"
    )
    codigo = campo("codigo")
    nombre = campo("nombre_producto")
    # Límite: un texto gigante pegado congela el navegador (prueba CP-15)
    descripcion = campo("texto_largo", blank=True)
    precio = models.DecimalField(max_digits=12, decimal_places=2, validators=limites.validadores_precio)
    precio_anterior = models.DecimalField(
        "precio anterior (oferta)",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=limites.validadores_precio,
    )
    iva_porcentaje = models.DecimalField(
        "IVA (%)",
        max_digits=5,
        decimal_places=2,
        default=Decimal("19.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
    )
    stock = models.IntegerField(default=0)
    # Para alertas de reabastecimiento; nunca negativo (hallado en las pruebas de valores límite)
    stock_minimo = models.IntegerField(default=0, validators=[MinValueValidator(0),
                                                              MaxValueValidator(limites.CANTIDAD_MAXIMA)])
    peso_gramos = models.PositiveIntegerField("Peso (gramos)", default=0,
                                              validators=[MaxValueValidator(limites.PESO_MAXIMO_GRAMOS)])
    # Presentación que ve el comprador: 1 L, 500 g, 5 lb, 30 unidades. Opcional, pero van los dos o ninguno.
    # Es distinta del peso: un litro de aceite pesa unos 920 g, y el envío se cobra por peso_gramos.
    contenido_cantidad = models.DecimalField(
        "contenido", max_digits=10, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(limites.CONTENIDO_MINIMO), MaxValueValidator(limites.CONTENIDO_MAXIMO)],
    )
    contenido_unidad = models.CharField(
        "unidad de medida", max_length=3, choices=UnidadContenido.choices, blank=True, default="",
    )
    activo = models.BooleanField(default=True)
    publicado = models.BooleanField(default=False)  # Cada negocio decide qué se ve en el marketplace.
    imagen = models.ImageField(
        upload_to=ruta_imagen_producto,
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    # Autor y licencia de la foto, cuando no es propia. Las licencias libres exigen citarlos.
    imagen_credito = campo("texto", blank=True)
    imagen_fuente = models.URLField(blank=True)

    class Meta:
        verbose_name = "producto"
        verbose_name_plural = "productos"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "codigo"], name="uq_producto_codigo_por_empresa"),
            longitud_minima("nombre", "nombre_producto", "producto"),
            # La base de datos rechaza valores imposibles aunque el código falle.
            models.CheckConstraint(condition=Q(stock__gte=0), name="ck_producto_stock_no_negativo"),
            models.CheckConstraint(condition=Q(precio__gte=0), name="ck_producto_precio_no_negativo"),
            models.CheckConstraint(
                condition=Q(precio_anterior__isnull=True) | Q(precio_anterior__gte=0),
                name="ck_producto_precio_anterior_no_negativo",
            ),
            models.CheckConstraint(
                condition=Q(iva_porcentaje__gte=0) & Q(iva_porcentaje__lte=100),
                name="ck_producto_iva_rango",
            ),
            # La presentación lleva cantidad y unidad juntas, o ninguna de las dos
            models.CheckConstraint(
                condition=(Q(contenido_cantidad__isnull=True) & Q(contenido_unidad=""))
                | (Q(contenido_cantidad__gt=0) & ~Q(contenido_unidad="")),
                name="ck_producto_contenido_completo",
            ),
        ]
        indexes = [
            models.Index(fields=["empresa", "nombre"], name="ix_producto_empresa_nombre"),
        ]

    def __str__(self):
        """Representación legible del producto con código y nombre."""
        return f"{self.codigo} · {self.nombre}"

    def clean(self):
        """La presentación va completa (cantidad y unidad) y las unidades se cuentan enteras."""
        super().clean()
        tiene_cantidad = self.contenido_cantidad is not None
        if tiene_cantidad and not self.contenido_unidad:
            raise ValidationError({"contenido_unidad": _("Elige la unidad de medida del contenido.")})
        if self.contenido_unidad and not tiene_cantidad:
            raise ValidationError({"contenido_cantidad": _("Escribe cuánto trae el producto.")})
        if (self.contenido_unidad == UnidadContenido.UNIDAD and tiene_cantidad
                and self.contenido_cantidad != self.contenido_cantidad.to_integral_value()):
            raise ValidationError({"contenido_cantidad": _("Las unidades se cuentan enteras.")})

    @property
    def presentacion(self):
        """Presentación para mostrar: «1 L», «500 g», «30 unidades». Vacía si el producto no la tiene."""
        return presentacion(self.contenido_cantidad, self.contenido_unidad)

    @property
    def stock_bajo(self):
        """Indica si el stock total alcanzó o bajó del mínimo configurado."""
        return self.stock <= self.stock_minimo

    @property
    def precio_con_iva(self):
        """Precio al consumidor: la Ley 1480 de 2011 (art. 26) exige informarlo con impuestos."""
        return self.precio + calcular_iva(self.precio, self.iva_porcentaje)

    @property
    def cargo_pasarela(self):
        """Comisión de Wompi de comprar una unidad sola (porcentaje + fijo + IVA)."""
        return cargo_pasarela(self.precio_con_iva, config=self.empresa.configuracion_pagos)

    @property
    def precio_marketplace(self):
        """Lo que paga el comprador por una unidad: precio, IVA y cargo de la pasarela."""
        return self.precio_con_iva + self.cargo_pasarela

    @property
    def tiene_oferta(self):
        """Indica si el producto tiene un precio anterior mayor al actual para mostrar descuento."""
        return bool(self.precio_anterior and self.precio_anterior > self.precio)

    @property
    def porcentaje_descuento(self):
        """Porcentaje entero de ahorro respecto al precio anterior (0 si no hay oferta)."""
        if not self.tiene_oferta:
            return 0
        # Acota entre 1 % y 99 % para evitar mostrar 0 % o 100 % por redondeo.
        return max(1, min(99, round((Decimal("1") - (self.precio / self.precio_anterior)) * 100)))

    @property
    def precio_anterior_marketplace(self):
        """Precio anterior equivalente en marketplace (con IVA y pasarela) para comparación transparente."""
        if not self.tiene_oferta:
            return None
        con_iva = self.precio_anterior + calcular_iva(self.precio_anterior, self.iva_porcentaje)
        return con_iva + cargo_pasarela(con_iva, config=self.empresa.configuracion_pagos)


FOTOS_EXTRA_MAXIMO = 8  # Galería: fotos además de la principal


class FotoProducto(ModeloTenant):
    """Fotos adicionales de un producto para la galería del marketplace."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="fotos")
    imagen = models.ImageField(
        upload_to=ruta_imagen_producto,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "foto de producto"
        verbose_name_plural = "fotos de producto"
        ordering = ["orden", "creado_en"]

    def __str__(self):
        """Representación legible de la foto indicando su orden y producto."""
        return f"Foto {self.orden + 1} · {self.producto.nombre}"


class MovimientoInventario(ModeloTenant):
    """Historial inmutable de cada cambio de stock (kardex)."""

    class Tipo(models.TextChoices):
        """Valores posibles de tipo de movimiento de inventario: «Entrada», «Salida», «Ajuste»."""
        ENTRADA = "entrada", "Entrada"
        SALIDA = "salida", "Salida"
        AJUSTE = "ajuste", "Ajuste"

    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    cantidad = models.IntegerField()  # Entrada/salida en positivo; un ajuste puede ser negativo.
    referencia = campo("referencia", blank=True)  # Ej.: "Factura 15".
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="movimientos_inventario"
    )
    # Vacía solo en movimientos anteriores a las bodegas
    bodega = models.ForeignKey(
        "Bodega", on_delete=models.PROTECT, related_name="movimientos", null=True, blank=True
    )

    class Meta:
        verbose_name = "movimiento de inventario"
        verbose_name_plural = "movimientos de inventario"
        ordering = ["-creado_en"]
        indexes = [
            models.Index(fields=["empresa", "producto", "-creado_en"], name="ix_movimiento_producto_fecha"),
        ]

    def __str__(self):
        """Representación legible del movimiento con tipo, cantidad y producto."""
        return f"{self.get_tipo_display()} {self.cantidad} · {self.producto}"



class Bodega(ModeloTenant):
    """Un lugar donde se guarda mercancía (bodega, sede, local).

    Cada negocio tiene exactamente una Principal (recibe compras y producción) y una que vende en línea
    (de la que el marketplace reserva stock); pueden ser la misma. Cada caja POS vende desde la bodega
    elegida al abrir el turno."""

    nombre = campo("nombre_general")
    direccion = campo("direccion", blank=True)
    activa = models.BooleanField(default=True)
    es_principal = models.BooleanField(default=False)
    vende_en_linea = models.BooleanField(default=False)

    class Meta:
        verbose_name = "bodega"
        verbose_name_plural = "bodegas"
        ordering = ["-es_principal", "nombre"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "nombre"], name="uq_bodega_nombre_por_empresa"),
            models.UniqueConstraint(fields=["empresa"], condition=Q(es_principal=True),
                                    name="uq_bodega_principal_por_empresa"),
            models.UniqueConstraint(fields=["empresa"], condition=Q(vende_en_linea=True),
                                    name="uq_bodega_en_linea_por_empresa"),
            # La principal y la de venta en línea no se pueden desactivar
            models.CheckConstraint(condition=Q(activa=True) | (Q(es_principal=False) & Q(vende_en_linea=False)),
                                   name="ck_bodega_clave_activa"),
        ]

    def __str__(self):
        """Representación legible de la bodega por su nombre."""
        return self.nombre


class Existencia(ModeloTenant):
    """Unidades de un producto en una bodega. La suma de todas las bodegas es Producto.stock."""

    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT, related_name="existencias")
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="existencias")
    cantidad = models.IntegerField(default=0)
    stock_minimo = models.PositiveIntegerField("stock mínimo en bodega", null=True, blank=True,
                                               validators=[MaxValueValidator(limites.CANTIDAD_MAXIMA)])

    class Meta:
        verbose_name = "existencia por bodega"
        verbose_name_plural = "existencias por bodega"
        constraints = [
            models.UniqueConstraint(fields=["bodega", "producto"], name="uq_existencia_bodega_producto"),
            models.CheckConstraint(condition=Q(cantidad__gte=0), name="ck_existencia_no_negativa"),
        ]

    def __str__(self):
        """Representación legible de la existencia con producto, bodega y cantidad."""
        return f"{self.producto} en {self.bodega}: {self.cantidad}"


class TrasladoBodega(ModeloTenant):
    """Traslado en tránsito entre bodegas: descuenta al enviar y suma al confirmar recepción."""

    class Estado(models.TextChoices):
        """Valores posibles de estado de traslado entre bodegas: «En tránsito (enviado)», «Recibido», «Cancelado»."""
        ENVIADO = "enviado", "En tránsito (enviado)"
        RECIBIDO = "recibido", "Recibido"
        CANCELADO = "cancelado", "Cancelado"

    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="traslados")
    origen = models.ForeignKey(Bodega, on_delete=models.PROTECT, related_name="traslados_salida")
    destino = models.ForeignKey(Bodega, on_delete=models.PROTECT, related_name="traslados_entrada")
    cantidad = models.PositiveIntegerField()
    estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.ENVIADO, db_index=True)
    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="traslados_enviados"
    )
    enviado_en = models.DateTimeField(default=timezone.now)
    recibido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="traslados_recibidos", null=True, blank=True
    )
    recibido_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "traslado entre bodegas"
        verbose_name_plural = "traslados entre bodegas"
        ordering = ["-enviado_en"]

    def __str__(self):
        """Representación legible del traslado indicando ruta, cantidad y estado."""
        return f"{self.producto} ({self.origen} → {self.destino}: {self.cantidad}, {self.get_estado_display()})"


class ConteoFisico(ModeloTenant):
    """Registro de conteo físico por bodega con ajuste masivo auditado en MovimientoInventario."""

    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT, related_name="conteos_fisicos")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="conteos_fisicos"
    )
    observaciones = campo("texto", blank=True)
    aplicado = models.BooleanField(default=False)
    aplicado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "conteo físico"
        verbose_name_plural = "conteos físicos"
        ordering = ["-creado_en"]

    def __str__(self):
        """Representación legible del conteo físico con bodega y fecha."""
        return f"Conteo {self.bodega} ({self.creado_en:%d/%m/%Y})"


class LineaConteoFisico(ModeloBase):
    """Detalle por producto de un conteo físico en bodega."""

    conteo = models.ForeignKey(ConteoFisico, on_delete=models.CASCADE, related_name="lineas")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    stock_sistema = models.IntegerField()
    stock_contado = models.IntegerField()
    diferencia = models.IntegerField()

    class Meta:
        verbose_name = "línea de conteo físico"
        verbose_name_plural = "líneas de conteo físico"

