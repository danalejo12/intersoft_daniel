"""Sección Idiomas: permite elegir el idioma de toda la interfaz (español o inglés)."""
from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import check_for_language, get_language, get_language_info
from django.views.i18n import set_language
from django.views.generic import TemplateView

# Bandera y región de cada idioma ofrecido en LANGUAGES
DETALLE_IDIOMAS = {
    "es-co": {"bandera": "🇨🇴", "region": "Colombia"},
    "en": {"bandera": "🇺🇸", "region": "United States"},
}


def cambiar_idioma(request):
    """Cambia el idioma con set_language de Django (cookie y redirección segura) y, si hay sesión iniciada, lo guarda
    en Usuario.idioma: así los correos que se le envíen después (recuperar la contraseña) llegan en ese idioma."""
    respuesta = set_language(request)
    idioma = request.POST.get("language")
    usuario = request.user
    valido = idioma in dict(settings.LANGUAGES) and check_for_language(idioma)
    if request.method == "POST" and usuario.is_authenticated and valido and usuario.idioma != idioma:
        usuario.idioma = idioma
        usuario.save(update_fields=["idioma"])
    return respuesta


class IdiomasView(TemplateView):
    """Lista los idiomas disponibles; el cambio lo procesa cambiar_idioma (set_language de Django)."""

    template_name = "core/idiomas.html"

    def _destino_seguro(self) -> str:
        """Página a la que se vuelve tras cambiar el idioma: solo del mismo sitio (evita redirecciones abiertas)."""
        destino = self.request.GET.get("next", "")
        if destino and url_has_allowed_host_and_scheme(
            destino, allowed_hosts={self.request.get_host()}, require_https=self.request.is_secure()
        ):
            return destino
        return self.request.path

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        actual = get_language()
        idiomas = []
        for codigo, _nombre in settings.LANGUAGES:
            info = get_language_info(codigo)
            detalle = DETALLE_IDIOMAS.get(codigo, {})
            idiomas.append({
                "codigo": codigo,
                "nombre_local": info["name_local"],
                "nombre_traducido": info["name_translated"],
                "bandera": detalle.get("bandera", ""),
                "region": detalle.get("region", ""),
                "activo": codigo == actual,
            })
        contexto["idiomas"] = idiomas
        contexto["destino"] = self._destino_seguro()
        contexto["plantilla_base"] = (
            "core/base.html" if getattr(self.request, "empresa", None) else "core/tienda/base.html"
        )
        return contexto
