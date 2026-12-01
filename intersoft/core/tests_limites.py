"""Límites numéricos del negocio (core/limites.py): un número gigante nunca debe tumbar una página.

Caso que lo originó: al reponer un producto con una cantidad enorme, el stock desbordaba la base de datos y la
página respondía error 500. Son pruebas de caja negra por HTTP, con valores límite."""
import json
from decimal import Decimal

from django.db import DataError
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse

from . import limites
from .models import Bodega, Cliente, Empresa, Producto, Usuario
from .tests_caja_negra import negocio, producto, registro

ENORME = "9" * 30  # un número que no cabe en ningún campo de la base de datos


class Base(TestCase):
    def setUp(self):
        self.duena = Client()
        self.duena.post(reverse("registro"), registro(email="duena@correo.co"))
        self.duena.post(reverse("negocio_registrar"), negocio())
        self.empresa = Empresa.objects.get(nit="900123456-7")
        self.duena.post(reverse("productos_crear"), producto(codigo="P-1", stock_inicial="10"))
        self.producto = Producto.objects.get(empresa=self.empresa, codigo="P-1")

    def mover(self, tipo, cantidad):
        """Reponer o ajustar desde el kardex. Devuelve la respuesta."""
        return self.duena.post(reverse("productos_movimiento", args=[self.producto.pk]),
                               {"tipo": tipo, "cantidad": str(cantidad), "referencia": "Prueba"})


class ReponerProductoTests(Base):
    def test_numero_gigante_no_tumba_la_pagina(self):
        respuesta = self.mover("entrada", ENORME)
        self.assertEqual(respuesta.status_code, 200)  # vuelve al formulario con el error, no 500
        self.assertIn("cantidad", respuesta.context["form"].errors)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)

    def test_valores_limite_de_la_cantidad(self):
        for cantidad, valido in ((limites.CANTIDAD_MAXIMA, True), (limites.CANTIDAD_MAXIMA + 1, False),
                                 (1, True), (0, False)):
            with self.subTest(cantidad=cantidad):
                respuesta = self.mover("entrada", cantidad)
                self.assertEqual(respuesta.status_code, 302 if valido else 200)

    def test_ajuste_negativo_tiene_el_mismo_limite(self):
        self.assertEqual(self.mover("ajuste", -(limites.CANTIDAD_MAXIMA + 1)).status_code, 200)
        self.assertEqual(self.mover("ajuste", -5).status_code, 302)

    def test_el_stock_no_supera_el_maximo_aunque_se_repita_la_entrada(self):
        for _ in range(limites.STOCK_MAXIMO // limites.CANTIDAD_MAXIMA - 1):
            self.mover("entrada", limites.CANTIDAD_MAXIMA)
        self.producto.refresh_from_db()
        self.assertLessEqual(self.producto.stock, limites.STOCK_MAXIMO)
        respuesta = self.mover("entrada", limites.CANTIDAD_MAXIMA)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "el máximo por bodega es 10.000.000")
        self.producto.refresh_from_db()
        self.assertLessEqual(self.producto.stock, limites.STOCK_MAXIMO)


class CamposDelProductoTests(Base):
    def test_numeros_gigantes_en_el_producto(self):
        for campo in ("precio", "stock_inicial", "stock_minimo", "peso_gramos", "iva_porcentaje"):
            with self.subTest(campo=campo):
                respuesta = self.duena.post(reverse("productos_crear"), producto(codigo=f"G-{campo}", **{campo: ENORME}))
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(campo, respuesta.context["form"].errors)

    def test_valores_limite(self):
        casos = (
            ("precio", str(limites.PRECIO_MAXIMO), True), ("precio", str(limites.PRECIO_MAXIMO + 1), False),
            ("peso_gramos", str(limites.PESO_MAXIMO_GRAMOS), True),
            ("peso_gramos", str(limites.PESO_MAXIMO_GRAMOS + 1), False),
            ("stock_minimo", str(limites.CANTIDAD_MAXIMA), True), ("stock_minimo", str(limites.CANTIDAD_MAXIMA + 1), False),
            ("stock_inicial", str(limites.CANTIDAD_MAXIMA), True),
            ("stock_inicial", str(limites.CANTIDAD_MAXIMA + 1), False),
        )
        for numero, (campo, valor, valido) in enumerate(casos):
            with self.subTest(campo=campo, valor=valor):
                respuesta = self.duena.post(reverse("productos_crear"), producto(codigo=f"VL-{numero}", **{campo: valor}))
                self.assertEqual(respuesta.status_code, 302 if valido else 200)


