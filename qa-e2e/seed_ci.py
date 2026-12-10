"""Sembrado determinista e idempotente para ejecutar `qa-e2e` en GitHub Actions."""

from datetime import timedelta
from decimal import Decimal
import os
from pathlib import Path
import secrets
import string
import sys

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent / "intersoft"
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "intersoft.settings")

import django  # noqa: E402

django.setup()

from django.db import transaction  # noqa: E402
from django.utils import timezone  # noqa: E402

from core.models import (  # noqa: E402
    Bodega,
    Categoria,
    Cliente,
    ConfiguracionPagos,
    CuentaCartera,
    Empresa,
    Existencia,
    Membresia,
    Producto,
    Rol,
    Usuario,
)
from core.permisos import sincronizar_catalogo_permisos  # noqa: E402
from datos_personales.models import AutorizacionDatos  # noqa: E402
from datos_personales.politica import FINALIDADES, VERSION_POLITICA  # noqa: E402
from plataforma.models import RolPlataforma  # noqa: E402
from plataforma.totp import generar_secreto_totp  # noqa: E402


def _generar_clave_temporal() -> str:
    alfabeto = string.ascii_letters + string.digits
    return "".join(secrets.choice(alfabeto) for _ in range(20)) + "!9"


def _exportar_github_env(variables: dict[str, str], secretos: set[str]) -> None:
    for nombre in secretos:
        valor = variables.get(nombre, "")
        if valor:
            print(f"::add-mask::{valor}")

    ruta_env = os.environ.get("GITHUB_ENV")
    if not ruta_env:
        return
    with open(ruta_env, "a", encoding="utf-8") as archivo:
        for clave, valor in variables.items():
            archivo.write(f"{clave}={valor}\n")


