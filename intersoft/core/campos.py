"""Campos de texto con sus límites y reglas en un solo lugar (tarea 5 del plan de validación).

En los modelos cada campo queda en una línea:  nombre = campo("nombre_persona")
Eso basta para tener las tres capas con los mismos números de validadores.LIMITES:
- Base de datos: max_length (VARCHAR) y, en los campos críticos, una restricción de longitud mínima
  (ver longitud_minima).
- Django: el validador del tipo y la normalización (espacios, mayúsculas o minúsculas) al validar.
- HTML: formfield() pasa min_length y max_length, y Django escribe minlength y maxlength en el <input>.

Por qué una clase propia y no solo validators=[...]: Django ignora lo que devuelve un validador, así que la
normalización se perdería. Aquí se hace en to_python(), que full_clean() sí guarda en el objeto."""
from django import forms
from django.db import models
from django.db.models.functions import Length
from django.db.models.lookups import GreaterThanOrEqual

from . import validadores as v

LIMITES = v.LIMITES

# Validador de cada tipo. «documento» no tiene uno general: depende del tipo (CC, CE, PP o NIT) y se valida en
# el clean() del modelo o se pasa explícito (validators=[validar_nit]).
VALIDADORES = {
    "nombre_persona": v.validar_nombre_persona,
    "nombre_completo": v.validar_nombre_completo,
    "nombre_negocio": v.validar_nombre_negocio,
    "nombre_general": v.validar_nombre_general,
    "nombre_producto": v.validar_nombre_producto,
    "ciudad": v.validar_ciudad,
    "direccion": v.validar_direccion,
    "telefono": v.validar_telefono,
    "correo": v.validar_correo_registro,
    "documento": None,
    "codigo": v.validar_codigo,
    "guia": v.validar_guia,
    "referencia": v.validar_referencia,
    "texto": v.validar_texto,
    "texto_largo": v.validar_texto_largo,
    "texto_legal": v.validar_texto_legal,
}


def _sin_espacios_extra(valor):
    """Un solo espacio entre palabras y ninguno en los extremos."""
    return " ".join(valor.split())


# Normalización que se guarda. Los textos libres solo se recortan en los extremos: colapsar los espacios
# borraría los saltos de línea de una descripción o de una PQRS.
NORMALIZADORES = {
    "codigo": lambda valor: valor.strip().upper(),
    "correo": lambda valor: valor.strip().lower(),
    "guia": str.strip,
    "documento": lambda valor: valor.replace(" ", "").strip(),
    "texto": str.strip,
    "texto_largo": str.strip,
    "texto_legal": str.strip,
}

# Tipos que por defecto son de varias líneas (TextField, se muestran como <textarea>)
TIPOS_MULTILINEA = {"texto_largo", "texto_legal"}


class _CampoConTipo:
    """Comportamiento común: límites, validador y normalización a partir del tipo de LIMITES."""

    def __init__(self, *args, tipo, **kwargs):
        if tipo not in LIMITES:
            raise ValueError(f"Tipo de campo desconocido: {tipo}. Agrégalo a validadores.LIMITES.")
        self.tipo = tipo
        kwargs.setdefault("max_length", LIMITES[tipo][1])
        if "validators" not in kwargs:
            validador = VALIDADORES.get(tipo)
            kwargs["validators"] = [validador] if validador else []
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        """Las migraciones guardan el tipo para reconstruir el campo igual."""
        nombre, ruta, args, kwargs = super().deconstruct()
        kwargs["tipo"] = self.tipo
        return nombre, ruta, args, kwargs

    def to_python(self, value):
        """Normaliza antes de validar; full_clean() guarda este valor en el objeto."""
        value = super().to_python(value)
        if isinstance(value, str):
            value = NORMALIZADORES.get(self.tipo, _sin_espacios_extra)(value)
        return value

    def formfield(self, **kwargs):
        """El formulario hereda mínimo y máximo: Django escribe minlength y maxlength en el HTML."""
        minimo, maximo = LIMITES[self.tipo]
        return super().formfield(**{"min_length": minimo, "max_length": maximo, **kwargs})


class CampoTexto(_CampoConTipo, models.CharField):
    """Texto de una línea con tipo de LIMITES."""


class CampoTextoLargo(_CampoConTipo, models.TextField):
    """Texto de varias líneas con tipo de LIMITES (el máximo también se valida, aunque la columna sea TEXT)."""


