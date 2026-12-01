"""Modo día / noche en el panel de negocios y en la consola de plataforma."""
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from core.models import Usuario
from plataforma.models import RolPlataforma

from .tests_compra import crear_negocio, crear_usuario


class TemaPanelYPlataformaTests(TestCase):
    def assertTieneInterruptor(self, respuesta):
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.content.decode()
        self.assertIn("data-tema-boton", html)
        self.assertIn('role="switch"', html)
        # El tema se aplica en <head>, antes de pintar (sin parpadeo), y el cambio lo maneja tema.js
        self.assertLess(html.index("core/js/tema-init.js"), html.index("core/css/app.css"))
        self.assertIn("core/js/tema.js", html)

    def test_panel_del_negocio_tiene_modo_dia_y_noche(self):
        dueno = crear_usuario("dueno@correo.co")
        crear_negocio("Dulce Hogar", "900", dueno)
        self.client.force_login(dueno)
        self.assertTieneInterruptor(self.client.get(reverse("dashboard")))

    def test_consola_de_plataforma_tiene_modo_dia_y_noche(self):
        dev = Usuario.objects.create_user(username="dev@intersoft.co", email="dev@intersoft.co",
                                          password="x", is_staff=True, first_name="Ana", last_name="Prueba")
        RolPlataforma.objects.create(usuario=dev, rol=RolPlataforma.Rol.DESARROLLADOR, activo=True)
        self.client.force_login(dev)
        sesion = self.client.session
        sesion["plataforma_totp_verificado"] = str(dev.pk)
        sesion.save()
        self.assertTieneInterruptor(self.client.get(reverse("plataforma_inicio")))

    def test_la_hoja_de_estilos_define_la_paleta_de_dia(self):
        with open(finders.find("core/css/app.css"), encoding="utf-8") as archivo:
            css = archivo.read()
        self.assertIn(':root[data-tema="claro"]', css)
        self.assertIn("--capa: 15, 23, 42;", css)
        # Las capas translúcidas ya no son blanco fijo: siguen el tema
        self.assertGreater(css.count("rgba(var(--capa)"), 40)


class PlantillasYCampanaTests(TestCase):
    """Comentarios de plantilla que no se ven y campana de notificaciones legible en los dos temas."""

    def test_ningun_comentario_de_una_linea_ocupa_varias_lineas(self):
        """{# … #} solo funciona en una línea; en varias se muestra como texto en la página."""
        import pathlib

        raiz = pathlib.Path(__file__).resolve().parent.parent
        malas = [
            f"{ruta.relative_to(raiz)}:{numero}"
            for ruta in raiz.glob("*/templates/**/*.html")
            for numero, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1)
            if "{#" in linea and "#}" not in linea.split("{#", 1)[1]
        ]
        self.assertEqual(malas, [], "Usa {% comment %} para comentarios de varias líneas")

    def test_la_campana_tiene_colores_para_el_modo_dia(self):
        with open(finders.find("core/css/app.css"), encoding="utf-8") as archivo:
            css = archivo.read()
        self.assertIn(':root[data-tema="claro"] .notificaciones-panel', css)
        self.assertIn(".notificaciones-item.aviso-alerta", css)

    def test_el_panel_cierra_los_menus_desplegables(self):
        with open(finders.find("core/js/app.js"), encoding="utf-8") as archivo:
            self.assertIn("details[data-desplegable]", archivo.read())

    def test_la_campana_muestra_los_avisos_con_su_tipo(self):
        from core.models import Producto

        usuario = crear_usuario()
        empresa = crear_negocio("Panadería", "900555111", usuario)
        Producto.objects.create(empresa=empresa, codigo="B-1", nombre="Harina", precio=1000, stock=1,
                                stock_minimo=5)
        self.client.force_login(usuario)
        html = self.client.get(reverse("dashboard")).content.decode()
        self.assertIn("notificaciones-item aviso-alerta", html)
        self.assertNotIn("Comandos del buscador global", html)


class ColoresDelTemaTests(TestCase):
    """Ningún fondo oscuro fijo en el panel: en modo día queda negro con letra oscura (POS, campana)."""

    # Oscuros a propósito: llevan letra blanca o son el velo detrás de una ventana
    PERMITIDOS = (
        "rgba(30, 28, 26, .85)",      # etiqueta del dock (letra blanca)
        "rgba(0, 0, 0, .25); font",   # atajo dentro del botón verde de cobrar
        "rgba(0, 0, 0, .62)",         # velo detrás del diálogo de cobro
        "rgba(5, 8, 18, .55)",        # velo detrás del buscador Ctrl + K
        "#1e1b4b, #312e81",           # interruptor de tema (letra clara)
        "select option",              # tiene su versión de modo día (fondo blanco)
    )

    def test_sin_fondos_oscuros_fijos_en_el_css_del_panel(self):
        import re

        def oscuro(color):
            """Un color de fondo es «oscuro» si su brillo es bajo y es casi opaco."""
            if color.startswith("#"):
                h = color[1:]
                h = "".join(c * 2 for c in h) if len(h) == 3 else h
                r, g, b, alfa = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0
            else:
                partes = [float(p) for p in re.findall(r"[\d.]+", color)]
                r, g, b = partes[:3]
                alfa = partes[3] if len(partes) > 3 else 1.0
            return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 70 and alfa >= 0.5

        colores = re.compile(r"#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}|rgba?\([\d.,\s]+\)")
        malas = []
        for nombre in ("core/css/app.css", "core/css/soporte-widget.css", "core/css/pedidos-panel.css"):
            with open(finders.find(nombre), encoding="utf-8") as archivo:
                for numero, linea in enumerate(archivo, 1):
                    texto = linea.strip()
                    if texto.startswith(("--", "/*")) or "data-tema=" in texto or "background" not in texto:
                        continue  # definición de los colores del tema o versión del modo día
                    fondo = texto.split("background", 1)[1]
                    if any(oscuro(c) for c in colores.findall(fondo.split(";")[0])) and not any(
                            permitido in texto for permitido in self.PERMITIDOS):
                        malas.append(f"{nombre}:{numero}: {texto}")
        self.assertEqual(malas, [], "Usa var(--emergente), var(--tinte) o var(--enfocado), que cambian con el tema")

    def test_el_buscador_de_clientes_del_pos_usa_el_color_del_tema(self):
        with open(finders.find("core/css/app.css"), encoding="utf-8") as archivo:
            css = archivo.read()
        bloque = css[css.index(".pos-resultados {"):css.index("}", css.index(".pos-resultados {"))]
        self.assertIn("var(--emergente)", bloque)
        self.assertIn("var(--texto)", bloque)
        claro = css[css.index(':root[data-tema="claro"] {'):]
        self.assertIn("--emergente: rgba(255, 255, 255", claro[:claro.index("}")])
