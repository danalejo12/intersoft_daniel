"""
Enrutamiento raíz del proyecto InterSoft.

Conecta el administrador de Django, los endpoints de salud y Service Worker,
los módulos independientes (plataforma, PQRS, soporte, API de suscripciones,
protección de datos personales) y las rutas principales de ``core``.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.i18n import JavaScriptCatalog

from core.views_idiomas import cambiar_idioma

from core.views_salud import healthz_view, salud_view, sw_view
from suscripciones.views_panel import PreciosPublicosView

urlpatterns = [
    path('admin/', admin.site.urls),
    # Endpoints operativos de salud y Service Worker
    path("salud/", salud_view, name="salud"),
    # Cambia el idioma (POST, como set_language de Django) y lo guarda como preferido del usuario
    path("i18n/setlang/", cambiar_idioma, name="set_language"),
    path("jsi18n/", JavaScriptCatalog.as_view(), name="javascript-catalog"),  # textos traducidos para JS
    path("healthz/", healthz_view, name="healthz"),
    path("sw.js", sw_view, name="sw_js"),
    # Páginas y módulos transversales de la plataforma
    path("precios/", PreciosPublicosView.as_view(), name="precios_publicos"),
    path("plataforma/", include("plataforma.urls")),
    path("pqrs/", include("pqrs.urls")),
    path("soporte/", include("soporte.urls")),
    path("api/", include("suscripciones.urls")),
    # Rutas legales de datos personales y catálogo/panel principal
    path("", include("datos_personales.urls")),
    path("", include("core.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # static() solo actúa con DEBUG=True
