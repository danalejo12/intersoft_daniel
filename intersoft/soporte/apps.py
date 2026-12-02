"""Configuración de la aplicación de soporte."""
from django.apps import AppConfig
from django.core.signals import got_request_exception


class SoporteConfig(AppConfig):
    """Configuración de la aplicación «Soporte, errores y feedback» (soporte)."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "soporte"
    verbose_name = "Soporte, errores y feedback"

    def ready(self):
        """Conecta la señal got_request_exception para capturar errores 500 automáticamente."""
        # Importación diferida para evitar cargar modelos antes de inicializar las apps de Django.
        from .errores import capturar_excepcion_request

        # dispatch_uid evita registros duplicados si ready() se ejecuta más de una vez.
        got_request_exception.connect(
            capturar_excepcion_request,
            dispatch_uid="soporte.capturar_excepcion_request",
        )
