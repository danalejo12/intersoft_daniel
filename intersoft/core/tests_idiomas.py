"""Idiomas: selector español/inglés, traducción del marketplace y calidad de los catálogos .po."""
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import translation

from .templatetags.idiomas import traducir

CARPETA_EN = Path(settings.BASE_DIR) / "locale" / "en" / "LC_MESSAGES"


def entradas_activas(ruta):
    """Bloques del .po que no son la cabecera ni entradas obsoletas (#~): las que el software usa hoy."""
    for bloque in ruta.read_text(encoding="utf-8").split("\n\n"):
        lineas = [linea for linea in bloque.strip().splitlines() if linea.strip()]
        if not any(linea.startswith(("msgid", "#~")) for linea in lineas):
            continue  # bloque de solo comentarios
        if any(linea.startswith("#~") for linea in lineas):
            continue  # obsoleta: guardada para reutilizar en otra fase, no se compila
        if re.search(r'^msgid ""\nmsgstr ""', "\n".join(lineas), re.M) and "Content-Type" in bloque:
            continue  # cabecera
        yield bloque


class CatalogosPoTests(SimpleTestCase):
    """Un .po con frases vacías o fuzzy deja textos sin traducir o mal traducidos en inglés: no se acepta."""

    def revisar(self, nombre):
        ruta = CARPETA_EN / nombre
        vacias, difusas = [], []
        for bloque in entradas_activas(ruta):
            msgid = re.search(r'^msgid "(.*)"', bloque, re.M)
            etiqueta = msgid.group(1)[:70] if msgid else bloque[:70]
            if re.search(r"^#,.*\bfuzzy\b", bloque, re.M):
                difusas.append(etiqueta)
            traducciones = re.findall(r'^msgstr(?:\[\d\])? ((?:".*"\n?)+)', bloque + "\n", re.M)
            if any(not "".join(re.findall(r'"(.*)"', t)) for t in traducciones):
                vacias.append(etiqueta)
        self.assertEqual(difusas, [], f"{nombre}: entradas fuzzy sin revisar")
        self.assertEqual(vacias, [], f"{nombre}: frases sin traducir")

    def test_django_po_completo(self):
        self.revisar("django.po")

    def test_djangojs_po_completo(self):
        self.revisar("djangojs.po")


class TraducirFiltroTests(SimpleTestCase):
    def test_traduce_textos_del_catalogo(self):
        with translation.override("en"):
            self.assertEqual(traducir("Más vendidos"), "Best sellers")

    def test_deja_intactos_textos_sin_traduccion_y_valores_no_texto(self):
        with translation.override("en"):
            self.assertEqual(traducir("Mi rol personalizado"), "Mi rol personalizado")
            self.assertEqual(traducir(42), 42)
            self.assertEqual(traducir(""), "")


