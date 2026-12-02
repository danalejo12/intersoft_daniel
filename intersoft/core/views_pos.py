"""Punto de venta del panel: ventas de mostrador con caja, varios medios de pago y ticket."""
import json
import re
import uuid
from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView

from . import limites
from . import caja, erp_services
from .mixins import PermisoRequeridoMixin, TenantMixin
from . import bodegas
from .models import Bodega, Cliente, CuentaTesoreria, DetalleFactura, Factura, MovimientoTesoreria, Producto, TurnoCaja

MAXIMO_RESULTADOS = 20
PRODUCTOS_FRECUENTES = 12


def _cantidad_entera(valor):
    """Acepta solo enteros explícitos (int o cadena de dígitos); rechaza bool y decimales."""
    if isinstance(valor, bool):
        raise ValueError("Booleano no permitido")
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str):
        texto = valor.strip()
        if re.fullmatch(r"-?\d+", texto):
            return int(texto)
    raise ValueError("Cantidad no entera")


def bodega_del_turno(turno):
    """Retorna la bodega asignada al turno o la bodega principal de la empresa."""
    return turno.bodega if turno.bodega_id else bodegas.bodega_principal(turno.empresa)


def con_disponible(productos, turno):
    """Marca en cada producto las unidades de la bodega de la caja (no el total del negocio)."""
    productos = list(productos)
    disponibles = bodegas.existencias_por_producto(bodega_del_turno(turno), productos)
    for producto in productos:
        producto.disponible = disponibles[producto.pk]
    return productos


def datos_producto(producto):
    """Lo que el POS necesita de un producto. En el panel el stock exacto sí se muestra."""
    return {
        "id": str(producto.pk),
        "codigo": producto.codigo,
        "nombre": producto.nombre,
        "precio": str(producto.precio),
        "iva": str(producto.iva_porcentaje),
        "stock": getattr(producto, "disponible", producto.stock),
        "imagen": producto.imagen.url if producto.imagen else "",
    }


def productos_frecuentes(empresa):
    """Los más vendidos de los últimos 30 días; si son pocos, se completan por nombre."""
    desde = timezone.now() - timedelta(days=30)
    activos = Producto.objects.de_empresa(empresa).filter(activo=True)
    ids = list(
        DetalleFactura.objects.filter(
            factura__empresa=empresa, factura__creado_en__gte=desde, producto__activo=True
        ).exclude(factura__estado=Factura.Estado.ANULADA)
        .values("producto").annotate(vendidos=Sum("cantidad")).order_by("-vendidos")
        .values_list("producto", flat=True)[:PRODUCTOS_FRECUENTES]
    )
    por_id = {p.pk: p for p in activos.filter(pk__in=ids)}
    lista = [por_id[i] for i in ids if i in por_id]
    if len(lista) < PRODUCTOS_FRECUENTES:
        lista += list(activos.exclude(pk__in=ids).order_by("nombre")[: PRODUCTOS_FRECUENTES - len(lista)])
    return lista


class PosMixin(PermisoRequeridoMixin):
    """Acceso al punto de venta: exige `ventas.crear` y que el plan incluya POS."""
    permiso_requerido = "ventas.crear"

    def dispatch(self, request, *args, **kwargs):
        """Valida que la suscripción activa del negocio habilite el módulo POS."""
        if (
            request.user.is_authenticated
            and getattr(request, "empresa", None) is not None
            and request.membresia
            and request.membresia.tiene_permiso(self.permiso_requerido)
        ):
            from suscripciones.services import crear_suscripcion_inicial

            sub = crear_suscripcion_inicial(request.empresa)
            if not sub.puede("pos"):
                if request.content_type == "application/json":
                    return JsonResponse(
                        {"ok": False, "error": "Tu plan actual no incluye Punto de Venta (POS)."},
                        status=403,
                    )
                messages.error(
                    request,
                    f"Tu plan actual ({sub.plan.nombre}) no incluye Punto de Venta (POS). Actualiza tu plan para usar la caja.",
                )
                return redirect("suscripcion_panel")
        return super().dispatch(request, *args, **kwargs)

    def turno(self):
        """Obtiene el turno de caja abierto para el usuario actual en la empresa."""
        return caja.turno_abierto(self.request.empresa, self.request.user)


