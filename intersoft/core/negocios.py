"""Alta de un negocio nuevo a partir de una cuenta que ya existe."""
from django.db import transaction
from django.utils.text import slugify

from . import bodegas
from .models import Empresa, Membresia, Rol
from .permisos import crear_roles_base


def _slug_disponible(nombre):
    """Slug libre para un negocio nuevo (agrega -2, -3… si ya existe)."""
    base = slugify(nombre)[:150] or "negocio"  # un nombre sin letras daría un slug vacío
    slug = base
    sufijo = 2
    while Empresa.objects.filter(slug=slug).exists():
        slug = f"{base}-{sufijo}"
        sufijo += 1
    return slug


@transaction.atomic
def registrar_negocio(*, usuario, datos):
    """Crea la empresa, su rol administrador, los roles base y la membresía: todo o nada."""
    empresa = Empresa.objects.create(slug=_slug_disponible(datos["nombre"]), **datos)
    # Crea el rol de administrador total antes de generar los roles operativos base
    rol = Rol.objects.create(
        empresa=empresa,
        nombre="Administrador",
        descripcion="Acceso total al negocio, configuración, equipo y roles.",
        es_admin=True,
    )
    crear_roles_base(empresa)
    Membresia.objects.create(usuario=usuario, empresa=empresa, rol=rol)
    bodegas.bodega_principal(empresa)  # nace con su bodega Principal, que también vende en línea
    from suscripciones.services import crear_suscripcion_inicial

    # Inicia automáticamente la suscripción o periodo de prueba de la empresa
    crear_suscripcion_inicial(empresa)
    return empresa
