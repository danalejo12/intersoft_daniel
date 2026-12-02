"""
Configuración WSGI del proyecto InterSoft.

Expone el objeto invocable WSGI en la variable de módulo ``application``.

Para más información sobre este archivo, consulta:
https://docs.djangoproject.com/en/6.1/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

# Selecciona el módulo de configuración principal si no viene definido en el entorno
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intersoft.settings')

application = get_wsgi_application()
