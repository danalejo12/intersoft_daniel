"""Clientes de cada empresa."""
from django.core.exceptions import ValidationError
from django.db import models

from ..validadores import (
    validar_direccion,
    validar_documento,
    LIMITES,
    validar_nombre_completo,
    validar_nombre_negocio,
    validar_telefono,
    validar_usuario_del_correo,
)
from .base import ModeloTenant


class Cliente(ModeloTenant):
    """Cliente de un negocio (persona o empresa a la que se le factura), único por tipo y número de documento."""
    class TipoDocumento(models.TextChoices):
        """Valores posibles de tipodocumento de cliente: «Cédula de ciudadanía», «NIT», «Cédula de extranjería»,
        «Pasaporte».
        """
        CC = "CC", "Cédula de ciudadanía"
        NIT = "NIT", "NIT"
        CE = "CE", "Cédula de extranjería"
        PP = "PP", "Pasaporte"

    tipo_documento = models.CharField(max_length=5, choices=TipoDocumento.choices)
    numero_documento = models.CharField(max_length=20)
    # Persona (nombre_completo, 60) o empresa con NIT (nombre_negocio, 50): el máximo es el mayor de los dos
    nombre = models.CharField(max_length=LIMITES["nombre_completo"][1])
    email = models.EmailField(blank=True, validators=[validar_usuario_del_correo])
    telefono = models.CharField(max_length=20, blank=True, validators=[validar_telefono])
    direccion = models.CharField(max_length=200, blank=True, validators=[validar_direccion])
    activo = models.BooleanField(default=True)  # Borrado lógico: nunca se elimina un cliente con facturas.
    # Ley 1581: el negocio es responsable de los datos de sus clientes y debe poder probar la autorización
    autoriza_datos = models.BooleanField(
        "autorizó el tratamiento de datos", default=False,
        help_text="Marca solo si el cliente autorizó usar sus datos (por escrito, de forma verbal grabada o en un formato firmado).",
    )
    autoriza_datos_en = models.DateTimeField("autorización registrada en", null=True, blank=True)

    class Meta:
        verbose_name = "cliente"
        verbose_name_plural = "clientes"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "tipo_documento", "numero_documento"],
                name="uq_cliente_documento_por_empresa",
            ),
        ]
        indexes = [
            models.Index(fields=["empresa", "nombre"], name="ix_cliente_empresa_nombre"),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.tipo_documento} {self.numero_documento})"

    def clean(self):
        """El nombre y el documento se validan según el tipo: persona (CC, CE, pasaporte) o empresa (NIT)."""
        errores = {}
        validar_nombre = (validar_nombre_negocio if self.tipo_documento == self.TipoDocumento.NIT
                          else validar_nombre_completo)
        for campo, validar in (("nombre", lambda: validar_nombre((self.nombre or "").strip())),
                               ("numero_documento", lambda: validar_documento(self.tipo_documento,
                                                                              self.numero_documento))):
            try:
                validar()
            except ValidationError as error:
                errores[campo] = error.messages
        if errores:
            raise ValidationError(errores)
