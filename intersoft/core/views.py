"""Vistas principales del panel: inicio, configuración del negocio, clientes y re-exportaciones."""
from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.tokens import default_token_generator
from django.contrib.messages.views import SuccessMessageMixin
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.core.exceptions import ValidationError
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.http import Http404, HttpResponseRedirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.formats import date_format
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from .forms import ClienteForm, DatosNegocioForm, PerfilUsuarioForm, PreferenciaDisenoForm
from .mixins import PermisoRequeridoMixin, TenantMixin
from .models import Bodega, Cliente, Factura, Membresia, Producto
from .primeros_pasos import pasos_del_negocio
from .redirecciones import destino_seguro
from .views_facturas import (
    FacturaAnularView,
    FacturaCobrarView,
    FacturaContabilizarView,
    FacturaCreateView,
    FacturaDetailView,
    FacturaEmitirDianView,
    FacturaListView,
    FacturaPDFView,
    PagoResultadoView,
    PagoSimuladorView,
    WompiWebhookView,
)
from .views_inventario import (
    CategoriaCreateView,
    CategoriaDeleteView,
    CategoriaFormMixin,
    CategoriaListView,
    CategoriaUpdateView,
    EliminarLogicoView,
    MovimientoCreateView,
    ProductoCreateView,
    ProductoDeleteView,
    ProductoFormMixin,
    ProductoKardexView,
    ProductoListView,
    ProductoUpdateView,
)


