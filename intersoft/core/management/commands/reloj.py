"""Comando `python manage.py reloj`: compara la hora del equipo con la hora universal de internet."""
from django.core.management.base import BaseCommand
from django.utils import timezone

from core import reloj


class Command(BaseCommand):
    help = "Muestra la hora del equipo, la hora universal (NTP) y la diferencia entre las dos."

    def handle(self, *args, **opciones):
        """Sincroniza con internet y muestra las dos horas en la zona horaria del proyecto."""
        datos = reloj.estado()
        self.stdout.write(f"Hora del equipo:    {timezone.localtime(datos['equipo']):%Y-%m-%d %H:%M:%S}")
        if datos["universal"] is None:
            self.stdout.write(self.style.WARNING(
                "Hora universal:     sin respuesta (revisa la conexión a internet). Las suscripciones usan la hora "
                "del equipo, pero nunca anterior a la última hora vista."
            ))
            return
        self.stdout.write(f"Hora universal:     {timezone.localtime(datos['universal']):%Y-%m-%d %H:%M:%S}"
                          f"  ({datos['origen']})")
        diferencia = datos["diferencia"]
        mensaje = f"Diferencia:         {diferencia:+.1f} s"
        self.stdout.write(self.style.WARNING(mensaje) if abs(diferencia) > 120 else mensaje)
        self.stdout.write("Las suscripciones usan la hora universal: cambiar la fecha del equipo no las mueve.")
