"""Validadores de datos de entrada compartidos para modelos, formularios, registro, panel e importaciones."""
import re
import unicodedata

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator, URLValidator

LETRA_O_NUMERO = re.compile(r"[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
LETRA = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
DIGITO = re.compile(r"\d")

# 1. Nombres y apellidos de persona (contrato de pruebas de caja negra: solo letras y espacios)
REGEX_NOMBRE_PERSONA = re.compile(r"^[^\W\d_]+(?: +[^\W\d_]+)*$")

# Ciudades reales (ej. Bogotá D.C., San José del Guaviare)
REGEX_CIUDAD = re.compile(
    r"^[A-Za-zÀ-ÖØ-öø-ÿ]+(?:(?:\.\s|[ '\u2019.-])[A-Za-zÀ-ÖØ-öø-ÿ]+)*\.?$"
)

def validar_nombre_general(valor):
    """Nombres de empresas, productos, categorías, bodegas, roles, etc.: letras, números y espacios, con los
    signos propios de un nombre legal o comercial (. , & - ( ) / % +, p. ej. «Ferretería López S.A.S.»).
    Debe empezar por letra o número y tener al menos una letra. Rechaza @ = * # _ $ ! y similares."""
    texto = (valor or "").strip()
    if not re.fullmatch(r"[^\W_](?:[^\W_]|[ .,&()/%+-])*", texto) or not LETRA.search(texto):
        raise ValidationError("Usa solo letras, números, espacios y . , & - ( ) / % + (sin @ = * # _ ni otros "
                              "símbolos), empezando por una letra o un número.", code="nombre_invalido")


# Teléfono: números, espacios y guiones, con + solo al inicio (7 a 20 caracteres)
validar_telefono = RegexValidator(
    r"^\+?[0-9\s-]{7,20}$", "Escribe un teléfono válido, por ejemplo 601 234 5678.", code="telefono_invalido",
)

# Documento de identidad según su tipo (clientes)
FORMATOS_DOCUMENTO = {
    "CC": (r"\d{3,12}", "La cédula de ciudadanía solo lleva números (entre 3 y 12)."),
    "CE": (r"\d{3,15}", "La cédula de extranjería solo lleva números (entre 3 y 15)."),
    "PP": (r"[0-9A-Za-z]{5,20}", "El pasaporte solo lleva letras y números (entre 5 y 20)."),
    "NIT": (r"\d{5,15}(?:-\d)?", "El NIT solo lleva números y, si quieres, el dígito de verificación con guion "
                                "(por ejemplo 900123456-7)."),
}


def validar_documento(tipo, numero):
    """Valida el número de documento según su tipo. Lanza ValidationError con el formato esperado."""
    formato = FORMATOS_DOCUMENTO.get(tipo)
    if formato and not re.fullmatch(formato[0], numero or ""):
        raise ValidationError(formato[1], code="documento_invalido")


# 2. Nombres comerciales reales (Colombia y global): letras, números, espacios, -, ., &, ', ,
REGEX_NOMBRE_NEGOCIO = re.compile(
    r"^[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:(?:\s*&\s*|[.,]\s+|[ '\u2019.&,-])[A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*\.?$"
)

# 3. NIT colombiano: solo dígitos, con separadores opcionales (puntos, espacios) y guion de DV
REGEX_NIT_COLOMBIA = re.compile(r"^[0-9]+(?:[.\s-][0-9]+)*$")

# 4. Documentos por tipo (tras quitar puntos y espacios)
REGEX_SOLO_DIGITOS = re.compile(r"^[0-9]{1,20}$")
REGEX_PASAPORTE = re.compile(r"^[0-9A-Za-z-]{1,20}$")

# 5. Códigos comerciales (SKU de producto y cupones: ej. SKU-001, TOR-3.5, A.1/2, PROMO_15)
REGEX_CODIGO_COMERCIAL = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{0,39}$")

# 6. Direcciones con nomenclatura real colombiana (Calle 10 # 20-30 Apto 402, Torre B)
REGEX_DIRECCION = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ0-9\s#.,°ºª/()'\u2019-]+$")

# 7. Número de guía de transportadora
REGEX_NUMERO_GUIA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,79}$")