class PosView(PosMixin, View):
    """Pantalla del punto de venta; si no hay caja abierta, muestra la apertura de turno. Ruta: `/panel/pos/`
    («pos»). Permiso: `ventas.crear`.
    """
    def get(self, request):
        """Muestra la interfaz de apertura de caja o la pantalla operativa del POS."""
        turno = self.turno()
        if turno is None:
            return render(request, "core/pos/abrir.html", {
                "bodegas": Bodega.objects.de_empresa(request.empresa).filter(activa=True),
            })
        frecuentes = con_disponible(productos_frecuentes(request.empresa), turno)
        return render(request, "core/pos/pos.html", {
            "turno": turno,
            "bodega": bodega_del_turno(turno),
            "frecuentes": frecuentes,
            "frecuentes_datos": [datos_producto(p) for p in frecuentes],
            "consumidor_final": caja.DOCUMENTO_CONSUMIDOR_FINAL,
        })


class AbrirTurnoView(PosMixin, View):
    """Abre la caja del cajero con su base en efectivo y la bodega desde la que venderá. Ruta: `/panel/pos/abrir/`
    («pos_abrir»). Permiso: `ventas.crear`.
    """
    http_method_names = ["post"]

    def post(self, request):
        """Valida la bodega elegida y abre un nuevo turno de caja para el cajero."""
        try:
            bodega = None
            if request.POST.get("bodega"):
                bodega = Bodega.objects.de_empresa(request.empresa).filter(pk=request.POST["bodega"]).first()
                if bodega is None:
                    raise caja.OperacionCaja("La bodega elegida no existe.")
            caja.abrir_turno(empresa=request.empresa, usuario=request.user, base=request.POST.get("base", "0"),
                             bodega=bodega)
            messages.success(request, "Caja abierta. ¡Buenas ventas!")
        except caja.OperacionCaja as error:
            messages.error(request, str(error))
        return redirect("pos")


class BuscarProductosView(PosMixin, View):
    """Busca productos para el POS por nombre o código (lector de código de barras) y devuelve JSON. Ruta:
    `/panel/pos/productos/` («pos_productos»). Permiso: `ventas.crear`.
    """
    def get(self, request):
        """Retorna en JSON la coincidencia exacta por código y los resultados por nombre o código."""
        q = request.GET.get("q", "").strip()
        if not q:
            return JsonResponse({"exacto": None, "productos": []})
        productos = Producto.objects.de_empresa(request.empresa).filter(activo=True)
        # Un lector de código de barras escribe el código exacto y pulsa Enter
        exacto = productos.filter(codigo__iexact=q).first()
        coincidencias = productos.filter(Q(nombre__icontains=q) | Q(codigo__icontains=q)).order_by("nombre")[:MAXIMO_RESULTADOS]
        turno = self.turno()
        if turno is not None:
            coincidencias = con_disponible(coincidencias, turno)
            if exacto is not None:
                exacto = con_disponible([exacto], turno)[0]
        return JsonResponse({
            "exacto": datos_producto(exacto) if exacto else None,
            "productos": [datos_producto(p) for p in coincidencias],
        })


class BuscarClientesView(PosMixin, View):
    """Busca clientes para la venta POS y devuelve JSON. Ruta: `/panel/pos/clientes/` («pos_clientes»). Permiso:
    `ventas.crear`.
    """
    def get(self, request):
        """Devuelve hasta 10 clientes activos coincidentes excluyendo consumidor final."""
        q = request.GET.get("q", "").strip()
        clientes = []
        if q:
            clientes = (
                Cliente.objects.de_empresa(request.empresa).filter(activo=True)
                .filter(Q(nombre__icontains=q) | Q(numero_documento__icontains=q))
                .exclude(numero_documento=caja.DOCUMENTO_CONSUMIDOR_FINAL)
                .order_by("nombre")[:10]
            )
        return JsonResponse({"clientes": [
            {"id": str(c.pk), "nombre": c.nombre, "documento": f"{c.tipo_documento} {c.numero_documento}"} for c in clientes
        ]})


