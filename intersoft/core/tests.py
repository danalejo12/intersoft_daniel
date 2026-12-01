"""
Pruebas automáticas de Intersoft.
Ejecutar:  python manage.py test core
"""
import json
from decimal import Decimal
from unittest import mock

from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import CategoriaForm, ProductoForm
from .models import (
    Categoria,
    Cliente,
    Empresa,
    Factura,
    Membresia,
    MovimientoInventario,
    Pago,
    Pedido,
    Permiso,
    Producto,
    Rol,
    Usuario,
)
from .pagos import (
    PagoNoPermitido,
    calcular_checksum,
    calcular_firma_integridad,
    crear_evento_simulado,
    crear_pago,
    monto_en_centavos,
)
from .services import StockInsuficiente, anular_factura, crear_factura, registrar_movimiento
from .testing_pagos import conectar_pruebas
from .pasarelas import credenciales_pago
from dataclasses import replace

class FacturacionTests(TestCase):
    def setUp(self):
        # setUp se ejecuta ANTES de cada prueba, con una base de datos limpia
        self.empresa = Empresa.objects.create(nombre="Empresa Test", nit="900000001", slug="empresa-test")
        self.usuario = Usuario.objects.create_user(username="v@test.co", email="v@test.co", password="x", first_name="Ana", last_name="Prueba")
        self.cliente = Cliente.objects.create(
            empresa=self.empresa, tipo_documento="CC", numero_documento="100000001", nombre="Cliente Test"
        )
        self.producto = Producto.objects.create(
            empresa=self.empresa, codigo="P1", nombre="Producto Test",
            precio=Decimal("1000.00"), iva_porcentaje=Decimal("19.00"), stock=10,
        )

    def vender(self, cantidad):
        return crear_factura(
            empresa=self.empresa, usuario=self.usuario, cliente=self.cliente,
            items=[{"producto": self.producto, "cantidad": cantidad}],
        )

    def test_calcula_totales_y_descuenta_stock(self):
        factura = self.vender(3)
        self.producto.refresh_from_db()   # vuelve a leer el producto desde la base
        self.assertEqual(factura.subtotal, Decimal("3000.00"))
        self.assertEqual(factura.iva, Decimal("570.00"))
        self.assertEqual(factura.total, Decimal("3570.00"))
        self.assertEqual(self.producto.stock, 7)
        self.assertEqual(MovimientoInventario.objects.count(), 1)

    def test_stock_insuficiente_no_deja_nada_a_medias(self):
        with self.assertRaises(StockInsuficiente):
            self.vender(11)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)
        self.assertEqual(Factura.objects.count(), 0)

    def test_consecutivo(self):
        self.assertEqual(self.vender(1).numero, 1)
        self.assertEqual(self.vender(1).numero, 2)

    def test_anular_devuelve_el_stock(self):
        factura = self.vender(4)
        anular_factura(factura=factura, usuario=self.usuario)
        self.producto.refresh_from_db()
        factura.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)
        self.assertEqual(factura.estado, Factura.Estado.ANULADA)

    def test_no_vende_producto_de_otra_empresa(self):
        otra = Empresa.objects.create(nombre="Otra", nit="900000002", slug="otra")
        ajeno = Producto.objects.create(empresa=otra, codigo="X", nombre="Ajeno", precio=Decimal("5"), stock=5)
        with self.assertRaises(ValueError):
            crear_factura(
                empresa=self.empresa, usuario=self.usuario, cliente=self.cliente,
                items=[{"producto": ajeno, "cantidad": 1}],
            )
        ajeno.refresh_from_db()
        self.assertEqual(ajeno.stock, 5)


class InventarioTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Empresa Inv", nit="900000010", slug="empresa-inv")
        self.usuario = Usuario.objects.create_user(username="i@test.co", email="i@test.co", password="x", first_name="Ana", last_name="Prueba")
        self.producto = Producto.objects.create(
            empresa=self.empresa, codigo="A1", nombre="Arroz", precio=Decimal("3000"), stock=0
        )

    def mover(self, tipo, cantidad):
        return registrar_movimiento(
            empresa=self.empresa, producto=self.producto, tipo=tipo, cantidad=cantidad, usuario=self.usuario
        )

    def test_entrada_y_ajuste_cambian_el_stock(self):
        self.mover(MovimientoInventario.Tipo.ENTRADA, 20)
        self.mover(MovimientoInventario.Tipo.AJUSTE, -3)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 17)
        self.assertEqual(MovimientoInventario.objects.filter(producto=self.producto).count(), 2)

    def test_ajuste_que_deja_negativo_no_registra_nada(self):
        self.mover(MovimientoInventario.Tipo.ENTRADA, 5)
        with self.assertRaises(StockInsuficiente):
            self.mover(MovimientoInventario.Tipo.AJUSTE, -6)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)
        self.assertEqual(MovimientoInventario.objects.filter(producto=self.producto).count(), 1)

    def test_codigo_repetido_en_la_misma_empresa_es_invalido(self):
        form = ProductoForm(
            data={"codigo": "a1", "nombre": "Otro", "precio": "100", "iva_porcentaje": "19", "stock_minimo": "0"},
            empresa=self.empresa,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("codigo", form.errors)


class EliminacionTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Mía", nit="900000020", slug="mia")
        self.ajena = Empresa.objects.create(nombre="Ajena", nit="900000021", slug="ajena")
        usuario = Usuario.objects.create_user(username="a@test.co", email="a@test.co", password="x", first_name="Ana", last_name="Prueba")
        rol = Rol.objects.create(empresa=self.empresa, nombre="Admin", es_admin=True)
        Membresia.objects.create(usuario=usuario, empresa=self.empresa, rol=rol)
        self.client.force_login(usuario)
        self.cliente = Cliente.objects.create(
            empresa=self.empresa, tipo_documento="CC", numero_documento="100000001", nombre="Mío"
        )
        self.producto = Producto.objects.create(
            empresa=self.empresa, codigo="E1", nombre="Producto", precio=Decimal("1000"), stock=5
        )

    def test_post_desactiva_cliente_sin_borrarlo(self):
        self.client.post(reverse("clientes_eliminar", args=[self.cliente.pk]))
        self.cliente.refresh_from_db()
        self.assertFalse(self.cliente.activo)

    def test_post_desactiva_producto_sin_borrarlo(self):
        self.client.post(reverse("productos_eliminar", args=[self.producto.pk]))
        self.producto.refresh_from_db()
        self.assertFalse(self.producto.activo)

    def test_get_no_elimina(self):
        respuesta = self.client.get(reverse("clientes_eliminar", args=[self.cliente.pk]))
        self.assertEqual(respuesta.status_code, 405)
        self.cliente.refresh_from_db()
        self.assertTrue(self.cliente.activo)

    def test_no_elimina_datos_de_otra_empresa(self):
        ajeno = Cliente.objects.create(
            empresa=self.ajena, tipo_documento="CC", numero_documento="100000002", nombre="Ajeno"
        )
        respuesta = self.client.post(reverse("clientes_eliminar", args=[ajeno.pk]))
        self.assertEqual(respuesta.status_code, 404)
        ajeno.refresh_from_db()
        self.assertTrue(ajeno.activo)
# pago -- pago
class PagoTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Empresa Pago", nit="900000030", slug="empresa-pago")
        conectar_pruebas(self.empresa)
        self.usuario = Usuario.objects.create_user(username="p@test.co", email="p@test.co", password="x", first_name="Ana", last_name="Prueba")
        cliente = Cliente.objects.create(
            empresa=self.empresa, tipo_documento="CC", numero_documento="100000001", nombre="Cliente"
        )
        producto = Producto.objects.create(
            empresa=self.empresa, codigo="P1", nombre="Producto",
            precio=Decimal("1000.00"), iva_porcentaje=Decimal("19.00"), stock=10,
        )
        self.factura = crear_factura(
            empresa=self.empresa, usuario=self.usuario, cliente=cliente,
            items=[{"producto": producto, "cantidad": 3}],
        )

    def test_firma_coincide_con_ejemplo_oficial_de_wompi(self):
        firma = calcular_firma_integridad(
            referencia="sk8-438k4-xmxm392-sn2m",
            monto_centavos=2490000,
            moneda="COP",
            secreto="prod_integrity_Z5mMke9x0k8gpErbDqwrJXMqsI6SFli6",
        )
        self.assertEqual(firma, "37c8407747e595535433ef8f6a811d853cd943046624a0ec04662b17bbf33bf5")

    def test_convierte_a_centavos(self):
        self.assertEqual(monto_en_centavos(Decimal("3570.00")), 357000)

    def test_el_monto_sale_de_la_factura(self):
        pago = crear_pago(factura=self.factura)
        self.assertEqual(pago.monto_centavos, 357000)
        self.assertEqual(pago.estado, Pago.Estado.PENDIENTE)
        self.assertEqual(pago.empresa_id, self.empresa.id)

    def test_no_cobra_factura_anulada(self):
        anular_factura(factura=self.factura, usuario=self.usuario)
        with self.assertRaises(PagoNoPermitido):
            crear_pago(factura=self.factura)

    def test_no_cobra_factura_ya_pagada(self):
        pago = crear_pago(factura=self.factura)
        pago.estado = Pago.Estado.APROBADO
        pago.save()
        with self.assertRaises(PagoNoPermitido):
            crear_pago(factura=self.factura)

    def test_la_base_impide_dos_pagos_aprobados(self):
        primero = crear_pago(factura=self.factura)
        segundo = crear_pago(factura=self.factura)
        primero.estado = Pago.Estado.APROBADO
        primero.save()
        segundo.estado = Pago.Estado.APROBADO
        with self.assertRaises(IntegrityError), transaction.atomic():
            segundo.save()

    def test_no_anula_factura_pagada(self):
        pago = crear_pago(factura=self.factura)
        pago.estado = Pago.Estado.APROBADO
        pago.save()
        with self.assertRaises(ValueError):
            anular_factura(factura=self.factura, usuario=self.usuario)
@override_settings(
    WOMPI_PUBLIC_KEY="pub_test_x",
    WOMPI_INTEGRITY_SECRET="secreto_de_prueba",
    WOMPI_CHECKOUT_URL="https://checkout.wompi.co/p/",
)
class CobroVistaTests(TestCase):
    def crear_factura_de(self, empresa, usuario):
        cliente = Cliente.objects.create(
            empresa=empresa, tipo_documento="CC", numero_documento="100000001", nombre="Cliente"
        )
        producto = Producto.objects.create(
            empresa=empresa, codigo="P1", nombre="Producto",
            precio=Decimal("1000.00"), iva_porcentaje=Decimal("19.00"), stock=10,
        )
        return crear_factura(
            empresa=empresa, usuario=usuario, cliente=cliente,
            items=[{"producto": producto, "cantidad": 3}],
        )

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Mía", nit="900000040", slug="mia-pago")
        conectar_pruebas(self.empresa)
        self.ajena = Empresa.objects.create(nombre="Ajena", nit="900000041", slug="ajena-pago")
        self.usuario = Usuario.objects.create_user(username="c@test.co", email="c@test.co", password="x", first_name="Ana", last_name="Prueba")
        rol = Rol.objects.create(empresa=self.empresa, nombre="Admin", es_admin=True)
        Membresia.objects.create(usuario=self.usuario, empresa=self.empresa, rol=rol)
        self.client.force_login(self.usuario)
        self.factura = self.crear_factura_de(self.empresa, self.usuario)

    def test_cobrar_redirige_al_checkout_sin_exponer_el_secreto(self):
        respuesta = self.client.post(reverse("facturas_cobrar", args=[self.factura.pk]))
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(respuesta.url.startswith("https://checkout.wompi.co/p/?"))
        self.assertIn("amount-in-cents=357000", respuesta.url)
        self.assertNotIn("secreto_de_prueba", respuesta.url)
        self.assertEqual(Pago.objects.count(), 1)

    def test_get_no_crea_pago(self):
        respuesta = self.client.get(reverse("facturas_cobrar", args=[self.factura.pk]))
        self.assertEqual(respuesta.status_code, 405)
        self.assertEqual(Pago.objects.count(), 0)


@override_settings(DEBUG=True, PASARELA_SIMULADA=True, WOMPI_EVENTS_SECRET="secreto_eventos")
class FlujoPagoTests(TestCase):
    def crear_factura_de(self, empresa):
        cliente = Cliente.objects.create(
            empresa=empresa, tipo_documento="CC", numero_documento="100000001", nombre="Cliente"
        )
        producto = Producto.objects.create(
            empresa=empresa, codigo="P1", nombre="Producto",
            precio=Decimal("1000.00"), iva_porcentaje=Decimal("19.00"), stock=10,
        )
        return crear_factura(
            empresa=empresa, usuario=self.usuario, cliente=cliente,
            items=[{"producto": producto, "cantidad": 3}],
        )

    def enviar(self, evento):
        with mock.patch("core.pagos.consultar_transaccion", return_value=evento["data"]["transaction"]):
            return self.client.post(
                reverse("wompi_webhook_negocio", args=[self.empresa.pk]),
                data=json.dumps(evento), content_type="application/json"
            )

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Mía", nit="900000050", slug="mia-flujo")
        conectar_pruebas(self.empresa)
        self.ajena = Empresa.objects.create(nombre="Ajena", nit="900000051", slug="ajena-flujo")
        self.usuario = Usuario.objects.create_user(username="f@test.co", email="f@test.co", password="x", first_name="Ana", last_name="Prueba")
        rol = Rol.objects.create(empresa=self.empresa, nombre="Admin", es_admin=True)
        Membresia.objects.create(usuario=self.usuario, empresa=self.empresa, rol=rol)
        self.client.force_login(self.usuario)
        self.factura = self.crear_factura_de(self.empresa)

    def test_cobrar_redirige_al_simulador(self):
        respuesta = self.client.post(reverse("facturas_cobrar", args=[self.factura.pk]))
        pago = Pago.objects.get()
        self.assertEqual(respuesta.url, reverse("pagos_simulador", args=[pago.pk]))

    def test_simulador_aprueba_el_pago(self):
        pago = crear_pago(factura=self.factura)
        self.client.post(reverse("pagos_simulador", args=[pago.pk]), {"resultado": "APPROVED"})
        pago.refresh_from_db()
        self.assertEqual(pago.estado, Pago.Estado.APROBADO)
        self.assertTrue(self.factura.esta_pagada)

    def test_simulador_no_existe_con_debug_false(self):
        pago = crear_pago(factura=self.factura)
        with self.settings(DEBUG=False):
            respuesta = self.client.get(reverse("pagos_simulador", args=[pago.pk]))
        self.assertEqual(respuesta.status_code, 404)

    @override_settings(
        PASARELA_SIMULADA=False,
        WOMPI_PUBLIC_KEY="pub_test_x",
        WOMPI_INTEGRITY_SECRET="secreto_integridad",
        WOMPI_CHECKOUT_URL="https://checkout.wompi.co/p/",
    )
    def test_modo_real_va_a_wompi_sin_exponer_el_secreto(self):
        respuesta = self.client.post(reverse("facturas_cobrar", args=[self.factura.pk]))
        self.assertTrue(respuesta.url.startswith("https://checkout.wompi.co/p/?"))
        self.assertIn("amount-in-cents=357000", respuesta.url)
        self.assertNotIn("secreto_integridad", respuesta.url)

    def test_webhook_repetido_no_cambia_el_pago(self):
        pago = crear_pago(factura=self.factura)
        evento = crear_evento_simulado(pago=pago, status="APPROVED", secreto="secreto_eventos")
        self.assertEqual(self.enviar(evento).status_code, 200)
        pago.refresh_from_db()
        primera_aprobacion = pago.aprobado_en
        self.assertEqual(self.enviar(evento).status_code, 200)
        pago.refresh_from_db()
        self.assertEqual(pago.aprobado_en, primera_aprobacion)

    def test_webhook_rechaza_firma_falsa(self):
        pago = crear_pago(factura=self.factura)
        evento = crear_evento_simulado(pago=pago, status="APPROVED", secreto="secreto_falso")
        self.assertEqual(self.enviar(evento).status_code, 400)
        pago.refresh_from_db()
        self.assertEqual(pago.estado, Pago.Estado.PENDIENTE)

    def test_monto_alterado_no_aprueba(self):
        pago = crear_pago(factura=self.factura)
        evento = crear_evento_simulado(pago=pago, status="APPROVED", secreto="secreto_eventos")
        evento["data"]["transaction"]["amount_in_cents"] = 100
        evento["signature"]["checksum"] = calcular_checksum(evento, "secreto_eventos")
        self.enviar(evento)
        pago.refresh_from_db()
        self.assertEqual(pago.estado, Pago.Estado.ERROR)

    # Antes tenía el mismo nombre que la siguiente y Python la reemplazaba: nunca se ejecutaba
    def test_cobrar_factura_de_otra_empresa_responde_404(self):
        ajena = self.crear_factura_de(self.ajena)
        respuesta = self.client.post(reverse("facturas_cobrar", args=[ajena.pk]))
        self.assertEqual(respuesta.status_code, 404)

    def test_no_cobra_factura_de_otra_empresa(self):
        ajena = self.crear_factura_de(self.ajena)
        respuesta = self.client.post(reverse("facturas_cobrar", args=[ajena.pk]))
        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(Pago.objects.count(), 0)


@override_settings(DEBUG=True, PASARELA_SIMULADA=False, WOMPI_PUBLIC_KEY="pub_test_x")
class ConsultaWompiTests(TestCase):
    """Respaldo del webhook: al volver del checkout se consulta la API de Wompi."""

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Mía", nit="900000060", slug="mia-consulta")
        conectar_pruebas(self.empresa)
        self.usuario = Usuario.objects.create_user(username="c@test.co", email="c@test.co", password="x", first_name="Ana", last_name="Prueba")
        rol = Rol.objects.create(empresa=self.empresa, nombre="Admin", es_admin=True)
        Membresia.objects.create(usuario=self.usuario, empresa=self.empresa, rol=rol)
        self.client.force_login(self.usuario)
        cliente = Cliente.objects.create(
            empresa=self.empresa, tipo_documento="CC", numero_documento="100000001", nombre="Cliente"
        )
        producto = Producto.objects.create(
            empresa=self.empresa, codigo="P1", nombre="Producto",
            precio=Decimal("1000.00"), iva_porcentaje=Decimal("19.00"), stock=10,
        )
        factura = crear_factura(
            empresa=self.empresa, usuario=self.usuario, cliente=cliente,
            items=[{"producto": producto, "cantidad": 3}],
        )
        self.pago = crear_pago(factura=factura)

    def transaccion(self, **cambios):
        datos = {
            "id": "1234-5678-90", "status": "APPROVED", "reference": self.pago.referencia,
            "amount_in_cents": self.pago.monto_centavos, "currency": "COP",
            "payment_method_type": "CARD",
        }
        return {**datos, **cambios}

    def volver_de_wompi(self, transaccion):
        with mock.patch("core.pagos.buscar_transaccion_por_referencia", return_value=transaccion) as consulta:
            respuesta = self.client.get(
                reverse("pagos_resultado", args=[self.pago.pk]), {"id": "1234-5678-90"}
            )
        self.pago.refresh_from_db()
        return respuesta, consulta

    def test_aprobado_en_wompi_aprueba_el_pago(self):
        respuesta, consulta = self.volver_de_wompi(self.transaccion())
        consulta.assert_called_once_with(self.pago.referencia, llaves=credenciales_pago(self.pago))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.pago.estado, Pago.Estado.APROBADO)

    def test_rechazado_en_wompi_rechaza_el_pago(self):
        self.volver_de_wompi(self.transaccion(status="DECLINED"))
        self.assertEqual(self.pago.estado, Pago.Estado.RECHAZADO)

    def test_transaccion_de_otra_referencia_no_cambia_el_pago(self):
        self.volver_de_wompi(self.transaccion(reference="INT-otra"))
        self.assertEqual(self.pago.estado, Pago.Estado.PENDIENTE)

    def test_wompi_no_responde_deja_pendiente(self):
        self.volver_de_wompi(None)
        self.assertEqual(self.pago.estado, Pago.Estado.PENDIENTE)

    def test_consulta_va_a_sandbox_con_llave_de_prueba(self):
        respuesta_api = mock.MagicMock()
        respuesta_api.__enter__.return_value.read.return_value = b'{"data": {"id": "1"}}'
        with mock.patch("core.pagos.urlopen", return_value=respuesta_api) as abrir:
            from .pagos import consultar_transaccion
            self.assertEqual(consultar_transaccion("1234-5678-90", llaves=credenciales_pago(self.pago)), {"id": "1"})
            self.assertIsNone(consultar_transaccion("../admin", llaves=credenciales_pago(self.pago)))
        self.assertEqual(abrir.call_count, 1)
        self.assertEqual(
            abrir.call_args.args[0].full_url, "https://sandbox.wompi.co/v1/transactions/1234-5678-90"
        )