# 8. Dominios con errores de escritura frecuentes y dominios reservados/locales
TYPOS_DOMINIO_CORREO = {
    "gmial.com": "gmail.com",
    "gmal.com": "gmail.com",
    "gamil.com": "gmail.com",
    "gnail.com": "gmail.com",
    "gmail.co": "gmail.com",
    "hotmial.com": "hotmail.com",
    "hotmal.com": "hotmail.com",
    "hotnail.com": "hotmail.com",
    "outlok.com": "outlook.com",
    "outllok.com": "outlook.com",
    "yaho.com": "yahoo.com",
    "yhoo.com": "yahoo.com",
}
DOMINIOS_BLOQUEADOS = {"localhost", "local", "invalid", "test"}
PREFIJOS_FORMULA = ("=", "+", "-", "@", "\t", "\r")

# Validadores de modelo de origin/main (mantenidos por compatibilidad con migraciones y modelos)
validar_nit = RegexValidator(
    r"^(?=.*\d)[0-9A-Za-z.\s-]{1,20}$",
    "El NIT solo puede tener números, letras, guion, puntos y espacios (por ejemplo 900123456-7).",
    code="nit_invalido",
)

validar_codigo_producto = RegexValidator(
    r"^[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ][0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ ._/-]*$",
    "El código solo puede tener letras, números, espacios y - _ . / (por ejemplo P-001).",
    code="codigo_invalido",
)


def exigir_letra_o_numero(valor):
    """Rechaza textos hechos solo de símbolos («=@», «*», «=»): un nombre debe tener al menos una letra o número."""
    if not LETRA_O_NUMERO.search(valor or ""):
        raise ValidationError(
            "Escribe al menos una letra o un número; no puede ser solo símbolos.",
            code="solo_simbolos",
        )


def validar_usuario_del_correo(valor):
    """Máximo 64 caracteres antes de la @ (RFC 5321). El validador de correo de Django no lo revisa."""
    if "@" in (valor or "") and len(valor.rsplit("@", 1)[0]) > 64:
        raise ValidationError(
            "La parte antes de la @ no puede tener más de 64 caracteres.",
            code="correo_usuario_largo",
        )


def validar_nombre_persona(valor):
    """Normaliza espacios y valida que un nombre o apellido use solo caracteres reales de persona."""
    limpio = " ".join((valor or "").strip().split())
    if not limpio:
        return limpio
    if not REGEX_NOMBRE_PERSONA.match(limpio):
        raise ValidationError(
            "Escribe solo letras y espacios, sin números ni caracteres especiales (ej.: María José).",
            code="nombre_persona_invalido",
        )
    return limpio


def validar_nombre_negocio(valor):
    """Normaliza espacios y valida que un nombre comercial use solo letras, números y signos permitidos."""
    limpio = " ".join((valor or "").strip().split())
    if not limpio:
        return limpio
    if not REGEX_NOMBRE_NEGOCIO.match(limpio):
        raise ValidationError(
            "Usa solo letras, números, espacios y signos comerciales válidos como guion, punto, apóstrofe o & "
            "(ej.: mi-empresa, Café & Pan S.A.S.)."
        )
    return limpio


def validar_nit_negocio(valor):
    """Valida el formato del NIT colombiano y lo normaliza quitando puntos y espacios."""
    crudo = (valor or "").strip()
    if not crudo:
        return crudo
    if not REGEX_NIT_COLOMBIA.match(crudo):
        raise ValidationError(
            "Escribe un NIT válido usando solo dígitos, puntos, espacios o guion para el dígito de verificación "
            "(ej.: 900.123.456-7)."
        )
    return crudo.replace(".", "").replace(" ", "")


