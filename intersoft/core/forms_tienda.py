"""Formularios públicos del marketplace: registro de compradores y negocios, datos de envío y opiniones."""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.validators import RegexValidator

from .models import Cliente, Comentario, Empresa
from .validadores import (
    LETRA,
    validar_direccion,
    validar_documento,
    validar_nombre_persona,
    validar_usuario_del_correo,
)

Usuario = get_user_model()

DEPARTAMENTOS = [
    "Amazonas", "Antioquia", "Arauca", "Atlántico", "Bogotá D.C.", "Bolívar", "Boyacá", "Caldas",
    "Caquetá", "Casanare", "Cauca", "Cesar", "Chocó", "Córdoba", "Cundinamarca", "Guainía",
    "Guaviare", "Huila", "La Guajira", "Magdalena", "Meta", "Nariño", "Norte de Santander",
    "Putumayo", "Quindío", "Risaralda", "San Andrés y Providencia", "Santander", "Sucre",
    "Tolima", "Valle del Cauca", "Vaupés", "Vichada",
]


class RegistroCompradorForm(UserCreationForm):
    """Formulario de usuario. Campos: first_name, last_name, email, password1, password2."""
    first_name = forms.CharField(label="Nombres", max_length=150, validators=[validar_nombre_persona])
    last_name = forms.CharField(label="Apellidos", max_length=150, validators=[validar_nombre_persona])
    # 150 y no 254: el correo también se guarda como username, que admite 150
    email = forms.EmailField(label="Correo electrónico", max_length=150, validators=[validar_usuario_del_correo])
    # Ley 1581 art. 9: autorización previa, expresa e informada. Nunca viene marcada por defecto.
    acepta_datos = forms.BooleanField(
        label="Autorizo el tratamiento de mis datos personales según la Política de tratamiento de datos.",
        error_messages={"required": "Para crear la cuenta debes autorizar el tratamiento de tus datos."},
    )
    mayor_edad = forms.BooleanField(
        label="Declaro que soy mayor de 18 años.",
        error_messages={"required": "Solo personas mayores de edad pueden crear una cuenta."},
    )

    class Meta(UserCreationForm.Meta):
        model = Usuario
        fields = ["first_name", "last_name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo_clave in ("password1", "password2"):
            if campo_clave in self.fields:
                self.fields[campo_clave].max_length = 128
                self.fields[campo_clave].widget.attrs["maxlength"] = 128

    def clean_email(self):
        correo = self.cleaned_data["email"].lower()
        # Se revisa también username porque una cuenta creada con otro método puede tener este valor
        if Usuario.objects.filter(email__iexact=correo).exists() or Usuario.objects.filter(username__iexact=correo).exists():
            raise forms.ValidationError("Ya existe una cuenta con este correo.")
        return correo

    def save(self, commit=True):
        self.instance.username = self.cleaned_data["email"]
        return super().save(commit=commit)


class RegistroNegocioForm(forms.ModelForm):
    """Formulario de empresa. Campos: nombre, nit, email, telefono, direccion."""
    class Meta:
        model = Empresa
        # slug, plan y activa los decide el servidor
        fields = ["nombre", "nit", "email", "telefono", "direccion"]
        labels = {
            "nombre": "Nombre del negocio",
            "nit": "NIT",
            "email": "Correo del negocio",
            "telefono": "Teléfono",
            "direccion": "Dirección de notificaciones",
        }
        error_messages = {"nit": {"unique": "Ya existe un negocio registrado con este NIT."}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        hacer_obligatorios_datos_legales(self)

    def clean_nit(self):
        return self.cleaned_data["nit"].replace(".", "").replace(" ", "")


def hacer_obligatorios_datos_legales(form):
    """Ley 1480, art. 53: el comprador debe poder identificar y contactar al vendedor."""
    form.fields["direccion"].required = True
    form.fields["direccion"].help_text = "Donde el negocio recibe notificaciones. La verán tus compradores."
    form.fields["telefono"].required = True
    form.fields["telefono"].validators.append(
        RegexValidator(r"^\+?[0-9\s-]{7,20}$", "Escribe un teléfono válido, por ejemplo 601 234 5678.")
    )


class DatosEnvioForm(forms.Form):
    """Formulario. Campos: nombre, tipo_documento, numero_documento, email, telefono, departamento, ciudad,
    direccion….
    """
    nombre = forms.CharField(
        label="Nombre completo", max_length=150, validators=[validar_nombre_persona],
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    tipo_documento = forms.ChoiceField(label="Tipo de documento", choices=Cliente.TipoDocumento.choices)
    numero_documento = forms.CharField(
        label="Número de documento", max_length=20,
        help_text="Lo necesitamos para tu factura.",
        validators=[RegexValidator(r"^[0-9A-Za-z.\s-]+$", "Escribe solo números y letras.")],
    )
    email = forms.EmailField(
        label="Correo electrónico", max_length=150,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    telefono = forms.CharField(
        label="Celular", max_length=20,
        help_text="Para avisarte cuando tu pedido vaya en camino.",
        validators=[RegexValidator(r"^\+?[0-9\s-]{7,20}$", "Escribe un número válido, por ejemplo 300 123 4567.")],
        widget=forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
    )
    departamento = forms.ChoiceField(
        label="Departamento",
        choices=[("", "Elige tu departamento")] + [(d, d) for d in DEPARTAMENTOS],
    )
    ciudad = forms.CharField(
        label="Ciudad o municipio", max_length=80,
        widget=forms.TextInput(attrs={"autocomplete": "address-level2"}),
    )
    direccion = forms.CharField(
        label="Dirección", max_length=200, validators=[validar_direccion],
        widget=forms.TextInput(attrs={"autocomplete": "street-address", "placeholder": "Calle 10 # 20-30"}),
    )
    indicaciones = forms.CharField(
        label="Indicaciones de entrega (opcional)", max_length=200, required=False,
        widget=forms.TextInput(attrs={"placeholder": "Apartamento, torre, barrio o una referencia"}),
    )

    def clean_numero_documento(self):
        return self.cleaned_data["numero_documento"].replace(".", "").replace(" ", "")

    def clean_ciudad(self):
        ciudad = (self.cleaned_data.get("ciudad") or "").strip()
        if not LETRA.search(ciudad):
            raise forms.ValidationError("Escribe un municipio o ciudad válida.")
        return ciudad

    def clean(self):
        datos = super().clean()
        tipo = datos.get("tipo_documento")
        numero = datos.get("numero_documento")
        if tipo and numero:
            try:
                validar_documento(tipo, numero)
            except forms.ValidationError as error:
                self.add_error("numero_documento", error)
        return datos


class ComentarioForm(forms.ModelForm):
    """Formulario de comentario. Campos: calificacion, texto."""
    class Meta:
        model = Comentario
        fields = ["calificacion", "texto"]
        error_messages = {
            "calificacion": {"required": "Elige de 1 a 5 estrellas.", "invalid": "Elige de 1 a 5 estrellas."},
            "texto": {"required": "Cuéntanos un poco más en tu comentario."},
        }