# ---------------------------------------------------------------
# Dashboard y Negocio
# ---------------------------------------------------------------
class DashboardView(TenantMixin, TemplateView):
    """Inicio del panel: saludo, accesos rápidos, «Para hoy», guía de primeros pasos e indicadores de ventas e
    inventario. Ruta: `/panel/` («dashboard»).
    """
    template_name = "core/dashboard.html"

    def get_context_data(self, **kwargs):
        """Prepara los indicadores de inventario, ventas, top de productos y cupones para el panel."""
        contexto = super().get_context_data(**kwargs)
        empresa = self.request.empresa

        # TemplateView NO pasa por get_queryset: filtramos por empresa a mano
        productos = Producto.objects.de_empresa(empresa).filter(activo=True)

        # Guía de primeros pasos: solo para quien administra el negocio y mientras falte algo
        if self.request.membresia.tiene_permiso("negocio.editar"):
            pasos = pasos_del_negocio(empresa, self.request.user)
            hechos = sum(paso.hecho for paso in pasos)
            if hechos < len(pasos):
                contexto["primeros_pasos"] = pasos
                contexto["pasos_hechos"] = hechos
                contexto["pasos_avance"] = round(100 * hechos / len(pasos))

        contexto["total_clientes"] = Cliente.objects.de_empresa(empresa).filter(activo=True).count()
        total_productos = productos.count()
        contexto["total_productos"] = total_productos
        # F("stock_minimo") compara dos columnas DENTRO de PostgreSQL
        stock_bajo = productos.filter(stock__lte=F("stock_minimo")).order_by("stock")
        contexto["stock_bajo"] = stock_bajo
        contexto["puede_mover"] = self.request.membresia.tiene_permiso("inventario.movimientos")

        # Salud del inventario: porcentaje de productos por encima de su mínimo
        n_stock_bajo = stock_bajo.count()
        contexto["n_stock_bajo"] = n_stock_bajo
        contexto["productos_sanos"] = total_productos - n_stock_bajo
        contexto["salud_inventario"] = (
            round(100 * (total_productos - n_stock_bajo) / total_productos) if total_productos else 100
        )

        # Ventas: solo si el rol tiene permiso de ver ventas o reportes
        puede_ver_ventas = (
            self.request.membresia.tiene_permiso("ventas.ver")
            or self.request.membresia.tiene_permiso("reportes.ver")
        )
        contexto["puede_ver_ventas"] = puede_ver_ventas
        # Filtro opcional por bodega activa para segmentar indicadores de ventas
        bodegas_disponibles = list(Bodega.objects.filter(empresa=empresa, activa=True).order_by("-es_principal", "nombre"))
        bodega_id = (self.request.GET.get("bodega") or "").strip()
        bodega_activa = next((b for b in bodegas_disponibles if str(b.pk) == bodega_id), None)
        contexto["bodegas_disponibles"] = bodegas_disponibles
        contexto["bodega_activa"] = bodega_activa

        if puede_ver_ventas:
            ventas = Factura.objects.de_empresa(empresa).exclude(estado=Factura.Estado.ANULADA)
            if bodega_activa is not None:
                ventas = ventas.filter(bodega=bodega_activa)
            ahora = timezone.localtime()
            inicio_mes = ahora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            # Inicio del mes calendario anterior para calcular variación porcentual
            if inicio_mes.month == 1:
                inicio_mes_anterior = inicio_mes.replace(year=inicio_mes.year - 1, month=12)
            else:
                inicio_mes_anterior = inicio_mes.replace(month=inicio_mes.month - 1)
            del_mes = ventas.filter(creado_en__gte=inicio_mes).aggregate(total=Sum("total"), cantidad=Count("id"))
            anterior = ventas.filter(
                creado_en__gte=inicio_mes_anterior, creado_en__lt=inicio_mes
            ).aggregate(total=Sum("total"))
            ventas_mes = del_mes["total"] or 0
            ventas_mes_anterior = anterior["total"] or 0
            variacion_pct = (
                round(float((ventas_mes - ventas_mes_anterior) * 100 / ventas_mes_anterior), 1)
                if ventas_mes_anterior
                else None
            )
            contexto["ventas_mes"] = ventas_mes
            contexto["ventas_mes_anterior"] = ventas_mes_anterior
            contexto["variacion_mes_pct"] = variacion_pct
            contexto["facturas_mes"] = del_mes["cantidad"]
            contexto["ticket_promedio_mes"] = (
                round(ventas_mes / del_mes["cantidad"], 0) if del_mes["cantidad"] else 0
            )
            contexto["ultimas_facturas"] = ventas.select_related("cliente").order_by("-numero")[:5]
            contexto["serie_meses"] = self.serie_meses(ventas, inicio_mes)
            contexto["serie_dias"] = self.serie_dias(ventas, ahora.date())

            from django.db.models import DecimalField, ExpressionWrapper

            from .models import CuponTienda, DetalleFactura, Pedido

            # Top 5 de productos más vendidos en los últimos 30 días (excluyendo anuladas)
            desde_30 = ahora - timedelta(days=30)
            detalles_30 = DetalleFactura.objects.filter(
                factura__empresa=empresa,
                factura__creado_en__gte=desde_30,
            ).exclude(factura__estado=Factura.Estado.ANULADA)
            if bodega_activa is not None:
                detalles_30 = detalles_30.filter(factura__bodega=bodega_activa)
            expr_subtotal = ExpressionWrapper(
                F("cantidad") * F("precio_unitario"),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            )
            contexto["top_productos_mes"] = list(
                detalles_30.values("producto__pk", "producto__nombre")
                .annotate(unidades=Sum("cantidad"), total=Sum(expr_subtotal))
                .order_by("-unidades", "-total")[:5]
            )
            cupones_empresa = CuponTienda.objects.de_empresa(empresa)
            contexto["cupones_activos"] = sum(1 for c in cupones_empresa if c.esta_vigente)
            contexto["cupones_usos"] = cupones_empresa.aggregate(u=Sum("usos_actuales"))["u"] or 0
            contexto["cupones_descuento_total"] = (
                Pedido.objects.filter(empresa=empresa, estado=Pedido.Estado.PAGADO)
                .aggregate(d=Sum("descuento"))["d"]
                or 0
            )
        else:
            contexto["ventas_mes"] = 0
            contexto["ventas_mes_anterior"] = 0
            contexto["variacion_mes_pct"] = None
            contexto["facturas_mes"] = 0
            contexto["ticket_promedio_mes"] = 0
            contexto["ultimas_facturas"] = []
            contexto["top_productos_mes"] = []
            contexto["cupones_activos"] = 0
            contexto["cupones_usos"] = 0
            contexto["cupones_descuento_total"] = 0
            contexto["serie_meses"] = {"etiquetas": [], "valores": []}
            contexto["serie_dias"] = {"etiquetas": [], "valores": []}
        contexto.update(self.contexto_bienvenida(empresa))
        return contexto

    def contexto_bienvenida(self, empresa):
        """Saludo y pendientes propios de esta persona para la parte de arriba del inicio."""
        from suscripciones.models import Suscripcion

        from .caja import turno_abierto

        usuario = self.request.user
        hora = timezone.localtime().hour
        saludo = "Buenos días" if hora < 12 else "Buenas tardes" if hora < 19 else "Buenas noches"
        extra = {
            "saludo": saludo,
            "nombre_saludo": (usuario.first_name or "").split(" ")[0],
            "hoy": timezone.localdate(),
            "caja_abierta": None,
            "aviso_plan": None,
        }
        if self.request.membresia.tiene_permiso("ventas.crear"):
            extra["caja_abierta"] = turno_abierto(empresa, usuario)
        if self.request.membresia.tiene_permiso("negocio.editar"):
            sub = Suscripcion.objects.filter(empresa=empresa).select_related("plan").first()
            if sub and sub.vence_en:
                dias = (timezone.localdate(sub.vence_en) - timezone.localdate()).days
                if 0 <= dias <= 7:
                    extra["aviso_plan"] = {
                        "dias": dias,
                        "es_prueba": sub.estado == Suscripcion.Estado.TRIAL,
                        "plan": sub.plan.nombre,
                    }
        return extra

    @staticmethod
    def serie_meses(ventas, inicio_mes, cantidad=6):
        """Total facturado en los últimos 6 meses, incluido el actual; los meses sin ventas valen 0."""
        meses = []
        anio, mes = inicio_mes.year, inicio_mes.month
        for _ in range(cantidad):
            meses.append((anio, mes))
            anio, mes = (anio - 1, 12) if mes == 1 else (anio, mes - 1)
        meses.reverse()
        desde = inicio_mes.replace(year=meses[0][0], month=meses[0][1])
        totales = {
            (fila["mes"].year, fila["mes"].month): fila["total"]
            for fila in ventas.filter(creado_en__gte=desde)
            .annotate(mes=TruncMonth("creado_en")).values("mes").annotate(total=Sum("total"))
        }
        return {
            "etiquetas": [date_format(date(anio, mes, 1), "M Y") for anio, mes in meses],
            "valores": [float(totales.get(clave, 0)) for clave in meses],
        }

    @staticmethod
    def serie_dias(ventas, hoy, cantidad=7):
        """Total facturado en los últimos 7 días, incluido hoy."""
        dias = [hoy - timedelta(days=atras) for atras in range(cantidad - 1, -1, -1)]
        totales = {
            fila["dia"]: fila["total"]
            for fila in ventas.filter(creado_en__date__gte=dias[0])
            .annotate(dia=TruncDate("creado_en")).values("dia").annotate(total=Sum("total"))
        }
        return {
            "etiquetas": [date_format(dia, "j M") for dia in dias],
            "valores": [float(totales.get(dia, 0)) for dia in dias],
        }


