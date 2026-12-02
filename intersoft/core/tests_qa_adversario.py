"""Pruebas adversarias de QA: fuzzing de UUIDs, borde $0 Wompi, sesión corrupta y XSS en correos."""
from decimal import Decimal

from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse

from . import compras, reservas
from .models import CuponTienda, ItemCarrito, Producto, Usuario
from .negocios import registrar_negocio
from .testing_pagos import conectar_pruebas

DATOS_ENVIO = {
    "tipo_documento": "CC",
    "numero_documento": "10101010",
    "nombre": "Ana QA",
    "email": "ana-qa@ejemplo.co",
    "telefono": "3001234567",
    "departamento": "Antioquia",
    "ciudad": "Medellín",
    "direccion": "Calle 10 # 20-30",
    "indicaciones": "",
}


class QAAdversarioTests(TestCase):
    """Intenta romper el sistema con entradas maliciosas, UUIDs corruptos y casos borde financieros."""

    def setUp(self):
        self.dueno = Usuario.objects.create_user(
            username="qa-dueno@alfa.co",
            email="qa-dueno@alfa.co",
            password="Password123*",
            first_name="Carlos",
            last_name="Dueno",
        )
        self.negocio = registrar_negocio(
            usuario=self.dueno,
            datos={
                "nombre": "QA Store",
                "nit": "900888777-1",
                "email": "qa@store.co",
                "telefono": "3007778899",
                "direccion": "Calle QA # 1-2",
            },
        )
        conectar_pruebas(self.negocio)
        self.comprador = Usuario.objects.create_user(
            username="ana-qa@ejemplo.co",
            email="ana-qa@ejemplo.co",
            password="Password123*",
            first_name="Ana",
            last_name="Lopez",
        )
        self.producto = Producto.objects.create(
            empresa=self.negocio,
            codigo="QA-1",
            nombre="Producto QA",
            precio=Decimal("10000.00"),
            iva_porcentaje=Decimal("0.00"),
            stock=10,
            publicado=True,
            activo=True,
        )

    def test_uuids_corruptos_en_post_nunca_dan_500(self):
        """Enviar basura o SQLi en campos *_id por POST debe devolver 404 limpio, nunca HTTP 500."""
        self.client.force_login(self.dueno)
        url_cupones = reverse("cupones_panel")
        for malo in ("no-es-uuid", "", "' OR 1=1 --", "<script>alert(1)</script>"):
            resp_toggle = self.client.post(url_cupones, {"accion": "toggle", "cupon_id": malo})
            self.assertEqual(resp_toggle.status_code, 404)
            resp_del = self.client.post(url_cupones, {"accion": "eliminar", "cupon_id": malo})
            self.assertEqual(resp_del.status_code, 404)

    def test_cupon_no_puede_dejar_total_bajo_minimo_wompi(self):
        """Un cupón de 100% o monto mayor al pedido no puede crear un pedido impagable ($0) en Wompi."""
        CuponTienda.objects.create(
            empresa=self.negocio,
            codigo="GRATIS100",
            tipo=CuponTienda.Tipo.PORCENTAJE,
            valor=Decimal("100"),
        )
        CuponTienda.objects.create(
            empresa=self.negocio,
            codigo="BAJO1500",
            tipo=CuponTienda.Tipo.FIJO,
            valor=Decimal("9000"),
        )
        with self.assertRaises(compras.OperacionNoPermitida):
            compras.evaluar_cupon(negocio=self.negocio, codigo="GRATIS100", total_productos=Decimal("10000"))
        with self.assertRaises(compras.OperacionNoPermitida):
            compras.crear_pedido(
                usuario=self.comprador,
                negocio=self.negocio,
                lineas=[{"producto": self.producto, "cantidad": 1}],
                datos=DATOS_ENVIO,
                codigo_cupon="BAJO1500",
            )

    def test_sesion_carrito_corrupta_no_rompe_carrito_ni_login(self):
        """Claves no-UUID o cantidades inválidas en session['carrito'] se descartan sin HTTP 500."""
        cliente = Client()
        sesion = cliente.session
        sesion["carrito"] = {"basura-no-uuid": 2, str(self.producto.pk): 1}
        sesion.save()

        # Invitado ve /carrito/ sin 500 y conserva el producto válido
        resp_inv = cliente.get(reverse("carrito"))
        self.assertEqual(resp_inv.status_code, 200)
        self.assertEqual(resp_inv.context["grupos"][0]["unidades"], 1)

        # Inyecta otra clave corrupta antes de iniciar sesión -> fusión no da 500
        sesion = cliente.session
        sesion["carrito"] = {"otra-basura": "nan", str(self.producto.pk): 2}
        sesion.save()
        cliente.force_login(self.comprador)
        self.assertEqual(ItemCarrito.objects.get(usuario=self.comprador, producto=self.producto).cantidad, 2)

    def test_xss_en_transportadora_escapado_en_correo_html(self):
        """Cualquier etiqueta HTML en transportadora o guía se escapa en el correo HTML."""
        pedido = compras.crear_pedido(
            usuario=self.comprador,
            negocio=self.negocio,
            lineas=[{"producto": self.producto, "cantidad": 1}],
            datos=DATOS_ENVIO,
        )
        reservas.marcar_pagado(pedido)
        mail.outbox.clear()

        with self.assertRaises(ValueError):
            reservas.actualizar_envio_pedido(
                pedido=pedido,
                estado_envio="enviado",
                transportadora="Servientrega",
                numero_guia="<b>G-1</b>",
            )

        reservas.actualizar_envio_pedido(
            pedido=pedido,
            estado_envio="enviado",
            transportadora='<script>alert("xss")</script>',
            numero_guia="GUIA-001",
        )
        self.assertEqual(len(mail.outbox), 1)
        html, _ = mail.outbox[0].alternatives[0]
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("GUIA-001", html)

    def test_filtros_get_corruptos_en_pqrs_tienda_y_panel_no_dan_500(self):
        """Parámetros GET maliciosos (UUID inválido, fechas imposibles, páginas basura) nunca causan 500."""
        self.client.force_login(self.comprador)
        for ruta in (
            f"{reverse('pqrs_radicar')}?pedido=no-es-uuid",
            f"{reverse('pqrs_radicar')}?pedido=' OR 1=1 --",
            f"{reverse('marketplace')}?categoria=<script>&orden=invalido&page=abc",
            f"{reverse('mis_pedidos')}?estado=invalido&page=-5",
        ):
            resp = self.client.get(ruta)
            self.assertNotEqual(resp.status_code, 500, f"HTTP 500 inesperado en {ruta}")

        self.client.force_login(self.dueno)
        for ruta in (
            f"{reverse('dashboard')}?bodega=no-es-uuid",
            f"{reverse('pedidos_panel_lista')}?estado=basura&envio=basura&page=xyz",
        ):
            resp = self.client.get(ruta)
            self.assertNotEqual(resp.status_code, 500, f"HTTP 500 inesperado en {ruta}")

    def test_limites_paginacion_marketplace_stock_minimo_telefono_y_pqrs(self):
        """Paginación fuera de rango devuelve 200, y formularios rechazan stock_minimo<0, teléfono inválido y PQRS >2000."""
        from .forms import ClienteForm, ProductoForm
        from pqrs.forms import RadicarPQRSCompradorForm

        # 1. Marketplace ?page=999999 y ?page=-5 devuelven 200 (no 404)
        self.assertEqual(self.client.get(f"{reverse('marketplace')}?page=999999").status_code, 200)
        self.assertEqual(self.client.get(f"{reverse('marketplace')}?page=-5").status_code, 200)

        # 2. ProductoForm rechaza stock_minimo negativo
        form_prod = ProductoForm(
            {
                "codigo": "NEG-1",
                "nombre": "Test",
                "precio": "10000",
                "iva_porcentaje": "19",
                "stock_inicial": "5",
                "stock_minimo": "-5",
            },
            empresa=self.negocio,
        )
        self.assertFalse(form_prod.is_valid())
        self.assertIn("stock_minimo", form_prod.errors)

        # 3. ClienteForm rechaza teléfono con letras/símbolos
        form_cli = ClienteForm(
            {
                "tipo_documento": "CC",
                "numero_documento": "12345678",
                "nombre": "Cliente QA",
                "telefono": "abc!@#123456",
            },
            empresa=self.negocio,
        )
        self.assertFalse(form_cli.is_valid())
        self.assertIn("telefono", form_cli.errors)

        # 4. RadicarPQRSCompradorForm rechaza descripción > 2000 caracteres
        form_pqrs = RadicarPQRSCompradorForm(
            {
                "tipo": "queja",
                "empresa": str(self.negocio.pk),
                "asunto": "Prueba límite",
                "descripcion": "X" * 2005,
            },
            usuario=self.comprador,
        )
        self.assertFalse(form_pqrs.is_valid())
        self.assertIn("descripcion", form_pqrs.errors)

    def test_validaciones_perfil_cliente_doc_y_nit_negocio(self):
        """PerfilUsuarioForm, ClienteForm y RegistroNegocioForm rechazan formatos inválidos."""
        from .forms import ClienteForm, PerfilUsuarioForm
        from .forms_tienda import RegistroNegocioForm

        # 1. Perfil rechaza teléfono con letras/símbolos
        form_perfil = PerfilUsuarioForm(
            {
                "first_name": "Comprador",
                "last_name": "QA",
                "telefono": "abc!!!@@@123",
            },
            instance=self.comprador,
        )
        self.assertFalse(form_perfil.is_valid())
        self.assertIn("telefono", form_perfil.errors)

        # 2. Cliente rechaza símbolos inválidos en numero_documento
        form_cli = ClienteForm(
            {
                "tipo_documento": "CC",
                "numero_documento": "DOC-INVALIDO!!!",
                "nombre": "Cliente QA",
                "telefono": "3001234567",
            },
            empresa=self.negocio,
        )
        self.assertFalse(form_cli.is_valid())
        self.assertIn("numero_documento", form_cli.errors)

        # 3. Registro de negocio rechaza NIT con símbolos o sin dígitos
        form_neg = RegistroNegocioForm(
            {
                "nombre": "Negocio QA",
                "nit": "NIT-INVALIDO!!!",
                "email": "negocio@ejemplo.co",
                "telefono": "3001234567",
                "direccion": "Calle 10 # 20-30",
            }
        )
        self.assertFalse(form_neg.is_valid())
        self.assertIn("nit", form_neg.errors)

    def test_validadores_nombres_personas_negocios_y_nit(self):
        """Registro de cuenta, perfil y negocio aceptan nombres reales y rechazan símbolos extraños o XSS."""
        from django.core.exceptions import ValidationError

        from .forms import PerfilUsuarioForm
        from .forms_tienda import RegistroCompradorForm, RegistroNegocioForm
        from .validadores import validar_nit, validar_nombre_negocio, validar_nombre_persona

        # Nombres reales de persona (solo letras con tildes/ñ y espacios)
        for valido in (
            "María José",
            "Ángel Ñáñez",
            "De la Cruz",
            "Sofía Vergara",
        ):
            self.assertEqual(validar_nombre_persona(valido), valido)

        # Nombres inválidos de persona (números, XSS, símbolos raros, bordes)
        for invalido in (
            "QA <script>window.__xss=1</script>",
            "Juan123",
            "Juan--Carlos",
            "-Juan",
            "Juan-",
            "---",
            "Juan@mail.com",
            "Juan!!!",
            "😀🔥",
        ):
            with self.assertRaises(ValidationError, msg=f"Debió rechazar persona: {invalido}"):
                validar_nombre_persona(invalido)

        # Nombres reales de negocio (guion, S.A.S., &, apóstrofe, coma, números)
        for valido in (
            "mi-empresa",
            "Inversiones El Sol S.A.S.",
            "Café & Pan",
            "H&M",
            "Gómez, Pérez & Cía.",
            "McDonald's",
            "Ferretería 365",
            "7-Eleven",
            "Dr. Mueble",
        ):
            self.assertEqual(validar_nombre_negocio(valido), valido)

        # Nombres inválidos de negocio
        for invalido in (
            "Tienda <script>alert(1)</script>",
            "Tienda!!!",
            "mi--empresa",
            "-mi-empresa",
            "mi-empresa-",
            "---",
            "Mi_Empresa$100",
            "Empresa @gmail",
        ):
            with self.assertRaises(ValidationError, msg=f"Debió rechazar negocio: {invalido}"):
                validar_nombre_negocio(invalido)

        # NIT colombiano válido vs inválido
        self.assertEqual(validar_nit("900.123.456-8"), "900123456-8")
        self.assertEqual(validar_nit("901998877"), "901998877-3")  # el dígito se calcula
        for nit_malo in ("NIT-INVALIDO!!!", "ABC-123", "900--123", "-900123", "900123-"):
            with self.assertRaises(ValidationError, msg=f"Debió rechazar NIT: {nit_malo}"):
                validar_nit(nit_malo)

        # Integración en formularios reales
        form_reg = RegistroCompradorForm(
            {
                "first_name": "QA <script>alert(1)</script>",
                "last_name": "Pérez123",
                "email": "nuevo.qa@ejemplo.co",
                "password1": "ClaveSegura2026!",
                "password2": "ClaveSegura2026!",
                "acepta_datos": True,
                "mayor_edad": True,
            }
        )
        self.assertFalse(form_reg.is_valid())
        self.assertIn("first_name", form_reg.errors)
        self.assertIn("last_name", form_reg.errors)

        form_perfil = PerfilUsuarioForm(
            {"first_name": "Ana María", "last_name": "Gómez", "telefono": "300 123 4567"},
            instance=self.comprador,
        )
        self.assertTrue(form_perfil.is_valid(), form_perfil.errors)

        form_neg_ok = RegistroNegocioForm(
            {
                "nombre": "mi-empresa S.A.S.",
                "nit": "901.555.444-7",
                "email": "hola@mi-empresa.co",
                "telefono": "3001234567",
                "direccion": "Calle 10 # 20-30",
            }
        )
        self.assertTrue(form_neg_ok.is_valid(), form_neg_ok.errors)

        form_neg_mal = RegistroNegocioForm(
            {
                "nombre": "mi_empresa!!!",
                "nit": "901.555.444-7",
                "email": "hola@mi-empresa.co",
                "telefono": "3001234567",
                "direccion": "Calle 10 # 20-30",
            }
        )
        self.assertFalse(form_neg_mal.is_valid())
        self.assertIn("nombre", form_neg_mal.errors)

    def test_ocho_validadores_mundo_real_completos(self):
        """Valida los 8 bloques: documento por tipo, códigos, ciudad/dirección, fórmulas, guías, spam y correo."""
        from django.core.exceptions import ValidationError

        from pqrs.forms import RadicarPQRSCompradorForm

        from .forms import BodegaForm, CategoriaForm, ClienteForm, PerfilUsuarioForm
        from .forms_tienda import ComentarioForm, DatosEnvioForm, RegistroCompradorForm
        from .validadores import (
            sanitizar_celda_hoja,
            validar_ciudad,
            validar_codigo,
            validar_correo_registro,
            validar_direccion,
            validar_documento,
            validar_numero_guia,
            validar_texto_util,
            validar_url_segura,
        )
        from .views_cupones import CuponTiendaForm

        # 1. Documento por tipo
        self.assertEqual(validar_documento("CC", "1.020.304.050"), "1020304050")
        # Pasaporte: se normaliza (sin guiones ni espacios, en mayúsculas) en vez de rechazar
        self.assertEqual(validar_documento("PP", "ab-12345"), "AB12345")
        for tipo, malo in (("CC", "ABC12345"), ("PP", "ab#12345"), ("CC", "12345678901"), ("CE", "1234567890123")):
            with self.assertRaises(ValidationError, msg=f"Debió rechazar {tipo} {malo}"):
                validar_documento(tipo, malo)

        # 2. Clientes, categorías, bodegas y cargo rechazan código/símbolos
        self.assertFalse(
            ClienteForm({"tipo_documento": "CC", "numero_documento": "ABC123", "nombre": "<b>X</b>"}, empresa=self.negocio).is_valid()
        )
        self.assertFalse(CategoriaForm({"nombre": "Ropa <script>"}, empresa=self.negocio).is_valid())
        self.assertFalse(BodegaForm({"nombre": "Bodega!!!"}).is_valid())
        self.assertFalse(
            PerfilUsuarioForm({"first_name": "Ana", "cargo": "<img src=x onerror=1>"}, instance=self.comprador).is_valid()
        )

        # 3. SKU y cupones
        self.assertEqual(validar_codigo("sku_2026-a"), "SKU_2026-A")
        with self.assertRaises(ValidationError):
            validar_codigo("SKU/123!")
        self.assertFalse(CuponTiendaForm({"codigo": "PROMO$10", "tipo": "porcentaje", "valor": "10"}).is_valid())

        # 4. Ciudad y dirección
        self.assertEqual(validar_ciudad("Bogotá D.C."), "Bogotá D.C.")
        with self.assertRaises(ValidationError):
            validar_ciudad("Cali123!!!")
        self.assertEqual(validar_direccion("Calle 10 # 20-30 Apto 402"), "Calle 10 # 20-30 Apto 402")
        with self.assertRaises(ValidationError):
            validar_direccion("<script>alert(1)</script>")
        with self.assertRaises(ValidationError):
            validar_direccion("###---")
        self.assertFalse(
            DatosEnvioForm(
                {
                    "nombre": "Ana Pérez",
                    "tipo_documento": "CC",
                    "numero_documento": "10203040",
                    "email": "ana@ejemplo.co",
                    "telefono": "3001234567",
                    "departamento": "Bogotá D.C.",
                    "ciudad": "Bogotá123",
                    "direccion": "Calle 10 # 20-30",
                }
            ).is_valid()
        )

        # 5. Formula Injection en Excel/CSV
        self.assertEqual(sanitizar_celda_hoja('=HYPERLINK("http://evil")'), '\'=HYPERLINK("http://evil")')
        self.assertEqual(sanitizar_celda_hoja("+SUM(A1:A2)"), "'+SUM(A1:A2)")
        self.assertEqual(sanitizar_celda_hoja("Texto normal"), "Texto normal")

        # 6. Guías y URLs seguras
        self.assertEqual(validar_numero_guia("SG-998877"), "SG-998877")
        with self.assertRaises(ValidationError):
            validar_numero_guia("GUIA 123!")
        self.assertEqual(validar_url_segura("https://mi-tienda.co"), "https://mi-tienda.co")
        with self.assertRaises(ValidationError):
            validar_url_segura("javascript:alert(1)")

        # 7. Anti-basura en comentarios y PQRS
        self.assertEqual(validar_texto_util("Excelente servicio"), "Excelente servicio")
        with self.assertRaises(ValidationError):
            validar_texto_util("..........")
        with self.assertRaises(ValidationError):
            validar_texto_util("aaaaaaaaaa")
        self.assertFalse(ComentarioForm({"calificacion": 5, "texto": "....."}).is_valid())
        self.assertFalse(
            RadicarPQRSCompradorForm(
                {"tipo": "queja", "empresa": str(self.negocio.pk), "asunto": "???", "descripcion": "aaaaaaaaaa"},
                usuario=self.comprador,
            ).is_valid()
        )

        # 8. Correos falsos y typos en registro
        self.assertEqual(validar_correo_registro("usuario@gmail.com"), "usuario@gmail.com")
        with self.assertRaises(ValidationError) as ctx:
            validar_correo_registro("ana@gmial.com")
        self.assertIn("gmail.com", str(ctx.exception))
        with self.assertRaises(ValidationError):
            validar_correo_registro("ana@test.local")
        form_typo = RegistroCompradorForm(
            {
                "first_name": "Ana",
                "last_name": "Pérez",
                "email": "ana@hotmial.com",
                "password1": "ClaveSegura2026!",
                "password2": "ClaveSegura2026!",
                "acepta_datos": True,
                "mayor_edad": True,
            }
        )
        self.assertFalse(form_typo.is_valid())
        self.assertIn("email", form_typo.errors)

    def test_correos_html_y_reply_to_en_recuperacion_pedidos_y_pqrs(self):
        """Recuperación de clave, pedidos/envíos y PQRS envían HTML + texto y Reply-To correcto."""
        from django.core import mail

        from pqrs.models import PQRS
        from pqrs.services import agregar_mensaje_pqrs, radicar_pqrs

        # 1. Recuperación de contraseña con HTML + botón
        mail.outbox.clear()
        resp = self.client.post(reverse("password_reset"), {"email": self.comprador.email})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(mail.outbox[0].alternatives)
        html_reset, mime_reset = mail.outbox[0].alternatives[0]
        self.assertEqual(mime_reset, "text/html")
        self.assertIn("Crear nueva contraseña", html_reset)

        # 2. Pedido pagado + envío con HTML y Reply-To al negocio
        self.negocio.email = "ventas@negocio.co"
        self.negocio.save(update_fields=["email"])
        mail.outbox.clear()
        pedido = compras.crear_pedido(
            usuario=self.comprador,
            negocio=self.negocio,
            lineas=[{"producto": self.producto, "cantidad": 1}],
            datos=DATOS_ENVIO,
        )
        from . import notificaciones

        reservas.marcar_pagado(pedido)
        notificaciones.notificar_negocio_pedido_pagado(pedido)
        correo_comprador = next(m for m in mail.outbox if DATOS_ENVIO["email"] in m.to)
        self.assertEqual(correo_comprador.reply_to, ["ventas@negocio.co"])
        self.assertEqual(correo_comprador.alternatives[0][1], "text/html")
        correo_negocio = next(m for m in mail.outbox if "ventas@negocio.co" in m.to)
        self.assertEqual(correo_negocio.reply_to, [DATOS_ENVIO["email"]])
        self.assertEqual(correo_negocio.alternatives[0][1], "text/html")

        # 3. PQRS radicada y respuesta pública con HTML y Reply-To
        mail.outbox.clear()
        pqrs = radicar_pqrs(
            autor=self.comprador,
            tipo=PQRS.Tipo.QUEJA,
            flujo=PQRS.Flujo.COMPRADOR_NEGOCIO,
            asunto="Consulta sobre entrega",
            descripcion="Necesito confirmar la fecha exacta de entrega.",
            empresa=self.negocio,
        )
        self.assertGreaterEqual(len(mail.outbox), 2)
        for m in mail.outbox:
            self.assertEqual(m.alternatives[0][1], "text/html")
            self.assertTrue(m.reply_to)

        mail.outbox.clear()
        agregar_mensaje_pqrs(pqrs, autor=self.dueno, texto="Tu pedido sale hoy mismo.", interno=False)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.comprador.email])
        self.assertEqual(mail.outbox[0].reply_to, ["ventas@negocio.co"])
        self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")

    def test_factura_pdf_bienvenida_aviso_stock_relacionados_analitica_y_errores(self):
        """Verifica PDF adjunto, bienvenida, aviso de stock, relacionados, analítica y plantillas 404/403/500."""
        from django.core import mail
        from django.template.loader import render_to_string

        from . import services
        from .models import AvisoStock, MovimientoInventario, Producto

        # 1. Factura PDF adjunta en confirmación de pedido pagado
        mail.outbox.clear()
        pedido = compras.crear_pedido(
            usuario=self.comprador,
            negocio=self.negocio,
            lineas=[{"producto": self.producto, "cantidad": 1}],
            datos=DATOS_ENVIO,
        )
        reservas.marcar_pagado(pedido)
        correo_pago = next(m for m in mail.outbox if DATOS_ENVIO["email"] in m.to)
        self.assertTrue(correo_pago.attachments)
        nombre_pdf, contenido_pdf, mime_pdf = correo_pago.attachments[0]
        self.assertTrue(nombre_pdf.startswith("factura-"))
        self.assertEqual(mime_pdf, "application/pdf")
        self.assertTrue(contenido_pdf.startswith(b"%PDF"))

        # 2. Correo de bienvenida al registrarse
        mail.outbox.clear()
        resp_reg = self.client.post(
            reverse("registro"),
            {
                "first_name": "Lucía",
                "last_name": "Rojas",
                "email": "lucia.rojas@gmail.com",
                "password1": "ClaveSegura2026!",
                "password2": "ClaveSegura2026!",
                "acepta_datos": True,
                "mayor_edad": True,
            },
        )
        self.assertEqual(resp_reg.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Bienvenido", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")

        # 3. Aviso de stock agotado → notificación automática al reponer
        agotado = Producto.objects.create(
            empresa=self.negocio,
            codigo="AGOT-01",
            nombre="Producto Agotado",
            precio=Decimal("15000.00"),
            iva_porcentaje=Decimal("0"),
            stock=0,
            publicado=True,
            activo=True,
        )
        resp_aviso = self.client.post(
            reverse("producto_avisar_stock", args=[agotado.pk]),
            {"email": "esperando@gmail.com"},
        )
        self.assertEqual(resp_aviso.status_code, 302)
        self.assertTrue(AvisoStock.objects.filter(producto=agotado, email="esperando@gmail.com", notificado=False).exists())

        mail.outbox.clear()
        services.registrar_movimiento(
            empresa=self.negocio,
            producto=agotado,
            tipo=MovimientoInventario.Tipo.ENTRADA,
            cantidad=4,
            usuario=self.dueno,
            referencia="Reposición QA",
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["esperando@gmail.com"])
        self.assertIn("Volvió el stock", mail.outbox[0].subject)
        self.assertTrue(AvisoStock.objects.filter(producto=agotado, email="esperando@gmail.com", notificado=True).exists())

        # 4. Productos relacionados en ficha pública
        resp_prod = self.client.get(reverse("tienda_producto", args=[self.producto.pk]))
        self.assertEqual(resp_prod.status_code, 200)
        self.assertIn(agotado, resp_prod.context["relacionados"])

        # 5. Analítica de ventas y cupones en el Dashboard
        self.client.force_login(self.dueno)
        resp_dash = self.client.get(reverse("dashboard"))
        self.assertEqual(resp_dash.status_code, 200)
        self.assertIn("top_productos_mes", resp_dash.context)
        self.assertIn("ticket_promedio_mes", resp_dash.context)
        self.assertIn("cupones_activos", resp_dash.context)

        # 6. Plantillas personalizadas de error 404, 403 y 500
        for tpl, texto in (("404.html", "Error 404"), ("403.html", "Error 403"), ("500.html", "Error 500")):
            self.assertIn(texto, render_to_string(tpl))

        # 7. AvisoStock rechaza producto que YA tiene stock y rechaza dominios falsos/typos
        self.client.post(
            reverse("producto_avisar_stock", args=[self.producto.pk]),
            {"email": "con_stock@gmail.com"},
        )
        self.assertFalse(AvisoStock.objects.filter(producto=self.producto, email="con_stock@gmail.com").exists())
        agotado2 = Producto.objects.create(
            empresa=self.negocio,
            codigo="AGOT-02",
            nombre="Producto Agotado Dos",
            precio=Decimal("10000.00"),
            iva_porcentaje=Decimal("0"),
            stock=0,
            publicado=True,
            activo=True,
        )
        self.client.post(
            reverse("producto_avisar_stock", args=[agotado2.pk]),
            {"email": "mal@gmial.com"},
        )
        self.assertFalse(AvisoStock.objects.filter(producto=agotado2, email="mal@gmial.com").exists())

    def test_crecimiento_marketplace_ofertas_filtros_og_y_qr(self):
        """Valida precio_anterior/oferta, filtros avanzados del catálogo, Open Graph y QR SVG de tienda."""
        from .forms import ProductoForm
        from .models import Producto

        # 1. Precio anterior <= precio actual se rechaza en ProductoForm
        form_mal = ProductoForm(
            {
                "codigo": "OFERTA-MAL",
                "nombre": "Producto Oferta Mal",
                "precio": "20000",
                "precio_anterior": "15000",
                "iva_porcentaje": "0",
                "stock_minimo": "0",
            },
            empresa=self.negocio,
        )
        self.assertFalse(form_mal.is_valid())
        self.assertIn("precio_anterior", form_mal.errors)

        # 2. Oferta válida calcula descuento y muestra precio tachado + Open Graph en ficha y tienda
        prod_oferta = Producto.objects.create(
            empresa=self.negocio,
            codigo="OFERTA-OK",
            nombre="Producto En Oferta",
            descripcion="Oferta especial de lanzamiento",
            precio=Decimal("15000.00"),
            precio_anterior=Decimal("20000.00"),
            iva_porcentaje=Decimal("0"),
            stock=5,
            publicado=True,
            activo=True,
        )
        self.assertTrue(prod_oferta.tiene_oferta)
        self.assertEqual(prod_oferta.porcentaje_descuento, 25)

        resp_ficha = self.client.get(reverse("tienda_producto", args=[prod_oferta.pk]))
        self.assertEqual(resp_ficha.status_code, 200)
        self.assertContains(resp_ficha, "-25%")
        self.assertContains(resp_ficha, 'property="og:type" content="product"')
        self.assertContains(resp_ficha, 'property="og:title"')

        resp_tienda = self.client.get(reverse("tienda_negocio", args=[self.negocio.slug]))
        self.assertEqual(resp_tienda.status_code, 200)
        self.assertContains(resp_tienda, 'property="og:title"')

        # 3. Filtros avanzados en Marketplace (y valores corruptos no rompen)
        resp_ok = self.client.get(f"{reverse('marketplace')}?precio_min=12000&precio_max=18000&disponible=1")
        self.assertEqual(resp_ok.status_code, 200)
        self.assertIn(prod_oferta, list(resp_ok.context["productos"]))

        resp_rating = self.client.get(f"{reverse('marketplace')}?rating=4&precio_min=NaN&precio_max=-5")
        self.assertEqual(resp_rating.status_code, 200)

        # 4. Código QR descargable de la tienda en /panel/negocio/qr.svg
        self.client.force_login(self.dueno)
        resp_qr = self.client.get(reverse("negocio_qr"))
        self.assertEqual(resp_qr.status_code, 200)
        self.assertIn("image/svg+xml", resp_qr["Content-Type"])
        self.assertIn(b"<svg", resp_qr.content)

        resp_qr_dl = self.client.get(f"{reverse('negocio_qr')}?descargar=1")
        self.assertEqual(resp_qr_dl.status_code, 200)
        self.assertIn("attachment;", resp_qr_dl["Content-Disposition"])

    def test_operacion_inteligente_notificaciones_cartera_y_catalogo_pdf(self):
        """Valida campana con cartera vencida, recordatorio por correo en ERP y exportación PDF del catálogo."""
        from datetime import timedelta

        from django.utils import timezone

        from .models import CuentaCartera, Producto

        hoy = timezone.localdate()
        cuenta = CuentaCartera.objects.create(
            empresa=self.negocio,
            tipo="cobrar",
            tercero="Distribuidora A & B",
            concepto="Factura crédito #99",
            fecha=hoy - timedelta(days=10),
            vencimiento=hoy - timedelta(days=3),
            total=Decimal("250000"),
            abonado=Decimal("50000"),
        )
        Producto.objects.create(
            empresa=self.negocio,
            codigo="CAT-01",
            nombre="Router & Switch Pro",
            precio=Decimal("180000"),
            precio_anterior=Decimal("220000"),
            iva_porcentaje=Decimal("0"),
            stock=4,
            publicado=True,
            activo=True,
        )

        self.client.force_login(self.dueno)

        # 1. Campana de notificaciones incluye cartera vencida
        resp_panel = self.client.get(reverse("dashboard"))
        self.assertEqual(resp_panel.status_code, 200)
        titulos_bell = [item["titulo"] for item in resp_panel.context["notificaciones_panel"]["items"]]
        self.assertTrue(any("por cobrar vencida" in t for t in titulos_bell), titulos_bell)

        # 2. Recordatorio por correo desde detalle de cartera (válido e inválido)
        mail.outbox.clear()
        url_cartera = reverse("erp_detalle", args=["cartera", cuenta.pk])
        resp_mal = self.client.post(url_cartera, {"accion": "recordar_correo", "correo": "no-es-correo"}, follow=True)
        self.assertEqual(resp_mal.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        resp_ok = self.client.post(
            url_cartera,
            {"accion": "recordar_correo", "correo": "pagos@cliente-ab.co"},
            follow=True,
        )
        self.assertEqual(resp_ok.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ["pagos@cliente-ab.co"])
        self.assertEqual(correo.reply_to, [self.negocio.email])
        self.assertIn("200.000", correo.body)
        self.assertTrue(any(alt[1] == "text/html" for alt in correo.alternatives))

        # 3. Exportación de catálogo imprimible/WhatsApp en PDF con QR y ofertas
        resp_pdf = self.client.get(reverse("productos_catalogo_pdf"))
        self.assertEqual(resp_pdf.status_code, 200)
        self.assertEqual(resp_pdf["Content-Type"], "application/pdf")
        self.assertTrue(resp_pdf.content.startswith(b"%PDF"))

    def test_healthz_produccion_bd_cache_y_migraciones(self):
        """Valida /healthz/ en estado sano (200) y degradación controlada (503) sin filtrar trazas."""
        from unittest.mock import patch

        resp_ok = self.client.get(reverse("healthz"))
        self.assertEqual(resp_ok.status_code, 200)
        self.assertEqual(resp_ok["Cache-Control"], "no-store")
        self.assertEqual(
            resp_ok.json(),
            {"estado": "ok", "bd": "ok", "cache": "ok", "migraciones": "ok"},
        )

        with patch("core.views_salud.cache.get", return_value=None):
            resp_cache = self.client.get(reverse("healthz"))
        self.assertEqual(resp_cache.status_code, 503)
        self.assertEqual(resp_cache.json()["estado"], "error")
        self.assertEqual(resp_cache.json()["cache"], "error")

        with patch("core.views_salud.MigrationExecutor.migration_plan", return_value=["0099_pendiente"]):
            resp_mig = self.client.get(reverse("healthz"))
        self.assertEqual(resp_mig.status_code, 503)
        self.assertEqual(resp_mig.json()["estado"], "error")
        self.assertEqual(resp_mig.json()["migraciones"], "pendientes")
