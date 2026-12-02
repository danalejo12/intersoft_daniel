"""Endpoints HTTP de verificación de salud para Docker, balanceadores y monitoreo."""
import uuid
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.db.migrations.executor import MigrationExecutor
from django.http import HttpResponse, JsonResponse


def salud_view(request):
    """Responde 200 si la base de datos contesta; 503 en caso contrario."""
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({"estado": "error", "bd": "no_disponible"}, status=503)
    return JsonResponse({"estado": "ok", "bd": "ok"}, status=200)


def _verificar_bd() -> str:
    """Comprueba conectividad básica contra la base de datos por defecto."""
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return "ok"
    except Exception:
        return "no_disponible"


def _verificar_cache() -> str:
    """Comprueba lectura y escritura en el backend de caché configurado."""
    clave = f"healthz:{uuid.uuid4().hex}"
    token = uuid.uuid4().hex
    try:
        cache.set(clave, token, timeout=10)
        valido = cache.get(clave) == token
        cache.delete(clave)
        return "ok" if valido else "error"
    except Exception:
        return "error"


def _verificar_migraciones() -> str:
    """Comprueba que no existan migraciones pendientes por aplicar."""
    try:
        conexion = connections["default"]
        ejecutor = MigrationExecutor(conexion)
        pendientes = ejecutor.migration_plan(ejecutor.loader.graph.leaf_nodes())
        return "pendientes" if pendientes else "ok"
    except Exception:
        return "error"


def healthz_view(request):
    """Verificación integral de producción: base de datos, caché y migraciones."""
    estado_bd = _verificar_bd()
    estado_cache = _verificar_cache()
    estado_migraciones = _verificar_migraciones() if estado_bd == "ok" else "error"
    todo_ok = estado_bd == "ok" and estado_cache == "ok" and estado_migraciones == "ok"
    respuesta = JsonResponse(
        {
            "estado": "ok" if todo_ok else "error",
            "bd": estado_bd,
            "cache": estado_cache,
            "migraciones": estado_migraciones,
        },
        status=200 if todo_ok else 503,
    )
    respuesta["Cache-Control"] = "no-store"
    return respuesta


def sw_view(request):
    """Sirve el Service Worker en la raíz (/) para habilitar la PWA en todo el sitio."""
    ruta = Path(settings.BASE_DIR) / "core" / "static" / "core" / "js" / "sw.js"
    return HttpResponse(ruta.read_text(encoding="utf-8"), content_type="application/javascript; charset=utf-8")
