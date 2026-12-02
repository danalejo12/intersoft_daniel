"""Pruebas por tipo de LIMITES (tarea 8 del plan de validación de datos).

Cada tipo de validadores.LIMITES tiene su TestCase con los mismos casos borde: vacío, mínimo - 1, mínimo, máximo,
máximo + 1 y espacios dobles, más los casos propios de su regla (números, símbolos, tildes y ñ). Al final, las
pruebas de campo(tipo): normalización con full_clean(), minlength y maxlength en el HTML y las CheckConstraint de
longitud mínima en la base de datos."""
from django import forms
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase

from . import validadores as v
from .campos import campo, campo_formulario
from .models import Categoria, Cliente, Empresa, Producto, Usuario
from .validadores import LIMITES

ABECEDARIO = "abcdefghij" * 210  # texto sin repeticiones de un solo carácter, de hasta 2.100 caracteres


def letras(n):
    """Palabra de n letras con tilde y ñ (válida en todos los tipos de nombre)."""
    return ("Ñá" + "a" * n)[:n]


class CasosBorde:
    """Casos comunes a todos los tipos. Cada TestCase define `tipo`, `validador` y `relleno(n)`, un valor válido
    de exactamente n caracteres ya normalizado."""

    tipo = None
    validador = None
    # Texto con espacios dobles y en los extremos, y cómo debe quedar
    espacios = None

    def relleno(self, n):
        raise NotImplementedError

    def validar(self, valor):
        return type(self).validador(valor)

    def assertRechaza(self, valor, code):
        with self.assertRaises(ValidationError) as error:
            self.validar(valor)
        self.assertEqual(error.exception.code, code, f"{self.tipo}: {valor!r}")

    def test_vacio_no_se_valida(self):
        # El vacío lo decide blank del campo, no el validador
        self.assertEqual(self.validar(""), "")

    def test_minimo_menos_uno(self):
        minimo = LIMITES[self.tipo][0]
        if minimo == 1:
            self.skipTest("El mínimo es 1: mínimo - 1 es el texto vacío")
        self.assertRechaza(self.relleno(minimo - 1), "longitud_invalida")

    def test_minimo(self):
        valor = self.relleno(LIMITES[self.tipo][0])
        self.assertEqual(len(self.validar(valor)), LIMITES[self.tipo][0])

    def test_maximo(self):
        valor = self.relleno(LIMITES[self.tipo][1])
        self.assertEqual(len(self.validar(valor)), LIMITES[self.tipo][1])

    def test_maximo_mas_uno(self):
        self.assertRechaza(self.relleno(LIMITES[self.tipo][1] + 1), "longitud_invalida")

    def test_espacios_dobles(self):
        entrada, esperado = self.espacios
        self.assertEqual(self.validar(entrada), esperado)

    def test_el_mensaje_dice_los_limites(self):
        minimo, maximo = LIMITES[self.tipo]
        with self.assertRaises(ValidationError) as error:
            self.validar(self.relleno(maximo + 1))
        self.assertIn(f"entre {minimo} y {maximo}", error.exception.messages[0])


class NombrePersonaTests(CasosBorde, SimpleTestCase):
    tipo = "nombre_persona"
    validador = staticmethod(v.validar_nombre_persona)
    espacios = ("  María   José  ", "María José")

    def relleno(self, n):
        return letras(n)

    def test_numeros_y_simbolos(self):
        for valor in ("Ana2", "Ana@", "Ana-María", "Ana_"):
            self.assertRechaza(valor, "nombre_persona_invalido")

    def test_tildes_y_enie(self):
        for valor in ("José", "Ñoño", "Müller", "Çelik"):
            self.assertEqual(self.validar(valor), valor)


