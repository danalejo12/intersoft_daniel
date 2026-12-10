"""Panel del comercio para gestionar pedidos del marketplace: liquidación, logística y reembolsos."""
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import redirect
from django.views import View
from django.views.generic import DetailView, ListView

from . import reservas
from .exportaciones import generar_pedidos_marketplace_excel
from .mixins import TenantMixin
from .models import Pedido


def _puede_reembolsar(membresia):
    """Indica si la membresía cuenta con algún permiso habilitado para reembolsos o dispersión."""
    return any(
        membresia.tiene_permiso(p)
        for p in ("facturas.anular", "ventas.anular", "tesoreria.gestionar")
    )


def _puede_gestionar_envio(membresia):
    """Indica si la membresía puede actualizar el estado logístico y guía de despacho."""
    return any(
        membresia.tiene_permiso(p)
        for p in ("ventas.crear", "inventario.movimientos", "facturas.anular", "ventas.anular")
    )


class AccesoPedidosPanelMixin(TenantMixin):
    """Permite acceso a pedidos web con ventas.ver o inventario.movimientos (despacho en bodega)."""

    permisos_requeridos = ("ventas.ver", "inventario.movimientos")

    def dispatch(self, request, *args, **kwargs):
        """Valida que la membresía posea al menos uno de los permisos requeridos para el panel de pedidos."""
        membresia = getattr(request, "membresia", None)
        if membresia and not any(membresia.tiene_permiso(p) for p in self.permisos_requeridos):
            raise PermissionDenied("No tienes permiso para esta acción.")
        return super().dispatch(request, *args, **kwargs)


class PedidoPanelListView(AccesoPedidosPanelMixin, ListView):
    """Lista de pedidos del negocio activo. Ruta: `/panel/pedidos/` («pedidos_panel_lista»)."""
    model = Pedido
    template_name = "core/pedidos_panel/lista.html"
    context_object_name = "pedidos"
    paginate_by = 20

    def get_queryset(self):
        """Obtiene los pedidos de la empresa filtrando por estado de pago, envío y búsqueda."""
        queryset = (
            super()
            .get_queryset()
            .select_related("comprador", "factura", "bodega")
            .prefetch_related("lineas__producto")
            .order_by("-numero")
        )
        self.estado_filtro = self.request.GET.get("estado", "").strip()
        self.envio_filtro = self.request.GET.get("envio", "").strip()
        self.q = self.request.GET.get("q", "").strip()
        if self.estado_filtro in Pedido.Estado.values:
            queryset = queryset.filter(estado=self.estado_filtro)
        if self.envio_filtro in Pedido.EstadoEnvio.values:
            queryset = queryset.filter(estado_envio=self.envio_filtro)
        if self.q:
            filtro_q = (
                Q(nombre__icontains=self.q)
                | Q(numero_documento__icontains=self.q)
                | Q(email__icontains=self.q)
                | Q(ciudad__icontains=self.q)
                | Q(numero_guia__icontains=self.q)
            )
            if self.q.lstrip("#").isdigit():
                filtro_q |= Q(numero=int(self.q.lstrip("#")))
            queryset = queryset.filter(filtro_q)
        return queryset

    def get_context_data(self, **kwargs):
        """Calcula resumen financiero de liquidación, conteos operativos y filtros activos."""
        contexto = super().get_context_data(**kwargs)
        empresa = self.request.empresa
        todos = Pedido.objects.de_empresa(empresa)
        filtro_pagado = Q(estado=Pedido.Estado.PAGADO)
        # Consolida importes de pedidos pagados y conteos operativos en una sola consulta SQL
        resumen = todos.aggregate(
            bruto=Sum("total", filter=filtro_pagado),
            subtotal=Sum("subtotal", filter=filtro_pagado),
            iva=Sum("iva", filter=filtro_pagado),
            pasarela=Sum("cargo_pasarela", filter=filtro_pagado),
            comision=Sum("comision_valor", filter=filtro_pagado),
            neto=Sum("neto_vendedor", filter=filtro_pagado),
            envio=Sum("costo_envio", filter=filtro_pagado),
            total=Count("id"),
            cantidad=Count("id", filter=filtro_pagado),
            pendientes_pago=Count("id", filter=Q(estado=Pedido.Estado.PENDIENTE)),
            vencidos=Count("id", filter=Q(estado=Pedido.Estado.VENCIDO)),
            pendientes_reembolso=Count("id", filter=Q(estado=Pedido.Estado.REQUIERE_REEMBOLSO)),
            reembolsados_total=Count("id", filter=Q(estado=Pedido.Estado.REEMBOLSADO)),
            pendientes_despacho=Count(
                "id",
                filter=filtro_pagado & Q(estado_envio__in=[Pedido.EstadoEnvio.PENDIENTE, Pedido.EstadoEnvio.PREPARANDO]),
            ),
            en_camino=Count("id", filter=filtro_pagado & Q(estado_envio=Pedido.EstadoEnvio.ENVIADO)),
            entregados=Count("id", filter=filtro_pagado & Q(estado_envio=Pedido.EstadoEnvio.ENTREGADO)),
        )
        cantidad_pagados = resumen["cantidad"] or 0
        bruto = resumen["bruto"] or Decimal("0.00")
        contexto["liquidacion"] = {
            "bruto": bruto,
            "subtotal": resumen["subtotal"] or Decimal("0.00"),
            "iva": resumen["iva"] or Decimal("0.00"),
            "pasarela": resumen["pasarela"] or Decimal("0.00"),
            "comision": resumen["comision"] or Decimal("0.00"),
            "neto": resumen["neto"] or Decimal("0.00"),
            "envio": resumen["envio"] or Decimal("0.00"),
            "cantidad": cantidad_pagados,
            "ticket_promedio": (bruto / cantidad_pagados) if cantidad_pagados else Decimal("0.00"),
            "comision_actual": empresa.comision_porcentaje,
        }
        contexto["pendientes_reembolso"] = resumen["pendientes_reembolso"] or 0
        contexto["reembolsados_total"] = resumen["reembolsados_total"] or 0
        contexto["pendientes_despacho"] = resumen["pendientes_despacho"] or 0
        contexto["conteos"] = {
            "total": resumen["total"] or 0,
            "pendientes_pago": resumen["pendientes_pago"] or 0,
            "pagados": cantidad_pagados,
            "en_camino": resumen["en_camino"] or 0,
            "entregados": resumen["entregados"] or 0,
            "vencidos": resumen["vencidos"] or 0,
        }
        contexto["estado_filtro"] = self.estado_filtro
        contexto["envio_filtro"] = self.envio_filtro
        contexto["q"] = self.q
        contexto["estados_pedido"] = Pedido.Estado.choices
        contexto["estados_envio"] = Pedido.EstadoEnvio.choices
        return contexto


