"""Bodegas o sedes: listado, creación/edición, desactivación y traslados entre bodegas."""
from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from . import bodegas
from .forms import BodegaForm, TrasladoForm
from .importaciones import importar_productos_excel
from .mixins import PermisoRequeridoMixin
from .models import Bodega, Existencia, Producto, TrasladoBodega
from .services import StockInsuficiente


class BodegaListView(PermisoRequeridoMixin, View):
    """Lista las bodegas del negocio con sus unidades y productos con stock. Ruta: `/panel/bodegas/`
    («bodegas_lista»). Permiso: `inventario.ver`.
    """
    permiso_requerido = "inventario.ver"

    def get(self, request):
        """Lista las bodegas de la empresa anotando unidades totales y productos con existencia."""
        lista = (
            Bodega.objects.de_empresa(request.empresa)
            .annotate(
                unidades=Sum("existencias__cantidad"),
                productos=Count("existencias", filter=Q(existencias__cantidad__gt=0)),
            )
            .order_by("-activa", "-es_principal", "nombre")
        )
        bodegas.bodega_principal(request.empresa)  # un negocio antiguo sin bodegas recibe la suya
        return render(request, "core/bodegas/lista.html", {
            "bodegas": lista,
            "puede_editar": request.membresia.tiene_permiso("inventario.editar"),
            "permite_varias": bodegas.permite_varias_bodegas(request.empresa),
        })


class BodegaFormView(PermisoRequeridoMixin, View):
    """Crea o edita una bodega y sus marcas (Principal, Vende en línea); exige el plan multisede para la segunda.
    Ruta: `/panel/bodegas/nueva/` («bodegas_crear»), `/panel/bodegas/<uuid:pk>/editar/` («bodegas_editar»).
    Permiso: `inventario.editar`.
    """
    permiso_requerido = "inventario.editar"

    def objeto(self, pk):
        """Obtiene la bodega de la empresa activa según su PK o retorna None si se está creando."""
        return get_object_or_404(Bodega.objects.de_empresa(self.request.empresa), pk=pk) if pk else None

    def get(self, request, pk=None):
        """Renderiza el formulario de creación o edición de bodega con sus valores iniciales."""
        bodega = self.objeto(pk)
        inicial = {}
        if bodega:
            inicial = {"nombre": bodega.nombre, "direccion": bodega.direccion,
                       "es_principal": bodega.es_principal, "vende_en_linea": bodega.vende_en_linea}
        return render(request, "core/bodegas/form.html", {"form": BodegaForm(initial=inicial), "bodega": bodega})

    def post(self, request, pk=None):
        """Valida y guarda la bodega delegando en el servicio de bodegas."""
        bodega = self.objeto(pk)
        form = BodegaForm(request.POST)
        if form.is_valid():
            try:
                bodega = bodegas.guardar_bodega(empresa=request.empresa, bodega=bodega, **form.cleaned_data)
            except bodegas.OperacionBodega as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, f"Bodega «{bodega.nombre}» guardada.")
                return redirect("bodegas_lista")
        return render(request, "core/bodegas/form.html", {"form": form, "bodega": bodega})


class BodegaDesactivarView(PermisoRequeridoMixin, View):
    """Desactiva una bodega sin mercancía ni caja abierta. Ruta: `/panel/bodegas/<uuid:pk>/desactivar/`
    («bodegas_desactivar»). Permiso: `inventario.editar`.
    """
    permiso_requerido = "inventario.editar"
    http_method_names = ["post"]

    def post(self, request, pk):
        """Desactiva una bodega activa de la empresa siempre que cumpla las reglas del negocio."""
        bodega = get_object_or_404(Bodega.objects.de_empresa(request.empresa), pk=pk, activa=True)
        try:
            bodegas.desactivar_bodega(empresa=request.empresa, bodega=bodega)
            messages.success(request, f"Desactivamos la bodega «{bodega.nombre}».")
        except bodegas.OperacionBodega as error:
            messages.error(request, str(error))
        return redirect("bodegas_lista")


