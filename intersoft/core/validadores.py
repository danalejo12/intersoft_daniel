"""Validadores de datos de entrada: una sola función por regla, compartida por modelos, formularios, registro,
panel e importaciones.

Convención: cada validador recibe el texto, lo normaliza (espacios, mayúsculas) y devuelve el valor limpio, o
lanza ValidationError con un `code`. Los formularios usan el valor devuelto. En `validators=[...]` de un modelo
Django ignora ese valor: por eso la normalización también se hace en el campo (core/campos.py).

Las migraciones citan por ruta algunas funciones (validar_nombre_general, validar_nombre_persona,
validar_direccion, validar_usuario_del_correo y exigir_letra_o_numero). No se pueden renombrar ni borrar sin
romperlas; si una regla cambia de nombre, la antigua queda como alias."""
import re
import unicodedata

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.utils.translation import gettext_lazy as _

# ---------- Límites de longitud: única fuente de verdad ----------
# (mínimo, máximo) en caracteres, medidos sobre el texto YA normalizado (sin espacios repetidos).
# Los usan los validadores, los campos de core/campos.py (max_length y minlength/maxlength del HTML) y las
# restricciones de la base de datos. Cambiar un número aquí cambia las tres capas.
LIMITES = {
    "nombre_persona": (2, 25),     # un nombre o un apellido
    "nombre_completo": (5, 60),    # nombres y apellidos en un solo campo (cliente, quien recibe, empleado)
    "nombre_negocio": (2, 50),     # razón social o nombre comercial
    "nombre_general": (2, 40),     # categorías, bodegas, roles, cuentas, servicios, cargos
    "nombre_producto": (3, 80),    # títulos del marketplace: más largos que un nombre general
    "ciudad": (3, 30),
    "direccion": (6, 50),          # la parte extra (apto, torre) va en «indicaciones»
    "telefono": (7, 20),           # con espacios y guiones; los dígitos reales se cuentan aparte (7 a 15)
    "correo": (6, 80),
    "documento": (3, 20),          # límite general; cada tipo (CC, CE, PP, NIT) tiene su rango real
    "codigo": (1, 40),
    "guia": (6, 40),
    "referencia": (2, 60),         # «Factura proveedor 4521»
    "texto": (3, 250),
    "texto_largo": (10, 500),
    "texto_legal": (20, 2000),     # PQRS y solicitudes de datos: la ley exige respuestas de fondo
}


def validar_longitud(valor, tipo):
    """Aplica LIMITES[tipo] al texto ya normalizado. El vacío no se valida aquí: eso lo decide blank del campo
    (un campo opcional vacío es válido; uno obligatorio vacío lo rechaza Django con «Este campo es obligatorio»)."""
    if not valor:
        return valor
    minimo, maximo = LIMITES[tipo]
    largo = len(valor)
    if not minimo <= largo <= maximo:
        raise ValidationError(_("Debe tener entre %(minimo)s y %(maximo)s caracteres (escribiste %(largo)s).")
                              % {"minimo": minimo, "maximo": maximo, "largo": largo},
                              code="longitud_invalida")
    return valor


# ---------- Conjuntos de caracteres ----------
# Un solo alfabeto para todas las reglas: letras latinas con tildes, ñ, ü y ç (À-ÖØ-öø-ÿ es el bloque Latin-1
# sin × ni ÷). Antes cada regla tenía el suyo y una persona podía pasar en un formulario y fallar en otro.
# Deja por fuera otros alfabetos (cirílico, chino…): para Colombia es más seguro que aceptarlo todo.
LETRAS = "A-Za-zÀ-ÖØ-öø-ÿ"
LETRA = re.compile(f"[{LETRAS}]")
LETRA_O_NUMERO = re.compile(f"[{LETRAS}0-9]")
DIGITO = re.compile(r"\d")

