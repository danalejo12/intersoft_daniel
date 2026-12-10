"""Hora universal (core/reloj.py): cambiar la fecha del equipo no la mueve.

La red se simula: _consultar() devuelve una hora fija y time.monotonic() se controla a mano."""
from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from suscripciones.models import Suscripcion
from suscripciones.services import crear_suscripcion_inicial
from suscripciones.tests import crear_empresa_con_usuario

from . import reloj

INTERNET = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)


class RelojLimpio:
    """Borra la sincronización guardada antes y después de cada prueba."""
    def setUp(self):
        super().setUp()
        reloj._base = None
        reloj._ultimo_intento = None
        self.addCleanup(setattr, reloj, "_base", None)
        self.addCleanup(setattr, reloj, "_ultimo_intento", None)


def con_internet(hora=INTERNET):
    return mock.patch.object(reloj, "_consultar", return_value=(hora, "ntp:prueba"))


def contador(segundos):
    return mock.patch.object(reloj.time, "monotonic", return_value=segundos)


@override_settings(RELOJ_EXTERNO=True)
class HoraUniversalTests(RelojLimpio, SimpleTestCase):
    def test_cambiar_la_fecha_del_equipo_no_la_mueve(self):
        with con_internet(), contador(1000):
            self.assertEqual(reloj.ahora_externa(), (INTERNET, True))
        # El equipo se adelanta 20 días; el contador monotónico solo avanzó 60 segundos
        with mock.patch("django.utils.timezone.now", return_value=INTERNET + timedelta(days=20)), contador(1060):
            self.assertEqual(reloj.ahora(), INTERNET + timedelta(seconds=60))

    def test_no_pregunta_a_internet_en_cada_llamada(self):
        with con_internet() as consulta, contador(1000):
            reloj.ahora()
        with con_internet() as consulta, contador(1000 + reloj.RESINCRONIZAR_CADA - 1):
            reloj.ahora()
            consulta.assert_not_called()
        with con_internet() as consulta, contador(1000 + reloj.RESINCRONIZAR_CADA):
            reloj.ahora()
            consulta.assert_called_once()

    def test_sin_internet_usa_el_equipo_y_lo_marca_no_confiable(self):
        with mock.patch.object(reloj, "_consultar", return_value=None), contador(1000):
            hora, confiable = reloj.ahora_externa()
        self.assertFalse(confiable)
        self.assertAlmostEqual(hora.timestamp(), timezone.now().timestamp(), delta=5)

    def test_si_se_cae_internet_sigue_con_la_ultima_sincronizacion(self):
        with con_internet(), contador(1000):
            reloj.ahora()
        with mock.patch.object(reloj, "_consultar", return_value=None), contador(1000 + 2 * reloj.RESINCRONIZAR_CADA):
            self.assertEqual(reloj.ahora_externa(),
                             (INTERNET + timedelta(seconds=2 * reloj.RESINCRONIZAR_CADA), True))

    @override_settings(RELOJ_EXTERNO=False)
    def test_apagado_usa_la_hora_del_equipo(self):
        with con_internet() as consulta:
            self.assertFalse(reloj.ahora_externa()[1])
            consulta.assert_not_called()

    def test_hora_ntp_lee_la_marca_de_transmision(self):
        segundos_ntp = int(INTERNET.timestamp()) + reloj._NTP_A_UNIX
        respuesta = bytes(40) + segundos_ntp.to_bytes(4, "big") + bytes(4)
        conexion = mock.MagicMock()
        conexion.__enter__.return_value.recvfrom.return_value = (respuesta, None)
        with mock.patch.object(reloj.socket, "socket", return_value=conexion):
            hora = reloj._hora_ntp("time.prueba")
        self.assertAlmostEqual(hora.timestamp(), INTERNET.timestamp(), delta=1)


@override_settings(RELOJ_EXTERNO=True)
class SuscripcionConHoraUniversalTests(RelojLimpio, TestCase):
    """Lo que vio el usuario: adelantó la fecha, la regresó y la prueba se quedó en la fecha adelantada."""

    def setUp(self):
        super().setUp()
        with mock.patch.object(reloj, "_consultar", return_value=None):
            self.empresa, _ = crear_empresa_con_usuario("utc-1")
        self.sub = Suscripcion.objects.get(empresa=self.empresa)
        # El intento sin internet de arriba no debe frenar el de cada prueba
        reloj._base = None
        reloj._ultimo_intento = None

    def test_la_hora_adelantada_sin_internet_se_corrige_con_internet(self):
        # Sin internet y con el equipo adelantado 10 días, quedó guardada una hora futura
        Suscripcion.objects.filter(pk=self.sub.pk).update(reloj_visto=self.sub.inicia_en + timedelta(days=10))
        hoy = self.sub.inicia_en + timedelta(days=1)
        with con_internet(hoy), contador(1000):
            sub = crear_suscripcion_inicial(self.empresa)
            self.assertEqual(sub.dias_restantes(), 13)
            self.assertTrue(sub.puede("pos"))
        self.assertEqual(Suscripcion.objects.get(pk=self.sub.pk).reloj_visto, hoy)

    def test_adelantar_el_equipo_con_internet_no_vence_la_prueba(self):
        hoy = self.sub.inicia_en + timedelta(days=1)
        with con_internet(hoy), contador(1000), \
                mock.patch("django.utils.timezone.now", return_value=hoy + timedelta(days=30)):
            sub = crear_suscripcion_inicial(self.empresa)
            self.assertEqual(sub.estado, Suscripcion.Estado.TRIAL)
            self.assertEqual(sub.dias_restantes(), 13)

    def test_atrasar_el_equipo_con_internet_no_da_dias(self):
        dia_13 = self.sub.inicia_en + timedelta(days=13)
        with con_internet(dia_13), contador(1000), \
                mock.patch("django.utils.timezone.now", return_value=self.sub.inicia_en):
            self.assertEqual(crear_suscripcion_inicial(self.empresa).dias_restantes(), 1)


@override_settings(RELOJ_EXTERNO=True)
class ComandoRelojTests(RelojLimpio, SimpleTestCase):
    def test_muestra_las_dos_horas(self):
        salida = StringIO()
        with con_internet(timezone.now()):
            call_command("reloj", stdout=salida)
        self.assertIn("Hora universal:", salida.getvalue())
        self.assertIn("ntp:prueba", salida.getvalue())

    def test_sin_internet_lo_avisa(self):
        salida = StringIO()
        with mock.patch.object(reloj, "_consultar", return_value=None):
            call_command("reloj", stdout=salida)
        self.assertIn("sin respuesta", salida.getvalue())