class DatosNegocioView(PermisoRequeridoMixin, SuccessMessageMixin, UpdateView):
    """Dirección y teléfono legales del negocio. Sin ellos, sus productos no salen en el marketplace."""

    permiso_requerido = "negocio.editar"  # solo el rol administrador, que tiene todos los permisos
    form_class = DatosNegocioForm
    template_name = "core/negocio/datos.html"
    success_url = reverse_lazy("dashboard")
    success_message = "¡Listo! Guardamos los datos de tu negocio."

    def get_object(self, queryset=None):
        """Retorna la empresa activa en la sesión sin depender de parámetros en la URL."""
        # El negocio es siempre el activo: nunca se recibe un id desde la URL
        return self.request.empresa

    def get_context_data(self, **kwargs):
        """Agrega al contexto la suscripción actual y la URL absoluta de la tienda pública del negocio."""
        from suscripciones.services import crear_suscripcion_inicial

        contexto = super().get_context_data(**kwargs)
        contexto["suscripcion_actual"] = crear_suscripcion_inicial(self.request.empresa)
        contexto["url_tienda_publica"] = self.request.build_absolute_uri(
            reverse("tienda_negocio", args=[self.request.empresa.slug])
        )
        return contexto


class NegocioQRView(PermisoRequeridoMixin, View):
    """Genera el código QR en SVG de la tienda pública del negocio (visualizable o descargable)."""

    permiso_requerido = "negocio.editar"
    http_method_names = ["get"]

    def get(self, request):
        """Construye localmente el código QR SVG de la tienda y lo devuelve como respuesta HTTP."""
        from django.http import HttpResponse
        from reportlab.graphics import renderSVG
        from reportlab.graphics.barcode import qr
        from reportlab.graphics.shapes import Drawing

        url_tienda = request.build_absolute_uri(reverse("tienda_negocio", args=[request.empresa.slug]))
        widget = qr.QrCodeWidget(url_tienda)
        bounds = widget.getBounds()
        ancho = bounds[2] - bounds[0]
        alto = bounds[3] - bounds[1]
        # Escala el código QR generado al tamaño fijo de 220x220 px en SVG
        tamano = 220
        dibujo = Drawing(tamano, tamano, transform=[tamano / ancho, 0, 0, tamano / alto, 0, 0])
        dibujo.add(widget)
        svg = renderSVG.drawToString(dibujo)
        resp = HttpResponse(svg, content_type="image/svg+xml; charset=utf-8")
        if request.GET.get("descargar") == "1":
            resp["Content-Disposition"] = f'attachment; filename="qr-tienda-{request.empresa.slug}.svg"'
        return resp

    def form_valid(self, form):
        """Delega en el método base omitiendo la asignación automática de empresa de TenantMixin."""
        # Se salta TenantMixin.form_valid: Empresa no tiene campo empresa
        return super(TenantMixin, self).form_valid(form)