class VenderView(PosMixin, View):
    """Registra una venta POS (JSON): valida cantidades, cobra con pagos mixtos y es idempotente por operación.
    Ruta: `/panel/pos/vender/` («pos_vender»). Permiso: `ventas.crear`.
    """
    http_method_names = ["post"]

    def error(self, mensaje, estado=400):
        """Construye una respuesta JSON de error estandarizada para el cliente POS."""
        return JsonResponse({"ok": False, "error": mensaje}, status=estado)

    def post(self, request):
        """Valida el JSON de la venta POS, agrupa cantidades y registra factura y pagos."""
        turno = self.turno()
        if turno is None:
            return self.error("No tienes una caja abierta. Recarga la página para abrirla.", 409)
        try:
            datos = json.loads(request.body)
        except (ValueError, TypeError):
            return self.error("La venta no tiene un formato válido.")
        if not isinstance(datos, dict) or not isinstance(datos.get("lineas"), list):
            return self.error("La venta no tiene un formato válido.")
        lineas = datos["lineas"]
        if len(lineas) > limites.LINEAS_MAXIMAS:
            return self.error(f"Una venta admite hasta {limites.LINEAS_MAXIMAS} productos distintos.")

        operacion = datos.get("operacion")
        if operacion is not None:
            if not isinstance(operacion, str):
                return self.error("La clave de operación no es válida.")
            try:
                operacion = uuid.UUID(operacion)
            except (ValueError, AttributeError):
                return self.error("La clave de operación no es válida.")

        # Se suman las cantidades repetidas y se ignora cualquier precio que mande el navegador
        cantidades = {}
        for linea in lineas:
            if not isinstance(linea, dict):
                return self.error("Una línea de la venta no es válida.")
            producto_raw = linea.get("producto")
            if not isinstance(producto_raw, str) or not producto_raw.strip():
                return self.error("Una línea de la venta no es válida.")
            try:
                producto_id = producto_raw.strip()
                cantidad = _cantidad_entera(linea.get("cantidad"))
            except (KeyError, TypeError, ValueError):
                return self.error("Una línea de la venta no es válida.")
            if not 1 <= cantidad <= 9999:
                return self.error("Las cantidades deben estar entre 1 y 9.999.")
            acumulada = cantidades.get(producto_id, 0) + cantidad
            if not 1 <= acumulada <= 9999:
                return self.error("Las cantidades deben estar entre 1 y 9.999.")
            cantidades[producto_id] = acumulada
        try:
            productos = {
                str(p.pk): p
                for p in Producto.objects.de_empresa(request.empresa).filter(pk__in=list(cantidades), activo=True)
            }
        except (ValidationError, ValueError):  # un id que no es UUID
            return self.error("Un producto de la venta no existe.")
        if len(productos) != len(cantidades):
            return self.error("Un producto de la venta ya no está disponible.")

        cliente = None
        if datos.get("cliente"):
            try:
                cliente = Cliente.objects.de_empresa(request.empresa).filter(pk=datos["cliente"]).first()
            except (ValidationError, ValueError):
                cliente = None
            if cliente is None:
                return self.error("El cliente elegido no existe.")

        try:
            factura = caja.registrar_venta(
                turno=turno,
                usuario=request.user,
                items=[{"producto": productos[i], "cantidad": c} for i, c in cantidades.items()],
                pagos=datos.get("pagos"),
                cliente=cliente,
                operacion=operacion,
            )
        except caja.OperacionCaja as error:
            return self.error(str(error), 409)

        pagos_caja = list(factura.pagos_caja.all())
        cambio = sum((p.cambio for p in pagos_caja), 0)
        return JsonResponse({
            "ok": True,
            "numero": factura.numero,
            "total": str(factura.total),
            "cambio": str(cambio),
            "ticket": reverse("pos_ticket", args=[factura.pk]),
        })


class CerrarTurnoView(PosMixin, View):
    """Cierra la caja con arqueo a ciegas: el cajero cuenta y el sistema calcula la diferencia. Ruta:
    `/panel/pos/cerrar/` («pos_cerrar»). Permiso: `ventas.crear`.
    """
    def get(self, request):
        """Muestra el formulario de cierre a ciegas si el cajero tiene un turno abierto."""
        turno = self.turno()
        if turno is None:
            messages.info(request, "No tienes una caja abierta.")
            return redirect("pos")
        # Arqueo a ciegas: se muestran las ventas, pero no el efectivo esperado
        return render(request, "core/pos/cerrar.html", {"turno": turno, "ventas": turno.facturas.count()})

    def post(self, request):
        """Registra el efectivo contado y cierra el turno actual calculando diferencias."""
        turno = self.turno()
        if turno is None:
            return redirect("pos")
        try:
            turno = caja.cerrar_turno(
                turno=turno, usuario=request.user,
                contado=request.POST.get("contado", ""), observaciones=request.POST.get("observaciones", ""),
            )
        except caja.OperacionCaja as error:
            messages.error(request, str(error))
            return redirect("pos_cerrar")
        messages.success(request, "Caja cerrada.")
        return redirect("pos_turno", pk=turno.pk)


