"""La prueba gratis no se alarga cambiando la fecha del equipo (hallazgo de la exposición, diciembre de 2026).

Dos formas de saltársela que se cierran aquí:
1. Adelantar el reloj: el plan seguía funcionando porque puede() solo miraba el estado TRIAL, y el paso a Gratis
   dependía de la tarea periódica, que corre cada hora o puede no estar corriendo.
2. Atrasar el reloj: los días restantes se medían con la hora del equipo. Ahora se miden desde la hora más reciente
   que el servidor ya vio (Suscripcion.reloj_visto), que solo avanza.
"""
from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from core.models import EjecucionTarea
from core.tareas import TAREAS, _reclamar

from .exceptions import LimitePlanExcedido, verificar_limite
from .models import Plan, Suscripcion
from .services import crear_suscripcion_inicial, verificar_vencimientos
from .tests import crear_empresa_con_usuario


def reloj_en(fecha):
    """Simula que el reloj del equipo marca `fecha` (timezone.now la usa en modelos y servicios)."""
    return mock.patch("django.utils.timezone.now", return_value=fecha)


class PruebaVencidaSinTareaPeriodicaTests(TestCase):
    """Adelantar el reloj más allá de los 14 días: la prueba vence en ese momento, sin esperar a la tarea."""

    def setUp(self):
        self.empresa, _ = crear_empresa_con_usuario("reloj-1")
        self.sub = Suscripcion.objects.get(empresa=self.empresa)

    def test_puede_responde_false_apenas_pasa_vence_en(self):
        with reloj_en(self.sub.vence_en + timedelta(minutes=1)):
            self.assertEqual(self.sub.estado, Suscripcion.Estado.TRIAL)
            self.assertFalse(self.sub.esta_vigente())
            self.assertFalse(self.sub.puede("pos"))

    def test_al_consultarla_pasa_a_gratis_con_historial(self):
        with reloj_en(self.sub.vence_en + timedelta(days=6)):
            sub = crear_suscripcion_inicial(self.empresa)
        self.assertEqual(sub.plan.codigo, "gratis")
        self.assertEqual(sub.estado, Suscripcion.Estado.ACTIVA)
        self.assertIsNone(sub.vence_en)
        self.assertEqual(sub.historial.first().motivo,
                         "Fin del periodo de prueba gratis: paso automático al plan Gratis")

    def test_los_limites_ya_son_los_del_plan_gratis(self):
        limite_gratis = Plan.objects.get(codigo="gratis").limites
        if limite_gratis.get("productos") is None:
            self.skipTest("El plan Gratis no limita productos")
        with reloj_en(self.sub.vence_en + timedelta(days=1)):
            with self.assertRaises(LimitePlanExcedido):
                verificar_limite(self.empresa, "productos", incremento=limite_gratis["productos"] + 1)

    def test_antes_de_vencer_sigue_en_prueba(self):
        with reloj_en(self.sub.vence_en - timedelta(hours=1)):
            sub = crear_suscripcion_inicial(self.empresa)
            self.assertTrue(sub.puede("pos"))
        self.assertEqual(sub.estado, Suscripcion.Estado.TRIAL)


class RelojAtrasadoTests(TestCase):
    """Atrasar el reloj después de usar la plataforma no devuelve días de prueba."""

    def setUp(self):
        self.empresa, _ = crear_empresa_con_usuario("reloj-2")
        self.sub = Suscripcion.objects.get(empresa=self.empresa)

    def test_la_hora_vista_solo_avanza(self):
        dia_10 = self.sub.inicia_en + timedelta(days=10)
        with reloj_en(dia_10):
            crear_suscripcion_inicial(self.empresa)
        with reloj_en(dia_10 - timedelta(days=5)):
            sub = crear_suscripcion_inicial(self.empresa)
        self.assertEqual(sub.reloj_visto, dia_10)

    def test_los_dias_restantes_no_crecen_al_atrasar_el_reloj(self):
        with reloj_en(self.sub.inicia_en + timedelta(days=10)):
            self.assertEqual(crear_suscripcion_inicial(self.empresa).dias_restantes(), 4)
        with reloj_en(self.sub.inicia_en + timedelta(days=2)):
            self.assertEqual(crear_suscripcion_inicial(self.empresa).dias_restantes(), 4)

    def test_vencida_y_reloj_atrasado_sigue_vencida(self):
        # Se usó el día 15 (ya vencida) y luego se regresó el reloj al día 3
        with reloj_en(self.sub.inicia_en + timedelta(days=15)):
            Suscripcion.objects.filter(pk=self.sub.pk).update(reloj_visto=timezone.now())
        with reloj_en(self.sub.inicia_en + timedelta(days=3)):
            sub = Suscripcion.objects.get(pk=self.sub.pk)
            self.assertFalse(sub.puede("pos"))
            self.assertEqual(crear_suscripcion_inicial(self.empresa).plan.codigo, "gratis")

    def test_la_tarea_periodica_vence_las_que_pasaron_su_hora_vista(self):
        Suscripcion.objects.filter(pk=self.sub.pk).update(reloj_visto=self.sub.vence_en + timedelta(hours=1))
        with reloj_en(self.sub.inicia_en + timedelta(days=1)):
            resultado = verificar_vencimientos()
        self.assertEqual(resultado["trials_vencidos"], 1)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.plan.codigo, "gratis")


class TareaConFechaFuturaTests(TestCase):
    """Si el reloj se adelantó y volvió, la última ejecución queda en el futuro: la tarea no se congela."""

    def test_se_reclama_aunque_la_ultima_ejecucion_este_en_el_futuro(self):
        tarea = next(t for t in TAREAS if t.nombre == "verificar_suscripciones")
        ahora = timezone.now()
        EjecucionTarea.objects.create(nombre=tarea.nombre, ultima_ejecucion=ahora + timedelta(days=20))
        self.assertTrue(_reclamar(tarea, ahora))
        self.assertEqual(EjecucionTarea.objects.get(nombre=tarea.nombre).ultima_ejecucion, ahora)

    def test_dentro_del_intervalo_no_se_repite(self):
        tarea = next(t for t in TAREAS if t.nombre == "verificar_suscripciones")
        ahora = timezone.now()
        EjecucionTarea.objects.create(nombre=tarea.nombre, ultima_ejecucion=ahora - timedelta(minutes=10))
        self.assertFalse(_reclamar(tarea, ahora))
