"""Pruebas de regresión de la Auditoría QA Extrema (QA-01 a QA-19)."""
from datetime import date, datetime, UTC
from decimal import Decimal
import io

import openpyxl
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from datos_personales.forms import SolicitudDatosForm

from . import erp_services
from .forms import ClienteForm
from .forms_tienda import RegistroCompradorForm
from .importaciones import importar_productos_excel
from .models import (
    Bodega,
    Cliente,
    Compra,
    Empresa,
    Empleado,
    Membresia,
    Permiso,
    Producto,
    Proveedor,
    Rol,
    Servicio,
    Usuario,
    Cita,
)


class AuditoriaQAExtremaTests(TestCase):
    """Regresión para los defectos P0–P3 detectados en la auditoría QA extrema."""

    def setUp(self):
        self.dueno = Usuario.objects.create_user(
            username="dueno.qa@ejemplo.co",
            email="dueno.qa@ejemplo.co",
            password="ClaveSegura2026!",
            first_name="Dueño",
            last_name="QA",
        )
        self.comprador = Usuario.objects.create_user(
            username="comprador.qa@ejemplo.co",
            email="comprador.qa@ejemplo.co",
            password="ClaveSegura2026!",
            first_name="Comprador",
            last_name="QA",
        )
        self.empresa = Empresa.objects.create(
            nombre="Empresa Auditoría QA",
            nit="901777666-8",
            slug="empresa-auditoria-qa",
            direccion="Calle 10 # 20-30",
            telefono="3001234567",
            activa=True,
        )
        self.rol_admin = Rol.objects.create(empresa=self.empresa, nombre="Administrador", es_admin=True)
        Membresia.objects.create(usuario=self.dueno, empresa=self.empresa, rol=self.rol_admin, activa=True)
        self.bodega = Bodega.objects.create(
            empresa=self.empresa, nombre="Principal", es_principal=True, vende_en_linea=True, activa=True
        )
        self.producto = Producto.objects.create(
            empresa=self.empresa,
            codigo="PROD-QA-1",
            nombre="Producto QA",
            precio=Decimal("25000.00"),
            iva_porcentaje=Decimal("0"),
            stock=10,
            publicado=True,
            activo=True,
        )

    def _excel_bytes(self, filas):
        """Genera un archivo .xlsx en memoria a partir de una lista de filas."""
        wb = openpyxl.Workbook()
        ws = wb.active
        for fila in filas:
            ws.append(fila)
        buf = io.BytesIO()
        wb.save(buf)
        return SimpleUploadedFile("productos.xlsx", buf.getvalue())

    def test_qa01_nul_bytes_en_querystring_no_dan_500(self):
        """QA-01: El byte NUL (%00) en buscadores GET se limpia sin provocar HTTP 500."""
        resp = self.client.get("/?q=%00prueba")
        self.assertEqual(resp.status_code, 200)

    def test_qa02_qa03_importacion_excel_nan_infinity_duplicado_case(self):
        """QA-02/QA-03: Excel rechaza NaN, Infinity, duplicados case-insensitive y precios extremos."""
        archivo = self._excel_bytes([
            ["codigo", "nombre", "precio", "stock_inicial", "stock_minimo"],
            ["prod-qa-1", "Duplicado case", "10000", "1", "0"],
            ["NAN-01", "Precio NaN", "NaN", "Infinity", "0"],
        ])
        resultado = importar_productos_excel(empresa=self.empresa, archivo=archivo, usuario=self.dueno)
        self.assertEqual(resultado["creados"], 0)
        self.assertEqual(len(resultado["errores"]), 2)

    def test_qa04_busqueda_pedidos_superindice_y_entero_gigante(self):
        """QA-04: /pedidos/?q=² y enteros > INT32 responden HTTP 200 sin 500."""
        self.client.force_login(self.comprador)
        for q in ("%C2%B2", "999999999999999999999999999999"):
            resp = self.client.get(f"{reverse('mis_pedidos')}?q={q}")
            self.assertEqual(resp.status_code, 200)

    def test_qa06_agenda_overflow_fecha_lanza_validation_error(self):
        """QA-06: Agendar 9999-12-31T23:30 + 1440 min convierte OverflowError en ValidationError."""
        cliente = Cliente.objects.create(
            empresa=self.empresa, tipo_documento="CC", numero_documento="102030", nombre="Cliente Cita"
        )
        empleado = Empleado.objects.create(
            empresa=self.empresa, documento="102031", nombre="Profesional QA", salario_base=Decimal("2000000")
        )
        servicio = Servicio.objects.create(
            empresa=self.empresa, nombre="Servicio Largo", duracion_minutos=1440, precio=Decimal("50000")
        )
        cita = Cita(
            empresa=self.empresa,
            cliente=cliente,
            empleado=empleado,
            servicio=servicio,
            inicio=datetime(9999, 12, 31, 23, 30, tzinfo=UTC),
        )
        with self.assertRaises(ValidationError):
            erp_services.reservar_cita(cita)

    def test_qa07_rbac_estricto_equipo_no_permite_solo_negocio_editar(self):
        """QA-07: Un rol con solo negocio.editar recibe HTTP 403 en /panel/equipo/."""
        editor = Usuario.objects.create_user(
            username="editor.qa@ejemplo.co",
            email="editor.qa@ejemplo.co",
            password="ClaveSegura2026!",
            first_name="Editor",
            last_name="QA",
        )
        rol_editor = Rol.objects.create(empresa=self.empresa, nombre="Editor Negocio", es_admin=False)
        perm, _ = Permiso.objects.get_or_create(codigo="negocio.editar", defaults={"nombre": "Editar negocio"})
        rol_editor.permisos.add(perm)
        Membresia.objects.create(usuario=editor, empresa=self.empresa, rol=rol_editor, activa=True)

        self.client.force_login(editor)
        resp = self.client.get(reverse("equipo_lista"))
        self.assertEqual(resp.status_code, 403)

    def test_qa15_dueno_no_puede_auto_resenar_su_producto(self):
        """QA-15: Un miembro activo de la empresa no puede calificar sus propios productos."""
        self.client.force_login(self.dueno)
        resp = self.client.post(
            reverse("comentar", args=[self.producto.pk]),
            {"calificacion": 5, "texto": "Excelente producto propio"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.producto.comentarios.count(), 0)

    def test_qa16_registro_rechaza_password_masiva(self):
        """QA-16: Registro rechaza contraseñas de más de 64 caracteres (LIMITE_CONTRASENA, anti-DoS de hashing)."""
        clave_enorme = "A1!" + ("x" * 200)
        form = RegistroCompradorForm(
            {
                "first_name": "Ana",
                "last_name": "Pérez",
                "email": "ana.larga@gmail.com",
                "password1": clave_enorme,
                "password2": clave_enorme,
                "acepta_datos": True,
                "mayor_edad": True,
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("password1", form.errors)

    def test_qa17_nit_duplicado_sin_guion_y_compra_vencimiento(self):
        """QA-17: ClienteForm detecta NIT duplicado con/sin guion; Compra rechaza vencimiento < fecha."""
        Cliente.objects.create(
            empresa=self.empresa, tipo_documento="NIT", numero_documento="900123456-8", nombre="Empresa Uno"
        )
        form_cli = ClienteForm(
            {"tipo_documento": "NIT", "numero_documento": "9001234568", "nombre": "Empresa Dos"},
            empresa=self.empresa,
        )
        self.assertFalse(form_cli.is_valid())
        self.assertIn("numero_documento", form_cli.errors)

        prov = Proveedor.objects.create(empresa=self.empresa, documento="800111222-7", nombre="Proveedor QA")
        compra = Compra(
            empresa=self.empresa,
            proveedor=prov,
            referencia="FAC-01",
            fecha=date(2026, 11, 30),
            vencimiento=date(2026, 11, 20),
        )
        with self.assertRaises(ValidationError):
            compra.clean()

    def test_qa19_solicitud_datos_tope_2000_en_servidor(self):
        """QA-19: SolicitudDatosForm rechaza en servidor detalles mayores a 2.000 caracteres."""
        form = SolicitudDatosForm({"tipo": "consulta", "detalle": "X" * 2005})
        self.assertFalse(form.is_valid())
        self.assertIn("detalle", form.errors)