class CambiarNegocioView(TenantMixin, View):
    """Cambia la empresa activa en la sesión solo si el usuario tiene membresía activa en ella."""

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        """Valida la membresía activa en el negocio solicitado y actualiza la empresa en sesión."""
        empresa_id = (request.POST.get("empresa_id") or "").strip()
        if not empresa_id:
            raise Http404("Negocio no especificado.")
        # Se valida que tanto la membresía como la empresa destino estén activas
        try:
            membresia = (
                Membresia.objects.select_related("empresa")
                .filter(
                    usuario=request.user,
                    empresa_id=empresa_id,
                    activa=True,
                    empresa__activa=True,
                )
                .first()
            )
        except (ValueError, ValidationError) as error:
            raise Http404("Identificador de negocio inválido.") from error

        if membresia is None:
            raise Http404("No tienes una membresía activa en ese negocio.")

        request.session["empresa_id"] = str(membresia.empresa_id)
        messages.success(request, f"Cambiaste al negocio «{membresia.empresa.nombre}».")
        return HttpResponseRedirect(destino_seguro(request) or reverse("dashboard"))


# ---------------------------------------------------------------
# Clientes
# ---------------------------------------------------------------
class ClienteListView(PermisoRequeridoMixin, ListView):
    """Lista de clientes del negocio activo. Ruta: `/panel/clientes/` («clientes_lista»). Permiso: `clientes.ver`."""
    model = Cliente
    permiso_requerido = "clientes.ver"
    template_name = "core/clientes/lista.html"
    context_object_name = "clientes"
    paginate_by = 20

    def get_queryset(self):
        """Retorna los clientes activos de la empresa filtrados por nombre o documento."""
        # super() ya trae solo los clientes de la empresa activa (TenantMixin)
        queryset = super().get_queryset().filter(activo=True).order_by("nombre")
        self.q = self.request.GET.get("q", "").strip()
        if self.q:
            queryset = queryset.filter(
                Q(nombre__icontains=self.q) | Q(numero_documento__icontains=self.q)
            )
        return queryset

    def get_context_data(self, **kwargs):
        """Incluye el término de búsqueda y los permisos de creación, edición y borrado."""
        contexto = super().get_context_data(**kwargs)
        membresia = self.request.membresia
        contexto["q"] = self.q
        # La plantilla no puede llamar tiene_permiso("..."): se lo damos ya resuelto
        contexto["puede_crear"] = membresia.tiene_permiso("clientes.crear")
        contexto["puede_editar"] = membresia.tiene_permiso("clientes.editar")
        contexto["puede_eliminar"] = self.request.membresia.tiene_permiso("clientes.eliminar")
        return contexto


class ClienteFormMixin:
    """Configuración compartida por crear y editar (no repetir código)."""

    model = Cliente
    form_class = ClienteForm
    template_name = "core/clientes/form.html"
    success_url = reverse_lazy("clientes_lista")
    success_message = "Cliente «%(nombre)s» guardado correctamente."

    def get_form_kwargs(self):
        """Inyecta la empresa activa en los argumentos del formulario de cliente."""
        kwargs = super().get_form_kwargs()
        kwargs["empresa"] = self.request.empresa   # llega al __init__ del formulario
        return kwargs