# ---------- Expresiones de cada regla ----------
# Persona: solo letras con un espacio entre palabras (el texto ya viene normalizado)
REGEX_NOMBRE_PERSONA = re.compile(f"^[{LETRAS}]+(?: [{LETRAS}]+)*$")
# Nombre comercial: letras, números, espacios y . , & - ' (ej.: Café & Pan S.A.S.)
REGEX_NOMBRE_NEGOCIO = re.compile(f"^[{LETRAS}0-9]+(?:(?:\\s*&\\s*|[.,]\\s+|[ '’.&,-])[{LETRAS}0-9]+)*\\.?$")
# Nombre general (productos, categorías, bodegas, roles): además admite ( ) / % +
REGEX_NOMBRE_GENERAL = re.compile(f"^[{LETRAS}0-9][{LETRAS}0-9 .,&()/%+'-]*$")
# Ciudad o municipio (ej.: Bogotá D.C., San José del Guaviare)
REGEX_CIUDAD = re.compile(f"^[{LETRAS}]+(?:(?:\\.\\s|[ '’.-])[{LETRAS}]+)*\\.?$")
# Dirección con nomenclatura colombiana (Calle 10 # 20-30 Apto 402, Torre B)
REGEX_DIRECCION = re.compile(f"^[{LETRAS}0-9\\s#.,°ºª/()'’-]+$")
# Teléfono: dígitos, espacios y guiones; + solo al inicio. Además se cuentan los dígitos reales: el formato
# solo no basta, porque «-------» o «+ - -» cumplen el patrón y no son un número.
REGEX_TELEFONO = re.compile(r"^\+?[0-9\s-]+$")
DIGITOS_TELEFONO = (7, 15)  # fijo local (7) hasta el máximo internacional E.164 (15)
# Código comercial (SKU, cupones, códigos internos): mayúsculas, números, punto, guion, guion bajo y barra.
# La barra es común en ferreterías y repuestos (TUBO-1/2, LLAVE-3/4).
REGEX_CODIGO = re.compile(r"^[A-Z0-9][A-Z0-9._/-]*$")
# Número de guía de transportadora
REGEX_NUMERO_GUIA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")

# Documento de identidad por tipo, ya sin puntos ni espacios. Rangos reales en Colombia:
# CC 3–10 dígitos (las cédulas antiguas pueden ser cortas) · CE 6–12 dígitos · PP 5–20 letras y números · NIT 6–10 dígitos y dígito de verificación opcional
REGEX_DOCUMENTO = {
    "CC": (re.compile(r"^\d{3,10}$"), _("La cédula de ciudadanía lleva entre 3 y 10 dígitos, sin letras ni símbolos.")),
    "CE": (re.compile(r"^\d{6,12}$"), _("La cédula de extranjería lleva entre 6 y 12 dígitos, sin letras ni símbolos.")),
    "PP": (re.compile(r"^[A-Z0-9]{5,20}$"), _("El pasaporte lleva entre 5 y 20 letras y números, sin símbolos.")),
    "NIT": (re.compile(r"^\d{6,10}(?:-\d)?$"),
            _("El NIT lleva entre 6 y 10 dígitos y, si quieres, el dígito de verificación con guion (ej.: 900123456-7).")),
}

# Pesos de la DIAN para el dígito de verificación del NIT, aplicados desde el último dígito hacia la izquierda
PESOS_NIT_DIAN = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)


def digito_verificacion_nit(numero):
    """Dígito de verificación de un NIT colombiano (módulo 11 de la DIAN). `numero` sin el dígito ni guiones."""
    # strict=False a propósito: el NIT (máx. 10 dígitos) es más corto que la lista de pesos (15)
    suma = sum(int(digito) * peso for digito, peso in zip(reversed(numero), PESOS_NIT_DIAN, strict=False))
    residuo = suma % 11
    return residuo if residuo in (0, 1) else 11 - residuo


