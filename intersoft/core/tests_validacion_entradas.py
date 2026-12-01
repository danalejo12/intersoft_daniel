"""Regresión del informe de pruebas de validación de datos de entrada (25 de noviembre de 2026).

Cada clase corresponde a un caso que no cumplía (CP-02, 04, 08, 09, 12, 13, 14 y 15)."""
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase

from .forms import PerfilUsuarioForm, ProductoForm
from .forms_equipo import MiembroCrearForm
from .forms_tienda import RegistroCompradorForm, RegistroNegocioForm
from .models import Empresa, Rol, Usuario

CLAVE = "Clave#Segura2026"


def datos_negocio(**extra):
    """Datos válidos del registro de negocio."""
    return {"nombre": "Pastelería Dulce", "nit": "900123456-8", "email": "", "telefono": "6011234567",
            "direccion": "Calle 10 # 5-20", **extra}


class CP02ApellidosTests(TestCase):
    def test_registro_exige_apellidos(self):
        for apellido in ("", "   "):
            form = RegistroCompradorForm({"first_name": "Ana", "last_name": apellido, "email": "a@x.co",
                                          "password1": CLAVE, "password2": CLAVE, "acepta_datos": "on",
                                          "mayor_edad": "on"})
            self.assertIn("last_name", form.errors)

    def test_crear_miembro_nuevo_exige_nombres_y_apellidos(self):
        empresa = Empresa.objects.create(nombre="Tienda", nit="900000001", slug="tienda")
        rol = Rol.objects.create(empresa=empresa, nombre="Vendedor")
        form = MiembroCrearForm({"email": "nuevo@x.co", "first_name": "", "last_name": " ", "rol": rol.pk,
                                 "password": CLAVE}, empresa=empresa)
        self.assertFalse(form.is_valid())
        self.assertIn("first_name", form.errors)
        self.assertIn("last_name", form.errors)

    def test_perfil_no_deja_borrar_los_apellidos(self):
        usuario = Usuario.objects.create_user(username="u@x.co", email="u@x.co", password=CLAVE, first_name="Ana", last_name="Prueba")
        form = PerfilUsuarioForm({"first_name": "Ana", "last_name": "  "}, instance=usuario)
        self.assertIn("last_name", form.errors)


class CP04ContrasenaTests(SimpleTestCase):
    def test_rechaza_contrasenas_comunes_repetidas_y_secuencias(self):
        for clave in ("contraseña", "Contrasena2026!", "Colombia2026", "intersoft1", "@@@@@@@@", "aaaaaaaa",
                      "abcdefgh1", "12345678", "password", "qwerty123"):
            with self.subTest(clave=clave), self.assertRaises(ValidationError):
                validate_password(clave)

    def test_acepta_una_contrasena_segura(self):
        validate_password("Torta#Fresa-2026")


class CP08CP09CP12EmpresaTests(TestCase):
    def errores(self, **extra):
        """Errores del formulario de registro de negocio con los datos indicados."""
        form = RegistroNegocioForm(datos_negocio(**extra))
        form.is_valid()
        return form.errors

    def test_datos_validos(self):
        self.assertEqual(self.errores(), {})

    def test_nombre_solo_simbolos(self):
        for nombre in ("=@", "***", "="):
            self.assertIn("nombre", self.errores(nombre=nombre))

    def test_nit_con_simbolos(self):
        for nit in ("=", "90012=3456", "abc*"):
            self.assertIn("nit", self.errores(nit=nit))

    def test_nit_con_guion_y_puntos_es_valido(self):
        self.assertNotIn("nit", self.errores(nit="900.123.456-8"))

    def test_direccion_incompleta(self):
        for direccion in ("a", "casa", "123", "=@#$%&"):
            self.assertIn("direccion", self.errores(direccion=direccion))


