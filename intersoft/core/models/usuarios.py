"""Usuarios y control de acceso basado en roles (RBAC)."""
import uuid
from functools import cached_property

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower

from ..campos import campo, longitud_minima
from .base import ModeloBase, ModeloTenant


class Usuario(AbstractUser):
    """Usuario personalizado: inicia sesión con correo.
    IMPORTANTE: debe existir ANTES de la primera migración del proyecto."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # `password` no se declara aquí: se hereda de AbstractBaseUser (CharField de 128) y guarda el HASH
    # («pbkdf2_sha256$...», unos 90 caracteres), no la contraseña. Por eso la columna no se limita a 64: el límite de
    # 8 a 64 caracteres de lo que escribe el usuario está en validadores.LIMITE_CONTRASENA (AUTH_PASSWORD_VALIDATORS).
    # Se redefinen para exigirlos (not null y not blank, también en la base de datos) y validar que sean
    # solo letras y espacios
    first_name = campo("nombre_persona", "nombres")  # reemplaza el 150 heredado de AbstractUser
    last_name = campo("nombre_persona", "apellidos")
    email = campo("correo", "correo electrónico", unique=True)
    foto = models.ImageField("foto de perfil", upload_to="perfiles/", blank=True, null=True)
    telefono = campo("telefono", "teléfono", blank=True)
    cargo = campo("nombre_general", "cargo o especialidad", blank=True)
    descripcion = campo("texto", "descripción", blank=True, multilinea=True)
    # Idioma en el que se le escriben los correos (recuperar contraseña, avisos). Se guarda al registrarse y cada
    # vez que el usuario cambia el idioma con la sesión iniciada. Es un código de settings.LANGUAGES, no texto libre.
    idioma = models.CharField(
        "idioma preferido", max_length=10, choices=settings.LANGUAGES, default=settings.LANGUAGE_CODE
    )

    USERNAME_FIELD = "email"
    # Lo pide createsuperuser además de email y contraseña
    REQUIRED_FIELDS = ["username", "first_name", "last_name"]

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        constraints = [
            # unique=True distingue mayúsculas; esto lo impide también en la base de datos
            models.UniqueConstraint(Lower("email"), name="uq_usuario_email_ci"),
            # Not blank en la base de datos: al menos un carácter que no sea espacio
            models.CheckConstraint(condition=models.Q(first_name__regex=r"\S"), name="ck_usuario_nombres_no_vacio"),
            models.CheckConstraint(condition=models.Q(last_name__regex=r"\S"), name="ck_usuario_apellidos_no_vacio"),
            longitud_minima("first_name", "nombre_persona", "usuario"),
            longitud_minima("last_name", "nombre_persona", "usuario"),
        ]

    def __str__(self):
        """Representación legible del usuario usando nombre completo o correo."""
        return self.get_full_name() or self.email


class Permiso(ModeloBase):
    """Catálogo global de permisos. Convención: "<modulo>.<accion>", ej. "ventas.crear"."""

    codigo = models.CharField(max_length=60, unique=True)
    descripcion = models.CharField(max_length=200)

    class Meta:
        verbose_name = "permiso"
        verbose_name_plural = "permisos"
        ordering = ["codigo"]

    def __str__(self):
        """Representación legible del permiso por su código."""
        return self.codigo


class Rol(ModeloTenant):
    """Cada empresa define sus propios roles a partir del catálogo de permisos."""

    nombre = campo("nombre_general")
    descripcion = campo("texto", blank=True)
    es_admin = models.BooleanField(default=False)  # Acceso total dentro de su empresa.
    permisos = models.ManyToManyField(Permiso, blank=True, related_name="roles")

    class Meta:
        verbose_name = "rol"
        verbose_name_plural = "roles"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "nombre"], name="uq_rol_nombre_por_empresa"),
        ]

    def __str__(self):
        """Representación legible del rol por su nombre."""
        return self.nombre


class Membresia(ModeloBase):
    """Relación usuario-empresa con un rol. Un usuario puede estar en varias empresas
    con un rol distinto en cada una."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membresias"
    )
    empresa = models.ForeignKey("Empresa", on_delete=models.CASCADE, related_name="membresias")
    rol = models.ForeignKey(Rol, on_delete=models.PROTECT, related_name="membresias")
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "membresía"
        verbose_name_plural = "membresías"
        constraints = [
            models.UniqueConstraint(fields=["usuario", "empresa"], name="uq_membresia_usuario_empresa"),
        ]

    def __str__(self):
        """Representación legible de la membresía con usuario, empresa y rol."""
        return f"{self.usuario} · {self.empresa} ({self.rol})"

    def clean(self):
        """Valida que el rol asignado pertenezca a la misma empresa de la membresía."""
        # Regla de integridad: el rol debe pertenecer a la misma empresa de la membresía.
        if self.rol_id and self.empresa_id and self.rol.empresa_id != self.empresa_id:
            raise ValidationError({"rol": "El rol no pertenece a esta empresa."})

    @cached_property
    def codigos_permiso(self):
        """Conjunto en caché con los códigos de permisos otorgados por el rol."""
        # Una sola consulta por petición; después se resuelve en memoria.
        return set(self.rol.permisos.values_list("codigo", flat=True))

    def tiene_permiso(self, codigo):
        """Indica si el usuario posee el permiso solicitado (o si su rol es administrador)."""
        return self.rol.es_admin or codigo in self.codigos_permiso
