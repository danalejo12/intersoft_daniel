"""Middleware multiempresa: fija la empresa y la membresía activas de cada petición (y el modo soporte)."""
from django.conf import settings
from django.core.exceptions import PermissionDenied

from .models import Empresa, Membresia


class _RolSoporteVirtual:
    """Rol de solo lectura que se usa cuando el personal de Intersoft entra a un negocio en modo soporte."""
    nombre = "Soporte InterSoft"
    es_admin = True


class _MembresiaSoporteVirtual:
    """Membresía virtual de solo sesión para que el equipo de soporte navegue el /panel/ de una empresa."""

    def __init__(self, empresa):
        """Inicializa la membresía virtual asociada a la empresa inspeccionada y su rol de soporte."""
        self.empresa = empresa
        self.empresa_id = empresa.id
        self.rol = _RolSoporteVirtual()

    def tiene_permiso(self, _codigo: str) -> bool:
        """Concede acceso de lectura a cualquier código de permiso del panel durante el modo soporte."""
        return True


class TenantMiddleware:
    """Pone en cada petición la empresa activa (`request.empresa`) y la membresía del usuario en ella."""
    def __init__(self, get_response):
        """Guarda el siguiente callable en la cadena de middlewares de Django."""
        # Django lo ejecuta UNA vez al arrancar el servidor
        self.get_response = get_response

    def __call__(self, request):
        r"""Sanea bytes NUL en querystring, resuelve empresa/membresía o modo soporte y delega la petición."""
        # Limpieza transversal de bytes NUL (\x00) en querystring para evitar HTTP 500 en PostgreSQL (QA-01)
        if any("\x00" in k or any("\x00" in v for v in vals) for k, vals in request.GET.lists()):
            copia = request.GET.copy()
            for k in list(copia.keys()):
                valores = [v.replace("\x00", "") for v in copia.getlist(k)]
                nuevo_k = k.replace("\x00", "")
                if nuevo_k != k:
                    del copia[k]
                if nuevo_k:
                    copia.setlist(nuevo_k, valores)
            request.GET = copia

        # Esto se ejecuta en CADA petición
        request.empresa = None
        request.membresia = None
        request.membresias_activas = []
        request.modo_soporte = False
        request.soporte_solo_lectura = False

        if request.user.is_authenticated:
            # Prioriza modo soporte si el personal autorizado activó inspección de empresa
            if self._aplicar_modo_soporte(request):
                if (
                    request.soporte_solo_lectura
                    and request.path.startswith("/panel/")
                    and request.method not in ("GET", "HEAD", "OPTIONS")
                ):
                    raise PermissionDenied(
                        "Modo soporte de solo lectura: no se permiten cambios en este negocio."
                    )
            else:
                membresia = self._membresia_activa(request)
                if membresia:
                    request.empresa = membresia.empresa
                    request.membresia = membresia

        # Deja pasar la petición hacia la vista
        return self.get_response(request)

    def _aplicar_modo_soporte(self, request) -> bool:
        """Si el personal de soporte entró «como» un negocio, activa esa empresa con el rol de soporte."""
        soporte_ctx = request.session.get("plataforma_soporte")
        if not soporte_ctx:
            return False
        if not request.user.is_staff:
            request.session.pop("plataforma_soporte", None)
            return False

        from plataforma.models import RolPlataforma

        rol_interno = RolPlataforma.objects.filter(
            usuario=request.user,
            activo=True,
            rol__in=(RolPlataforma.Rol.DUENO, RolPlataforma.Rol.SOPORTE),
        ).first()
        if rol_interno is None:
            request.session.pop("plataforma_soporte", None)
            return False

        empresa = Empresa.objects.filter(pk=soporte_ctx.get("empresa_id")).first()
        if empresa is None:
            request.session.pop("plataforma_soporte", None)
            return False

        request.empresa = empresa
        request.membresia = _MembresiaSoporteVirtual(empresa)
        request.modo_soporte = True
        request.soporte_solo_lectura = bool(soporte_ctx.get("solo_lectura", True))
        return True

    def _membresia_activa(self, request):
        # Siempre se parte de las membresías del usuario: la sesión nunca da acceso a una empresa ajena
        """Membresía activa del usuario: la elegida en la sesión o la primera disponible."""
        membresias = list(
            Membresia.objects
            .select_related("empresa", "rol")   # una sola consulta en vez de tres
            .filter(usuario=request.user, activa=True, empresa__activa=True)
            .order_by("empresa__nombre", "empresa_id")
        )
        request.membresias_activas = membresias
        if not membresias:
            return None

        empresa_id = request.session.get("empresa_id")
        if empresa_id:
            empresa_id_str = str(empresa_id)
            for m in membresias:
                if str(m.empresa_id) == empresa_id_str:
                    return m

        membresia = membresias[0]
        request.session["empresa_id"] = str(membresia.empresa_id)
        return membresia