class CP13CP14CP15ProductoTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Tienda", nit="900000002", slug="tienda-2")

    def errores(self, **extra):
        """Errores del formulario de producto con los datos indicados."""
        datos = {"codigo": "P-001", "nombre": "Torta de fresa", "precio": "10000", "iva_porcentaje": "19",
                 "stock_minimo": "0", "stock_inicial": "0", "descripcion": "", **extra}
        form = ProductoForm(datos, empresa=self.empresa)
        form.instance.empresa = self.empresa
        form.is_valid()
        return form.errors

    def test_datos_validos(self):
        self.assertEqual(self.errores(), {})

    def test_codigo_con_simbolos(self):
        for codigo in ("=", "*", "P*1", "-P1"):
            self.assertIn("codigo", self.errores(codigo=codigo))

    def test_codigos_normales_son_validos(self):
        for codigo in ("LAP-PRO-14", "TEC_01", "A.1-2", "X"):
            self.assertNotIn("codigo", self.errores(codigo=codigo))

    def test_nombre_solo_simbolos(self):
        for nombre in ("=", "*", "=*"):
            self.assertIn("nombre", self.errores(nombre=nombre))

    def test_descripcion_tiene_limite_en_el_navegador_y_en_el_servidor(self):
        form = ProductoForm(empresa=self.empresa)
        # LIMITES["texto_largo"] = (10, 500): el navegador recibe minlength y maxlength
        self.assertEqual(form.fields["descripcion"].widget.attrs.get("maxlength"), "500")
        self.assertIn('maxlength="500"', str(form["descripcion"]))
        self.assertIn('minlength="10"', str(form["descripcion"]))
        self.assertIn("descripcion", self.errores(descripcion=("abcde" * 101)[:501]))
        self.assertNotIn("descripcion", self.errores(descripcion=("abcde" * 100)[:500]))


class NombresDePersonaTests(TestCase):
    """Nombres y apellidos de personas: solo letras y espacios, sin números ni caracteres especiales."""

    INVALIDOS = ("@", "Ana1", "Ana-María", "O'Neil", "Ana_", "=", "Ana.", "*Luis")
    VALIDOS = ("Ana María", "José Ñañez", "Müller")

    def registro(self, nombre, apellido):
        """Formulario de registro con el nombre y apellido indicados."""
        return RegistroCompradorForm({"first_name": nombre, "last_name": apellido, "email": "a@x.co",
                                      "password1": CLAVE, "password2": CLAVE, "acepta_datos": "on",
                                      "mayor_edad": "on"})

    def test_registro_rechaza_caracteres_especiales(self):
        for texto in self.INVALIDOS:
            with self.subTest(texto=texto):
                errores = self.registro(texto, texto).errors
                self.assertIn("first_name", errores)
                self.assertIn("last_name", errores)

    def test_registro_acepta_letras_con_tildes(self):
        for texto in self.VALIDOS:
            with self.subTest(texto=texto):
                self.assertTrue(self.registro(texto, texto).is_valid())

    def test_perfil_y_equipo_rechazan_caracteres_especiales(self):
        usuario = Usuario.objects.create_user(username="u@x.co", email="u@x.co", password=CLAVE, first_name="Ana", last_name="Prueba")
        perfil = PerfilUsuarioForm({"first_name": "Ana@", "last_name": "Ruiz1"}, instance=usuario)
        self.assertIn("first_name", perfil.errors)
        self.assertIn("last_name", perfil.errors)
        empresa = Empresa.objects.create(nombre="Tienda", nit="900000003", slug="tienda-3")
        rol = Rol.objects.create(empresa=empresa, nombre="Vendedor")
        equipo = MiembroCrearForm({"email": "n@x.co", "first_name": "L=uis", "last_name": "Pérez*", "rol": rol.pk,
                                   "password": CLAVE}, empresa=empresa)
        self.assertIn("first_name", equipo.errors)
        self.assertIn("last_name", equipo.errors)

    def test_nombre_del_comprador_al_pagar(self):
        from .forms_tienda import DatosEnvioForm

        self.assertIn("nombre", DatosEnvioForm({"nombre": "Ana @Ruiz"}).errors)
        self.assertNotIn("nombre", DatosEnvioForm({"nombre": "Ana Ruiz"}).errors)


class NombresNoNulosNiVaciosTests(TestCase):
    """Nombres y apellidos not null y not blank, también en la base de datos (no solo en los formularios)."""

    def test_la_base_de_datos_rechaza_nombres_vacios_o_solo_espacios(self):
        from django.db import IntegrityError, transaction

        for nombre, apellido in (("", "Ruiz"), ("Ana", ""), ("   ", "Ruiz"), ("Ana", "  ")):
            with self.subTest(nombre=nombre, apellido=apellido), self.assertRaises(IntegrityError), \
                    transaction.atomic():
                Usuario.objects.create_user(username=f"{nombre}{apellido}@x.co", email=f"v{len(nombre)}@x.co",
                                            password=CLAVE, first_name=nombre, last_name=apellido)

    def test_el_modelo_exige_nombres_y_apellidos(self):
        usuario = Usuario(username="m@x.co", email="m@x.co")
        with self.assertRaises(ValidationError) as error:
            usuario.full_clean(exclude=["password"])
        self.assertIn("first_name", error.exception.message_dict)
        self.assertIn("last_name", error.exception.message_dict)

    def test_createsuperuser_pide_nombres_y_apellidos(self):
        self.assertIn("first_name", Usuario.REQUIRED_FIELDS)
        self.assertIn("last_name", Usuario.REQUIRED_FIELDS)