class PedidoPanelExportarExcelView(AccesoPedidosPanelMixin, View):
    """Exporta a Excel (.xlsx) los pedidos del marketplace filtrados."""

    def get(self, request):
        """Reutiliza los filtros del listado para generar y descargar el Excel de pedidos."""
        vista = PedidoPanelListView()
        vista.request = request
        pedidos = vista.get_queryset()
        contenido = generar_pedidos_marketplace_excel(empresa=request.empresa, pedidos=pedidos)
        respuesta = HttpResponse(
            contenido,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = 'attachment; filename="pedidos-marketplace.xlsx"'
        return respuesta


class PedidoPanelDetailView(AccesoPedidosPanelMixin, DetailView):
    """Detalle de un pedido. Ruta: `/panel/pedidos/<uuid:pk>/` («pedidos_panel_detalle»)."""
    model = Pedido
    template_name = "core/pedidos_panel/detalle.html"
    context_object_name = "pedido"

    def get_queryset(self):
        """Precarga relaciones del pedido, líneas con producto e intentos de pago."""
        return (
            super()
            .get_queryset()
            .select_related("comprador", "factura", "reembolsado_por")
            .prefetch_related("lineas__producto", "pagos")
        )

    def get_context_data(self, **kwargs):
        """Incluye capacidades de reembolso/envío y catálogos de estados para formularios."""
        contexto = super().get_context_data(**kwargs)
        membresia = self.request.membresia
        contexto["puede_reembolsar"] = _puede_reembolsar(membresia)
        contexto["puede_gestionar_envio"] = _puede_gestionar_envio(membresia)
        contexto["estados_envio"] = Pedido.EstadoEnvio.choices
        contexto["estados_dispersion"] = Pedido.EstadoDispersion.choices
        return contexto

    def post(self, request, *args, **kwargs):
        """Procesa acciones de reembolso, actualización de envío o registro de dispersión."""
        pedido = self.get_object()
        membresia = request.membresia
        accion = (request.POST.get("accion") or "").strip()

        if accion == "reembolsar":
            if not _puede_reembolsar(membresia):
                raise PermissionDenied("No tienes permiso para registrar reembolsos.")
            try:
                reservas.registrar_reembolso(
                    pedido=pedido,
                    usuario=request.user,
                    referencia=request.POST.get("referencia", ""),
                    nota=request.POST.get("nota", ""),
                )
            except ValueError as error:
                messages.error(request, str(error))
            else:
                messages.success(request, f"Reembolso del pedido #{pedido.numero} registrado correctamente.")
            return redirect("pedidos_panel_detalle", pk=pedido.pk)

        if accion == "actualizar_envio":
            if not _puede_gestionar_envio(membresia):
                raise PermissionDenied("No tienes permiso para actualizar el despacho de pedidos.")
            try:
                reservas.actualizar_envio_pedido(
                    pedido=pedido,
                    estado_envio=request.POST.get("estado_envio", ""),
                    transportadora=request.POST.get("transportadora", ""),
                    numero_guia=request.POST.get("numero_guia", ""),
                    url_rastreo=request.POST.get("url_rastreo", ""),
                )
            except ValueError as error:
                messages.error(request, str(error))
            else:
                messages.success(request, f"Estado de envío del pedido #{pedido.numero} actualizado.")
            return redirect("pedidos_panel_detalle", pk=pedido.pk)

        if accion == "registrar_dispersion":
            if not _puede_reembolsar(membresia):
                raise PermissionDenied("No tienes permiso para registrar la dispersión del pedido.")
            try:
                reservas.registrar_dispersion_pedido(
                    pedido=pedido,
                    referencia=request.POST.get("dispersion_referencia", ""),
                    estado_dispersion=request.POST.get(
                        "estado_dispersion", Pedido.EstadoDispersion.LIQUIDADA
                    ),
                )
            except ValueError as error:
                messages.error(request, str(error))
            else:
                messages.success(
                    request,
                    f"Dispersión del pedido #{pedido.numero} registrada correctamente.",
                )
            return redirect("pedidos_panel_detalle", pk=pedido.pk)

        messages.error(request, "Acción no reconocida.")
        return redirect("pedidos_panel_detalle", pk=pedido.pk)
