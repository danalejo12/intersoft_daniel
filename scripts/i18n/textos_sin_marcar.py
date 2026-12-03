"""Lista los textos visibles de plantillas que todavía no están marcados para traducción.

Uso: python scripts/i18n/textos_sin_marcar.py ruta/plantilla.html [...]
Muestra línea y texto de cada nodo de texto o atributo visible (placeholder, aria-label, title, alt) con letras,
fuera de {% %}, {{ }}, <script> y <style>. Sirve para revisar a mano lo que el marcado automático no cubrió."""
import re
import sys
from pathlib import Path

PROTEGIDAS = re.compile(r"(\{%.*?%\}|\{\{.*?\}\}|<script\b.*?</script>|<style\b.*?</style>|\{#.*?#\})", re.S)

for ruta in sys.argv[1:]:
    texto = Path(ruta).read_text(encoding="utf-8")
    # Las zonas protegidas se reemplazan por espacios del mismo largo para conservar los números de línea
    limpio = PROTEGIDAS.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), texto)
    hallazgos = []
    for m in re.finditer(r">([^<>]+)<", limpio):
        contenido = " ".join(m.group(1).split())
        if re.search(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]{2,}", contenido):
            hallazgos.append((limpio.count("\n", 0, m.start()) + 1, contenido))
    for m in re.finditer(r'\b(placeholder|aria-label|title|alt)="([^"]*)"', limpio):
        valor = m.group(2).strip()
        if re.search(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]{2,}", valor):
            hallazgos.append((limpio.count("\n", 0, m.start()) + 1, f"[{m.group(1)}] {valor}"))
    for linea, contenido in sorted(hallazgos):
        print(f"{ruta}:{linea}: {contenido[:110]}")