class ReglasDeLaTarea4Tests(SimpleTestCase):
    """Ajustes aprobados el 1 de diciembre de 2026: letra en nombre de negocio, dos palabras en nombre completo,
    dígitos reales del teléfono y dígito de verificación del NIT (módulo 11 DIAN)."""

    def assertValido(self, funcion, valor, esperado=None):
        """El validador acepta el valor y, si se indica, lo normaliza al esperado."""
        resultado = funcion(valor)
        if esperado is not None:
            self.assertEqual(resultado, esperado)

    def assertRechaza(self, funcion, valor, code):
        """El validador rechaza el valor con ese code."""
        with self.assertRaises(ValidationError) as error:
            funcion(valor)
        self.assertEqual(error.exception.error_list[0].code, code, f"{funcion.__name__}({valor!r})")

    def test_nombre_negocio_exige_una_letra(self):
        from .validadores import validar_nombre_negocio

        self.assertRechaza(validar_nombre_negocio, "123", "nombre_negocio_invalido")
        for valido in ("3M", "Droguería 24 Horas", "Café & Pan S.A.S."):
            with self.subTest(valido=valido):
                self.assertValido(validar_nombre_negocio, valido, valido)

    def test_nombre_completo_exige_nombre_y_apellido(self):
        from .validadores import validar_nombre_completo

        self.assertRechaza(validar_nombre_completo, "Luisa", "nombre_incompleto")
        self.assertRechaza(validar_nombre_completo, "Luis", "longitud_invalida")
        self.assertValido(validar_nombre_completo, "Li Wu", "Li Wu")
        self.assertValido(validar_nombre_completo, "Carlos Andrés Mejía Vargas", "Carlos Andrés Mejía Vargas")
        self.assertValido(validar_nombre_completo, "Ana  María", "Ana María")  # doble espacio normalizado

    def test_telefono_cuenta_digitos_reales(self):
        from .validadores import validar_telefono

        self.assertRechaza(validar_telefono, "-------", "telefono_digitos")
        self.assertRechaza(validar_telefono, "+ - - - - -", "telefono_digitos")
        self.assertRechaza(validar_telefono, "123 456", "telefono_digitos")              # 6 dígitos
        self.assertValido(validar_telefono, "123 4567")                                   # 7 dígitos
        self.assertValido(validar_telefono, "+57 300 123 4567")                           # 12 dígitos
        self.assertValido(validar_telefono, "123456789012345")                            # 15 dígitos
        self.assertRechaza(validar_telefono, "1234567890123456", "telefono_digitos")    # 16 dígitos
        self.assertRechaza(validar_telefono, "300+1234567", "telefono_invalido")         # + en medio

    def test_nit_con_digito_de_verificacion(self):
        from .validadores import digito_verificacion_nit, validar_nit

        # NIT reales: DIAN 800.197.268-4 y Bancolombia 890.903.938-8
        self.assertEqual(digito_verificacion_nit("800197268"), 4)
        self.assertEqual(digito_verificacion_nit("890903938"), 8)
        self.assertValido(validar_nit, "800.197.268-4", "800197268-4")
        self.assertValido(validar_nit, "800197268", "800197268-4")                        # sin dígito: se calcula
        self.assertRechaza(validar_nit, "800197268-5", "nit_digito_verificacion")
        self.assertRechaza(validar_nit, "12345", "documento_invalido")                    # 5 dígitos


class ClienteEmpresaTests(TestCase):
    """El nombre del cliente se valida según el documento en Cliente.clean(), no en el campo: una empresa con NIT
    no puede fallar por la regla de persona."""

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Tienda", nit="900000004", slug="tienda-cliente")

    def test_cliente_nit_con_razon_social_pasa_full_clean(self):
        from .models import Cliente

        cliente = Cliente(empresa=self.empresa, tipo_documento="NIT", numero_documento="800197268-4",
                          nombre="Café & Pan S.A.S.")
        cliente.full_clean()  # no debe lanzar error

    def test_cliente_persona_exige_nombre_y_apellido_en_full_clean(self):
        from .models import Cliente

        cliente = Cliente(empresa=self.empresa, tipo_documento="CC", numero_documento="1020304050", nombre="Luisa")
        with self.assertRaises(ValidationError) as error:
            cliente.full_clean()
        self.assertIn("nombre", error.exception.message_dict)

    def test_el_campo_nombre_no_tiene_validador_de_tipo(self):
        from .models import Cliente
        from .validadores import validar_nombre_completo, validar_nombre_negocio

        campo = Cliente._meta.get_field("nombre")
        self.assertEqual(campo.max_length, 60)
        self.assertNotIn(validar_nombre_completo, campo.validators)
        self.assertNotIn(validar_nombre_negocio, campo.validators)


