"""Formularios de protección de datos: autorización y solicitudes del titular."""
from django import forms

from .models import SolicitudDatos


class AutorizacionForm(forms.Form):
    """Aceptación expresa de la política vigente. Las casillas nunca vienen marcadas."""

    acepta_datos = forms.BooleanField(
        label="Autorizo el tratamiento de mis datos personales para las finalidades descritas.",
        error_messages={"required": "Debes marcar la autorización para seguir usando tu cuenta."},
    )
    mayor_edad = forms.BooleanField(
        label="Declaro que soy mayor de 18 años.",
        error_messages={"required": "Solo personas mayores de edad pueden usar una cuenta."},
    )


class SolicitudDatosForm(forms.ModelForm):
    """Radicación de una consulta o reclamo sobre los datos personales del titular."""

    detalle = forms.CharField(
        label="Cuéntanos los detalles (opcional)",
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3, "maxlength": 2000}),
    )

    class Meta:
        model = SolicitudDatos
        fields = ["tipo", "detalle"]
        labels = {"tipo": "¿Qué necesitas?"}

    def __init__(self, *args, **kwargs):
        """Agrega un marcador inicial vacío al selector de tipo de solicitud."""
        super().__init__(*args, **kwargs)
        self.fields["tipo"].choices = [("", "Selecciona una opción")] + list(SolicitudDatos.Tipo.choices)

    def clean_detalle(self):
        """Limita en servidor el detalle de la solicitud a 2.000 caracteres."""
        detalle = (self.cleaned_data.get("detalle") or "").strip()
        if len(detalle) > 2000:
            raise forms.ValidationError("El detalle no puede superar los 2.000 caracteres.")
        return detalle


class RespuestaSolicitudForm(forms.Form):
    """Respuesta del equipo al titular desde la consola de plataforma."""

    respuesta = forms.CharField(
        label="Respuesta para el titular",
        widget=forms.Textarea(attrs={"rows": 5, "minlength": "5", "maxlength": "4000"}),
        max_length=4000,
    )