# ---------- Correo ----------
# Errores de escritura frecuentes en el dominio y dominios reservados o locales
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
# Exportaciones a hojas de cálculo: estos prefijos convierten un texto en fórmula
PREFIJOS_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _espacios(valor):
    """Quita espacios al inicio y al final y deja uno solo entre palabras."""
    return " ".join((valor or "").split())


# ---------- Nombres ----------
def validar_nombre_persona(valor, tipo="nombre_persona"):
    """Un nombre o un apellido: solo letras y un espacio entre palabras. Devuelve el texto normalizado.
    `tipo` permite reusar la regla con otro límite (nombre_completo)."""
    limpio = validar_longitud(_espacios(valor), tipo)
    if limpio and not REGEX_NOMBRE_PERSONA.match(limpio):
        raise ValidationError(_("El nombre solo puede contener letras y espacios, sin números ni caracteres especiales."),
                              code="nombre_persona_invalido")
    return limpio


def validar_nombre_completo(valor):
    """Nombres y apellidos en un solo campo: mismas reglas que una persona, con límite de 5 a 60 y al menos dos
    palabras (nombre y apellido). El largo solo no alcanza: «Luisa» tiene 5 letras y no es un nombre completo."""
    limpio = validar_nombre_persona(valor, "nombre_completo")
    if limpio and len(limpio.split(" ")) < 2:
        raise ValidationError(_("Escribe el nombre y el apellido (ej.: Luisa Gómez)."), code="nombre_incompleto")
    return limpio


def validar_nombre_negocio(valor):
    """Razón social o nombre comercial: letras, números, espacios y . , & - '."""
    limpio = validar_longitud(_espacios(valor), "nombre_negocio")
    # Al menos una letra, como nombre_general: «123» no identifica a un negocio; «3M» sí
    if limpio and (not REGEX_NOMBRE_NEGOCIO.match(limpio) or not LETRA.search(limpio)):
        raise ValidationError(_("Usa letras (al menos una), números, espacios y los signos . , & - ' "
                                "(ej.: Café & Pan S.A.S.)."),
                              code="nombre_negocio_invalido")
    return limpio


def validar_nombre_general(valor, tipo="nombre_general"):
    """Categorías, bodegas, roles, cuentas, servicios: letras, números, espacios y . , & - ' ( ) / % +, empezando
    por letra o número y con al menos una letra (un nombre como «123» o «=@» no dice nada)."""
    limpio = validar_longitud(_espacios(valor), tipo)
    if limpio and (not REGEX_NOMBRE_GENERAL.match(limpio) or not LETRA.search(limpio)):
        # «%%» y «% {}»: el texto lleva un signo % literal y el catálogo lo trata como formato de Python
        raise ValidationError(_("Usa solo letras, números, espacios y . , & - ( ) / %% +, empezando por una letra o "
                                "un número (sin @ = * # _ ni otros símbolos).") % {}, code="nombre_invalido")
    return limpio


def validar_nombre_producto(valor):
    """Nombre de producto: mismas reglas que un nombre general, con límite de 3 a 80 (títulos del marketplace)."""
    return validar_nombre_general(valor, "nombre_producto")


# Alias: migraciones antiguas citan esta ruta. La regla vigente es validar_nombre_general.
exigir_letra_o_numero = validar_nombre_general


# ---------- Ubicación ----------
def validar_ciudad(valor):
    """Ciudad o municipio: letras, espacios, punto y guion (ej.: Bogotá D.C.)."""
    limpio = validar_longitud(_espacios(valor), "ciudad")
    if limpio and not REGEX_CIUDAD.match(limpio):
        raise ValidationError(_("Escribe un nombre de ciudad válido usando solo letras, espacios, punto o guion."),
                              code="ciudad_invalida")
    return limpio


def validar_direccion(valor):
    """Dirección física con nomenclatura colombiana; debe tener letras y un número (vía y número)."""
    limpio = validar_longitud(_espacios(valor), "direccion")
    if limpio and (not LETRA.search(limpio) or not DIGITO.search(limpio) or not REGEX_DIRECCION.match(limpio)):
        raise ValidationError(_("Escribe una dirección completa con vía y número (ej.: Calle 10 # 5-20)."),
                              code="direccion_incompleta")
    return limpio