@override_settings(DEBUG=True, PASARELA_SIMULADA=False, WOMPI_PUBLIC_KEY="pub_test_x",
                   WOMPI_INTEGRITY_SECRET="test_integrity_x", WOMPI_PRIVATE_KEY="prv_test_x")
class WompiDesdeLocalTests(ConsultaWompiTests):
    """En 127.0.0.1 Wompi bloquea el redirect-url: se cobra sin él y se busca por referencia."""

    def test_redirect_local_no_se_envia(self):
        from .pagos import url_checkout
        self.assertNotIn("redirect-url", url_checkout(pago=self.pago, redirect_url="http://127.0.0.1:8000/x/"))
        self.assertNotIn("redirect-url", url_checkout(pago=self.pago, redirect_url="http://localhost:8000/x/"))
        self.assertIn("redirect-url", url_checkout(pago=self.pago, redirect_url="https://intersoft.co/x/"))

    def test_sin_id_busca_por_referencia(self):
        with mock.patch("core.pagos.buscar_transaccion_por_referencia",
                        return_value=self.transaccion(status="DECLINED")) as buscar:
            self.client.get(reverse("pagos_resultado", args=[self.pago.pk]))
        buscar.assert_called_once_with(self.pago.referencia, llaves=credenciales_pago(self.pago))
        self.pago.refresh_from_db()
        self.assertEqual(self.pago.estado, Pago.Estado.RECHAZADO)

    def test_busqueda_usa_llave_privada_en_sandbox(self):
        respuesta_api = mock.MagicMock()
        respuesta_api.__enter__.return_value.read.return_value = json.dumps({"data": [
            {"id": "viejo", "created_at": "2026-11-01T10:00:00Z"},
            {"id": "nuevo", "created_at": "2026-11-05T10:00:00Z"},
        ]}).encode()
        with mock.patch("core.pagos.urlopen", return_value=respuesta_api) as abrir:
            from .pagos import buscar_transaccion_por_referencia
            self.assertEqual(buscar_transaccion_por_referencia("INT-abc", llaves=credenciales_pago(self.pago))["id"], "nuevo")
        peticion = abrir.call_args.args[0]
        self.assertEqual(peticion.full_url, "https://sandbox.wompi.co/v1/transactions?reference=INT-abc")
        self.assertEqual(peticion.get_header("Authorization"), "Bearer prv_test_x")

    @override_settings(WOMPI_PRIVATE_KEY="")
    def test_sin_llave_privada_no_consulta(self):
        with mock.patch("core.pagos.urlopen") as abrir:
            from .pagos import buscar_transaccion_por_referencia
            self.assertIsNone(buscar_transaccion_por_referencia("INT-abc", llaves=replace(credenciales_pago(self.pago), privada="")))
        abrir.assert_not_called()


