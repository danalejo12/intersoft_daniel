"""Hora universal (UTC) que no depende del reloj del computador.

Problema (exposición, diciembre de 2026): al cambiar la fecha del equipo se movía la prueba gratis, porque
timezone.now() lee el reloj del sistema operativo y cualquiera puede cambiarlo.

Cómo funciona:
1. Se pide la hora a un servidor de hora de internet (NTP, puerto UDP 123). Si el NTP está bloqueado, se usa la
   cabecera «Date» de un servidor HTTPS conocido.
2. Se guarda esa hora junto con time.monotonic(), un contador del sistema que avanza solo y que NO cambia cuando
   alguien mueve la fecha del equipo.
3. ahora() = hora de internet + segundos transcurridos en el contador. Aunque cambien la fecha del computador,
   el resultado no se mueve. Se vuelve a sincronizar cada hora.
4. Sin internet (y sin una sincronización previa) se usa timezone.now() y ahora_externa() lo marca como no
   confiable; las suscripciones caen entonces a su red de seguridad (Suscripcion.reloj_visto, que solo avanza).

No se envía ningún dato del usuario: solo se pregunta la hora.
"""
import email.utils
import logging
import socket
import struct
import threading
import time
import urllib.request
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

# Segundos entre 1900-01-01 (inicio de NTP) y 1970-01-01 (inicio de Unix)
_NTP_A_UNIX = 2_208_988_800
# Cada cuánto se vuelve a preguntar la hora, y cuánto esperar antes de reintentar si no hubo respuesta
RESINCRONIZAR_CADA = 60 * 60
REINTENTAR_TRAS_FALLO = 60
TIEMPO_DE_ESPERA = 1.5

_candado = threading.Lock()
_base = None             # (hora UTC de internet, time.monotonic() en ese instante, origen)
_ultimo_intento = None   # time.monotonic() del último intento, exitoso o no


def _hora_ntp(servidor):
    """Hora UTC de un servidor NTP (SNTP v3, RFC 4330), corrigiendo la mitad del tiempo de ida y vuelta."""
    paquete = b"\x1b" + 47 * b"\0"  # LI=0, versión 3, modo 3 (cliente)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexion:
        conexion.settimeout(TIEMPO_DE_ESPERA)
        salida = time.monotonic()
        conexion.sendto(paquete, (servidor, 123))
        respuesta, _ = conexion.recvfrom(48)
        viaje = time.monotonic() - salida
    if len(respuesta) < 48:
        raise OSError("Respuesta NTP incompleta")
    segundos, fraccion = struct.unpack("!II", respuesta[40:48])  # marca de transmisión del servidor
    if segundos == 0:
        raise OSError("El servidor NTP no envió la hora")
    unix = segundos - _NTP_A_UNIX + fraccion / 2**32 + viaje / 2
    return datetime.fromtimestamp(unix, tz=UTC)


def _hora_http(url):
    """Hora UTC de la cabecera Date de un servidor HTTPS (precisión de un segundo)."""
    peticion = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "reloj/1.0"})
    with urllib.request.urlopen(peticion, timeout=TIEMPO_DE_ESPERA) as respuesta:  # noqa: S310 - URL fija
        fecha = respuesta.headers.get("Date")
    if not fecha:
        raise OSError("El servidor no envió la cabecera Date")
    return email.utils.parsedate_to_datetime(fecha).astimezone(UTC)


def _consultar():
    """(hora UTC, origen) del primer servidor que responda, o None si ninguno responde."""
    for servidor in getattr(settings, "RELOJ_SERVIDORES_NTP", ()):
        try:
            return _hora_ntp(servidor), f"ntp:{servidor}"
        except OSError:
            continue
    for url in getattr(settings, "RELOJ_URLS_HTTP", ()):
        try:
            return _hora_http(url), f"http:{url}"
        except (OSError, ValueError):
            continue
    return None


def sincronizar(forzar=False):
    """Pide la hora a internet si ya toca (o si `forzar`). Devuelve True si hay una hora de internet válida."""
    global _base, _ultimo_intento
    with _candado:
        ahora_mono = time.monotonic()
        if not forzar and _ultimo_intento is not None:
            espera = RESINCRONIZAR_CADA if _base is not None else REINTENTAR_TRAS_FALLO
            if ahora_mono - _ultimo_intento < espera:
                return _base is not None
        _ultimo_intento = ahora_mono
        resultado = _consultar()
        if resultado is None:
            if _base is None:
                logger.warning("No se pudo obtener la hora de internet; se usa la del equipo")
            # Si ya hubo una sincronización, se sigue con ella: el contador monotónico no se ve afectado
            return _base is not None
        hora, origen = resultado
        _base = (hora, time.monotonic(), origen)
        diferencia = (timezone.now() - hora).total_seconds()
        if abs(diferencia) > 120:
            logger.warning("El reloj del equipo está desfasado %.0f s respecto a la hora universal (%s)",
                           diferencia, origen)
        return True


def ahora_externa():
    """(hora UTC, confiable). confiable=True si viene de internet; si no, es timezone.now() y no se puede creer."""
    if not getattr(settings, "RELOJ_EXTERNO", False):
        return timezone.now(), False
    sincronizar()
    base = _base
    if base is None:
        return timezone.now(), False
    hora, mono, _ = base
    return hora + timedelta(seconds=time.monotonic() - mono), True


def ahora():
    """La hora universal si se pudo obtener; si no, la del equipo. Úsala donde cambiar la fecha no debe servir."""
    return ahora_externa()[0]


def estado():
    """Para diagnóstico: hora del equipo, hora universal, diferencia en segundos y de dónde salió."""
    sincronizar(forzar=True)
    local = timezone.now()
    base = _base
    if base is None:
        return {"equipo": local, "universal": None, "diferencia": None, "origen": None}
    hora, mono, origen = base
    universal = hora + timedelta(seconds=time.monotonic() - mono)
    return {"equipo": local, "universal": universal, "diferencia": (local - universal).total_seconds(),
            "origen": origen}