# ---------- Contacto ----------
def validar_telefono(valor):
    """Teléfono o celular: dígitos, espacios y guiones, con + solo al inicio."""
    limpio = validar_longitud(_espacios(valor), "telefono")
    if not limpio:
        return limpio
    if not REGEX_TELEFONO.match(limpio):
        raise ValidationError(_("Escribe un teléfono válido, por ejemplo 601 234 5678 o +57 300 123 4567."),
                              code="telefono_invalido")
    digitos = sum(caracter.isdigit() for caracter in limpio)
    minimo, maximo = DIGITOS_TELEFONO
    if not minimo <= digitos <= maximo:
        raise ValidationError(_("El teléfono debe tener entre %(minimo)s y %(maximo)s dígitos (escribiste %(digitos)s).")
                              % {"minimo": minimo, "maximo": maximo, "digitos": digitos},
                              code="telefono_digitos")
    return limpio


def validar_usuario_del_correo(valor):
    """Máximo 64 caracteres antes de la @ (RFC 5321); el validador de correo de Django no lo revisa."""
    if "@" in (valor or "") and len(valor.rsplit("@", 1)[0]) > 64:
        raise ValidationError(_("La parte antes de la @ no puede tener más de 64 caracteres."),
                              code="correo_usuario_largo")
    return valor


def validar_correo_registro(correo):
    """Correo en minúsculas, sin dominios locales o inválidos ni errores de escritura obvios."""
    limpio = validar_longitud((correo or "").strip().lower(), "correo")
    if not limpio or "@" not in limpio:
        return limpio
    validar_usuario_del_correo(limpio)
    dominio = limpio.rsplit("@", 1)[1]
    if dominio in TYPOS_DOMINIO_CORREO:
        raise ValidationError(_("¿Quisiste escribir @%(dominio)s? Revisa el dominio de tu correo.")
                              % {"dominio": TYPOS_DOMINIO_CORREO[dominio]},
                              code="correo_dominio_typo")
    partes = dominio.split(".")
    if len(partes) < 2 or dominio in DOMINIOS_BLOQUEADOS or partes[-1] in DOMINIOS_BLOQUEADOS or len(partes[-1]) < 2:
        raise ValidationError(_("Usa un correo electrónico con un dominio real y válido."), code="correo_dominio_invalido")
    return limpio


# ---------- Documentos ----------
def validar_documento(tipo, valor):
    """Número de documento según su tipo (CC, CE, PP o NIT), devuelto normalizado:
    - Todos: sin puntos ni espacios («1.020.304.050» → «1020304050»).
    - Pasaporte: además sin guiones y en mayúsculas («ab-12345» → «AB12345»). Se normaliza en vez de rechazar,
      igual que los puntos de la cédula: el guion es formato de escritura, no parte del número.
    - NIT: siempre con dígito de verificación. Si lo escriben, se comprueba; si no, se calcula
      («900123456» → «900123456-8»). La facturación electrónica DIAN exige el NIT completo."""
    normalizado = (valor or "").replace(".", "").replace(" ", "").strip()
    if tipo == "PP":
        normalizado = normalizado.replace("-", "").upper()
    normalizado = validar_longitud(normalizado, "documento")
    if not normalizado:
        return normalizado
    regla = REGEX_DOCUMENTO.get(tipo)
    if regla is None:
        raise ValidationError(_("Elige un tipo de documento válido (CC, CE, PP o NIT)."), code="tipo_documento_invalido")
    patron, mensaje = regla
    if not patron.match(normalizado):
        raise ValidationError(mensaje, code="documento_invalido")
    if tipo == "NIT":
        normalizado = _nit_con_digito(normalizado)
    return normalizado


