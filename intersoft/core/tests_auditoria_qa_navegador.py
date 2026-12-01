"""Pruebas de regresión de la auditoría QA exploratoria en navegador y de valores límite."""
from datetime import date
from decimal import Decimal
import io

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
import openpyxl

from core import bodegas
from core.importaciones import importar_productos_excel
from core.models import (
    Categoria,
    Cita,
    Cliente,
    Comentario,
    Compra,
    CuentaTesoreria,
    Empleado,
    Membresia,
    MovimientoInventario,
    MovimientoTesoreria,
    Permiso,
    Producto,
    Proveedor,
    Rol,
    Servicio,
)
from core.negocios import registrar_negocio
from core.permisos import sincronizar_catalogo_permisos
from core.services import crear_factura, registrar_movimiento
from suscripciones.services import cambiar_plan

Usuario = get_user_model()


def _libro_excel(filas):
    wb = openpyxl.Workbook()
    ws = wb.active
    for fila in filas:
        ws.append(fila)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


class AuditoriaQARegresionTests(TestCase):
    """Cubre los defectos P0, P1 y P2 hallados durante la auditoría QA en navegador."""

    def setUp(self):
        sincronizar_catalogo_permisos()
        self.dueno = Usuario.objects.create_user(
            username="dueno.qa@prueba.co",
            email="dueno.qa@prueba.co",
            password="Qa#Limite-2026!",
            first_name="Dueno",
            last_name="Prueba",
        )
        self.empresa = registrar_negocio(
            usuario=self.dueno,
            datos={
                "nombre": "Comercial QA SAS",
                "nit": "901222333-4",
                "email": "contacto@comercialqa.co",
                "telefono": "601 234 5678",
                "direccion": "Calle 10 # 20-30",
            },
        )
        from datos_personales.services import registrar_autorizacion

        registrar_autorizacion(self.dueno, medio="prueba", mayor_de_edad=True)
        self.categoria = Categoria.objects.create(empresa=self.empresa, nombre="General")
        self.producto = Producto.objects.create(
            empresa=self.empresa,
            categoria=self.categoria,
            codigo="QA-001",
            nombre="Producto QA",
            precio=Decimal("10000.00"),
            iva_porcentaje=Decimal("19.00"),
            publicado=True,
        )
        self.bodega = bodegas.bodega_principal(self.empresa)
        registrar_movimiento(
            empresa=self.empresa,
            producto=self.producto,
            tipo=MovimientoInventario.Tipo.ENTRADA,
            cantidad=10,
            usuario=self.dueno,
            bodega=self.bodega,
        )
        self.cliente = Cliente.objects.create(
            empresa=self.empresa,
            tipo_documento="CC",
            numero_documento="1020304050",
            nombre="Cliente QA",
            email="cliente@prueba.co",
        )
        self.client.force_login(self.dueno)

    def test_nul_byte_en_buscadores_get_no_genera_error_500(self):
        rutas = [
            "/?categoria=&q=%00",
            "/buscar/sugerencias/?q=pan%00",
            "/pedidos/?q=%00",
            "/panel/productos/?q=%00",
            "/panel/clientes/?q=%00",
            "/panel/pedidos/?q=%00",
            "/panel/categorias/?q=%00",
            "/panel/pos/productos/?q=%00",
            "/panel/pos/clientes/?q=%00",
            "/panel/erp/proveedores/?q=%00",
            "/panel/erp/compras/?q=%00",
            "/panel/erp/contabilidad/?q=%00",
            "/panel/erp/agenda/?q=%00",
            "/panel/erp/nomina/?q=%00",
            "/panel/erp/cartera/?q=%00",
            "/panel/erp/tesoreria/?q=%00",
        ]
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                resp = self.client.get(ruta)
                self.assertLess(resp.status_code, 500)

    def test_pedidos_y_pqrs_con_parametros_extremos_no_fallan(self):
        self.assertEqual(self.client.get("/pedidos/?q=%C2%B2").status_code, 200)
        self.assertEqual(self.client.get("/pedidos/?q=999999999999999999999999999999").status_code, 200)
        self.assertEqual(self.client.get("/pqrs/nueva/?pedido=no-es-un-uuid").status_code, 200)
        self.assertEqual(self.client.get("/pqrs/nueva/?pedido=12345").status_code, 200)

    def test_importar_excel_rechaza_nan_infinity_limites_duplicados_ci_y_cupo_plan(self):
        # 1. NaN e Infinity no lanzan HTTP 500
        res_nan = importar_productos_excel(
            empresa=self.empresa,
            archivo=_libro_excel([["codigo", "nombre", "precio"], ["NAN1", "Prod NaN", "NaN"]]),
            usuario=self.dueno,
        )
        self.assertEqual(res_nan["creados"], 0)
        self.assertTrue(res_nan["errores"])

        res_inf = importar_productos_excel(
            empresa=self.empresa,
            archivo=_libro_excel(
                [["codigo", "nombre", "precio", "stock_inicial"], ["INF1", "Prod Inf", 1000, "Infinity"]]
            ),
            usuario=self.dueno,
        )
        self.assertEqual(res_inf["creados"], 0)
        self.assertTrue(res_inf["errores"])

        # 2. Duplicados mayúsculas/minúsculas y límites del negocio
        res_dup = importar_productos_excel(
            empresa=self.empresa,
            archivo=_libro_excel(
                [["codigo", "nombre", "precio"], ["DUP-CI", "Uno", 1000], ["dup-ci", "Dos", 2000]]
            ),
            usuario=self.dueno,
        )
        self.assertEqual(res_dup["creados"], 0)

        res_lim = importar_productos_excel(
            empresa=self.empresa,
            archivo=_libro_excel(
                [
                    ["codigo", "nombre", "categoria", "precio", "iva_porcentaje", "stock_minimo"],
                    ["BYP-1", "Exceso", "=@*#<script>", 5_000_000_000, "19.999", 99_999_999],
                ]
            ),
            usuario=self.dueno,
        )
        self.assertEqual(res_lim["creados"], 0)
        self.assertEqual(len(res_lim["errores"]), 1)

        # 3. Cupo de productos del plan Gratis (20 productos)
        cambiar_plan(self.empresa, "gratis")
        filas = [["codigo", "nombre", "precio"]] + [[f"G-{i:02d}", f"Prod {i}", 1000] for i in range(25)]
        res_cupo = importar_productos_excel(
            empresa=self.empresa, archivo=_libro_excel(filas), usuario=self.dueno
        )
        self.assertEqual(res_cupo["creados"], 0)
        self.assertIn("cupo", res_cupo["errores"][0]["error"])

    def test_conteo_fisico_permite_diferencias_mayores_a_un_millon(self):
        registrar_movimiento(
            empresa=self.empresa,
            producto=self.producto,
            tipo=MovimientoInventario.Tipo.ENTRADA,
            cantidad=1_000_000,
            usuario=self.dueno,
            bodega=self.bodega,
        )
        registrar_movimiento(
            empresa=self.empresa,
            producto=self.producto,
            tipo=MovimientoInventario.Tipo.ENTRADA,
            cantidad=1_000_000,
            usuario=self.dueno,
            bodega=self.bodega,
        )
        bodegas.aplicar_conteo_fisico(
            empresa=self.empresa,
            bodega=self.bodega,
            conteos={str(self.producto.pk): 0},
            usuario=self.dueno,
        )
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 0)

    def test_agenda_cerca_del_anio_9999_no_lanza_overflow_500(self):
        emp = Empleado.objects.create(
            empresa=self.empresa, nombre="Ana Gómez", documento="10998877", cargo="Estilista", salario_base=2_000_000
        )
        srv = Servicio.objects.create(
            empresa=self.empresa, nombre="Jornada", precio=50_000, duracion_minutos=1440
        )
        resp = self.client.post(
            reverse("erp_crear", args=["agenda"]),
            {
                "cliente": str(self.cliente.pk),
                "empleado": str(emp.pk),
                "servicio": str(srv.pk),
                "inicio": "9999-12-31T23:30",
                "observaciones": "",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Cita.objects.filter(empresa=self.empresa).exists())

    def test_detalle_factura_muestra_boton_anular_y_compra_valida_vencimiento(self):
        factura = crear_factura(
            empresa=self.empresa,
            usuario=self.dueno,
            cliente=self.cliente,
            items=[{"producto": self.producto, "cantidad": 1}],
        )
        resp = self.client.get(reverse("facturas_detalle", args=[factura.pk]))
        self.assertContains(resp, reverse("facturas_anular", args=[factura.pk]))

        prov = Proveedor.objects.create(empresa=self.empresa, nombre="Prov SAS", documento="900555666-1")
        compra_inv = Compra(
            empresa=self.empresa,
            proveedor=prov,
            referencia="F-001",
            fecha=date(2026, 11, 26),
            vencimiento=date(2020, 1, 1),
        )
        with self.assertRaises(ValidationError):
            compra_inv.full_clean()

        cta = CuentaTesoreria.objects.create(empresa=self.empresa, nombre="Caja General", tipo="caja")
        mov = MovimientoTesoreria(
            empresa=self.empresa, cuenta=cta, tipo="ingreso", concepto="Abono inicial", monto=Decimal("5000"),
            usuario=self.dueno,
        )
        self.assertIn("Abono inicial", str(mov))

    def test_equipo_respeta_rbac_y_cupo_y_valida_correo(self):
        rol_solo_negocio = Rol.objects.create(empresa=self.empresa, nombre="Solo Negocio", es_admin=False)
        rol_solo_negocio.permisos.add(Permiso.objects.get(codigo="negocio.editar"))
        rol_gestor_equipo = Rol.objects.create(empresa=self.empresa, nombre="Gestor Equipo", es_admin=False)
        rol_gestor_equipo.permisos.add(Permiso.objects.get(codigo="equipo.gestionar"))

        gestor_negocio = Usuario.objects.create_user(
            username="gestor@prueba.co",
            email="gestor@prueba.co",
            password="Qa#Limite-2026!",
            first_name="Gestor",
            last_name="Uno",
        )
        gestor_equipo = Usuario.objects.create_user(
            username="rrhh@prueba.co",
            email="rrhh@prueba.co",
            password="Qa#Limite-2026!",
            first_name="Recursos",
            last_name="Humanos",
        )
        from datos_personales.services import registrar_autorizacion

        registrar_autorizacion(gestor_negocio, medio="prueba", mayor_de_edad=True)
        registrar_autorizacion(gestor_equipo, medio="prueba", mayor_de_edad=True)
        Membresia.objects.create(usuario=gestor_negocio, empresa=self.empresa, rol=rol_solo_negocio, activa=True)
        Membresia.objects.create(usuario=gestor_equipo, empresa=self.empresa, rol=rol_gestor_equipo, activa=True)

        # 1. Quien solo tiene negocio.editar recibe 403 en /panel/equipo/ (sin escalación de privilegios)
        self.client.force_login(gestor_negocio)
        self.assertEqual(self.client.get(reverse("equipo_lista")).status_code, 403)
        self.assertEqual(self.client.get(reverse("equipo_miembro_crear")).status_code, 403)

        # 2. Correo con >64 caracteres antes de @ es rechazado en creación de miembros
        self.client.force_login(gestor_equipo)
        resp_largo = self.client.post(
            reverse("equipo_miembro_crear"),
            {
                "email": ("a" * 65) + "@prueba.co",
                "first_name": "Correo",
                "last_name": "Largo",
                "rol": str(rol_solo_negocio.pk),
                "password": "Qa#Limite-2026!",
            },
        )
        self.assertEqual(resp_largo.status_code, 200)
        self.assertContains(resp_largo, "64 caracteres")

        # 3. Al llegar a 5 miembros activos, tanto GET como POST bloquean el #6
        for i in range(2):
            u = Usuario.objects.create_user(
                username=f"m{i}@prueba.co",
                email=f"m{i}@prueba.co",
                password="Qa#Limite-2026!",
                first_name="Miembro",
                last_name="Extra",
            )
            Membresia.objects.create(usuario=u, empresa=self.empresa, rol=rol_solo_negocio, activa=True)

        self.assertRedirects(self.client.get(reverse("equipo_miembro_crear")), reverse("suscripcion_panel"))
        resp_post = self.client.post(
            reverse("equipo_miembro_crear"),
            {
                "email": "sexto@prueba.co",
                "first_name": "Sexto",
                "last_name": "Usuario",
                "rol": str(rol_solo_negocio.pk),
                "password": "Qa#Limite-2026!",
            },
        )
        self.assertRedirects(resp_post, reverse("suscripcion_panel"))
        self.assertEqual(Membresia.objects.filter(empresa=self.empresa, activa=True).count(), 5)

    def test_soporte_rechaza_svg_disfrazado_de_png_y_bloquea_autoresena(self):
        falso_png = SimpleUploadedFile(
            "falso.png",
            b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></svg>',
            content_type="image/png",
        )
        resp_rep = self.client.post(
            reverse("soporte_reportar_problema"),
            {"url": "/panel/", "descripcion": "Fallo visual", "captura": falso_png},
        )
        self.assertEqual(resp_rep.status_code, 200)
        self.assertContains(resp_rep, "imagen real válida")

        self.client.post(
            reverse("comentar", args=[self.producto.pk]),
            {"calificacion": 5, "texto": "Excelente mi propio producto"},
        )
        self.assertFalse(Comentario.objects.filter(producto=self.producto, autor=self.dueno).exists())