class NombreCompletoTests(CasosBorde, SimpleTestCase):
    tipo = "nombre_completo"
    validador = staticmethod(v.validar_nombre_completo)
    espacios = ("  Luisa    Gómez ", "Luisa Gómez")

    def relleno(self, n):
        return "Ñ" * (n - 2) + " á"

    def test_exige_dos_palabras(self):
        self.assertRechaza("Luisa", "nombre_incompleto")

    def test_numeros_y_simbolos(self):
        for valor in ("Luisa Gómez 3", "Luisa G.", "Luisa @Gómez"):
            self.assertRechaza(valor, "nombre_persona_invalido")

    def test_tildes_y_enie(self):
        self.assertEqual(self.validar("Ñusta Peña Ríos"), "Ñusta Peña Ríos")


class NombreNegocioTests(CasosBorde, SimpleTestCase):
    tipo = "nombre_negocio"
    validador = staticmethod(v.validar_nombre_negocio)
    espacios = ("  Café   &   Pan  ", "Café & Pan")

    def relleno(self, n):
        return letras(n)

    def test_numeros(self):
        self.assertEqual(self.validar("3M"), "3M")
        self.assertRechaza("123", "nombre_negocio_invalido")

    def test_simbolos(self):
        self.assertEqual(self.validar("Café & Pan S.A.S."), "Café & Pan S.A.S.")
        for valor in ("Tienda@", "Tienda #1", "=Tienda"):
            self.assertRechaza(valor, "nombre_negocio_invalido")

    def test_tildes_y_enie(self):
        self.assertEqual(self.validar("Panadería Peñalosa"), "Panadería Peñalosa")

    def test_apostrofo_y_guion(self):
        self.assertEqual(self.validar("Niño's 24-7"), "Niño's 24-7")


class NombreGeneralTests(CasosBorde, SimpleTestCase):
    tipo = "nombre_general"
    validador = staticmethod(v.validar_nombre_general)
    espacios = ("  Bodega    Norte ", "Bodega Norte")

    def relleno(self, n):
        return letras(n)

    def test_numeros(self):
        self.assertEqual(self.validar("Bodega 2"), "Bodega 2")
        self.assertRechaza("123", "nombre_invalido")

    def test_simbolos(self):
        self.assertEqual(self.validar("Tubos 1/2 (PVC) 10% + IVA"), "Tubos 1/2 (PVC) 10% + IVA")
        for valor in ("Bodega_1", "Bodega@", "*Ofertas", "=SUMA(A1)"):
            self.assertRechaza(valor, "nombre_invalido")

    def test_tildes_y_enie(self):
        self.assertEqual(self.validar("Cañería y Grifería"), "Cañería y Grifería")


class NombreProductoTests(CasosBorde, SimpleTestCase):
    tipo = "nombre_producto"
    validador = staticmethod(v.validar_nombre_producto)
    espacios = ("  Arroz   Diana  500 g ", "Arroz Diana 500 g")

    def relleno(self, n):
        return letras(n)

    def test_numeros(self):
        self.assertEqual(self.validar("Arroz 500 g"), "Arroz 500 g")
        self.assertRechaza("12345", "nombre_invalido")

    def test_simbolos(self):
        for valor in ("=SUMA(A1)", "Arroz #1", "Arroz_Diana"):
            self.assertRechaza(valor, "nombre_invalido")

    def test_tildes_y_enie(self):
        self.assertEqual(self.validar("Piña Golden Ácida"), "Piña Golden Ácida")


class CiudadTests(CasosBorde, SimpleTestCase):
    tipo = "ciudad"
    validador = staticmethod(v.validar_ciudad)
    espacios = ("  San   José  del Guaviare ", "San José del Guaviare")

    def relleno(self, n):
        return letras(n)

    def test_numeros(self):
        self.assertRechaza("Medellín 2", "ciudad_invalida")

    def test_simbolos(self):
        self.assertEqual(self.validar("Bogotá D.C."), "Bogotá D.C.")
        for valor in ("Cali@", "Cali/Valle", "Cali #"):
            self.assertRechaza(valor, "ciudad_invalida")

    def test_tildes_y_enie(self):
        self.assertEqual(self.validar("Cúcuta"), "Cúcuta")
        self.assertEqual(self.validar("El Peñol"), "El Peñol")