class TrasladoView(PermisoRequeridoMixin, View):
    """Pasar unidades de un producto entre bodegas."""

    permiso_requerido = "inventario.movimientos"

    def producto(self, pk):
        """Recupera el producto activo de la empresa para el traslado."""
        return get_object_or_404(Producto, pk=pk, empresa=self.request.empresa, activo=True)

    def mostrar(self, producto, form):
        """Muestra el formulario de traslado con las existencias del producto en cada bodega activa."""
        activas = list(Bodega.objects.de_empresa(self.request.empresa).filter(activa=True))
        # Consulta en bloque para evitar N+1 cuando hay varias bodegas activas
        por_bodega = dict(
            Existencia.objects.filter(producto=producto, bodega__in=activas).values_list("bodega_id", "cantidad")
        )
        return render(self.request, "core/bodegas/traslado.html", {
            "producto": producto, "form": form,
            "existencias": [(b, por_bodega.get(b.pk, 0)) for b in activas],
        })

    def get(self, request, pk):
        """Muestra el formulario vacío para trasladar existencias del producto indicado."""
        producto = self.producto(pk)
        return self.mostrar(producto, TrasladoForm(empresa=request.empresa))

    def post(self, request, pk):
        """Registra un traslado inmediato o en tránsito entre bodegas según lo seleccionado."""
        producto = self.producto(pk)
        form = TrasladoForm(request.POST, empresa=request.empresa)
        if form.is_valid():
            # El envío en tránsito descuenta de origen y queda pendiente de confirmar en destino
            en_transito = bool(request.POST.get("en_transito"))
            try:
                if en_transito:
                    bodegas.enviar_traslado(
                        empresa=request.empresa, producto=producto, usuario=request.user, **form.cleaned_data
                    )
                else:
                    bodegas.trasladar(
                        empresa=request.empresa, producto=producto, usuario=request.user, **form.cleaned_data
                    )
            except (StockInsuficiente, ValueError) as error:
                form.add_error("cantidad", str(error))
            else:
                if en_transito:
                    messages.success(
                        request,
                        f"Envío en tránsito registrado ({form.cleaned_data['cantidad']} de «{producto.nombre}»).",
                    )
                    return redirect("bodegas_traslados")
                messages.success(request, f"Trasladamos {form.cleaned_data['cantidad']} de «{producto.nombre}».")
                return redirect("productos_kardex", pk=producto.pk)
        return self.mostrar(producto, form)


class TrasladosTransitoListView(PermisoRequeridoMixin, View):
    """Lista los traslados entre bodegas (en tránsito y recibidos)."""

    permiso_requerido = "inventario.ver"

    def get(self, request):
        """Renderiza los últimos 100 traslados entre bodegas de la empresa."""
        traslados = TrasladoBodega.objects.filter(empresa=request.empresa).select_related(
            "producto", "origen", "destino", "enviado_por", "recibido_por"
        )[:100]
        return render(
            request,
            "core/bodegas/traslados.html",
            {
                "traslados": traslados,
                "puede_confirmar": request.membresia.tiene_permiso("inventario.movimientos"),
            },
        )


class ConfirmarTrasladoView(PermisoRequeridoMixin, View):
    """Confirma la recepción de un traslado en tránsito en la bodega destino."""

    permiso_requerido = "inventario.movimientos"
    http_method_names = ["post"]

    def post(self, request, pk):
        """Marca como recibido un traslado en tránsito y suma las unidades en la bodega destino."""
        try:
            traslado = bodegas.confirmar_traslado(empresa=request.empresa, pk=pk, usuario=request.user)
            messages.success(
                request,
                f"Recepción confirmada: {traslado.cantidad} de «{traslado.producto.nombre}» en {traslado.destino.nombre}.",
            )
        except bodegas.OperacionBodega as error:
            messages.error(request, str(error))
        return redirect("bodegas_traslados")


