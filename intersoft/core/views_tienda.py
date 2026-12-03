"""Vistas públicas del marketplace y registro de cuentas y negocios."""
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg, Count, Q
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.decorators.http import require_GET
from django.views.generic import DetailView, FormView, ListView
from django.utils.translation import gettext

from .forms_tienda import RegistroCompradorForm, RegistroNegocioForm
from .marketplace import (
    ORDENES,
    categorias_publicas,
    con_valoraciones,
    empresas_publicas,
    negocios_con_valoracion,
    ordenar,
    productos_publicos,
)
from .negocios import registrar_negocio
from .redirecciones import destino_seguro


class MarketplaceView(ListView):
    """Listado. Ruta: `/` («marketplace»)."""
    template_name = "core/tienda/inicio.html"
    context_object_name = "productos"
    paginate_by = 24

    def paginate_queryset(self, queryset, page_size):
        """Usa get_page() para que ?page=-5 o ?page=999999 no lancen 404 sino primera/última página."""
        paginator = self.get_paginator(
            queryset,
            page_size,
            orphans=self.get_paginate_orphans(),
            allow_empty_first_page=self.get_allow_empty(),
        )
        page = paginator.get_page(self.request.GET.get(self.page_kwarg))
        return paginator, page, page.object_list, page.has_other_pages()

    def _parsear_precio_filtro(self, clave):
        """Convierte un parámetro GET de precio en Decimal finito no negativo (None si es inválido)."""
        from decimal import Decimal, InvalidOperation

        crudo = (self.request.GET.get(clave) or "").strip()
        if not crudo:
            return None
        try:
            valor = Decimal(crudo)
        except (InvalidOperation, ValueError):
            return None
        if not valor.is_finite() or valor < Decimal("0") or valor > Decimal("9999999999"):
            return None
        return valor

    def get_queryset(self):
        """Aplica filtros públicos de búsqueda, categoría, precio, stock y calificación, y ordena."""
        self.q = self.request.GET.get("q", "").strip()[:100]
        self.categorias = categorias_publicas()
        categoria = self.request.GET.get("categoria", "").strip()
        self.categoria = categoria if categoria in self.categorias else ""  # solo valores conocidos
        orden = self.request.GET.get("orden", "")
        self.orden = orden if orden in ORDENES else "relevancia"
        self.precio_min = self._parsear_precio_filtro("precio_min")
        self.precio_max = self._parsear_precio_filtro("precio_max")
        self.solo_disponibles = self.request.GET.get("disponible") == "1"
        rating_raw = (self.request.GET.get("rating") or "").strip()
        self.rating_min = int(rating_raw) if rating_raw in ("3", "4") else None

        productos = productos_publicos()
        if self.q:
            productos = productos.filter(
                Q(nombre__icontains=self.q) | Q(empresa__nombre__icontains=self.q)
            )
        if self.categoria:
            productos = productos.filter(categoria__nombre=self.categoria)
        if self.precio_min is not None:
            productos = productos.filter(precio__gte=self.precio_min)
        if self.precio_max is not None:
            productos = productos.filter(precio__lte=self.precio_max)
        if self.solo_disponibles:
            productos = productos.filter(stock__gt=0)

        qs = con_valoraciones(productos)
        if self.rating_min is not None:
            qs = qs.filter(promedio__gte=self.rating_min)
        return ordenar(qs, self.orden)

    def get_context_data(self, **kwargs):
        """Agrega filtros activos, negocios destacados y fotos de vitrina al contexto del marketplace."""
        contexto = super().get_context_data(**kwargs)
        contexto.update({
            "q": self.q,
            "categoria_activa": self.categoria,
            "categorias": self.categorias,
            "orden": self.orden,
            "ordenes": ORDENES,
            "precio_min": "" if self.precio_min is None else str(self.precio_min),
            "precio_max": "" if self.precio_max is None else str(self.precio_max),
            "solo_disponibles": self.solo_disponibles,
            "rating_min": str(self.rating_min) if self.rating_min else "",
            "negocios": negocios_con_valoracion(),
            "filtrando": bool(
                self.q
                or self.categoria
                or self.precio_min is not None
                or self.precio_max is not None
                or self.solo_disponibles
                or self.rating_min is not None
            ),
        })
        # Fotos reales de productos para la composición de la portada
        vitrina = list(productos_publicos().exclude(imagen="")[:3])
        contexto["vitrina"] = vitrina
        contexto["vitrina_flotantes"] = [vitrina[-1], vitrina[0]] if len(vitrina) > 1 else vitrina
        return contexto


