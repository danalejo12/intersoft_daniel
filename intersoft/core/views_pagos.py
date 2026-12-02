"""Panel › Pagos: cada negocio conecta su propia cuenta de Wompi."""
import uuid
from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.debug import sensitive_post_parameters

from .cifrado import SecretoIlegible
from .forms_pagos import ConfiguracionPagosForm
from .mixins import PermisoRequeridoMixin
from .models import AuditoriaPagos, ConfiguracionPagos, Empresa
from .pasarela_negocio import SEGUNDOS_ENTRE_VERIFICACIONES, verificar_llaves

PERMISO = "pagos.configurar"


def configuracion_de(empresa) -> ConfiguracionPagos | None:
    """Retorna la configuración de Wompi asociada a la empresa o None si aún no existe."""
    return ConfiguracionPagos.objects.de_empresa(empresa).first()


def auditar(request, accion, campos=()):
    """Registra una entrada en el log de auditoría de configuración de pagos."""
    AuditoriaPagos.objects.create(empresa=request.empresa, usuario=request.user,
                                  accion=accion, campos=list(campos))


def bloquear_negocio(request):
    """Adquiere un bloqueo de fila sobre la empresa para serializar cambios de pasarela."""
    Empresa.objects.select_for_update().get(pk=request.empresa.pk)


class PagosBaseView(PermisoRequeridoMixin, View):
    """Base de las vistas de Pagos en línea del negocio. Permiso: `pagos.configurar`."""
    permiso_requerido = PERMISO

    def config_o_aviso(self) -> ConfiguracionPagos | None:
        """Configuración de pagos del negocio, o None con un mensaje si aún no se guardaron llaves."""
        config = configuracion_de(self.request.empresa)
        if config is None:
            messages.error(self.request, "Primero guarda las llaves de Wompi.")
        return config


@method_decorator(  # los reportes de error nunca incluyen las llaves
    sensitive_post_parameters("llave_privada", "secreto_integridad", "secreto_eventos"), name="dispatch",
)
class PagosNegocioView(PagosBaseView):
    """Muestra y guarda las llaves de Wompi del negocio (cifradas) y sus tarifas. Ruta: `/panel/negocio/pagos/`
    («negocio_pagos»). Permiso: `pagos.configurar`.
    """
    template_name = "core/negocio/pagos.html"

    def get(self, request, *args, **kwargs):
        """Muestra la configuración actual de pagos y tarifas de la empresa."""
        config = configuracion_de(request.empresa)
        return self.mostrar(config, ConfiguracionPagosForm(instance=config))

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        """Guarda llaves cifradas o tarifas de Wompi rotando la revisión cuando cambian las llaves."""
        bloquear_negocio(request)
        config = configuracion_de(request.empresa) or ConfiguracionPagos(empresa=request.empresa)
        form = ConfiguracionPagosForm(request.POST, instance=config)
        if not form.is_valid():
            return self.mostrar(configuracion_de(request.empresa), form, status=400)
        cambio_llaves = form.cambio_llaves
        config = form.save(commit=False)
        if cambio_llaves:
            # Una nueva revisión invalida verificaciones previas en curso con llaves anteriores
            config.revision = uuid.uuid4()
        config.actualizada_por = request.user
        config.save()
        auditar(request, "guardar", form.changed_data)
        if cambio_llaves:
            messages.success(request, "Guardamos tus llaves cifradas. Ahora verifícalas con Wompi para empezar a cobrar.")
        else:
            messages.success(request, "Guardamos la configuración de tarifas.")
        return redirect("negocio_pagos")

    def mostrar(self, config, form, status=200):
        """Renderiza la página de pagos con la URL del webhook que se debe configurar en Wompi."""
        from django.urls import reverse
        contexto = {"config": config, "form": form, "webhook_url": self.request.build_absolute_uri(
            reverse("wompi_webhook_negocio", args=[self.request.empresa.pk]))}
        return render(self.request, self.template_name, contexto, status=status)