class DireccionTests(CasosBorde, SimpleTestCase):
    tipo = "direccion"
    validador = staticmethod(v.validar_direccion)
    espacios = ("  Calle 10   # 5-20  ", "Calle 10 # 5-20")

    def relleno(self, n):
        return "C" + "1" * (n - 1)

    def test_exige_letras_y_numero(self):
        self.assertRechaza("Calle sin número", "direccion_incompleta")
        self.assertRechaza("123456", "direccion_incompleta")

    def test_simbolos(self):
        self.assertEqual(self.validar("Cra 7 # 5-20 Apto 402, Torre B"), "Cra 7 # 5-20 Apto 402, Torre B")
        for valor in ("Calle 10 $ 5", "Calle 10 @ 5", "Calle 10 * 5"):
            self.assertRechaza(valor, "direccion_incompleta")

    def test_tildes_y_enie(self):
        self.assertEqual(self.validar("Vía 4 Ñ # 3-2"), "Vía 4 Ñ # 3-2")


class TelefonoTests(CasosBorde, SimpleTestCase):
    tipo = "telefono"
    validador = staticmethod(v.validar_telefono)
    espacios = ("  300   123  4567 ", "300 123 4567")

    def relleno(self, n):
        # Hasta 15 dígitos reales; el resto, guiones (el largo y los dígitos se validan aparte)
        return "1" * min(n, 15) + "-" * max(0, n - 15)

    def test_formatos_validos(self):
        for valor in ("+57 300 123 4567", "300-123-4567", "601 234 5678"):
            self.assertEqual(self.validar(valor), valor)

    def test_cuenta_digitos_reales(self):
        self.assertRechaza("-------", "telefono_digitos")
        self.assertRechaza("123-456", "telefono_digitos")        # 6 dígitos
        self.assertRechaza("1" * 16, "telefono_digitos")         # 16 dígitos

    def test_letras_y_simbolos(self):
        for valor in ("300123456a", "300+1234567", "(300) 1234567", "300.123.4567"):
            self.assertRechaza(valor, "telefono_invalido")

    def test_tildes_y_enie(self):
        self.assertRechaza("300 ñ 1234567", "telefono_invalido")


class CorreoTests(CasosBorde, SimpleTestCase):
    tipo = "correo"
    validador = staticmethod(v.validar_correo_registro)
    espacios = ("  Ana@Gmail.COM  ", "ana@gmail.com")

    def relleno(self, n):
        # La parte antes de la @ no pasa de 60 (el límite real es 64); el dominio completa el largo
        usuario = "a" * max(0, min(60, n - 5))
        return f"{usuario}@{'b' * (n - len(usuario) - 4)}.co"

    def test_usuario_de_mas_de_64(self):
        self.assertRechaza("a" * 65 + "@x.co", "correo_usuario_largo")

    def test_usuario_de_64_en_el_maximo_total(self):
        correo = "a" * 64 + "@" + "d" * 12 + ".co"
        self.assertEqual(len(correo), LIMITES["correo"][1])
        self.assertEqual(self.validar(correo), correo)

    def test_dominios_invalidos(self):
        self.assertRechaza("ana@gmial.com", "correo_dominio_typo")
        for valor in ("ana@localhost", "ana@x.test", "ana@x.c"):
            self.assertRechaza(valor, "correo_dominio_invalido")

    def test_numeros(self):
        self.assertEqual(self.validar("ana2026@x.co"), "ana2026@x.co")