class CampoCorreo(_CampoConTipo, models.EmailField):
    """Correo con tipo «correo»: además del formato de Django, 64 caracteres antes de la @ y dominio real."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("tipo", "correo")
        kwargs.setdefault("validators", [v.validar_usuario_del_correo, v.validar_correo_registro])
        super().__init__(*args, **kwargs)


def campo(tipo, *args, multilinea=None, **kwargs):
    """Fábrica de campos de modelo: campo("nombre_persona"), campo("texto", blank=True).

    `multilinea` fuerza TextField (True) o CharField (False). Por defecto, texto_largo y texto_legal son de varias
    líneas y el resto de una. Se usa en campos «texto» que ya eran TextField, para no cambiar su <textarea>."""
    if tipo == "correo":
        return CampoCorreo(*args, **kwargs)
    if multilinea is None:
        multilinea = tipo in TIPOS_MULTILINEA
    clase = CampoTextoLargo if multilinea else CampoTexto
    return clase(*args, tipo=tipo, **kwargs)


def campo_formulario(tipo, *, required=True, **kwargs):
    """Campo para formularios que no salen de un modelo (registro, pago, equipo), con los mismos límites."""
    minimo, maximo = LIMITES[tipo]
    validador = VALIDADORES.get(tipo)
    kwargs.setdefault("validators", [validador] if validador else [])
    clase = forms.EmailField if tipo == "correo" else forms.CharField
    if tipo in TIPOS_MULTILINEA:
        kwargs.setdefault("widget", forms.Textarea(attrs={"rows": 4}))
    return clase(min_length=minimo, max_length=maximo, required=required, **kwargs)


def longitud_minima(nombre_campo, tipo, prefijo):
    """Restricción de base de datos: el campo tiene al menos el mínimo de LIMITES[tipo] caracteres.
    Se usa solo en campos obligatorios y críticos: protege aunque alguien escriba sin pasar por Django."""
    return models.CheckConstraint(
        condition=GreaterThanOrEqual(Length(nombre_campo), LIMITES[tipo][0]),
        name=f"ck_{prefijo}_{nombre_campo}_min",
    )


class Departamento(models.TextChoices):
    """Los 32 departamentos de Colombia y Bogotá D.C. (lista cerrada: evita «Bogota», «BOGOTÁ» o «Bgta»)."""

    AMAZONAS = "Amazonas", "Amazonas"
    ANTIOQUIA = "Antioquia", "Antioquia"
    ARAUCA = "Arauca", "Arauca"
    ATLANTICO = "Atlántico", "Atlántico"
    BOGOTA = "Bogotá D.C.", "Bogotá D.C."
    BOLIVAR = "Bolívar", "Bolívar"
    BOYACA = "Boyacá", "Boyacá"
    CALDAS = "Caldas", "Caldas"
    CAQUETA = "Caquetá", "Caquetá"
    CASANARE = "Casanare", "Casanare"
    CAUCA = "Cauca", "Cauca"
    CESAR = "Cesar", "Cesar"
    CHOCO = "Chocó", "Chocó"
    CORDOBA = "Córdoba", "Córdoba"
    CUNDINAMARCA = "Cundinamarca", "Cundinamarca"
    GUAINIA = "Guainía", "Guainía"
    GUAVIARE = "Guaviare", "Guaviare"
    HUILA = "Huila", "Huila"
    LA_GUAJIRA = "La Guajira", "La Guajira"
    MAGDALENA = "Magdalena", "Magdalena"
    META = "Meta", "Meta"
    NARINO = "Nariño", "Nariño"
    NORTE_DE_SANTANDER = "Norte de Santander", "Norte de Santander"
    PUTUMAYO = "Putumayo", "Putumayo"
    QUINDIO = "Quindío", "Quindío"
    RISARALDA = "Risaralda", "Risaralda"
    SAN_ANDRES = ("Archipiélago de San Andrés, Providencia y Santa Catalina",
                  "Archipiélago de San Andrés, Providencia y Santa Catalina")
    SANTANDER = "Santander", "Santander"
    SUCRE = "Sucre", "Sucre"
    TOLIMA = "Tolima", "Tolima"
    VALLE_DEL_CAUCA = "Valle del Cauca", "Valle del Cauca"
    VAUPES = "Vaupés", "Vaupés"
    VICHADA = "Vichada", "Vichada"
