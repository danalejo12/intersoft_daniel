"""Registro en Django Admin para los modelos de plataforma."""
from django.contrib import admin

from .models import AnuncioGlobal, AuditoriaPlataforma, ConfiguracionCobroPlataforma, RolPlataforma


@admin.register(RolPlataforma)
class RolPlataformaAdmin(admin.ModelAdmin):
    """Administración de roles de plataforma en /admin/ (columnas, filtros y campos de solo lectura)."""
    list_display = ("usuario", "rol", "activo", "creado_en")
    list_filter = ("rol", "activo")
    search_fields = ("usuario__email", "usuario__first_name", "usuario__last_name")


@admin.register(AuditoriaPlataforma)
class AuditoriaPlataformaAdmin(admin.ModelAdmin):
    """Administración de auditorías de plataforma en /admin/ (columnas, filtros y campos de solo lectura)."""
    list_display = ("fecha", "accion", "actor", "objeto_tipo", "objeto_id", "ip")
    list_filter = ("accion", "objeto_tipo")
    search_fields = ("accion", "actor__email", "objeto_id")
    readonly_fields = ("id", "actor", "accion", "objeto_tipo", "objeto_id", "detalle", "ip", "fecha", "creado_en")

    def has_add_permission(self, request):
        """Impide crear registros de auditoría manualmente desde el panel de administración."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Impide eliminar registros de auditoría para preservar la integridad de la bitácora."""
        return False


@admin.register(ConfiguracionCobroPlataforma)
class ConfiguracionCobroPlataformaAdmin(admin.ModelAdmin):
    """Administración de configuraciones de cobro de plataforma en /admin/ (columnas, filtros y campos de solo
    lectura).
    """
    list_display = ("modo", "llave_publica", "activa", "verificada_en", "actualizada_por")
    readonly_fields = (
        "id",
        "llave_privada_final",
        "secreto_integridad_final",
        "secreto_eventos_final",
        "verificada_en",
        "comercio_verificado",
        "ultimo_intento_verificacion",
        "creado_en",
        "actualizado_en",
    )
    # Oculta los blobs cifrados para evitar exponer material sensible en el formulario.
    exclude = ("llave_privada_cifrada", "secreto_integridad_cifrado", "secreto_eventos_cifrado")


@admin.register(AnuncioGlobal)
class AnuncioGlobalAdmin(admin.ModelAdmin):
    """Administración de anuncios globales en /admin/ (columnas, filtros y campos de solo lectura)."""
    list_display = ("titulo", "tipo", "activo", "inicia_en", "vence_en", "creado_por")
    list_filter = ("tipo", "activo")
