"""Vistas del panel para gestionar el equipo (membresías) y los roles/permisos del negocio."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from .forms_equipo import MiembroCrearForm, MiembroEditarForm, RolForm
from .mixins import TenantMixin
from .models import Membresia, Rol
from .permisos import sincronizar_catalogo_permisos


def _puede_ver_equipo(membresia):
    """Indica si la membresía puede ver el equipo (estricto: equipo.ver o equipo.gestionar)."""
    if not membresia:
        return False
    return any(membresia.tiene_permiso(p) for p in ("equipo.ver", "equipo.gestionar"))


def _puede_gestionar_equipo(membresia):
    """Indica si la membresía puede gestionar el equipo (estricto: equipo.gestionar)."""
    if not membresia:
        return False
    return membresia.tiene_permiso("equipo.gestionar")


class EquipoVerMixin(TenantMixin):
    """Exige poder ver el equipo (equipo.ver, equipo.gestionar o negocio.editar)."""
    def dispatch(self, request, *args, **kwargs):
        """Deniega el acceso si la membresía no tiene permiso de visualización de equipo."""
        if request.user.is_authenticated and request.membresia and not _puede_ver_equipo(request.membresia):
            raise PermissionDenied("No tienes permiso para ver el equipo.")
        return super().dispatch(request, *args, **kwargs)


class EquipoGestionarMixin(TenantMixin):
    """Exige poder gestionar el equipo (equipo.gestionar o negocio.editar)."""
    def dispatch(self, request, *args, **kwargs):
        """Deniega el acceso si la membresía no tiene permiso para administrar equipo y roles."""
        if request.user.is_authenticated and request.membresia and not _puede_gestionar_equipo(request.membresia):
            raise PermissionDenied("No tienes permiso para gestionar el equipo y los roles.")
        return super().dispatch(request, *args, **kwargs)


class EquipoView(EquipoVerMixin, View):
    """Lista los miembros del equipo y los roles del negocio. Ruta: `/panel/equipo/` («equipo_lista»)."""
    template_name = "core/equipo/lista.html"

    def get(self, request):
        """Sincroniza el catálogo de permisos y renderiza miembros y roles de la empresa."""
        # Garantiza que cualquier permiso nuevo del código exista en BD antes de mostrar roles
        sincronizar_catalogo_permisos()
        empresa = request.empresa
        membresias = (
            Membresia.objects.filter(empresa=empresa)
            .select_related("usuario", "rol")
            .order_by("-activa", "-rol__es_admin", "usuario__email")
        )
        roles = (
            Rol.objects.de_empresa(empresa)
            .prefetch_related("permisos")
            .annotate(total_miembros=Count("membresias"))
            .order_by("-es_admin", "nombre")
        )
        return render(
            request,
            self.template_name,
            {
                "membresias": membresias,
                "roles": roles,
                "puede_gestionar": _puede_gestionar_equipo(request.membresia),
            },
        )


class MiembroCreateView(EquipoGestionarMixin, View):
    """Agrega un miembro al equipo (cuenta nueva o existente), respetando el límite de usuarios del plan. Ruta:
    `/panel/equipo/miembros/nuevo/` («equipo_miembro_crear»).
    """
    template_name = "core/equipo/miembro_form.html"

    def dispatch(self, request, *args, **kwargs):
        """Verifica el límite de usuarios activos del plan antes de permitir crear otro miembro."""
        if (
            request.user.is_authenticated
            and getattr(request, "empresa", None) is not None
            and request.membresia
            and _puede_gestionar_equipo(request.membresia)
        ):
            from suscripciones.exceptions import LimitePlanExcedido, verificar_limite

            # Valida cupo de usuarios del plan vigente antes de mostrar o procesar el alta
            try:
                verificar_limite(request.empresa, "usuarios")
            except LimitePlanExcedido as exc:
                messages.error(
                    request,
                    f"Alcanzaste el límite de {exc.limite} usuarios activos de tu plan ({exc.plan_actual}). "
                    "Mejora tu plan para agregar más miembros al equipo.",
                )
                return redirect("suscripcion_panel")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        """Muestra el formulario para agregar un nuevo miembro al equipo."""
        form = MiembroCrearForm(empresa=request.empresa)
        return render(request, self.template_name, {"form": form, "es_nuevo": True})

    def post(self, request):
        """Revisa el límite de usuarios del plan, valida y crea la membresía del nuevo integrante con su rol."""
        from suscripciones.exceptions import LimitePlanExcedido, verificar_limite

        try:
            verificar_limite(request.empresa, "usuarios")
        except LimitePlanExcedido as exc:
            messages.error(
                request,
                f"Alcanzaste el límite de {exc.limite} usuarios activos de tu plan ({exc.plan_actual}). "
                "Mejora tu plan para agregar más miembros al equipo.",
            )
            return redirect("suscripcion_panel")

        form = MiembroCrearForm(request.POST, empresa=request.empresa)
        if form.is_valid():
            membresia = form.guardar()
            messages.success(
                request,
                f"Agregaste a {membresia.usuario.email} con el rol {membresia.rol.nombre}.",
            )
            return redirect("equipo_lista")
        return render(request, self.template_name, {"form": form, "es_nuevo": True})


class MiembroUpdateView(EquipoGestionarMixin, View):
    """Cambia el rol o el estado de un miembro sin dejar al negocio sin administrador. Ruta:
    `/panel/equipo/miembros/<uuid:pk>/editar/` («equipo_miembro_editar»).
    """
    template_name = "core/equipo/miembro_form.html"

    def obtener(self, request, pk):
        """Recupera la membresía solicitada dentro de la empresa activa."""
        return get_object_or_404(
            Membresia.objects.filter(empresa=request.empresa).select_related("usuario", "rol"),
            pk=pk,
        )

    def get(self, request, pk):
        """Muestra el formulario de edición de rol y estado de la membresía."""
        membresia = self.obtener(request, pk)
        form = MiembroEditarForm(instance=membresia, empresa=request.empresa)
        return render(
            request,
            self.template_name,
            {"form": form, "membresia": membresia, "es_nuevo": False},
        )

    def post(self, request, pk):
        """Actualiza rol o estado de la membresía controlando el límite de usuarios al reactivar."""
        membresia = self.obtener(request, pk)
        estaba_activa = membresia.activa
        form = MiembroEditarForm(request.POST, instance=membresia, empresa=request.empresa)
        if form.is_valid():
            # Solo valida cupo del plan cuando se reactiva una membresía previamente inactiva
            if not estaba_activa and form.cleaned_data.get("activa"):
                from suscripciones.exceptions import LimitePlanExcedido, verificar_limite

                try:
                    verificar_limite(request.empresa, "usuarios")
                except LimitePlanExcedido as exc:
                    messages.error(
                        request,
                        f"Alcanzaste el límite de {exc.limite} usuarios activos de tu plan ({exc.plan_actual}). "
                        "Mejora tu plan para reactivar más miembros.",
                    )
                    return redirect("suscripcion_panel")
            form.save()
            messages.success(request, f"Actualizaste la membresía de {membresia.usuario.email}.")
            return redirect("equipo_lista")
        return render(
            request,
            self.template_name,
            {"form": form, "membresia": membresia, "es_nuevo": False},
        )


class RolCreateView(EquipoGestionarMixin, View):
    """Crea un rol con su conjunto de permisos. Ruta: `/panel/equipo/roles/nuevo/` («equipo_rol_crear»)."""
    template_name = "core/equipo/rol_form.html"

    def get(self, request):
        """Muestra el formulario vacío para crear un rol personalizado."""
        form = RolForm(empresa=request.empresa)
        return render(request, self.template_name, {"form": form, "es_nuevo": True})

    def post(self, request):
        """Valida y guarda el nuevo rol con los permisos seleccionados."""
        form = RolForm(request.POST, empresa=request.empresa)
        if form.is_valid():
            rol = form.save()
            messages.success(request, f"Rol «{rol.nombre}» creado correctamente.")
            return redirect("equipo_lista")
        return render(request, self.template_name, {"form": form, "es_nuevo": True})


class RolUpdateView(EquipoGestionarMixin, View):
    """Edita el nombre y los permisos de un rol. Ruta: `/panel/equipo/roles/<uuid:pk>/editar/`
    («equipo_rol_editar»).
    """
    template_name = "core/equipo/rol_form.html"

    def obtener(self, request, pk):
        """Obtiene el rol perteneciente a la empresa activa."""
        return get_object_or_404(Rol.objects.de_empresa(request.empresa), pk=pk)

    def get(self, request, pk):
        """Carga el formulario de edición para el rol indicado."""
        rol = self.obtener(request, pk)
        form = RolForm(instance=rol, empresa=request.empresa)
        return render(
            request,
            self.template_name,
            {"form": form, "rol": rol, "es_nuevo": False},
        )

    def post(self, request, pk):
        """Valida y actualiza el nombre y los permisos del rol."""
        rol = self.obtener(request, pk)
        form = RolForm(request.POST, instance=rol, empresa=request.empresa)
        if form.is_valid():
            rol = form.save()
            messages.success(request, f"Rol «{rol.nombre}» actualizado.")
            return redirect("equipo_lista")
        return render(
            request,
            self.template_name,
            {"form": form, "rol": rol, "es_nuevo": False},
        )


class RolDeleteView(EquipoGestionarMixin, View):
    """Eliminación lógica: desactiva sin borrar. Ruta: `/panel/equipo/roles/<uuid:pk>/eliminar/`
    («equipo_rol_eliminar»).
    """
    http_method_names = ["post"]

    def post(self, request, pk):
        """Elimina el rol solo si no tiene miembros asignados actualmente."""
        rol = get_object_or_404(Rol.objects.de_empresa(request.empresa), pk=pk)
        if rol.membresias.exists():
            messages.error(
                request,
                f"No puedes eliminar el rol «{rol.nombre}» porque tiene miembros asignados.",
            )
            return redirect("equipo_lista")
        nombre = rol.nombre
        rol.delete()
        messages.success(request, f"Rol «{nombre}» eliminado.")
        return redirect("equipo_lista")
