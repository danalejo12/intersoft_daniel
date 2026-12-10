"""Formularios de PQRS para compradores, negocios (/panel/) e Intersoft (/plataforma/)."""
from django import forms

from core.models import Empresa, Pedido, Usuario
from core.validadores import validar_texto_util

from .models import PQRS, MensajePQRS


class RadicarPQRSCompradorForm(forms.Form):
    """Formulario para que un comprador radique una PQRS (flujo B) en /pqrs/."""

    tipo = forms.ChoiceField(label="Tipo de solicitud", choices=PQRS.Tipo.choices)
    pedido = forms.ModelChoiceField(
        label="Pedido relacionado (opcional)",
        queryset=Pedido.objects.none(),
        required=False,
        empty_label="Sin pedido específico",
    )
    empresa = forms.ModelChoiceField(
        label="Negocio",
        queryset=Empresa.objects.filter(activa=True).order_by("nombre"),
        required=False,
        empty_label="Selecciona un negocio (si no elegiste pedido)",
    )
    asunto = forms.CharField(
        label="Asunto",
        max_length=160,
        widget=forms.TextInput(attrs={"minlength": "3", "maxlength": "160"}),
    )
    descripcion = forms.CharField(
        label="Descripción",
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 4, "minlength": "5", "maxlength": "2000"}),
    )
    adjunto = forms.FileField(
        label="Adjunto (imagen o PDF, máx. 5 MB)",
        required=False,
    )

    def __init__(self, *args, usuario=None, **kwargs):
        """Inicializa el formulario filtrando los pedidos que pertenecen al comprador."""
        super().__init__(*args, **kwargs)
        if usuario is not None:
            self.fields["pedido"].queryset = (
                Pedido.objects.filter(comprador=usuario)
                .select_related("empresa")
                .order_by("-creado_en")
            )

    def clean_asunto(self):
        """Rechaza asuntos vacíos o de puro relleno repetitivo."""
        return validar_texto_util(self.cleaned_data["asunto"], min_caracteres=3)

    def clean_descripcion(self):
        """Rechaza descripciones vacías o de puro relleno repetitivo."""
        return validar_texto_util(self.cleaned_data["descripcion"], min_caracteres=5)

    def clean(self):
        """Deriva la empresa desde el pedido seleccionado o exige elegir un negocio."""
        datos = super().clean()
        pedido = datos.get("pedido")
        empresa = datos.get("empresa")
        # Si el comprador eligió un pedido, se impone su negocio asociado.
        if pedido is not None:
            datos["empresa"] = pedido.empresa
        elif empresa is None:
            self.add_error("empresa", "Selecciona un negocio o un pedido.")
        return datos


class RadicarPQRSNegocioForm(forms.Form):
    """Formulario para que un negocio radique una PQRS hacia Intersoft (flujo A) en /panel/pqrs/."""

    tipo = forms.ChoiceField(label="Tipo de solicitud", choices=PQRS.Tipo.choices)
    prioridad = forms.ChoiceField(
        label="Prioridad",
        choices=PQRS.Prioridad.choices,
        initial=PQRS.Prioridad.MEDIA,
    )
    asunto = forms.CharField(
        label="Asunto",
        max_length=160,
        widget=forms.TextInput(attrs={"minlength": "3", "maxlength": "160"}),
    )
    descripcion = forms.CharField(
        label="Descripción",
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 4, "minlength": "5", "maxlength": "2000"}),
    )
    adjunto = forms.FileField(
        label="Adjunto (imagen o PDF, máx. 5 MB)",
        required=False,
    )

    def clean_asunto(self):
        """Rechaza asuntos vacíos o de puro relleno repetitivo."""
        return validar_texto_util(self.cleaned_data["asunto"], min_caracteres=3)

    def clean_descripcion(self):
        """Rechaza descripciones vacías o de puro relleno repetitivo."""
        return validar_texto_util(self.cleaned_data["descripcion"], min_caracteres=5)


class MensajePQRSForm(forms.ModelForm):
    """Formulario para responder en el hilo de una PQRS."""

    class Meta:
        model = MensajePQRS
        fields = ["texto", "adjunto", "interno"]
        widgets = {
            "texto": forms.Textarea(
                attrs={
                    "rows": 3,
                    "minlength": "3",
                    "maxlength": "5000",
                    "placeholder": "Escribe tu mensaje o respuesta...",
                }
            ),
        }

    def __init__(self, *args, permitir_interno: bool = False, **kwargs):
        """Inicializa el formulario y oculta el campo de nota interna si no está autorizado."""
        super().__init__(*args, **kwargs)
        if not permitir_interno:
            self.fields.pop("interno", None)

    def clean_texto(self):
        """Rechaza respuestas vacías o de puro relleno repetitivo."""
        return validar_texto_util(self.cleaned_data["texto"], min_caracteres=3)


class EncuestaSatisfaccionForm(forms.Form):
    """Encuesta de satisfacción al cerrar una PQRS (1 a 5)."""

    calificacion = forms.TypedChoiceField(
        label="Califica la atención recibida",
        choices=[(i, f"{i} / 5") for i in range(1, 6)],
        coerce=int,
    )
    comentario_satisfaccion = forms.CharField(
        label="Comentario opcional",
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"maxlength": "255"}),
    )


class GestionPQRSPlataformaForm(forms.Form):
    """Formulario para actualizar estado, prioridad y asignación desde /plataforma/pqrs/."""

    estado = forms.ChoiceField(label="Estado", choices=PQRS.Estado.choices)
    prioridad = forms.ChoiceField(label="Prioridad", choices=PQRS.Prioridad.choices)
    asignado_a = forms.ModelChoiceField(
        label="Asignado a",
        queryset=Usuario.objects.filter(is_staff=True, is_active=True).order_by("email"),
        required=False,
        empty_label="Sin asignar",
    )