class ConteoFisicoView(PermisoRequeridoMixin, View):
    """Hoja imprimible de conteo físico por bodega y ajuste masivo en MovimientoInventario."""

    permiso_requerido = "inventario.movimientos"
    template_name = "core/bodegas/conteo.html"

    def _contexto(self, request, bodega):
        """Productos activos con el stock que el sistema tiene en la bodega (para el conteo físico)."""
        productos = list(Producto.objects.filter(empresa=request.empresa, activo=True).order_by("nombre"))
        existencias = bodegas.existencias_por_producto(bodega, productos)
        filas = [{"producto": p, "stock_sistema": existencias.get(p.pk, 0)} for p in productos]
        return {"bodega": bodega, "filas": filas}

    def get(self, request, pk):
        """Muestra la hoja de conteo físico con las existencias actuales del sistema en la bodega."""
        bodega = get_object_or_404(Bodega.objects.de_empresa(request.empresa), pk=pk, activa=True)
        return render(request, self.template_name, self._contexto(request, bodega))

    def post(self, request, pk):
        """Procesa las cantidades contadas y genera los ajustes masivos de inventario."""
        bodega = get_object_or_404(Bodega.objects.de_empresa(request.empresa), pk=pk, activa=True)
        conteos = {}
        # Extrae los campos conteo_<id> no vacíos validando que sean enteros
        for clave, valor in request.POST.items():
            if not clave.startswith("conteo_") or valor in (None, ""):
                continue
            prod_id = clave.replace("conteo_", "", 1)
            try:
                import uuid

                uuid.UUID(str(prod_id))
                conteos[prod_id] = int(valor)
            except ValueError:
                messages.error(request, "Todos los valores de conteo deben ser números enteros válidos.")
                return render(request, self.template_name, self._contexto(request, bodega))

        if not conteos:
            messages.warning(request, "No ingresaste cantidades contadas.")
            return redirect("bodegas_conteo", pk=bodega.pk)

        try:
            bodegas.aplicar_conteo_fisico(
                empresa=request.empresa,
                bodega=bodega,
                conteos=conteos,
                usuario=request.user,
                observaciones=request.POST.get("observaciones", ""),
            )
        except ValueError as error:
            messages.error(request, str(error))
            return render(request, self.template_name, self._contexto(request, bodega))

        messages.success(request, f"Conteo físico aplicado en «{bodega.nombre}».")
        return redirect("bodegas_lista")


class ImportarProductosExcelView(PermisoRequeridoMixin, View):
    """Importación masiva de productos y stock inicial desde Excel (.xlsx)."""

    permiso_requerido = "inventario.crear"
    template_name = "core/productos/importar.html"

    def get(self, request):
        """Muestra el formulario de carga de Excel con las bodegas activas disponibles."""
        bodegas_activas = Bodega.objects.de_empresa(request.empresa).filter(activa=True)
        return render(request, self.template_name, {"bodegas": bodegas_activas, "errores": []})

    def post(self, request):
        """Valida el archivo .xlsx recibido y ejecuta la importación masiva de productos."""
        bodegas_activas = Bodega.objects.de_empresa(request.empresa).filter(activa=True)
        archivo = request.FILES.get("archivo")
        if not archivo:
            return render(
                request,
                self.template_name,
                {
                    "bodegas": bodegas_activas,
                    "errores": [{"fila": 1, "error": "Selecciona un archivo .xlsx."}],
                },
            )
        # Bodega destino opcional donde se cargará el stock inicial importado
        bodega_id = request.POST.get("bodega")
        bodega = (
            Bodega.objects.de_empresa(request.empresa).filter(pk=bodega_id, activa=True).first()
            if bodega_id
            else None
        )
        resultado = importar_productos_excel(
            empresa=request.empresa, archivo=archivo, usuario=request.user, bodega=bodega
        )
        if resultado["errores"]:
            return render(
                request,
                self.template_name,
                {"bodegas": bodegas_activas, "errores": resultado["errores"]},
            )
        messages.success(request, f"Se importaron {resultado['creados']} producto(s) correctamente.")
        return redirect("productos_lista")