class VerificarPagosView(PagosBaseView):
    """Verifica en Wompi las llaves del negocio (máximo una vez cada pocos segundos). Ruta:
    `/panel/negocio/pagos/verificar/` («negocio_pagos_verificar»). Permiso: `pagos.configurar`.
    """
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        """Valida las llaves contra la API de Wompi respetando cooldown y consistencia de revisión."""
        config = self.config_o_aviso()
        if config is None:
            return redirect("negocio_pagos")
        ahora = timezone.now()
        limite = ahora - timedelta(seconds=SEGUNDOS_ENTRE_VERIFICACIONES)
        # UPDATE condicional: dos clics seguidos no disparan dos consultas a Wompi
        turno = ConfiguracionPagos.objects.filter(pk=config.pk).exclude(
            ultimo_intento_verificacion__gt=limite
        ).update(ultimo_intento_verificacion=ahora)
        if not turno:
            messages.warning(request, f"Espera {SEGUNDOS_ENTRE_VERIFICACIONES} segundos antes de verificar otra vez.")
            return redirect("negocio_pagos")
        try:
            resultado = verificar_llaves(config)
        except SecretoIlegible:
            messages.error(request, "No pudimos leer tus llaves. Revisa la clave de cifrado o vuelve a guardarlas.")
            return redirect("negocio_pagos")
        with transaction.atomic():
            bloquear_negocio(request)
            # Solo persiste el resultado si nadie modificó las llaves ni lanzó otra verificación mientras consultábamos a Wompi
            actual = ConfiguracionPagos.objects.filter(pk=config.pk, revision=config.revision,
                                                       ultimo_intento_verificacion=ahora)
            if not actual.exists():
                messages.warning(request, "La configuración cambió o hay una verificación más reciente. Verifica el estado actual.")
                return redirect("negocio_pagos")
            if resultado.ok:
                actual.update(verificada_en=ahora, comercio_verificado=resultado.comercio)
            else:
                actual.update(verificada_en=None, activa=False)
            auditar(request, "verificar_ok" if resultado.ok else "verificar_error")
        if resultado.ok:
            nombre = f" «{resultado.comercio}»" if resultado.comercio else ""
            messages.success(request, f"¡Conectado! Wompi reconoce tus llaves del comercio{nombre}.")
        else:
            for error in resultado.errores:
                messages.error(request, error)
        return redirect("negocio_pagos")


class ActivarPagosView(PagosBaseView):
    """Activa o pausa los cobros en línea del negocio (solo con llaves verificadas). Ruta:
    `/panel/negocio/pagos/activar/` («negocio_pagos_activar»). Permiso: `pagos.configurar`.
    """
    http_method_names = ["post"]

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        """Habilita o pausa el cobro con la cuenta propia de Wompi si las llaves están verificadas."""
        bloquear_negocio(request)
        config = self.config_o_aviso()
        if config is None:
            return redirect("negocio_pagos")
        activar = request.POST.get("activa") == "1"
        if activar and config.verificada_en is None:
            messages.error(request, "Verifica tus llaves con Wompi antes de activar los cobros.")
            return redirect("negocio_pagos")
        ConfiguracionPagos.objects.filter(pk=config.pk).update(activa=activar, actualizada_por=request.user)
        auditar(request, "activar" if activar else "pausar")
        if activar:
            messages.success(request, "Cobros en línea activados con tu cuenta de Wompi.")
        else:
            messages.info(request, "Pausaste los cobros en línea de tu cuenta de Wompi.")
        return redirect("negocio_pagos")


class EliminarPagosView(PagosBaseView):
    """Eliminación lógica: desactiva sin borrar. Ruta: `/panel/negocio/pagos/borrar/` («negocio_pagos_eliminar»).
    Permiso: `pagos.configurar`.
    """
    http_method_names = ["post"]

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        """Elimina la configuración de llaves de Wompi del negocio y registra la auditoría."""
        bloquear_negocio(request)
        borrados, _ = ConfiguracionPagos.objects.de_empresa(request.empresa).delete()
        if borrados:
            auditar(request, "eliminar")
            messages.info(request, "Borramos tus llaves de Wompi de Intersoft.")
        return redirect("negocio_pagos")