def validar_documento_por_tipo(tipo_documento, valor):
    """Valida el número de documento según su tipo (CC, CE, NIT o PP) y lo devuelve normalizado."""
    crudo = (valor or "").strip()
    if not crudo:
        return crudo
    if tipo_documento == "NIT":
        return validar_nit_negocio(crudo)
    normalizado = crudo.replace(".", "").replace(" ", "")
    if tipo_documento in ("CC", "CE"):
        if not REGEX_SOLO_DIGITOS.match(normalizado):
            raise ValidationError("Para cédula (CC o CE) escribe solo números, sin letras ni símbolos.")
        return normalizado
    if tipo_documento == "PP":
        if not REGEX_PASAPORTE.match(normalizado):
            raise ValidationError("Para pasaporte escribe solo letras, números o guion.")
        return normalizado.upper()
    if not REGEX_PASAPORTE.match(normalizado):
        raise ValidationError("Escribe solo números, letras o guion en el número de documento.")
    return normalizado


def validar_codigo_comercial(valor, ejemplo="SKU-001"):
    """Normaliza a mayúsculas y valida un código SKU o cupón (solo A-Z, 0-9, punto, guion y guion bajo)."""
    codigo = (valor or "").strip().upper()
    if not codigo:
        return codigo
    if not REGEX_CODIGO_COMERCIAL.match(codigo):
        raise ValidationError(
            f"Usa solo letras, números, punto (.), guion (-) o guion bajo (_) sin espacios (ej.: {ejemplo})."
        )
    return codigo


def validar_ciudad(valor):
    """Valida nombres reales de ciudad o municipio (ej.: Bogotá D.C., San José del Guaviare)."""
    limpio = " ".join((valor or "").strip().split())
    if not limpio:
        return limpio
    if not REGEX_CIUDAD.match(limpio):
        raise ValidationError("Escribe un nombre de ciudad válido usando solo letras, espacios, punto o guion.")
    return limpio


def validar_direccion(valor):
    """Valida una dirección física con nomenclatura colombiana y rechaza código o símbolos inválidos."""
    limpio = " ".join((valor or "").strip().split())
    if not limpio:
        return limpio
    if (
        len(limpio) < 6
        or not LETRA.search(limpio)
        or not DIGITO.search(limpio)
        or not REGEX_DIRECCION.match(limpio)
    ):
        raise ValidationError(
            "Escribe una dirección completa y válida con vía y número (por ejemplo Calle 10 # 5-20).",
            code="direccion_incompleta",
        )
    return limpio


def validar_numero_guia(valor):
    """Valida que el número de guía de envío solo contenga letras, números y guiones."""
    limpio = (valor or "").strip()
    if not limpio:
        return limpio
    if not REGEX_NUMERO_GUIA.match(limpio):
        raise ValidationError("Escribe un número de guía válido usando solo letras, números y guiones (sin espacios).")
    return limpio


def validar_url_segura(valor):
    """Valida que una URL use únicamente esquema http:// o https:// y dominio válido."""
    limpio = (valor or "").strip()
    if not limpio:
        return limpio
    URLValidator(schemes=["http", "https"])(limpio)
    return limpio


def validar_texto_util(valor, min_caracteres=3):
    """Rechaza mensajes de puro relleno, espacios o repetición absurda de un mismo carácter."""
    limpio = (valor or "").strip()
    if not limpio:
        return limpio
    alnum = [c for c in limpio if c.isalnum()]
    if len(alnum) < min_caracteres:
        raise ValidationError(f"Escribe un mensaje más claro (al menos {min_caracteres} caracteres con texto real).")
    if len(alnum) >= 6 and len({c.lower() for c in alnum}) == 1:
        raise ValidationError("El texto parece repetitivo; escribe una descripción real.")
    return limpio