@transaction.atomic
def poblar_entorno_ci() -> dict[str, str]:
    sincronizar_catalogo_permisos()

    empresa, _ = Empresa.objects.get_or_create(
        slug="intersoft-ci",
        defaults={
            "nombre": "InterSoft CI Demo",
            "nit": "900999888-1",
            "direccion": "Calle 10 # 20-30",
            "telefono": "3001234567",
            "email": "ci@intersoft.test",
            "activa": True,
        },
    )

    bodega = Bodega.objects.filter(empresa=empresa, es_principal=True).first()
    if bodega is None:
        bodega = Bodega.objects.create(
            empresa=empresa,
            nombre="Bodega Principal CI",
            direccion="Calle 10 # 20-30",
            activa=True,
            es_principal=True,
            vende_en_linea=True,
        )
    elif not bodega.vende_en_linea or not bodega.activa:
        bodega.vende_en_linea = True
        bodega.activa = True
        bodega.save(update_fields=["vende_en_linea", "activa", "actualizado_en"])

    config_pagos, creada_pasarela = ConfiguracionPagos.objects.get_or_create(
        empresa=empresa,
        defaults={
            "proveedor": ConfiguracionPagos.Proveedor.WOMPI,
            "modo": ConfiguracionPagos.Modo.PRUEBAS,
            "llave_publica": "pub_test_ci_placeholder_0001",
            "secreto_integridad_cifrado": "pendiente",
            "secreto_eventos_cifrado": "pendiente",
            "secreto_integridad_final": "0001",
            "secreto_eventos_final": "0001",
            "activa": True,
            "verificada_en": timezone.now(),
            "comercio_verificado": "InterSoft CI Demo",
        },
    )
    if creada_pasarela:
        config_pagos.poner_secreto("llave_privada", "prv_test_ci_placeholder_secret_0001")
        config_pagos.poner_secreto("secreto_integridad", "test_integrity_ci_placeholder_0001")
        config_pagos.poner_secreto("secreto_eventos", "test_events_ci_placeholder_0001")
        config_pagos.save()

    categoria, _ = Categoria.objects.get_or_create(
        empresa=empresa,
        nombre="Tecnología CI",
        defaults={"activa": True},
    )

    producto, _ = Producto.objects.get_or_create(
        empresa=empresa,
        codigo="CI-PROD-01",
        defaults={
            "categoria": categoria,
            "nombre": "Producto Demo CI",
            "descripcion": "Producto de demostración sembrado para pruebas E2E en CI.",
            "precio": Decimal("100000.00"),
            "iva_porcentaje": Decimal("19.00"),
            "stock": 25,
            "stock_minimo": 2,
            "peso_gramos": 500,
            "activo": True,
            "publicado": True,
        },
    )
    Existencia.objects.update_or_create(
        bodega=bodega,
        producto=producto,
        defaults={"empresa": empresa, "cantidad": producto.stock},
    )

    Cliente.objects.get_or_create(
        empresa=empresa,
        tipo_documento=Cliente.TipoDocumento.CC,
        numero_documento="1010101010",
        defaults={
            "nombre": "Cliente CI Demo",
            "email": "cliente-ci@intersoft.test",
            "telefono": "3007654321",
            "direccion": "Carrera 15 # 25-40",
            "activo": True,
            "autoriza_datos": True,
            "autoriza_datos_en": timezone.now(),
        },
    )

    CuentaCartera.objects.get_or_create(
        empresa=empresa,
        tercero="Cliente CI Demo",
        concepto="Factura demo CI",
        defaults={
            "tipo": "cobrar",
            "fecha": timezone.localdate(),
            "vencimiento": timezone.localdate() + timedelta(days=15),
            "total": Decimal("150000.00"),
        },
    )

    rol_admin = Rol.objects.filter(empresa=empresa, es_admin=True).first()
    if rol_admin is None:
        rol_admin = Rol.objects.create(empresa=empresa, nombre="Administrador CI", es_admin=True)

    email = "qa-ci@intersoft.test"
    password = _generar_clave_temporal()
    usuario, _ = Usuario.objects.get_or_create(
        email=email,
        defaults={
            "username": "qa_ci",
            "first_name": "Usuario",
            "last_name": "Prueba",
            "is_staff": True,
            "is_active": True,
        },
    )
    usuario.first_name = "Usuario"
    usuario.last_name = "Prueba"
    usuario.is_staff = True
    usuario.is_active = True
    usuario.set_password(password)
    usuario.save()

    Membresia.objects.update_or_create(
        usuario=usuario,
        empresa=empresa,
        defaults={"rol": rol_admin, "activa": True},
    )

    AutorizacionDatos.objects.get_or_create(
        usuario=usuario,
        revocada_en__isnull=True,
        defaults={
            "version_politica": VERSION_POLITICA,
            "finalidades": list(FINALIDADES),
            "medio": "registro",
            "mayor_de_edad": True,
        },
    )

    secreto_totp = generar_secreto_totp()
    rol_plataforma, _ = RolPlataforma.objects.get_or_create(
        usuario=usuario,
        defaults={"rol": RolPlataforma.Rol.DUENO, "activo": True},
    )
    rol_plataforma.rol = RolPlataforma.Rol.DUENO
    rol_plataforma.activo = True
    rol_plataforma.establecer_totp_secreto(secreto_totp)
    rol_plataforma.totp_activo = True
    rol_plataforma.save()

    return {
        "INTERSOFT_EMAIL": email,
        "INTERSOFT_PASSWORD": password,
        "INTERSOFT_ADMIN_EMAIL": email,
        "INTERSOFT_ADMIN_PASSWORD": password,
        "INTERSOFT_ADMIN_TOTP_SECRET": secreto_totp,
    }


def main() -> None:
    variables = poblar_entorno_ci()
    _exportar_github_env(
        variables,
        {"INTERSOFT_PASSWORD", "INTERSOFT_ADMIN_PASSWORD", "INTERSOFT_ADMIN_TOTP_SECRET"},
    )
    print("Entorno CI sembrado correctamente para InterSoft (empresa intersoft-ci).")


if __name__ == "__main__":
    main()
