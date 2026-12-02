"""Rutas de la consola interna de plataforma (/plataforma/)."""
from django.urls import path

from datos_personales.views import PlataformaSolicitudDatosDetalleView, PlataformaSolicitudesDatosView
from pqrs.views import PlataformaPQRSDetalleView, PlataformaPQRSListView
from soporte.views import (
    PlataformaComentariosListView,
    PlataformaErrorDetalleView,
    PlataformaErroresListView,
    PlataformaIdeasListView,
)

from . import views

urlpatterns = [
    # Tablero principal y verificación 2FA del equipo interno.
    path("", views.InicioPlataformaView.as_view(), name="plataforma_inicio"),
    path("2fa/", views.PlataformaTOTPView.as_view(), name="plataforma_totp"),
    # Directorio de negocios, anuncios globales y salida del modo soporte.
    path(
        "negocios/",
        views.PlataformaNegociosView.as_view(),
        name="plataforma_negocios",
    ),
    path(
        "negocios/salir-soporte/",
        views.SalirModoSoporteView.as_view(),
        name="plataforma_salir_soporte",
    ),
    # Gestión comercial: planes, cobros, cortesías, cupones, feature flags y llaves Wompi.
    path(
        "planes-cobros/",
        views.PlanesCobrosPlataformaView.as_view(),
        name="plataforma_planes_cobros",
    ),
    path(
        "planes-cobros/planes/<uuid:pk>/",
        views.EditarPlanPlataformaView.as_view(),
        name="plataforma_editar_plan",
    ),
    # Atención al cliente y soporte técnico (PQRS, errores, comentarios e ideas).
    path(
        "pqrs/",
        PlataformaPQRSListView.as_view(),
        name="plataforma_pqrs",
    ),
    path(
        "pqrs/<uuid:pk>/",
        PlataformaPQRSDetalleView.as_view(),
        name="plataforma_pqrs_detalle",
    ),
    path(
        "errores/",
        PlataformaErroresListView.as_view(),
        name="plataforma_errores",
    ),
    path(
        "errores/<uuid:pk>/",
        PlataformaErrorDetalleView.as_view(),
        name="plataforma_error_detalle",
    ),
    path(
        "comentarios/",
        PlataformaComentariosListView.as_view(),
        name="plataforma_comentarios",
    ),
    path(
        "ideas/",
        PlataformaIdeasListView.as_view(),
        name="plataforma_ideas",
    ),
    # Solicitudes de habeas data, diagnóstico operativo y bitácora de auditoría.
    path("datos-personales/", PlataformaSolicitudesDatosView.as_view(), name="plataforma_datos"),
    path("datos-personales/<uuid:pk>/", PlataformaSolicitudDatosDetalleView.as_view(), name="plataforma_datos_detalle"),
    path("operacion/", views.OperacionPlataformaView.as_view(), name="plataforma_operacion"),
    path("auditoria/", views.AuditoriaPlataformaView.as_view(), name="plataforma_auditoria"),
]