@override_settings(DEBUG=True, PASARELA_SIMULADA=False, WOMPI_PUBLIC_KEY="pub_test_x",
                   WOMPI_INTEGRITY_SECRET="test_integrity_x", WOMPI_PRIVATE_KEY="prv_test_x")
class PagoPendienteTests(ConsultaWompiTests):
    """Un pago aprobado en Wompi se refleja al volver, sin pasar por la página de resultado."""

    def test_lista_muestra_verificar_en_vez_de_pagar(self):
        with mock.patch("core.pagos.buscar_transaccion_por_referencia") as buscar:
            html = self.client.get(reverse("facturas_lista")).content.decode()
        buscar.assert_not_called()  # la lista no llama a Wompi
        self.assertIn("Verificar pago", html)
        self.assertNotIn("Pagar con Wompi", html)

    def test_detalle_consulta_wompi_y_marca_pagada(self):
        with mock.patch("core.pagos.buscar_transaccion_por_referencia", return_value=self.transaccion()):
            html = self.client.get(reverse("facturas_detalle", args=[self.pago.factura_id])).content.decode()
        self.pago.refresh_from_db()
        self.assertEqual(self.pago.estado, Pago.Estado.APROBADO)
        self.assertNotIn("Pagar con Wompi", html)

    def test_no_cobra_dos_veces_si_wompi_ya_aprobo(self):
        with mock.patch("core.pagos.buscar_transaccion_por_referencia", return_value=self.transaccion()):
            respuesta = self.client.post(reverse("facturas_cobrar", args=[self.pago.factura_id]))
        self.assertEqual(respuesta.url, reverse("facturas_lista"))
        self.assertEqual(Pago.objects.count(), 1)
        self.pago.refresh_from_db()
        self.assertEqual(self.pago.estado, Pago.Estado.APROBADO)