class AlfabetoPasaporteYNitTests(SimpleTestCase):
    """Ajustes aprobados antes de la tarea 5: alfabeto latino extendido, pasaporte normalizado y NIT siempre con
    su dígito de verificación."""

    def test_alfabeto_latino_extendido(self):
        from .validadores import validar_nombre_completo

        for valido in ("João Silva", "Zoë Müller", "François Lefèvre", "Iñaki Peña"):
            with self.subTest(valido=valido):
                self.assertEqual(validar_nombre_completo(valido), valido)
        for otro_alfabeto in ("Иван Петров", "李明 王"):
            with self.subTest(invalido=otro_alfabeto), self.assertRaises(ValidationError):
                validar_nombre_completo(otro_alfabeto)

    def test_nombre_de_una_palabra_en_otro_alfabeto(self):
        from .validadores import validar_nombre_persona

        for otro_alfabeto in ("Иван", "李明"):
            with self.subTest(invalido=otro_alfabeto), self.assertRaises(ValidationError):
                validar_nombre_persona(otro_alfabeto)

    def test_pasaporte_se_normaliza(self):
        from .validadores import validar_documento

        self.assertEqual(validar_documento("PP", "ab-12345"), "AB12345")
        self.assertEqual(validar_documento("PP", "ab 123 45"), "AB12345")
        with self.assertRaises(ValidationError):
            validar_documento("PP", "AB#12345")

    def test_nit_queda_siempre_con_digito_de_verificacion(self):
        from .validadores import validar_nit

        self.assertEqual(validar_nit("900123456"), "900123456-8")       # sin dígito: se calcula
        self.assertEqual(validar_nit("900.123.456-8"), "900123456-8")   # con dígito correcto: se verifica
        with self.assertRaises(ValidationError) as error:
            validar_nit("900123456-5")                                    # dígito incorrecto: se rechaza
        self.assertEqual(error.exception.error_list[0].code, "nit_digito_verificacion")


class NitDuplicadoPorNumeroBaseTests(TestCase):
    """Un NIT guardado antes sin dígito y el mismo NIT nuevo con dígito son el mismo negocio o cliente."""

    def test_registro_de_negocio_detecta_nit_antiguo_sin_digito(self):
        Empresa.objects.create(nombre="Negocio Antiguo", nit="900123456", slug="negocio-antiguo")
        form = RegistroNegocioForm({"nombre": "Negocio Nuevo", "nit": "900.123.456", "email": "",
                                    "telefono": "6011234567", "direccion": "Calle 10 # 5-20"})
        self.assertFalse(form.is_valid())
        self.assertIn("nit", form.errors)

    def test_registro_de_negocio_guarda_el_nit_completo(self):
        form = RegistroNegocioForm({"nombre": "Negocio Nuevo", "nit": "900123456", "email": "",
                                    "telefono": "6011234567", "direccion": "Calle 10 # 5-20"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["nit"], "900123456-8")

    def test_cliente_nit_antiguo_sin_digito_es_duplicado(self):
        from .forms import ClienteForm
        from .models import Cliente

        empresa = Empresa.objects.create(nombre="Tienda", nit="900000004-4", slug="tienda-dup")
        Cliente.objects.create(empresa=empresa, tipo_documento="NIT", numero_documento="800197268",
                               nombre="Cliente Antiguo")
        form = ClienteForm({"tipo_documento": "NIT", "numero_documento": "800.197.268-4", "nombre": "Cliente Nuevo"},
                           empresa=empresa)
        self.assertFalse(form.is_valid())
        self.assertIn("numero_documento", form.errors)


class SemillasDentroDeLimitesTests(SimpleTestCase):
    """Los datos que crea el sistema solo también deben cumplir LIMITES: si no, fallan al crear cada negocio."""

    def test_cuentas_puc_base_caben_en_nombre_general(self):
        from .contabilidad_automatica import CUENTAS_PUC_BASE
        from .validadores import validar_nombre_general

        for codigo, nombre, _ in CUENTAS_PUC_BASE:
            with self.subTest(codigo=codigo):
                self.assertEqual(validar_nombre_general(nombre), nombre)
