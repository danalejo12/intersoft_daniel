"""Formularios públicos del marketplace: registro de compradores y negocios, datos de envío y opiniones."""
from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm, UserCreationForm
from django.core.validators import RegexValidator
from django.db.models import Q
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from .campos import Departamento, campo_formulario
from .models import Cliente, Comentario, Empresa
from .validadores import (
    LongitudContrasenaValidator,
    atributos_contrasena,
    validar_ciudad,
    validar_correo_registro,
    validar_direccion,
    validar_documento,
    numero_base_nit,
    validar_nit,
    validar_nombre_negocio,
    validar_nombre_completo,
    validar_nombre_persona,
    validar_texto_util,
)

Usuario = get_user_model()



class RegistroCompradorForm(UserCreationForm):
    """Formulario de usuario. Campos: first_name, last_name, email, password1, password2."""
    first_name = campo_formulario("nombre_persona", label=_("Nombres"))
    last_name = campo_formulario("nombre_persona", label=_("Apellidos"))
    # Máximo 80 (LIMITES["correo"]): cabe en username, que admite 150
    email = campo_formulario("correo", label=_("Correo electrónico"))
    # Ley 1581 art. 9: autorización previa, expresa e informada. Nunca viene marcada por defecto.
    acepta_datos = forms.BooleanField(
        label=_("Autorizo el tratamiento de mis datos personales según la Política de tratamiento de datos."),
        error_messages={"required": _("Para crear la cuenta debes autorizar el tratamiento de tus datos.")},
    )
    mayor_edad = forms.BooleanField(
        label=_("Declaro que soy mayor de 18 años."),
        error_messages={"required": _("Solo personas mayores de edad pueden crear una cuenta.")},
    )

    class Meta(UserCreationForm.Meta):
        model = Usuario
        fields = ["first_name", "last_name", "email"]

    def __init__(self, *args, **kwargs):
        """Aplica el mínimo y el máximo de la contraseña (LIMITE_CONTRASENA) en el HTML y en cada campo.

        El validador de settings ya los revisa, pero Django lo corre solo sobre password2; el validador del campo
        marca el error también en password1 y frena una contraseña enorme antes de calcular el hash."""
        super().__init__(*args, **kwargs)
        for campo in ("password1", "password2"):
            if campo in self.fields:
                self.fields[campo].validators.append(LongitudContrasenaValidator().validate)
                self.fields[campo].widget.attrs.update(atributos_contrasena())

    def clean_first_name(self):
        """Valida que los nombres solo contengan caracteres reales de persona."""
        return validar_nombre_persona(self.cleaned_data["first_name"])

    def clean_last_name(self):
        """Valida que los apellidos solo contengan caracteres reales de persona."""
        return validar_nombre_persona(self.cleaned_data["last_name"])

    def clean_email(self):
        """Normaliza el correo y valida que no esté registrado ni como email ni como username."""
        correo = validar_correo_registro(self.cleaned_data["email"])
        # Se revisa también username porque una cuenta creada con otro método puede tener este valor
        if Usuario.objects.filter(email__iexact=correo).exists() or Usuario.objects.filter(username__iexact=correo).exists():
            raise forms.ValidationError(_("Ya existe una cuenta con este correo."))
        return correo

    def save(self, commit=True):
        """Sincroniza el username con el correo electrónico antes de guardar el usuario."""
        self.instance.username = self.cleaned_data["email"]
        # Los correos (por ejemplo, recuperar la contraseña) se le escriben en el idioma con el que se registró
        idioma = translation.get_language()
        if idioma in dict(settings.LANGUAGES):
            self.instance.idioma = idioma
        return super().save(commit=commit)


class RegistroNegocioForm(forms.ModelForm):
    """Formulario de empresa. Campos: nombre, nit, email, telefono, direccion."""
    class Meta:
        model = Empresa
        # slug, plan y activa los decide el servidor
        fields = ["nombre", "nit", "email", "telefono", "direccion"]
        labels = {
            "nombre": _("Nombre del negocio"),
            "nit": _("NIT"),
            "email": _("Correo del negocio"),
            "telefono": _("Teléfono"),
            "direccion": _("Dirección de notificaciones"),
        }
        error_messages = {"nit": {"unique": _("Ya existe un negocio registrado con este NIT.")}}

    def __init__(self, *args, **kwargs):
        """Marca como obligatorios los datos legales de contacto exigidos al vendedor."""
        super().__init__(*args, **kwargs)
        hacer_obligatorios_datos_legales(self)

    def clean_nombre(self):
        """Valida que el nombre del negocio use solo letras, números y signos comerciales permitidos."""
        return validar_nombre_negocio(self.cleaned_data["nombre"])

    def clean_nit(self):
        """Valida el NIT, lo deja completo con su dígito de verificación y rechaza duplicados por número base:
        un negocio guardado antes como «900123456» y uno nuevo «900123456-8» son el mismo NIT, aunque la
        restricción unique de la base de datos solo compara el texto exacto."""
        nit = validar_nit(self.cleaned_data["nit"])
        base = numero_base_nit(nit)
        duplicado = Empresa.objects.filter(Q(nit=base) | Q(nit__startswith=f"{base}-")).exclude(pk=self.instance.pk)
        if duplicado.exists():
            raise forms.ValidationError(_("Ya existe un negocio registrado con este NIT."), code="unique")
        return nit

    def clean_direccion(self):
        """Valida la dirección legal de notificaciones del negocio."""
        return validar_direccion(self.cleaned_data["direccion"])