class AislamientoPanelTests(TestCase):
    """Otra empresa nunca ve ni cambia lo de este negocio: cada vista responde 404."""

    def setUp(self):
        self.mia = Empresa.objects.create(nombre="Mía", nit="900000070", slug="mia-aislada")
        self.ajena = Empresa.objects.create(nombre="Ajena", nit="900000071", slug="ajena-aislada")
        self.usuario = Usuario.objects.create_user(username="m@test.co", email="m@test.co", password="x", first_name="Ana", last_name="Prueba")
        rol = Rol.objects.create(empresa=self.mia, nombre="Admin", es_admin=True)
        Membresia.objects.create(usuario=self.usuario, empresa=self.mia, rol=rol)
        self.client.force_login(self.usuario)

        dueno_ajeno = Usuario.objects.create_user(username="otro@test.co", email="otro@test.co", password="x", first_name="Ana", last_name="Prueba")
        self.categoria = Categoria.objects.create(empresa=self.ajena, nombre="Categoría Ajena")
        self.cliente = Cliente.objects.create(empresa=self.ajena, tipo_documento="CC", numero_documento="100000009", nombre="Ajeno")
        self.producto = Producto.objects.create(
            empresa=self.ajena, codigo="AJ1", nombre="Ajeno", precio=Decimal("1000"), stock=10
        )
        self.factura = crear_factura(
            empresa=self.ajena, usuario=dueno_ajeno, cliente=self.cliente,
            items=[{"producto": self.producto, "cantidad": 1}],
        )
        from datetime import timedelta
        from django.utils import timezone
        self.pedido = Pedido.objects.create(
            empresa=self.ajena,
            comprador=dueno_ajeno,
            numero=1,
            total=Decimal("1000"),
            expira_en=timezone.now() + timedelta(minutes=30),
            tipo_documento="CC",
            numero_documento="9",
            nombre="Ajeno",
            email="otro@test.co",
            telefono="3001234567",
            departamento="Meta",
            ciudad="Acacías",
            direccion="Calle 1",
        )

    def test_clientes_editar(self):
        url = reverse("clientes_editar", args=[self.cliente.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        respuesta = self.client.post(url, {"tipo_documento": "CC", "numero_documento": "9", "nombre": "Cambiado"})
        self.assertEqual(respuesta.status_code, 404)
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.nombre, "Ajeno")

    def test_productos_editar(self):
        url = reverse("productos_editar", args=[self.producto.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        respuesta = self.client.post(url, {"codigo": "AJ1", "nombre": "Cambiado", "precio": "1", "iva_porcentaje": "0", "stock_minimo": "0"})
        self.assertEqual(respuesta.status_code, 404)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.nombre, "Ajeno")

    def test_productos_kardex(self):
        self.assertEqual(self.client.get(reverse("productos_kardex", args=[self.producto.pk])).status_code, 404)

    def test_productos_movimiento(self):
        url = reverse("productos_movimiento", args=[self.producto.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        respuesta = self.client.post(url, {"tipo": "entrada", "cantidad": "5", "referencia": "x"})
        self.assertEqual(respuesta.status_code, 404)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 9)

    def test_facturas_detalle(self):
        self.assertEqual(self.client.get(reverse("facturas_detalle", args=[self.factura.pk])).status_code, 404)

    def test_facturas_anular(self):
        respuesta = self.client.post(reverse("facturas_anular", args=[self.factura.pk]))
        self.assertEqual(respuesta.status_code, 404)
        self.factura.refresh_from_db()
        self.assertEqual(self.factura.estado, Factura.Estado.EMITIDA)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 9)

    def test_categorias_editar_y_eliminar(self):
        url_editar = reverse("categorias_editar", args=[self.categoria.pk])
        self.assertEqual(self.client.get(url_editar).status_code, 404)
        self.assertEqual(self.client.post(url_editar, {"nombre": "Cambiada"}).status_code, 404)
        url_eliminar = reverse("categorias_eliminar", args=[self.categoria.pk])
        self.assertEqual(self.client.post(url_eliminar).status_code, 404)
        self.categoria.refresh_from_db()
        self.assertEqual(self.categoria.nombre, "Categoría Ajena")
        self.assertTrue(self.categoria.activa)

    def test_pedidos_panel_detalle(self):
        url = reverse("pedidos_panel_detalle", args=[self.pedido.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.post(url, {"accion": "actualizar_envio", "estado_envio": "enviado"}).status_code,
            404,
        )


class CategoriasCRUDTests(TestCase):
    """Pruebas del CRUD de categorías en el panel, bloqueo por productos activos y permisos."""

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Cat Test", nit="900000180", slug="cat-test")
        self.admin = Usuario.objects.create_user(username="admin-cat@test.co", email="admin-cat@test.co", password="x", first_name="Ana", last_name="Prueba")
        rol_admin = Rol.objects.create(empresa=self.empresa, nombre="Admin", es_admin=True)
        Membresia.objects.create(usuario=self.admin, empresa=self.empresa, rol=rol_admin)
        self.client.force_login(self.admin)

    def test_crear_listar_editar_y_evitar_duplicados(self):
        resp_crear = self.client.post(reverse("categorias_crear"), {"nombre": "  Panadería artesanal  "}, follow=True)
        self.assertEqual(resp_crear.status_code, 200)
        categoria = Categoria.objects.get(empresa=self.empresa)
        self.assertEqual(categoria.nombre, "Panadería artesanal")

        # No permite duplicar el nombre en la misma empresa
        form_dup = CategoriaForm(data={"nombre": "panadería artesanal"}, empresa=self.empresa)
        self.assertFalse(form_dup.is_valid())
        self.assertIn("nombre", form_dup.errors)

        # Editar
        resp_editar = self.client.post(
            reverse("categorias_editar", args=[categoria.pk]),
            {"nombre": "Repostería"},
            follow=True,
        )
        self.assertEqual(resp_editar.status_code, 200)
        categoria.refresh_from_db()
        self.assertEqual(categoria.nombre, "Repostería")

    def test_bloquea_eliminar_categoria_con_productos_activos_y_permite_cuando_se_desactivan(self):
        categoria = Categoria.objects.create(empresa=self.empresa, nombre="Bebidas")
        producto = Producto.objects.create(
            empresa=self.empresa,
            categoria=categoria,
            codigo="BEB-1",
            nombre="Café",
            precio=Decimal("5000"),
            activo=True,
        )
        resp_bloqueada = self.client.post(reverse("categorias_eliminar", args=[categoria.pk]), follow=True)
        self.assertContains(resp_bloqueada, "productos activos asociados")
        categoria.refresh_from_db()
        self.assertTrue(categoria.activa)

        # Al desactivar el producto, sí permite eliminar lógicamente la categoría
        producto.activo = False
        producto.save(update_fields=["activo"])
        resp_ok = self.client.post(reverse("categorias_eliminar", args=[categoria.pk]), follow=True)
        self.assertEqual(resp_ok.status_code, 200)
        categoria.refresh_from_db()
        self.assertFalse(categoria.activa)

    def test_permisos_de_inventario_en_categorias(self):
        lector = Usuario.objects.create_user(username="lector-cat@test.co", email="lector-cat@test.co", password="x", first_name="Ana", last_name="Prueba")
        rol_lector = Rol.objects.create(empresa=self.empresa, nombre="Solo ver", es_admin=False)
        perm_ver, _ = Permiso.objects.get_or_create(codigo="inventario.ver", defaults={"descripcion": "Ver inventario"})
        rol_lector.permisos.add(perm_ver)
        Membresia.objects.create(usuario=lector, empresa=self.empresa, rol=rol_lector)

        self.client.force_login(lector)
        self.assertEqual(self.client.get(reverse("categorias_lista")).status_code, 200)
        self.assertEqual(self.client.get(reverse("categorias_crear")).status_code, 403)




class PerfilUsuarioTests(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            username="perfil@test.co",
            email="perfil@test.co",
            password="Clave#2026",
            first_name="Miguel",
            last_name="Ortiz",
        )

    def test_perfil_requiere_login(self):
        respuesta = self.client.get(reverse("perfil"))
        self.assertEqual(respuesta.status_code, 302)

    def test_usuario_sin_empresa_ve_y_edita_su_perfil_con_foto(self):
        import io
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (40, 40), color=(15, 42, 92)).save(buffer, format="PNG")
        foto = SimpleUploadedFile("avatar.png", buffer.getvalue(), content_type="image/png")

        self.client.force_login(self.usuario)
        with tempfile.TemporaryDirectory() as media_tmp, override_settings(MEDIA_ROOT=media_tmp):
            resp_get = self.client.get(reverse("perfil"))
            self.assertEqual(resp_get.status_code, 200)
            self.assertContains(resp_get, "Miguel Ortiz")

            resp_post = self.client.post(
                reverse("perfil"),
                {
                    "first_name": "Miguel Angel",
                    "last_name": "Ortiz Castillo",
                    "telefono": "3001112233",
                    "cargo": "Director General",
                    "descripcion": "Apasionado por el desarrollo de software y ERP.",
                    "foto": foto,
                },
                follow=True,
            )
            self.assertEqual(resp_post.status_code, 200)
            self.usuario.refresh_from_db()
            self.assertEqual(self.usuario.first_name, "Miguel Angel")
            self.assertEqual(self.usuario.last_name, "Ortiz Castillo")
            self.assertEqual(self.usuario.cargo, "Director General")
            self.assertEqual(self.usuario.telefono, "3001112233")
            self.assertIn("Apasionado por el desarrollo", self.usuario.descripcion)
            self.assertTrue(bool(self.usuario.foto.name))
            self.assertContains(resp_post, self.usuario.foto.url)

    def test_usuario_con_empresa_tiene_enlace_a_perfil_en_panel(self):
        empresa = Empresa.objects.create(nombre="InterSoft Demo", nit="900900111", slug="intersoft-demo")
        rol = Rol.objects.create(empresa=empresa, nombre="Admin", es_admin=True)
        Membresia.objects.create(usuario=self.usuario, empresa=empresa, rol=rol)
        self.client.force_login(self.usuario)
        resp_panel = self.client.get(reverse("dashboard"))
        self.assertContains(resp_panel, reverse("perfil"))
        resp_perfil = self.client.get(reverse("perfil"))
        self.assertContains(resp_perfil, "InterSoft Demo")


    def test_admin_actualiza_perfil_de_negocio_con_logo_y_descripcion(self):
        import io
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        empresa = Empresa.objects.create(
            nombre="InterSoft Tienda",
            nit="900900222",
            slug="intersoft-tienda",
            direccion="Calle 10 # 20-30",
            telefono="3004445566",
        )
        rol = Rol.objects.create(empresa=empresa, nombre="Admin", es_admin=True)
        Membresia.objects.create(usuario=self.usuario, empresa=empresa, rol=rol)
        self.client.force_login(self.usuario)

        buffer = io.BytesIO()
        Image.new("RGB", (40, 40), color=(16, 185, 129)).save(buffer, format="PNG")
        logo = SimpleUploadedFile("logo.png", buffer.getvalue(), content_type="image/png")

        with tempfile.TemporaryDirectory() as media_tmp, override_settings(MEDIA_ROOT=media_tmp):
            resp_get = self.client.get(reverse("negocio_datos"))
            self.assertEqual(resp_get.status_code, 200)
            self.assertContains(resp_get, "Perfil del negocio")

            resp_post = self.client.post(
                reverse("negocio_datos"),
                {
                    "direccion": "Carrera 15 # 80-20",
                    "telefono": "6015559988",
                    "email": "hola@intersoft.co",
                    "sitio_web": "https://intersoft.co",
                    "descripcion": "Soluciones ERP y tecnología para comercios.",
                    "logo": logo,
                },
            )
            self.assertRedirects(resp_post, reverse("dashboard"))
            empresa.refresh_from_db()
            self.assertEqual(empresa.sitio_web, "https://intersoft.co")
            self.assertIn("Soluciones ERP", empresa.descripcion)
            self.assertTrue(bool(empresa.logo.name))

            resp_tienda = self.client.get(reverse("tienda_negocio", args=[empresa.slug]))
            self.assertContains(resp_tienda, "Soluciones ERP y tecnología para comercios.")
            self.assertContains(resp_tienda, empresa.logo.url)


    def test_recuperacion_de_contrasena_flujo_completo(self):
        from django.core import mail

        resp_login = self.client.get(reverse("login"))
        self.assertContains(resp_login, reverse("password_reset"))

        resp_solicitud = self.client.post(
            reverse("password_reset"),
            {"email": self.usuario.email},
            follow=True,
        )
        self.assertEqual(resp_solicitud.status_code, 200)
        self.assertContains(resp_solicitud, "Revisa tu correo")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("recuperar-contrasena/", mail.outbox[0].body)

        # Extraer URL de confirmación desde el correo enviado
        import re
        coincidencia = re.search(r"https?://[^/]+(/recuperar-contrasena/[^\s]+)", mail.outbox[0].body)
        self.assertIsNotNone(coincidencia)
        url_confirmar = coincidencia.group(1)

        resp_form = self.client.get(url_confirmar, follow=True)
        self.assertEqual(resp_form.status_code, 200)
        url_set_password = resp_form.redirect_chain[-1][0]

        resp_confirm = self.client.post(
            url_set_password,
            {"new_password1": "Torta#Fresa-2026!", "new_password2": "Torta#Fresa-2026!"},
            follow=True,
        )
        self.assertEqual(resp_confirm.status_code, 200)
        self.assertContains(resp_confirm, "Contraseña actualizada")

        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("Torta#Fresa-2026!"))


    def test_enlace_incompleto_de_recuperacion_muestra_pagina_amigable(self):
        resp = self.client.get("/recuperar-contrasena/YTIiZGI1NmYtN2VjNS00NmQ5LTIjMDgtYT=")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Enlace inválido o vencido")