class ClienteCreateView(PermisoRequeridoMixin, ClienteFormMixin, SuccessMessageMixin, CreateView):
    """Crea un cliente. Ruta: `/panel/clientes/nuevo/` («clientes_crear»). Permiso: `clientes.crear`."""
    permiso_requerido = "clientes.crear"


class ClienteUpdateView(PermisoRequeridoMixin, ClienteFormMixin, SuccessMessageMixin, UpdateView):
    """Edita un cliente. Ruta: `/panel/clientes/<uuid:pk>/editar/` («clientes_editar»). Permiso:
    `clientes.editar`.
    """
    permiso_requerido = "clientes.editar"


class PerfilView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    """Permite a cualquier usuario autenticado ver su perfil, descripción y editar foto o datos."""

    form_class = PerfilUsuarioForm
    template_name = "core/perfil.html"
    success_url = reverse_lazy("perfil")
    success_message = "Tu perfil se actualizó correctamente."

    def get_object(self, queryset=None):
        """Retorna el usuario autenticado actual como objeto a editar."""
        return self.request.user

    def get_context_data(self, **kwargs):
        """Selecciona la plantilla base según si el usuario está dentro de un negocio o en la tienda."""
        contexto = super().get_context_data(**kwargs)
        contexto["plantilla_base"] = (
            "core/base.html" if getattr(self.request, "empresa", None) else "core/tienda/base.html"
        )
        return contexto


class PreferenciaDisenoView(LoginRequiredMixin, View):
    """Guarda el diseño visual desde las opciones de la barra superior."""

    http_method_names = ["post"]

    def post(self, request):
        """Valida la opción enviada, persiste en el usuario actual y vuelve al destino local."""
        formulario = PreferenciaDisenoForm(request.POST, instance=request.user)
        if formulario.is_valid():
            formulario.save()
            messages.success(request, "Se guardó tu diseño de interfaz.")
        else:
            messages.error(request, "Selecciona un diseño de interfaz válido.")
        return HttpResponseRedirect(destino_seguro(request) or reverse("perfil"))


class CerrarOtrasSesionesView(LoginRequiredMixin, View):
    """Cierra todas las demás sesiones activas del usuario manteniendo viva únicamente la actual."""

    http_method_names = ["post"]

    def post(self, request):
        """Recorre las sesiones vigentes y elimina las que pertenecen al usuario fuera de la actual."""
        from django.contrib.sessions.models import Session
        from django.shortcuts import redirect

        uid_actual = str(request.user.pk)
        clave_actual = request.session.session_key
        claves_a_borrar = []
        # Inspecciona sesiones no expiradas para identificar otras sesiones del mismo usuario
        for sesion in Session.objects.filter(expire_date__gte=timezone.now()).iterator():
            if sesion.session_key == clave_actual:
                continue
            try:
                datos = sesion.get_decoded()
            except Exception:
                continue
            if str(datos.get("_auth_user_id") or "") == uid_actual:
                claves_a_borrar.append(sesion.session_key)
        if claves_a_borrar:
            Session.objects.filter(session_key__in=claves_a_borrar).delete()
            messages.success(
                request,
                f"Se cerraron {len(claves_a_borrar)} sesión(es) activa(s) en otros dispositivos.",
            )
        else:
            messages.info(request, "No tenías otras sesiones abiertas en otros dispositivos.")
        return redirect("perfil")


