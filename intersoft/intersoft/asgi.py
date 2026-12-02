"""
Configuración ASGI del proyecto InterSoft.

Expone el objeto invocable ASGI en la variable de módulo ``application``.

Para más información sobre este archivo, consulta:
https://docs.djangoproject.com/en/6.1/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

# Selecciona el módulo de configuración principal si no viene definido en el entorno
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intersoft.settings')

application = get_asgi_application()