class TurnosView(PermisoRequeridoMixin, ListView):
    """Lista de turnos de caja del negocio activo. Ruta: `/panel/pos/cajas/` («pos_turnos»). Permiso: `ventas.ver`."""
    permiso_requerido = "ventas.ver"
    model = TurnoCaja
    template_name = "core/pos/turnos.html"
    context_object_name = "turnos"
    paginate_by = 20

    def get_queryset(self):
        """Precarga cajero y bodega de cada turno para el listado paginado."""
        return super().get_queryset().select_related("cajero", "bodega")


class TurnosExportarExcelView(PermisoRequeridoMixin, View):
    """Exporta a Excel (.xlsx) el historial de turnos de caja POS."""

    permiso_requerido = "ventas.ver"

    def get(self, request):
        """Genera y descarga el libro Excel con los turnos de caja de la empresa."""
        from .exportaciones import generar_turnos_pos_excel

        turnos = TurnoCaja.objects.de_empresa(request.empresa).select_related("cajero", "bodega").order_by("-creado_en")
        contenido = generar_turnos_pos_excel(empresa=request.empresa, turnos=turnos)
        respuesta = HttpResponse(
            contenido,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = 'attachment; filename="turnos-caja-pos.xlsx"'
        return respuesta


class TurnoView(PermisoRequeridoMixin, DetailView):
    """Detalle de un turno de caja. Ruta: `/panel/pos/cajas/<uuid:pk>/` («pos_turno»). Permiso: `ventas.ver`."""
    permiso_requerido = "ventas.ver"
    model = TurnoCaja
    template_name = "core/pos/turno.html"
    context_object_name = "turno"

    def get_context_data(self, **kwargs):
        """Agrega resumen de arqueo, facturas del turno y opciones de traslado a tesorería."""
        contexto = super().get_context_data(**kwargs)
        turno = self.object
        empresa = self.request.empresa
        membresia = self.request.membresia
        movimiento_tesoreria = (
            MovimientoTesoreria.objects.filter(empresa=empresa, operacion=turno.pk)
            .select_related("cuenta")
            .first()
        )
        puede_trasladar_tesoreria = bool(membresia and membresia.tiene_permiso("tesoreria.gestionar"))
        contexto["resumen"] = caja.resumen_turno(turno)
        contexto["facturas"] = turno.facturas.select_related("cliente").order_by("-numero")
        contexto["movimiento_tesoreria"] = movimiento_tesoreria
        contexto["puede_trasladar_tesoreria"] = puede_trasladar_tesoreria
        contexto["cuentas_tesoreria"] = (
            CuentaTesoreria.objects.filter(empresa=empresa, activa=True).order_by("nombre")
            if (puede_trasladar_tesoreria and not turno.abierto and movimiento_tesoreria is None)
            else []
        )
        return contexto

    def post(self, request, pk):
        """Traslada el efectivo de un turno cerrado a la cuenta de tesorería seleccionada."""
        if not (request.membresia and request.membresia.tiene_permiso("tesoreria.gestionar")):
            raise PermissionDenied("No tienes permiso para trasladar fondos a tesorería.")
        turno = self.get_object()
        from .http_utils import obtener_por_uuid_o_404

        cuenta = obtener_por_uuid_o_404(
            CuentaTesoreria,
            request.POST.get("cuenta_tesoreria"),
            empresa=request.empresa,
            activa=True,
        )
        try:
            mov = erp_services.trasladar_turno_a_tesoreria(
                empresa=request.empresa,
                turno=turno,
                cuenta_tesoreria=cuenta,
                usuario=request.user,
            )
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, f"Efectivo trasladado a tesorería ({mov.cuenta.nombre}).")
        return redirect("pos_turno", pk=turno.pk)