class TrasladoYConteoTests(Base):
    def setUp(self):
        super().setUp()
        self.otra = Bodega.objects.create(empresa=self.empresa, nombre="Sede Norte", activa=True)

    def test_traslado_gigante(self):
        respuesta = self.duena.post(reverse("productos_trasladar", args=[self.producto.pk]), {
            "origen": Bodega.objects.get(empresa=self.empresa, es_principal=True).pk, "destino": self.otra.pk,
            "cantidad": ENORME,
        })
        self.assertIn(respuesta.status_code, (200, 302))
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)

    def test_conteo_fisico_gigante(self):
        principal = Bodega.objects.get(empresa=self.empresa, es_principal=True)
        respuesta = self.duena.post(reverse("bodegas_conteo", args=[principal.pk]),
                                    {f"conteo_{self.producto.pk}": ENORME})
        self.assertEqual(respuesta.status_code, 200)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)


class CajaPOSTests(Base):
    def test_venta_con_cantidad_gigante(self):
        self.duena.post(reverse("pos_abrir"), {"base_inicial": "0"})
        respuesta = self.duena.post(reverse("pos_vender"), json.dumps({
            "lineas": [{"producto": str(self.producto.pk), "cantidad": ENORME}],
            "pagos": [{"metodo": "efectivo", "monto": "1000"}],
        }), content_type="application/json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertFalse(respuesta.json()["ok"])

    def test_venta_con_demasiadas_lineas(self):
        self.duena.post(reverse("pos_abrir"), {"base_inicial": "0"})
        lineas = [{"producto": str(self.producto.pk), "cantidad": "1"}] * (limites.LINEAS_MAXIMAS + 1)
        respuesta = self.duena.post(reverse("pos_vender"), json.dumps({"lineas": lineas, "pagos": []}),
                                    content_type="application/json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn(str(limites.LINEAS_MAXIMAS), respuesta.json()["error"])

    def test_pago_gigante(self):
        self.duena.post(reverse("pos_abrir"), {"base_inicial": "0"})
        respuesta = self.duena.post(reverse("pos_vender"), json.dumps({
            "lineas": [{"producto": str(self.producto.pk), "cantidad": "1"}],
            "pagos": [{"metodo": "efectivo", "monto": ENORME}],
        }), content_type="application/json")
        self.assertIn(respuesta.status_code, (400, 409))
        self.assertFalse(respuesta.json()["ok"])


class TotalesTests(Base):
    def test_factura_que_no_cabe_en_la_base_de_datos_se_rechaza_con_mensaje(self):
        from .services import crear_factura

        caro = Producto.objects.create(empresa=self.empresa, codigo="CARO", nombre="Maquinaria",
                                       precio=limites.PRECIO_MAXIMO, iva_porcentaje=Decimal("19"))
        from . import bodegas
        bodegas.mover(producto=caro, bodega=bodegas.bodega_principal(self.empresa), variacion=5000)
        cliente = Cliente.objects.create(empresa=self.empresa, tipo_documento="CC", numero_documento="123456",
                                         nombre="Laura Gómez")
        with self.assertRaises(limites.LimiteExcedido):
            crear_factura(empresa=self.empresa, usuario=Usuario.objects.get(email="duena@correo.co"),
                          cliente=cliente, items=[{"producto": caro, "cantidad": 5000}])


class RedDeSeguridadTests(TestCase):
    """Si un número gigante se escapa de todas las validaciones, el usuario ve un mensaje, no un error 500."""

    def test_data_error_se_convierte_en_mensaje(self):
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.contrib.sessions.backends.db import SessionStore

        from .middleware import ErrorDeDatosMiddleware

        peticion = RequestFactory().post("/panel/productos/")
        peticion.session = SessionStore()
        peticion._messages = FallbackStorage(peticion)
        respuesta = ErrorDeDatosMiddleware(lambda r: None).process_exception(
            peticion, DataError("numeric field overflow"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn("demasiado grande", [str(m) for m in peticion._messages][0])

    def test_peticion_json_recibe_json(self):
        from .middleware import ErrorDeDatosMiddleware

        peticion = RequestFactory().post("/panel/pos/vender/", data="{}", content_type="application/json")
        respuesta = ErrorDeDatosMiddleware(lambda r: None).process_exception(
            peticion, limites.LimiteExcedido("La cantidad no puede superar 1.000.000"))
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("1.000.000", respuesta.content.decode())

    def test_otros_errores_no_se_ocultan(self):
        from .middleware import ErrorDeDatosMiddleware

        peticion = RequestFactory().get("/")
        self.assertIsNone(ErrorDeDatosMiddleware(lambda r: None).process_exception(peticion, KeyError("x")))