class DocumentoTests(CasosBorde, SimpleTestCase):
    tipo = "documento"
    espacios = ("  1.020  304 050 ", "1020304050")

    def validar(self, valor):
        # Cédula si son solo dígitos (hasta 10); pasaporte si no: así se cubre el rango general de 3 a 20
        return v.validar_documento("CC" if valor.replace(".", "").replace(" ", "").isdigit() else "PP", valor)

    def relleno(self, n):
        return "1" * n if n <= 10 else "A" * n

    def test_cedula(self):
        self.assertEqual(v.validar_documento("CC", "1.020.304.050"), "1020304050")
        for valor in ("12345678901", "10203A", "1020-304"):
            with self.assertRaises(ValidationError):
                v.validar_documento("CC", valor)

    def test_cedula_de_extranjeria(self):
        self.assertEqual(v.validar_documento("CE", "123456"), "123456")
        with self.assertRaises(ValidationError):
            v.validar_documento("CE", "12345")

    def test_pasaporte_se_normaliza(self):
        self.assertEqual(v.validar_documento("PP", "ab-12345"), "AB12345")
        with self.assertRaises(ValidationError):
            v.validar_documento("PP", "AB12Ñ45")

    def test_nit_con_digito_de_verificacion(self):
        self.assertEqual(v.validar_nit("900.123.456"), "900123456-8")
        self.assertEqual(v.validar_nit("900123456-8"), "900123456-8")
        with self.assertRaises(ValidationError) as error:
            v.validar_nit("900123456-7")
        self.assertEqual(error.exception.code, "nit_digito_verificacion")

    def test_rangos_por_tipo(self):
        for tipo, valido in (("CC", "123"), ("CC", "1234567890"), ("CE", "123456789012")):
            with self.subTest(tipo=tipo, valor=valido):
                self.assertEqual(v.validar_documento(tipo, valido), valido)
        for tipo, invalido, code in (("CC", "12", "longitud_invalida"),
                                     ("CE", "1234567890123", "documento_invalido"),
                                     ("NIT", "12345", "documento_invalido"),
                                     ("NIT", "90012345678", "documento_invalido"),
                                     ("NIT", "90012345A", "documento_invalido")):
            with self.subTest(tipo=tipo, valor=invalido), self.assertRaises(ValidationError) as error:
                v.validar_documento(tipo, invalido)
            self.assertEqual(error.exception.code, code)

    def test_numero_base_del_nit(self):
        self.assertEqual(v.numero_base_nit("900.123.456-8"), "900123456")

    def test_tipo_desconocido(self):
        with self.assertRaises(ValidationError) as error:
            v.validar_documento("XX", "123456")
        self.assertEqual(error.exception.code, "tipo_documento_invalido")


class CodigoTests(CasosBorde, SimpleTestCase):
    tipo = "codigo"
    validador = staticmethod(v.validar_codigo)
    espacios = ("  sku-001  ", "SKU-001")

    def relleno(self, n):
        return "A" * n

    def test_numeros_y_simbolos_permitidos(self):
        for valor in ("TUBO-1/2", "SKU.001", "SKU_001", "123"):
            self.assertEqual(self.validar(valor), valor)

    def test_simbolos_y_espacios(self):
        for valor in ("SKU 001", "SKU@1", "-SKU", "SKU#1"):
            self.assertRechaza(valor, "codigo_invalido")

    def test_tildes_y_enie(self):
        for valor in ("año1", "CÓDIGO"):
            self.assertRechaza(valor, "codigo_invalido")


class GuiaTests(CasosBorde, SimpleTestCase):
    tipo = "guia"
    validador = staticmethod(v.validar_guia)
    espacios = ("  ABC-123456  ", "ABC-123456")

    def relleno(self, n):
        return "A" * n

    def test_numeros(self):
        self.assertEqual(self.validar("1234567890"), "1234567890")

    def test_simbolos_y_espacios(self):
        for valor in ("ABC 123456", "ABC/123456", "-ABC123", "ABC_123456"):
            self.assertRechaza(valor, "guia_invalida")

    def test_tildes_y_enie(self):
        self.assertRechaza("GUÍA12345", "guia_invalida")