def hacer_obligatorios_datos_legales(form):
    """Ley 1480, art. 53: el comprador debe poder identificar y contactar al vendedor."""
    form.fields["direccion"].required = True
    form.fields["direccion"].help_text = _("Donde el negocio recibe notificaciones. La verán tus compradores.")
    form.fields["telefono"].required = True
    form.fields["telefono"].validators.append(
        RegexValidator(r"^\+?[0-9\s-]{7,20}$", _("Escribe un teléfono válido, por ejemplo 601 234 5678."))
    )


class DatosEnvioForm(forms.Form):
    """Formulario. Campos: nombre, tipo_documento, numero_documento, email, telefono, departamento, ciudad,
    direccion….
    """
    nombre = campo_formulario(
        "nombre_completo", label=_("Nombre completo"), widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    tipo_documento = forms.ChoiceField(label=_("Tipo de documento"), choices=Cliente.TipoDocumento.choices)
    # El formato según el tipo (CC, CE, PP o NIT) lo valida clean() con validar_documento
    numero_documento = campo_formulario(
        "documento", label=_("Número de documento"), help_text=_("Lo necesitamos para tu factura."),
    )
    email = campo_formulario(
        "correo", label=_("Correo electrónico"),
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    telefono = campo_formulario(
        "telefono", label=_("Celular"),
        help_text=_("Para avisarte cuando tu pedido vaya en camino."),
        widget=forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
    )
    departamento = forms.ChoiceField(
        label=_("Departamento"),
        choices=[("", _("Elige tu departamento")), *Departamento.choices],
    )
    ciudad = campo_formulario(
        "ciudad", label=_("Ciudad o municipio"),
        widget=forms.TextInput(attrs={"autocomplete": "address-level2"}),
    )
    direccion = campo_formulario(
        "direccion", label=_("Dirección"),
        widget=forms.TextInput(attrs={"autocomplete": "street-address", "placeholder": "Calle 10 # 20-30"}),
    )
    indicaciones = campo_formulario(
        "texto", label=_("Indicaciones de entrega (opcional)"), required=False,
        widget=forms.TextInput(attrs={"placeholder": _("Apartamento, torre, barrio o una referencia")}),
    )

    def clean_nombre(self):
        """Valida el nombre completo de quien recibe (nombres y apellidos, 5 a 60)."""
        return validar_nombre_completo(self.cleaned_data["nombre"])

    def clean_ciudad(self):
        """Valida el nombre de la ciudad o municipio de entrega."""
        return validar_ciudad(self.cleaned_data["ciudad"])

    def clean_direccion(self):
        """Valida la dirección de entrega con nomenclatura real."""
        return validar_direccion(self.cleaned_data["direccion"])

    def clean_numero_documento(self):
        """Normaliza el número de documento eliminando puntos y espacios."""
        return self.cleaned_data["numero_documento"].replace(".", "").replace(" ", "")

    def clean(self):
        """Valida el número de documento según el tipo elegido (CC, CE, NIT o PP)."""
        datos = super().clean()
        tipo = datos.get("tipo_documento")
        numero = datos.get("numero_documento")
        if tipo and numero:
            try:
                datos["numero_documento"] = validar_documento(tipo, numero)
            except forms.ValidationError as exc:
                self.add_error("numero_documento", exc)
        return datos


class ComentarioForm(forms.ModelForm):
    """Formulario de comentario. Campos: calificacion, texto."""
    class Meta:
        model = Comentario
        fields = ["calificacion", "texto"]
        error_messages = {
            "calificacion": {"required": _("Elige de 1 a 5 estrellas."), "invalid": _("Elige de 1 a 5 estrellas.")},
            "texto": {"required": _("Cuéntanos un poco más en tu comentario.")},
        }

    def clean_texto(self):
        """Rechaza reseñas vacías o de relleno repetitivo."""
        return validar_texto_util(self.cleaned_data["texto"], min_caracteres=3)


class RecuperarContrasenaForm(PasswordResetForm):
    """Recuperar la contraseña: el correo (asunto y cuerpo) va en el idioma preferido del usuario que lo recibe, no
    en el de quien llena el formulario. Si el usuario no tiene un idioma válido, se usa el idioma por defecto."""

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        """Renderiza y envía el correo dentro de translation.override con el idioma del destinatario."""
        idioma = getattr(context.get("user"), "idioma", "")
        if idioma not in dict(settings.LANGUAGES):
            idioma = settings.LANGUAGE_CODE
        with translation.override(idioma):
            super().send_mail(subject_template_name, email_template_name, context, from_email, to_email,
                              html_email_template_name=html_email_template_name)


class NuevaContrasenaForm(SetPasswordForm):
    """Elegir una nueva contraseña desde el enlace de recuperación, con minlength y maxlength en el HTML."""

    def __init__(self, *args, **kwargs):
        """Agrega a los dos campos el mínimo y el máximo de LIMITE_CONTRASENA."""
        super().__init__(*args, **kwargs)
        for campo in ("new_password1", "new_password2"):
            self.fields[campo].widget.attrs.update(atributos_contrasena())
        self.fields["new_password1"].widget.attrs["autofocus"] = True
