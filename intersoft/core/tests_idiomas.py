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