class TicketView(TenantMixin, View):
    """Permite abrir el recibo tanto a quien consulta ventas como al cajero que cobra en el POS."""
    permisos_permitidos = ("ventas.ver", "ventas.crear")

    def dispatch(self, request, *args, **kwargs):
        """Autoriza acceso al ticket si la membresía tiene ventas.ver o ventas.crear."""
        membresia = request.membresia
        if membresia and not any(membresia.tiene_permiso(p) for p in self.permisos_permitidos):
            raise PermissionDenied("No tienes permiso para esta acción.")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, pk):
        """Renderiza el ticket HTML de la venta POS con sus pagos y cambio."""
        factura = get_object_or_404(
            Factura.objects.de_empresa(request.empresa).select_related("cliente", "creada_por"), pk=pk
        )
        pagos = list(factura.pagos_caja.all())
        documento_cliente = factura.cliente_documento or f"{factura.cliente.tipo_documento} {factura.cliente.numero_documento}"
        return render(request, "core/pos/ticket.html", {
            "factura": factura,
            "empresa": request.empresa,
            "detalles": factura.detalles.select_related("producto"),
            "pagos": pagos,
            "cambio": sum((p.cambio for p in pagos), 0),
            "imprimir": request.GET.get("imprimir") == "1",
            "consumidor_final": documento_cliente.endswith(caja.DOCUMENTO_CONSUMIDOR_FINAL),
        })


class TicketPDFView(TenantMixin, View):
    """Descarga el ticket POS en formato PDF (ReportLab)."""

    permisos_permitidos = ("ventas.ver", "ventas.crear")

    def dispatch(self, request, *args, **kwargs):
        """Autoriza la descarga del ticket PDF si la membresía tiene ventas.ver o ventas.crear."""
        membresia = request.membresia
        if membresia and not any(membresia.tiene_permiso(p) for p in self.permisos_permitidos):
            raise PermissionDenied("No tienes permiso para esta acción.")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, pk):
        """Genera y responde en línea el comprobante PDF de la factura POS."""
        from .exportaciones import generar_ticket_pos_pdf

        factura = get_object_or_404(
            Factura.objects.de_empresa(request.empresa).select_related("cliente", "creada_por"), pk=pk
        )
        pdf = generar_ticket_pos_pdf(factura)
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="ticket-{factura.numero}.pdf"'
        return resp


class TicketEnviarCorreoView(TenantMixin, View):
    """Envía el ticket POS en PDF por correo electrónico al cliente."""

    permisos_permitidos = ("ventas.ver", "ventas.crear")
    http_method_names = ["post"]

    def dispatch(self, request, *args, **kwargs):
        """Autoriza el envío por correo si la membresía tiene ventas.ver o ventas.crear."""
        membresia = request.membresia
        if membresia and not any(membresia.tiene_permiso(p) for p in self.permisos_permitidos):
            raise PermissionDenied("No tienes permiso para esta acción.")
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, pk):
        """Valida el correo destino, adjunta el ticket PDF y envía la notificación al cliente."""
        from django.core.validators import validate_email

        from .exportaciones import generar_ticket_pos_pdf
        from .notificaciones import _correo_html, _enviar

        factura = get_object_or_404(
            Factura.objects.de_empresa(request.empresa).select_related("cliente", "creada_por"), pk=pk
        )
        correo = (request.POST.get("correo") or factura.cliente.email or "").strip()
        if not correo:
            messages.error(request, "Ingresa el correo del cliente para enviar el ticket.")
            return redirect("pos_ticket", pk=factura.pk)
        try:
            validate_email(correo)
        except ValidationError:
            messages.error(request, "Escribe una dirección de correo válida.")
            return redirect("pos_ticket", pk=factura.pk)

        pdf = generar_ticket_pos_pdf(factura)
        cliente_nom = factura.cliente_nombre or factura.cliente.nombre
        total_txt = f"$ {factura.total:,.0f}".replace(",", ".")
        html = _correo_html(
            titulo=f"Ticket de compra #{factura.numero}",
            saludo=f"Hola {cliente_nom},",
            parrafos=[
                f"Adjuntamos en PDF tu comprobante de compra en {request.empresa.nombre}.",
                "Gracias por tu compra.",
            ],
            detalles=[
                ("Negocio", request.empresa.nombre),
                ("Comprobante", f"#{factura.numero}"),
                ("Total pagado", total_txt),
            ],
        )
        _enviar(
            asunto=f"Ticket de compra #{factura.numero} · {request.empresa.nombre}",
            mensaje=(
                f"Hola {cliente_nom},\n\n"
                f"Adjuntamos tu ticket de compra N.º {factura.numero} por valor de {total_txt}.\n"
                f"Gracias por tu compra en {request.empresa.nombre}."
            ),
            destinatarios=[correo],
            html=html,
            reply_to=[request.empresa.email] if request.empresa.email else None,
            adjuntos=[(f"ticket-{factura.numero}.pdf", pdf, "application/pdf")],
        )
        messages.success(request, f"Ticket #{factura.numero} enviado por correo a {correo}.")
        return redirect("pos_ticket", pk=factura.pk)