def _nit_con_digito(nit):
    """Devuelve el NIT como «número-dígito»: comprueba el dígito escrito o lo calcula si falta."""
    numero, _guion, digito = nit.partition("-")  # no usar «_»: es la función de traducción
    esperado = digito_verificacion_nit(numero)
    if digito and int(digito) != esperado:
        # Un dígito escrito que no cuadra casi siempre es un número mal digitado: se avisa, no se corrige
        raise ValidationError(_("El dígito de verificación no corresponde a ese NIT (para %(numero)s es %(esperado)s).")
                              % {"numero": numero, "esperado": esperado},
                              code="nit_digito_verificacion")
    return f"{numero}-{esperado}"


def numero_base_nit(nit):
    """Número del NIT sin puntos, espacios ni dígito de verificación: sirve para detectar duplicados entre NIT
    guardados antes (sin dígito) y los nuevos (con dígito)."""
    return (nit or "").replace(".", "").replace(" ", "").partition("-")[0]


def validar_nit(valor):
    """NIT colombiano (de la empresa o de un proveedor): la regla NIT de validar_documento."""
    return validar_documento("NIT", valor)


# ---------- Códigos ----------
def validar_codigo(valor, ejemplo="SKU-001"):
    """SKU, cupones y códigos internos: se pasa a mayúsculas; solo letras, números, punto, guion, guion bajo y
    barra, sin espacios. `ejemplo` personaliza el mensaje (P-001 en productos, PROMO15 en cupones)."""
    codigo = validar_longitud((valor or "").strip().upper(), "codigo")
    if codigo and not REGEX_CODIGO.match(codigo):
        raise ValidationError(_("Usa solo letras, números, punto (.), guion (-), guion bajo (_) o barra (/), sin "
                                "espacios (ej.: %(ejemplo)s).") % {"ejemplo": ejemplo}, code="codigo_invalido")
    return codigo


def validar_numero_guia(valor):
    """Número de guía de envío: letras, números y guiones, sin espacios."""
    limpio = validar_longitud((valor or "").strip(), "guia")
    if limpio and not REGEX_NUMERO_GUIA.match(limpio):
        raise ValidationError(_("Escribe un número de guía válido usando solo letras, números y guiones (sin espacios)."),
                              code="guia_invalida")
    return limpio


# Nombre del tipo «guia» en LIMITES; la regla es la misma función
validar_guia = validar_numero_guia


def validar_referencia(valor):
    """Referencia corta (ej.: «Factura proveedor 4521»): texto libre con al menos una letra o un número."""
    limpio = validar_longitud(_espacios(valor), "referencia")
    if limpio and not LETRA_O_NUMERO.search(limpio):
        raise ValidationError(_("La referencia debe tener al menos una letra o un número."), code="referencia_invalida")
    return limpio


# ---------- Textos y enlaces ----------
def validar_url_segura(valor):
    """URL con esquema http:// o https:// y dominio válido (evita javascript:, data:, etc.)."""
    limpio = (valor or "").strip()
    if limpio:
        URLValidator(schemes=["http", "https"])(limpio)
    return limpio


def validar_texto_util(valor, min_caracteres=3, tipo=None):
    """Texto libre con contenido real: rechaza relleno, solo espacios o un mismo carácter repetido.
    Con `tipo` (texto, texto_largo, texto_legal) también aplica su longitud de LIMITES."""
    limpio = (valor or "").strip()
    if tipo:
        validar_longitud(limpio, tipo)
    if not limpio:
        return limpio
    alnum = [c for c in limpio if c.isalnum()]
    if len(alnum) < min_caracteres:
        raise ValidationError(_("Escribe un mensaje más claro (al menos %(minimo)s caracteres con texto real).")
                              % {"minimo": min_caracteres},
                              code="texto_sin_contenido")
    if len(alnum) >= 6 and len({c.lower() for c in alnum}) == 1:
        raise ValidationError(_("El texto parece repetitivo; escribe una descripción real."), code="texto_repetitivo")
    return limpio