class ContentSecurityPolicyMiddleware:
    """Agrega cabeceras de seguridad HTTP: CSP (sin 'unsafe-inline' en scripts), Permissions-Policy y COOP."""

    def __init__(self, get_response):
        """Almacena el callable siguiente de la pila de middlewares."""
        self.get_response = get_response

    def __call__(self, request):
        """Añade cabeceras de seguridad y CSP a respuestas HTML fuera de la documentación de API."""
        response = self.get_response(request)
        ruta = request.path_info or request.path
        tipo = (response.get("Content-Type") or "").lower()
        # Aplica políticas de permisos, referencia y COOP únicamente sobre respuestas HTML
        if "text/html" in tipo:
            if "Permissions-Policy" not in response:
                camara = "(self)" if ruta.startswith("/panel/pos/") else "()"
                response["Permissions-Policy"] = (
                    f'camera={camara}, microphone=(), geolocation=(), payment=(self "https://checkout.wompi.co")'
                )
            if "Referrer-Policy" not in response:
                response["Referrer-Policy"] = "strict-origin-when-cross-origin"
            if "Cross-Origin-Opener-Policy" not in response:
                response["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"

        if not getattr(settings, "CSP_ACTIVA", True):
            return response
        if ruta.startswith(("/api/docs/", "/api/schema/")):
            return response
        if "text/html" in tipo and "Content-Security-Policy" not in response:
            politica = getattr(settings, "CSP_POLITICA", "")
            if politica:
                response["Content-Security-Policy"] = politica
        return response


class ErrorDeDatosMiddleware:
    """Última red ante números o textos que no caben en la base de datos (DataError) o que superan un límite
    del negocio (LimiteExcedido): en vez de una página de error 500, vuelve a la pantalla con un mensaje.

    Los límites se validan antes en formularios, modelos y servicios (core/limites.py); esto solo atrapa lo
    que se haya escapado, y lo deja en el registro para corregirlo."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if "\x00" in request.META.get("QUERY_STRING", "") or any(
            "\x00" in k or any("\x00" in v for v in valores)
            for k, valores in request.GET.lists()
        ):
            limpio = request.GET.copy()
            limpio.clear()
            for clave, valores in request.GET.lists():
                limpio.setlist(clave.replace("\x00", ""), [v.replace("\x00", "") for v in valores])
            limpio._mutable = False
            request.GET = limpio
        return self.get_response(request)

    def process_exception(self, request, exception):
        """Convierte DataError y LimiteExcedido en un mensaje claro; deja pasar cualquier otro error."""
        import logging

        from django.contrib import messages
        from django.db import DataError
        from django.http import HttpResponseRedirect, JsonResponse

        from .limites import LimiteExcedido

        if not isinstance(exception, (DataError, LimiteExcedido)):
            return None
        mensaje = (str(exception) if isinstance(exception, LimiteExcedido) else
                   "Algún valor es demasiado grande para guardarlo. Revisa las cantidades y los montos e "
                   "intenta de nuevo.")
        logging.getLogger(__name__).warning("Dato fuera de límite en %s: %s", request.path, exception)
        quiere_json = ("application/json" in request.headers.get("Accept", "")
                       or request.content_type == "application/json")
        if quiere_json:
            return JsonResponse({"ok": False, "error": mensaje}, status=400)
        messages.error(request, mensaje)
        destino = request.path if request.method in ("GET", "HEAD") and request.GET else request.get_full_path()
        return HttpResponseRedirect(destino)
