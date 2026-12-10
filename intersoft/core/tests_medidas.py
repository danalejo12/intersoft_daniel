"""Unidades de medida del producto (core/medidas.py).

- Presentación: cantidad + unidad (unidades, g, kg, lb, oz, ml, L, gal) que se muestra en el marketplace.
- Peso para el envío: se escribe en g, kg, lb u oz y se guarda en gramos (Producto.peso_gramos)."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import translation

from . import limites
from .medidas import a_gramos, peso_para_mostrar, presentacion
from .models import Producto
from .tests_caja_negra import producto
from .tests_limites import Base


class ConversionTests(SimpleTestCase):
    def test_a_gramos(self):
        self.assertEqual(a_gramos(Decimal("1.5"), "kg"), 1500)
        self.assertEqual(a_gramos(Decimal("1"), "lb"), 454)       # 453,59237 g
        self.assertEqual(a_gramos(Decimal("16"), "oz"), 454)      # 16 oz = 1 lb
        self.assertEqual(a_gramos(Decimal("250"), "g"), 250)

    def test_peso_para_mostrar_usa_kilos_exactos(self):
        self.assertEqual(peso_para_mostrar(2000), (2, "kg"))
        self.assertEqual(peso_para_mostrar(1450), (1450, "g"))
        self.assertEqual(peso_para_mostrar(0), (0, "g"))

    def test_presentacion(self):
        self.assertEqual(presentacion(Decimal("1.000"), "l"), "1 L")
        self.assertEqual(presentacion(Decimal("2.5"), "kg"), "2,5 kg")
        self.assertEqual(presentacion(Decimal("1"), "und"), "1 unidad")
        self.assertEqual(presentacion(Decimal("30"), "und"), "30 unidades")
        self.assertEqual(presentacion(None, ""), "")
        with translation.override("en"):
            self.assertEqual(presentacion(Decimal("30"), "und"), "30 units")


class FormularioDeProductoTests(Base):
    def crear(self, codigo, **datos):
        return self.duena.post(reverse("productos_crear"), producto(codigo=codigo, **datos))

    def test_el_peso_en_kilos_se_guarda_en_gramos(self):
        self.assertEqual(self.crear("K-1", peso_gramos="1.5", peso_unidad="kg").status_code, 302)
        self.assertEqual(Producto.objects.get(empresa=self.empresa, codigo="K-1").peso_gramos, 1500)

    def test_el_peso_en_libras_se_guarda_en_gramos(self):
        self.assertEqual(self.crear("L-1", peso_gramos="2", peso_unidad="lb").status_code, 302)
        self.assertEqual(Producto.objects.get(empresa=self.empresa, codigo="L-1").peso_gramos, 907)

    def test_sin_unidad_el_peso_sigue_en_gramos(self):
        self.assertEqual(self.crear("G-1", peso_gramos="800").status_code, 302)
        self.assertEqual(Producto.objects.get(empresa=self.empresa, codigo="G-1").peso_gramos, 800)

    def test_el_maximo_es_el_mismo_en_cualquier_unidad(self):
        tope_kg = limites.PESO_MAXIMO_GRAMOS // 1000
        self.assertEqual(self.crear("M-1", peso_gramos=str(tope_kg), peso_unidad="kg").status_code, 302)
        respuesta = self.crear("M-2", peso_gramos=str(tope_kg + 1), peso_unidad="kg")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("peso_gramos", respuesta.context["form"].errors)

    def test_al_editar_muestra_kilos_exactos(self):
        self.crear("E-1", peso_gramos="3", peso_unidad="kg")
        p = Producto.objects.get(empresa=self.empresa, codigo="E-1")
        form = self.duena.get(reverse("productos_editar", args=[p.pk])).context["form"]
        self.assertEqual((form.initial["peso_gramos"], form.initial["peso_unidad"]), (3, "kg"))

    def test_presentacion_se_guarda_y_se_ve_en_el_marketplace(self):
        respuesta = self.crear("A-1", contenido_cantidad="1", contenido_unidad="l", publicado="on",
                               stock_inicial="5")
        self.assertEqual(respuesta.status_code, 302)
        p = Producto.objects.get(empresa=self.empresa, codigo="A-1")
        self.assertEqual(p.presentacion, "1 L")
        self.assertContains(self.client.get(reverse("tienda_producto", args=[p.pk])), "1 L")

    def test_presentacion_incompleta_se_rechaza(self):
        for codigo, datos, campo in (("I-1", {"contenido_cantidad": "500"}, "contenido_unidad"),
                                     ("I-2", {"contenido_unidad": "g"}, "contenido_cantidad")):
            with self.subTest(datos=datos):
                respuesta = self.crear(codigo, **datos)
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(campo, respuesta.context["form"].errors)

    def test_las_unidades_se_cuentan_enteras(self):
        respuesta = self.crear("U-1", contenido_cantidad="1.5", contenido_unidad="und")
        self.assertIn("contenido_cantidad", respuesta.context["form"].errors)
        self.assertEqual(self.crear("U-2", contenido_cantidad="30", contenido_unidad="und").status_code, 302)

    def test_la_base_rechaza_presentacion_incompleta(self):
        with transaction.atomic(), self.assertRaises(IntegrityError):
            Producto.objects.filter(pk=self.producto.pk).update(contenido_cantidad=Decimal("1"))
        with self.assertRaises(ValidationError):
            self.producto.contenido_unidad = "kg"
            self.producto.full_clean()