class ReferenciaTests(CasosBorde, SimpleTestCase):
    tipo = "referencia"
    validador = staticmethod(v.validar_referencia)
    espacios = ("  Factura   proveedor  4521 ", "Factura proveedor 4521")

    def relleno(self, n):
        return letras(n)

    def test_numeros(self):
        self.assertEqual(self.validar("4521"), "4521")

    def test_solo_simbolos(self):
        for valor in ("---", "#/#", "@@"):
            self.assertRechaza(valor, "referencia_invalida")

    def test_tildes_y_enie(self):
        self.assertEqual(self.validar("Remisión Nº 5 Peña"), "Remisión Nº 5 Peña")


class TextoLibre(CasosBorde):
    """Los textos libres solo se recortan en los extremos: los espacios y saltos de línea internos se conservan."""

    def relleno(self, n):
        return ABECEDARIO[:n]

    def test_saltos_de_linea_se_conservan(self):
        valor = "Primera línea\n\nSegunda línea con ñ"
        self.assertEqual(self.validar(f"  {valor}  "), valor)

    def test_relleno_sin_contenido(self):
        self.assertRechaza("!!!" + " " * 20 + "!!!" * 5, "texto_sin_contenido")

    def test_un_caracter_repetido(self):
        self.assertRechaza("a" * LIMITES[self.tipo][0] + "aaaaaa", "texto_repetitivo")

    def test_numeros_y_tildes(self):
        valor = ("Pedido 123: café, ñame y piña " * 2).strip()[:LIMITES[self.tipo][1]]
        self.assertEqual(self.validar(valor), valor)


class TextoTests(TextoLibre, SimpleTestCase):
    tipo = "texto"
    validador = staticmethod(v.validar_texto)
    espacios = ("  hola  mundo  ", "hola  mundo")


class TextoLargoTests(TextoLibre, SimpleTestCase):
    tipo = "texto_largo"
    validador = staticmethod(v.validar_texto_largo)
    espacios = ("  descripción  del  producto  ", "descripción  del  producto")


class TextoLegalTests(TextoLibre, SimpleTestCase):
    tipo = "texto_legal"
    validador = staticmethod(v.validar_texto_legal)
    espacios = ("  Solicito  la  corrección  de  mis datos  ", "Solicito  la  corrección  de  mis datos")


class TodosLosTiposTienenPruebasTests(SimpleTestCase):
    def test_cada_tipo_de_limites_tiene_su_testcase(self):
        cubiertos = {clase.tipo for clase in globals().values()
                     if isinstance(clase, type) and issubclass(clase, CasosBorde) and clase.tipo}
        self.assertEqual(cubiertos, set(LIMITES))


# ---------- campo(tipo) ----------
def html_del_campo(campo_de_formulario):
    """HTML del <input> o <textarea> de un formulario con un solo campo."""
    formulario = type("Formulario", (forms.Form,), {"valor": campo_de_formulario})()
    return str(formulario["valor"])


class CampoEnFormularioTests(SimpleTestCase):
    def test_minlength_y_maxlength_en_el_html_de_cada_tipo(self):
        for tipo, (minimo, maximo) in LIMITES.items():
            with self.subTest(tipo=tipo):
                html = html_del_campo(campo(tipo).formfield())
                self.assertIn(f'minlength="{minimo}"', html)
                self.assertIn(f'maxlength="{maximo}"', html)

    def test_campo_formulario_tiene_los_mismos_limites(self):
        for tipo, (minimo, maximo) in LIMITES.items():
            with self.subTest(tipo=tipo):
                html = html_del_campo(campo_formulario(tipo))
                self.assertIn(f'minlength="{minimo}"', html)
                self.assertIn(f'maxlength="{maximo}"', html)

    def test_max_length_de_la_columna_sale_de_limites(self):
        for tipo, (_, maximo) in LIMITES.items():
            with self.subTest(tipo=tipo):
                self.assertEqual(campo(tipo).max_length, maximo)

    def test_tipo_desconocido_falla_al_definir_el_modelo(self):
        with self.assertRaises(ValueError):
            campo("no_existe")


class CampoNormalizaConFullCleanTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Tienda QA", nit="900123456-8", slug="tienda-qa")

    def test_nombre_general_colapsa_espacios(self):
        categoria = Categoria(empresa=self.empresa, nombre="  Tubos    PVC  ")
        categoria.full_clean()
        categoria.save()
        categoria.refresh_from_db()
        self.assertEqual(categoria.nombre, "Tubos PVC")

    def test_correo_telefono_y_direccion_de_la_empresa(self):
        self.empresa.email = "  Ventas@Tienda.CO "
        self.empresa.telefono = " 300   123  4567 "
        self.empresa.direccion = "  Calle 10   # 5-20 "
        self.empresa.full_clean()
        self.assertEqual(self.empresa.email, "ventas@tienda.co")
        self.assertEqual(self.empresa.telefono, "300 123 4567")
        self.assertEqual(self.empresa.direccion, "Calle 10 # 5-20")

    def test_producto_codigo_en_mayusculas_y_nombre_normalizado(self):
        producto = Producto(empresa=self.empresa, codigo="  sku-01  ", nombre="  Pan   Integral ", precio=1000)
        producto.full_clean()
        self.assertEqual(producto.codigo, "SKU-01")
        self.assertEqual(producto.nombre, "Pan Integral")

    def test_nombre_y_nit_de_la_empresa(self):
        empresa = Empresa(nombre="  Café   &   Pan  ", nit=" 900000101-0 ", slug="cafe-pan")
        empresa.full_clean()
        self.assertEqual(empresa.nombre, "Café & Pan")
        self.assertEqual(empresa.nit, "900000101-0")

    def test_full_clean_rechaza_fuera_de_limites(self):
        categoria = Categoria(empresa=self.empresa, nombre="A")
        with self.assertRaises(ValidationError) as error:
            categoria.full_clean()
        self.assertIn("nombre", error.exception.message_dict)


class LongitudMinimaEnBaseDeDatosTests(TestCase):
    """CheckConstraint de longitud mínima: protegen aunque se escriba sin pasar por Django (update() no valida)."""

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Tienda QA", nit="900123456-8", slug="tienda-qa")
        self.usuario = Usuario.objects.create_user(username="qa@x.co", email="qa@x.co", password="Clave#Segura2026",
                                                   first_name="Ana", last_name="Gómez")

    def assertIntegrityError(self, queryset, **valores):
        with self.assertRaises(IntegrityError), transaction.atomic():
            queryset.update(**valores)

    def test_empresa(self):
        empresas = Empresa.objects.filter(pk=self.empresa.pk)
        self.assertIntegrityError(empresas, nombre="A")
        self.assertIntegrityError(empresas, nit="12")

    def test_usuario(self):
        usuarios = Usuario.objects.filter(pk=self.usuario.pk)
        self.assertIntegrityError(usuarios, first_name="A")
        self.assertIntegrityError(usuarios, last_name="")

    def test_en_el_minimo_si_se_guarda(self):
        Empresa.objects.filter(pk=self.empresa.pk).update(nombre="AB")
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.nombre, "AB")

    def test_producto_y_cliente(self):
        producto = Producto.objects.create(empresa=self.empresa, codigo="P1", nombre="Pan integral", precio=100)
        self.assertIntegrityError(Producto.objects.filter(pk=producto.pk), nombre="Ab")
        cliente = Cliente.objects.create(empresa=self.empresa, tipo_documento="CC", numero_documento="1020304",
                                         nombre="Ana Gómez")
        self.assertIntegrityError(Cliente.objects.filter(pk=cliente.pk), numero_documento="12")

    def test_producto_y_cliente_tienen_su_restriccion(self):
        for modelo, nombre in ((Producto, "ck_producto_nombre_min"), (Cliente, "ck_cliente_numero_documento_min")):
            with self.subTest(modelo=modelo.__name__):
                self.assertIn(nombre, {restriccion.name for restriccion in modelo._meta.constraints})