def validar_correo_registro(correo):
    """Valida que el correo de registro no use dominios locales/inválidos ni typos obvios."""
    limpio = (correo or "").strip().lower()
    if not limpio or "@" not in limpio:
        return limpio
    validar_usuario_del_correo(limpio)
    dominio = limpio.rsplit("@", 1)[1]
    if dominio in TYPOS_DOMINIO_CORREO:
        sugerido = TYPOS_DOMINIO_CORREO[dominio]
        raise ValidationError(f"¿Quisiste escribir @{sugerido}? Revisa el dominio de tu correo.")
    partes = dominio.split(".")
    if (
        len(partes) < 2
        or dominio in DOMINIOS_BLOQUEADOS
        or partes[-1] in DOMINIOS_BLOQUEADOS
        or len(partes[-1]) < 2
    ):
        raise ValidationError("Usa un correo electrónico con un dominio real y válido.")
    return limpio


def sanitizar_celda_hoja(valor):
    """Neutraliza prefijos de fórmula (=, +, -, @) al exportar textos a CSV o Excel."""
    if isinstance(valor, str) and valor.lstrip().startswith(PREFIJOS_FORMULA):
        return "'" + valor
    return valor


# ---------- Contraseñas ----------
CONTRASENAS_COMUNES_ES = {
    "contrasena", "contrasenas", "clave", "claves", "miclave", "micontrasena", "secreto", "acceso", "entrar",
    "ingresar", "usuario", "administrador", "admin", "colombia", "bogota", "medellin", "cali", "barranquilla",
    "intersoft", "tienda", "negocio", "empresa", "hola", "holamundo", "teamo", "tequiero", "amor", "amorcito",
    "princesa", "familia", "futbol", "millonarios", "nacional", "america", "junior", "dios", "diosesamor",
    "jesus", "maria", "mama", "papa", "bebe", "estrella", "mariposa", "corazon", "felicidad", "libertad",
    "qwerty", "asdfgh", "zxcvbn", "abcdef", "abc", "password", "pass", "welcome", "bienvenido", "cambiar",
    "cambiame", "nueva", "nuevaclave", "prueba", "pruebas", "test", "demo", "temporal",
}


def _normalizar(texto):
    """Minúsculas y sin tildes, para comparar «Contraseña» con «contrasena»."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sin_tildes.lower()


class ContrasenaSeguraValidator:
    """Complementa los validadores de Django: rechaza contraseñas comunes en español, repetidas y secuencias."""

    SECUENCIAS = ("abcdefghijklmnopqrstuvwxyz", "0123456789", "qwertyuiop", "asdfghjkl", "zxcvbnm")

    def validate(self, password, user=None):
        """Lanza ValidationError si la contraseña es común en español, repetida o una secuencia."""
        texto = _normalizar(password or "")
        base = re.sub(r"[^a-z]", "", texto)
        if texto in CONTRASENAS_COMUNES_ES or (len(base) >= 3 and base in CONTRASENAS_COMUNES_ES):
            raise ValidationError(
                "Esta contraseña es muy común. Usa una combinación que no sea una palabra conocida.",
                code="contrasena_comun_es",
            )
        if len(set(texto)) <= 2:
            raise ValidationError(
                "La contraseña no puede repetir el mismo carácter. Mezcla letras, números y símbolos.",
                code="contrasena_repetida",
            )
        compacta = re.sub(r"[^a-z0-9]", "", texto)
        if len(compacta) >= 6 and any(compacta[:6] in sec or compacta[:6] in sec[::-1] for sec in self.SECUENCIAS):
            raise ValidationError(
                "La contraseña no puede empezar con una secuencia como «abcdef» o «123456».",
                code="contrasena_secuencia",
            )

    def get_help_text(self):
        """Texto de ayuda mostrado al usuario sobre requisitos de contraseña segura."""
        return "No uses palabras comunes, caracteres repetidos ni secuencias como 123456."