def validar_texto(valor):
    """Texto corto: descripciones, observaciones, conceptos y comentarios (3 a 250)."""
    return validar_texto_util(valor, tipo="texto")


def validar_texto_largo(valor):
    """Texto largo: descripción de producto, ideas, anuncios y observaciones extensas (10 a 500)."""
    return validar_texto_util(valor, tipo="texto_largo")


def validar_texto_legal(valor):
    """PQRS y solicitudes de datos personales (20 a 2.000): la respuesta debe ser de fondo (Ley 1755 y 1581)."""
    return validar_texto_util(valor, tipo="texto_legal")


def sanitizar_celda_hoja(valor):
    """Neutraliza prefijos de fórmula (=, +, -, @) al exportar textos a CSV o Excel (inyección de fórmulas)."""
    if isinstance(valor, str) and valor.lstrip().startswith(PREFIJOS_FORMULA):
        return "'" + valor
    return valor


# ---------- Contraseñas ----------
# Mínimo y máximo de la contraseña en texto plano (lo que escribe el usuario). No va en LIMITES porque no es un
# campo que se guarde: la columna `password` de Usuario guarda el hash («pbkdf2_sha256$...», unos 90 caracteres) y
# por eso conserva sus 128. El máximo también evita contraseñas enormes que vuelven lento el hash.
LIMITE_CONTRASENA = (8, 64)


class LongitudContrasenaValidator:
    """Exige entre LIMITE_CONTRASENA[0] y LIMITE_CONTRASENA[1] caracteres. Reemplaza al MinimumLengthValidator de
    Django para que el mínimo y el máximo salgan de un solo lugar."""

    def validate(self, password, user=None):
        """Lanza ValidationError si la contraseña es más corta o más larga de lo permitido."""
        minimo, maximo = LIMITE_CONTRASENA
        if not minimo <= len(password or "") <= maximo:
            raise ValidationError(
                _("La contraseña debe tener entre %(minimo)s y %(maximo)s caracteres."),
                code="contrasena_longitud",
                params={"minimo": minimo, "maximo": maximo},
            )

    def get_help_text(self):
        """Texto de ayuda con el mínimo y el máximo de caracteres."""
        minimo, maximo = LIMITE_CONTRASENA
        return _("Tu contraseña debe tener entre %(minimo)s y %(maximo)s caracteres.") % {
            "minimo": minimo, "maximo": maximo,
        }


def atributos_contrasena():
    """minlength y maxlength para los <input type="password"> donde se crea o cambia una contraseña."""
    minimo, maximo = LIMITE_CONTRASENA
    return {"minlength": str(minimo), "maxlength": str(maximo)}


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
        # Quita números y símbolos para detectar palabras comunes camufladas (ej. «clave123»)
        base = re.sub(r"[^a-z]", "", texto)
        if texto in CONTRASENAS_COMUNES_ES or (len(base) >= 3 and base in CONTRASENAS_COMUNES_ES):
            raise ValidationError(
                _("Esta contraseña es muy común. Usa una combinación que no sea una palabra conocida."),
                code="contrasena_comun_es",
            )
        if len(set(texto)) <= 2:
            raise ValidationError(
                _("La contraseña no puede repetir el mismo carácter. Mezcla letras, números y símbolos."),
                code="contrasena_repetida",
            )
        # Revisa secuencias directas o invertidas de 6 caracteres en teclado o alfanuméricas
        compacta = re.sub(r"[^a-z0-9]", "", texto)
        if len(compacta) >= 6 and any(compacta[:6] in sec or compacta[:6] in sec[::-1] for sec in self.SECUENCIAS):
            raise ValidationError(
                _("La contraseña no puede empezar con una secuencia como «abcdef» o «123456»."),
                code="contrasena_secuencia",
            )

    def get_help_text(self):
        """Texto de ayuda mostrado al usuario sobre requisitos de contraseña segura."""
        return _("No uses palabras comunes, caracteres repetidos ni secuencias como 123456.")