class RecuperarContrasenaView(auth_views.PasswordResetView):
    """Solicita restablecimiento de contraseña y, solo en DEBUG=True, guarda un acceso de prueba en sesión."""

    template_name = "core/auth/password_reset_form.html"
    email_template_name = "core/auth/password_reset_email.txt"
    html_email_template_name = "core/auth/password_reset_email.html"
    subject_template_name = "core/auth/password_reset_subject.txt"

    def post(self, request, *args, **kwargs):
        """Aplica limitación de tasa antes de procesar la solicitud de restablecimiento de clave."""
        from .rate_limit import respuesta_limite_excedido, verificar_limite

        # Limita a 6 intentos cada 15 minutos por cliente para evitar abuso del envío de correos
        if not verificar_limite(request, ambito="recuperar_clave", maximo=6, ventana_segundos=900):
            return respuesta_limite_excedido(
                "Demasiadas solicitudes de recuperación de contraseña. Inténtalo de nuevo en 15 minutos."
            )
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        """Envía el correo de recuperación y, solo en modo DEBUG, guarda el enlace en sesión."""
        respuesta = super().form_valid(form)
        # En desarrollo se expone el enlace directo en sesión para facilitar pruebas sin SMTP real
        if settings.DEBUG:
            correo = (form.cleaned_data.get("email") or "").strip()
            usuario = next(form.get_users(correo), None)
            if usuario is not None:
                uid = urlsafe_base64_encode(force_bytes(usuario.pk))
                token = default_token_generator.make_token(usuario)
                self.request.session["debug_reset_url"] = self.request.build_absolute_uri(
                    reverse("password_reset_confirm", kwargs={"uidb64": uid, "token": token})
                )
            else:
                self.request.session.pop("debug_reset_url", None)
        return respuesta

    """Confirma que se envió el correo para recuperar la contraseña (en DEBUG muestra el enlace de prueba). Ruta:
    `/recuperar-contrasena/enviado/` («password_reset_done»).
    """
class RecuperarContrasenaEnviadoView(auth_views.PasswordResetDoneView):
    """Confirma que se envió el correo para recuperar la contraseña (en DEBUG muestra el enlace de prueba). Ruta:
    `/recuperar-contrasena/enviado/` («password_reset_done»).
    """
    template_name = "core/auth/password_reset_done.html"

    def get_context_data(self, **kwargs):
        """Extrae de sesión el enlace de recuperación en modo DEBUG para mostrarlo en la vista."""
        contexto = super().get_context_data(**kwargs)
        if settings.DEBUG:
            contexto["debug_reset_url"] = self.request.session.pop("debug_reset_url", None)
        return contexto


class ClienteDeleteView(EliminarLogicoView):
    """Desactiva un cliente sin borrarlo (eliminación lógica). Ruta: `/panel/clientes/<uuid:pk>/eliminar/`
    («clientes_eliminar»). Permiso: `clientes.eliminar`.
    """
    model = Cliente
    permiso_requerido = "clientes.eliminar"
    url_lista = "clientes_lista"


class ProductoCatalogoPDFView(PermisoRequeridoMixin, View):
    """Exporta el catálogo activo del negocio en PDF listo para imprimir o compartir por WhatsApp."""

    permiso_requerido = "inventario.ver"
    http_method_names = ["get"]

    def get(self, request):
        """Genera y devuelve el catálogo PDF del negocio activo con enlace QR a su tienda."""
        from django.http import HttpResponse
        from .exportaciones import generar_catalogo_pdf

        productos = (
            Producto.objects.de_empresa(request.empresa)
            .filter(activo=True)
            .select_related("categoria")
            .order_by("categoria__nombre", "nombre")[:500]
        )
        url_tienda = request.build_absolute_uri(reverse("tienda_negocio", args=[request.empresa.slug]))
        pdf = generar_catalogo_pdf(request.empresa, productos, url_tienda=url_tienda)
        respuesta = HttpResponse(pdf, content_type="application/pdf")
        respuesta["Content-Disposition"] = f'inline; filename="catalogo-{request.empresa.slug}.pdf"'
        return respuesta


__all__ = [
    "DashboardView",
    "DatosNegocioView",
    "NegocioQRView",
    "CambiarNegocioView",
    "PerfilView",
    "RecuperarContrasenaView",
    "RecuperarContrasenaEnviadoView",
    "ClienteListView",
    "ClienteFormMixin",
    "ClienteCreateView",
    "ClienteUpdateView",
    "ClienteDeleteView",
    "CategoriaListView",
    "CategoriaFormMixin",
    "CategoriaCreateView",
    "CategoriaUpdateView",
    "CategoriaDeleteView",
    "ProductoListView",
    "ProductoCatalogoPDFView",
    "ProductoFormMixin",
    "ProductoCreateView",
    "ProductoUpdateView",
    "ProductoKardexView",
    "MovimientoCreateView",
    "ProductoDeleteView",
    "EliminarLogicoView",
    "FacturaListView",
    "FacturaDetailView",
    "FacturaPDFView",
    "FacturaCreateView",
    "FacturaAnularView",
    "FacturaEmitirDianView",
    "FacturaContabilizarView",
    "FacturaCobrarView",
    "PagoResultadoView",
    "PagoSimuladorView",
    "WompiWebhookView",
]
