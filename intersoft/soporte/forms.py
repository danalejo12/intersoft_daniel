"""Formularios de soporte, feedback e ideas."""
from django import forms

from .models import ComentarioWidget, EncuestaNPS, ErrorRegistrado, Idea, ReporteProblema


class ReporteProblemaForm(forms.ModelForm):
    """Formulario corto para que el usuario reporte un problema desde el panel."""

    # Se rellena automáticamente desde el frontend o HTTP_REFERER sin mostrarlo como campo editable.
    url = forms.CharField(widget=forms.HiddenInput(), required=False)

    class Meta:
        model = ReporteProblema
        fields = ["url", "descripcion", "captura"]
        labels = {
            "descripcion": "¿Qué pasó?",
            "captura": "Captura de pantalla (opcional, máx. 5 MB)",
        }
        widgets = {
            "descripcion": forms.Textarea(
                attrs={
                    "rows": 4,
                    "minlength": "10",
                    "maxlength": "5000",
                    "placeholder": "Cuéntanos brevemente qué estabas haciendo y qué ocurrió...",
                }
            ),
        }


class ComentarioWidgetForm(forms.ModelForm):
    """Formulario de comentario rápido. Campos: util, comentario, pantalla."""
    class Meta:
        model = ComentarioWidget
        fields = ["util", "comentario", "pantalla"]


class EncuestaNPSForm(forms.ModelForm):
    """Formulario de encuesta NPS. Campos: puntaje, comentario, pantalla."""
    class Meta:
        model = EncuestaNPS
        fields = ["puntaje", "comentario", "pantalla"]


class IdeaForm(forms.ModelForm):
    """Formulario de idea. Campos: titulo, descripcion."""
    class Meta:
        model = Idea
        fields = ["titulo", "descripcion"]
        labels = {
            "titulo": "Título de la idea",
            "descripcion": "¿Qué problema resuelve y cómo debería funcionar?",
        }
        widgets = {
            "titulo": forms.TextInput(attrs={"minlength": "5", "maxlength": "160"}),
            "descripcion": forms.Textarea(attrs={"rows": 3, "minlength": "10", "maxlength": "3000"}),
        }


class ErrorEstadoForm(forms.ModelForm):
    """Formulario de error registrado. Campos: estado, notas_internas."""
    # Usado en la bandeja interna de plataforma para clasificar y documentar errores 500.
    class Meta:
        model = ErrorRegistrado
        fields = ["estado", "notas_internas"]
        widgets = {
            "notas_internas": forms.Textarea(attrs={"rows": 3, "maxlength": "5000"}),
        }


class IdeaEstadoForm(forms.ModelForm):
    """Formulario de idea. Campos: estado."""
    # Usado por el equipo de plataforma para mover propuestas entre estados del roadmap.
    class Meta:
        model = Idea
        fields = ["estado"]