class TiendaNegocioView(ListView):
    """Listado. Ruta: `/tienda/<slug:slug>/` («tienda_negocio»)."""
    template_name = "core/tienda/negocio.html"
    context_object_name = "productos"
    paginate_by = 24

    def get_queryset(self):
        """Carga el negocio público por slug y retorna sus productos con valoraciones."""
        self.negocio = get_object_or_404(empresas_publicas(), slug=self.kwargs["slug"])
        return con_valoraciones(productos_publicos().filter(empresa=self.negocio)).order_by("nombre", "id")

    def get_context_data(self, **kwargs):
        """Incluye el objeto del negocio en el contexto de su tienda pública."""
        contexto = super().get_context_data(**kwargs)
        contexto["negocio"] = self.negocio
        return contexto


class ProductoPublicoView(DetailView):
    """Detalle. Ruta: `/tienda/producto/<uuid:pk>/` («tienda_producto»)."""
    template_name = "core/tienda/producto.html"
    context_object_name = "producto"

    def get_queryset(self):
        """Restringe el detalle únicamente a productos publicados en el marketplace."""
        return productos_publicos()

    def get_context_data(self, **kwargs):
        """Agrega comentarios, promedio de calificación, estado de favorito y productos relacionados."""
        from .models import Favorito

        contexto = super().get_context_data(**kwargs)
        comentarios = self.object.comentarios.select_related("autor")
        contexto["comentarios"] = comentarios[:30]
        contexto["opiniones"] = comentarios.aggregate(promedio=Avg("calificacion"), total=Count("id"))
        if self.request.user.is_authenticated:
            contexto["mi_comentario"] = comentarios.filter(autor=self.request.user).first()
            contexto["es_favorito"] = Favorito.objects.filter(
                usuario=self.request.user, producto=self.object
            ).exists()
        else:
            contexto["es_favorito"] = False

        # Completa hasta 4 productos relacionados priorizando la misma categoría y luego la misma tienda
        relacionados = []
        base_rel = con_valoraciones(productos_publicos().exclude(pk=self.object.pk))
        if self.object.categoria_id:
            relacionados = list(base_rel.filter(categoria=self.object.categoria)[:4])
        if len(relacionados) < 4:
            vistos = [p.pk for p in relacionados]
            faltan = 4 - len(relacionados)
            relacionados += list(
                base_rel.filter(empresa=self.object.empresa).exclude(pk__in=vistos)[:faltan]
            )
        contexto["relacionados"] = relacionados
        return contexto


class AvisoStockCreateView(View):
    """Registra el correo de un comprador para avisarle cuando un producto agotado vuelva a tener stock."""

    http_method_names = ["post"]

    def post(self, request, pk):
        """Valida rate limit y correo electrónico, y registra el aviso pendiente si no hay stock."""
        from django.core.exceptions import ValidationError
        from django.core.validators import validate_email

        from .models import AvisoStock
        from .rate_limit import respuesta_limite_excedido, verificar_limite
        from .validadores import validar_correo_registro

        if not verificar_limite(request, ambito="aviso_stock", maximo=10, ventana_segundos=900):
            return respuesta_limite_excedido(
                gettext("Has registrado varios avisos en pocos minutos. Inténtalo de nuevo más tarde.")
            )

        producto = get_object_or_404(productos_publicos(), pk=pk)
        if producto.disponible > 0:
            messages.info(request, gettext("«%(nombre)s» ya tiene unidades disponibles; puedes añadirlo al carrito.") % {"nombre": producto.nombre})
            return redirect("tienda_producto", pk=producto.pk)

        correo = (
            request.POST.get("email")
            or (request.user.email if request.user.is_authenticated else "")
        ).strip().lower()
        try:
            validate_email(correo)
            correo = validar_correo_registro(correo)
        except ValidationError as exc:
            messages.error(request, exc.messages[0] if exc.messages else gettext("Escribe un correo electrónico válido."))
            return redirect("tienda_producto", pk=producto.pk)

        AvisoStock.objects.get_or_create(
            producto=producto,
            email=correo,
            notificado=False,
            defaults={"usuario": request.user if request.user.is_authenticated else None},
        )
        messages.success(
            request,
            gettext("¡Listo! Te avisaremos a %(correo)s en cuanto «%(nombre)s» vuelva a tener stock.") % {"correo": correo, "nombre": producto.nombre},
        )
        return redirect("tienda_producto", pk=producto.pk)