class SeccionIdiomasTests(TestCase):
    def test_lista_los_idiomas_disponibles_en_espanol_por_defecto(self):
        respuesta = self.client.get(reverse("idiomas"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Idiomas")
        self.assertContains(respuesta, 'value="en"')
        self.assertContains(respuesta, 'value="es-co"')
        self.assertContains(respuesta, '<html lang="es-co">')

    def test_elegir_ingles_traduce_el_marketplace_y_se_recuerda(self):
        respuesta = self.client.post(
            reverse("set_language"), {"language": "en", "next": reverse("marketplace")}, follow=True
        )
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "en")
        self.assertContains(respuesta, '<html lang="en">')
        self.assertContains(respuesta, "Search products or stores")
        self.assertNotContains(respuesta, "Buscar productos o tiendas")

    def test_volver_a_espanol(self):
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        self.client.post(reverse("set_language"), {"language": "es-co", "next": "/"})
        self.assertContains(self.client.get(reverse("marketplace")), "Buscar productos o tiendas")

    def test_destino_externo_se_ignora(self):
        respuesta = self.client.get(reverse("idiomas"), {"next": "https://malicioso.example/"})
        self.assertNotContains(respuesta, 'value="https://malicioso.example/"')
        self.assertContains(respuesta, f'name="next" value="{reverse("idiomas")}"')

    def test_catalogo_javascript_en_ingles(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
        respuesta = self.client.get(reverse("javascript-catalog"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "View cart")

    def test_carrito_vacio_en_ingles(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
        respuesta = self.client.get(reverse("carrito"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, '<html lang="en">')


class RegistroEnInglesTests(TestCase):
    """Fase 2: registro, ingreso, recuperar contraseña, páginas legales y protección de datos."""

    CLAVE = "Zq7!pasteleria-segura"

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.Usuario = get_user_model()
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"

    def crear_usuario(self, correo, idioma):
        return self.Usuario.objects.create_user(
            username=correo, email=correo, password=self.CLAVE, first_name="Ana", last_name="Ruiz", idioma=idioma
        )

    def test_login_y_registro_en_ingles(self):
        self.assertContains(self.client.get(reverse("login")), "Forgot your password?")
        respuesta = self.client.get(reverse("registro"))
        self.assertContains(respuesta, "Create your account")
        self.assertContains(respuesta, "Privacy notice.")
        self.assertNotContains(respuesta, "Aviso de privacidad")

    def test_registro_guarda_el_idioma_con_el_que_se_registro(self):
        datos = {"first_name": "Ana", "last_name": "Ruiz", "email": "ana.en@correo.co", "password1": self.CLAVE,
                 "password2": self.CLAVE, "acepta_datos": "on", "mayor_edad": "on"}
        respuesta = self.client.post(reverse("registro"), datos)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self.Usuario.objects.get(email="ana.en@correo.co").idioma, "en")

    def test_error_de_validador_traducido_con_sus_marcadores(self):
        datos = {"first_name": "A", "last_name": "Ruiz", "email": "corto@correo.co", "password1": self.CLAVE,
                 "password2": self.CLAVE, "acepta_datos": "on", "mayor_edad": "on"}
        respuesta = self.client.post(reverse("registro"), datos)
        self.assertContains(respuesta, "Must be between 2 and 25 characters (you entered 1).")

    def test_cambiar_idioma_con_sesion_lo_guarda_como_preferido(self):
        usuario = self.crear_usuario("pref@correo.co", "es-co")
        self.client.force_login(usuario)
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        usuario.refresh_from_db()
        self.assertEqual(usuario.idioma, "en")

    def test_idioma_invalido_no_se_guarda(self):
        usuario = self.crear_usuario("inv@correo.co", "es-co")
        self.client.force_login(usuario)
        self.client.post(reverse("set_language"), {"language": "xx", "next": "/"})
        usuario.refresh_from_db()
        self.assertEqual(usuario.idioma, "es-co")

    def test_correo_de_recuperacion_en_el_idioma_del_usuario(self):
        from django.core import mail

        self.crear_usuario("ingles@correo.co", "en")
        # Quien llena el formulario usa español; el correo sigue el idioma preferido del destinatario
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "es-co"
        self.client.post(reverse("password_reset"), {"email": "ingles@correo.co"})
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.subject, "Reset password · InterSoft")
        self.assertIn("We received a request to reset the password", correo.body)
        html = correo.alternatives[0][0]
        self.assertIn('<html lang="en">', html)
        self.assertIn("Reset your password", html)

    def test_correo_de_recuperacion_en_espanol_aunque_se_pida_desde_ingles(self):
        from django.core import mail

        self.crear_usuario("espanol@correo.co", "es-co")
        self.client.post(reverse("password_reset"), {"email": "espanol@correo.co"})
        self.assertEqual(mail.outbox[0].subject, "Restablecer contraseña · InterSoft")
        self.assertIn("Recibimos una solicitud para restablecer la contraseña", mail.outbox[0].body)

    def test_paginas_legales_en_ingles_avisan_que_prevalece_el_espanol(self):
        for nombre in ("legal_terminos", "legal_privacidad", "legal_devoluciones"):
            with self.subTest(pagina=nombre):
                respuesta = self.client.get(reverse(nombre))
                self.assertContains(respuesta, "the Spanish version prevails")
                self.assertContains(respuesta, "View the Spanish version")

    def test_paginas_legales_en_espanol_no_muestran_la_nota(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "es-co"
        for nombre in ("legal_terminos", "legal_privacidad", "legal_devoluciones"):
            with self.subTest(pagina=nombre):
                self.assertNotContains(self.client.get(reverse(nombre)), "prevalece la versión en español")

    def test_politica_de_privacidad_traducida(self):
        respuesta = self.client.get(reverse("legal_privacidad"))
        self.assertContains(respuesta, "Personal Data Processing Policy")
        self.assertContains(respuesta, "Create and manage your account and authenticate you securely.")

    def test_autorizacion_en_ingles_guarda_la_prueba_en_espanol(self):
        from datos_personales.models import AutorizacionDatos
        from datos_personales.politica import FINALIDADES

        usuario = self.crear_usuario("prueba1581@correo.co", "en")
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse("datos_autorizar"))
        self.assertContains(respuesta, "Before you continue")
        self.assertContains(respuesta, "the Spanish version prevails")
        self.client.post(reverse("datos_autorizar"), {"acepta_datos": "on", "mayor_edad": "on", "next": "/"})
        autorizacion = AutorizacionDatos.objects.get(usuario=usuario)
        with translation.override("es-co"):
            self.assertEqual(autorizacion.finalidades, [str(f) for f in FINALIDADES])
        self.assertIn("Crear y administrar tu cuenta y autenticarte de forma segura.", autorizacion.finalidades)


class ValidadoresEnInglesTests(SimpleTestCase):
    """Los mensajes de validadores.py se traducen con sus marcadores con nombre (sin f-strings)."""

    def test_nit_con_digito_equivocado(self):
        from django.core.exceptions import ValidationError

        from .validadores import validar_nit

        with translation.override("en"), self.assertRaises(ValidationError) as error:
            validar_nit("900123456-5")
        self.assertEqual(error.exception.messages,
                         ["The check digit doesn't match that NIT (for 900123456 it is 8)."])

    def test_signo_porcentaje_literal(self):
        from django.core.exceptions import ValidationError

        from .validadores import validar_nombre_general

        with translation.override("es-co"), self.assertRaises(ValidationError) as error:
            validar_nombre_general("Caja @ 1")
        self.assertIn("/ % +", error.exception.messages[0])


class PagoEnInglesTests(TestCase):
    """Fase 3: compra, pedidos y precios. Los pesos colombianos se ven igual en español y en inglés."""

    def setUp(self):
        from datetime import timedelta
        from decimal import Decimal

        from django.contrib.auth import get_user_model
        from django.utils import timezone

        from .models import Empresa, Pedido, Producto

        self.empresa = Empresa.objects.create(
            nombre="Pastelería Dulce", nit="900123456-8", slug="dulce", direccion="Calle 1 # 2-3", telefono="6011234567"
        )
        self.producto = Producto.objects.create(
            empresa=self.empresa, nombre="Torta de chocolate", codigo="P-1", precio=Decimal("1250000"),
            publicado=True, activo=True, stock=5,
        )
        self.comprador = get_user_model().objects.create_user(
            username="ana@correo.co", email="ana@correo.co", password="x", first_name="Ana", last_name="Ruiz"
        )
        self.pedido = Pedido.objects.create(
            pago_directo=True, empresa=self.empresa, comprador=self.comprador, numero=7, total=Decimal("1250000.50"),
            expira_en=timezone.now() + timedelta(minutes=30), tipo_documento="CC", numero_documento="10001",
            nombre="Ana Ruiz", email="ana@correo.co", telefono="3001234567", departamento="Meta", ciudad="Acacías",
            direccion="Calle 1 # 2-3",
        )
        self.client.force_login(self.comprador)

    def ver(self, nombre_url, idioma, *args):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = idioma
        return self.client.get(reverse(nombre_url, args=args))

    def test_formato_de_numeros_igual_en_los_dos_idiomas(self):
        from decimal import Decimal

        from django.template import Context, Template

        plantilla = Template('{{ a|floatformat:"0g" }}|{{ b|floatformat:"-2g" }}')
        contexto = {"a": Decimal("1250000"), "b": Decimal("12500.5")}
        resultados = {}
        for idioma in ("es-co", "en"):
            with translation.override(idioma):
                resultados[idioma] = plantilla.render(Context(contexto))
        self.assertEqual(resultados["es-co"], "1.250.000|12.500,50")
        self.assertEqual(resultados["en"], resultados["es-co"])

    def test_fechas_siguen_en_ingles(self):
        import datetime

        from django.utils.formats import date_format

        with translation.override("en"):
            self.assertEqual(date_format(datetime.date(2026, 12, 3)), "Dec. 3, 2026")

    def test_precio_del_producto_en_pesos_en_ingles(self):
        respuesta = self.ver("tienda_producto", "en", self.producto.pk)
        self.assertContains(respuesta, "$1.487.500")  # 1.250.000 más IVA del 19 %
        self.assertNotContains(respuesta, "1,487,500")

    def test_detalle_del_pedido_en_ingles(self):
        respuesta = self.ver("pedido_detalle", "en", self.pedido.pk)
        self.assertContains(respuesta, '<html lang="en">')
        self.assertContains(respuesta, "Your products are reserved until")
        self.assertContains(respuesta, "Order No. 7")
        self.assertContains(respuesta, "$1.250.000,50")
        self.assertNotContains(respuesta, "1,250,000")

    def test_mis_pedidos_en_ingles_y_en_espanol_con_el_mismo_precio(self):
        ingles = self.ver("mis_pedidos", "en")
        self.assertContains(ingles, "My orders")
        self.assertContains(ingles, "Awaiting payment")
        espanol = self.ver("mis_pedidos", "es-co")
        self.assertContains(espanol, "Mis pedidos")
        for respuesta in (ingles, espanol):
            self.assertContains(respuesta, "$1.250.000,50")

    def test_mensaje_de_servicio_traducido(self):
        from . import compras

        with translation.override("en"), self.assertRaises(compras.OperacionNoPermitida) as error:
            compras.evaluar_cupon(negocio=self.empresa, codigo="NOEXISTE", total_productos=1000)
        self.assertEqual(str(error.exception), "The coupon you entered doesn't exist for this business.")