class RegistroCompradorView(FormView):
    """Registro de una cuenta de comprador; conserva el carrito al terminar. Ruta: `/registro/` («registro»)."""
    template_name = "core/tienda/registro.html"
    form_class = RegistroCompradorForm

    def _ir_al_destino(self):
        """Redirige a la URL segura solicitada o al marketplace principal."""
        # HttpResponseRedirect y no redirect(): el destino viene del usuario y no es un nombre de ruta
        return HttpResponseRedirect(destino_seguro(self.request) or reverse("marketplace"))

    def dispatch(self, request, *args, **kwargs):
        """Evita mostrar el registro si el usuario ya inició sesión."""
        if request.user.is_authenticated:
            return self._ir_al_destino()
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        """Aplica limitación de tasa por conexión antes de procesar el formulario de registro."""
        from .rate_limit import respuesta_limite_excedido, verificar_limite

        if not verificar_limite(request, ambito="registro", maximo=10, ventana_segundos=900):
            return respuesta_limite_excedido(
                gettext("Demasiados intentos de registro desde esta conexión. Inténtalo de nuevo en 15 minutos.")
            )
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        """Crea el usuario, registra su autorización de datos, envía bienvenida e inicia sesión."""
        # Con django-axes hay dos backends: se indica el que de verdad autentica
        from datos_personales.services import registrar_autorizacion

        usuario = form.save()
        # Prueba de la autorización (Decreto 1377 art. 8): versión, fecha, IP y navegador
        registrar_autorizacion(usuario, medio="registro", request=self.request,
                               mayor_de_edad=form.cleaned_data["mayor_edad"])
        from .notificaciones import notificar_bienvenida_usuario

        notificar_bienvenida_usuario(usuario)
        login(self.request, usuario, backend="core.backends.EmailBackend")
        return self._ir_al_destino()

    def get_context_data(self, **kwargs):
        """Incluye el destino seguro de redirección para mantenerlo en el formulario."""
        contexto = super().get_context_data(**kwargs)
        contexto["next"] = destino_seguro(self.request)
        return contexto


class RegistrarNegocioView(LoginRequiredMixin, FormView):
    """Registra un negocio para la cuenta actual (datos legales obligatorios) con sus roles base. Ruta:
    `/negocio/registrar/` («negocio_registrar»).
    """
    login_url = "registro"
    template_name = "core/tienda/registrar_negocio.html"
    form_class = RegistroNegocioForm

    def form_valid(self, form):
        """Crea la empresa con su membresía administradora y la activa en la sesión."""
        empresa = registrar_negocio(usuario=self.request.user, datos=form.cleaned_data)
        self.request.session["empresa_id"] = str(empresa.pk)  # la sesión solo guarda texto, no UUID
        messages.success(self.request, gettext("¡Listo! %(negocio)s ya está registrado.") % {"negocio": empresa.nombre})
        return redirect("dashboard")


def despues_de_login(request):
    """Redirige al dashboard si la cuenta pertenece a una empresa o al marketplace en caso contrario."""
    return redirect("dashboard" if request.empresa else "marketplace")


SUGERENCIAS_MAXIMO = 6
SUGERENCIAS_MINIMO_LETRAS = 2


@require_GET
def sugerencias_busqueda(request):
    """Autocompletar del buscador: pocos resultados, solo datos públicos del catálogo."""
    q = request.GET.get("q", "").strip()[:60]
    if len(q) < SUGERENCIAS_MINIMO_LETRAS:
        return JsonResponse({"productos": [], "negocios": []})
    productos = (
        productos_publicos()
        .filter(Q(nombre__icontains=q) | Q(empresa__nombre__icontains=q) | Q(categoria__nombre__icontains=q))
        .order_by("nombre", "id")[:SUGERENCIAS_MAXIMO]
    )
    negocios = empresas_publicas().filter(nombre__icontains=q).order_by("nombre")[:3]
    return JsonResponse({
        "productos": [
            {
                "nombre": p.nombre,
                "negocio": p.empresa.nombre,
                "precio": f"${p.precio_marketplace:,.0f}".replace(",", "."),
                "imagen": p.imagen.url if p.imagen else "",
                "url": reverse("tienda_producto", args=[p.pk]),
            }
            for p in productos
        ],
        "negocios": [{"nombre": n.nombre, "url": reverse("tienda_negocio", args=[n.slug])} for n in negocios],
    })
