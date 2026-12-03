"""Marca para traducción los textos fijos de plantillas Django que ya tienen traducción en el compendio.

Uso (desde la raíz del repositorio):
    python scripts/i18n/marcar_plantillas.py ruta/a/plantilla.html [...]

Es conservador a propósito: solo envuelve con {% translate %} un texto que coincide EXACTAMENTE con un msgid
traducido del compendio (scripts/i18n/compendio_en.po), y solo en dos lugares:
  1. texto visible entre etiquetas HTML (>Texto<), recortando espacios;
  2. atributos visibles: placeholder, aria-label, title y alt.
No toca nada dentro de {% %}, {{ }}, <script> ni <style>. Agrega {% load i18n %} si hace falta.
Lo que no coincide (textos nuevos o con variables) se marca a mano y se revisa en el diff."""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def leer_compendio(ruta):
    """Diccionario msgid -> msgstr de las entradas traducidas, sin fuzzy ni obsoletas."""
    texto = ruta.read_text(encoding="utf-8")
    entradas = {}
    for bloque in texto.split("\n\n"):
        if "#, fuzzy" in bloque or bloque.lstrip().startswith("#~"):
            continue
        msgid = re.search(r'^msgid ((?:".*"\n?)+)', bloque, re.M)
        msgstr = re.search(r'^msgstr ((?:".*"\n?)+)', bloque, re.M)
        if not msgid or not msgstr:
            continue
        unir = lambda partes: "".join(re.findall(r'"(.*)"', partes)).encode().decode("unicode_escape").encode(
            "latin-1").decode("utf-8")
        clave, valor = unir(msgid.group(1)), unir(msgstr.group(1))
        if clave and valor:
            entradas[clave] = valor
    return entradas


def escapar(texto):
    """Comillas dobles escapadas para usar el texto dentro de {% translate "..." %}."""
    return texto.replace("\\", "\\\\").replace('"', '\\"')


def marcar(plantilla, compendio):
    """Devuelve (texto nuevo, cantidad de marcas)."""
    # Zonas que no se tocan: etiquetas de plantilla, variables, scripts y estilos
    protegidas = re.compile(r"(\{%.*?%\}|\{\{.*?\}\}|<script\b.*?</script>|<style\b.*?</style>|\{#.*?#\})", re.S)
    partes = protegidas.split(plantilla)
    marcas = 0

    def texto_visible(m):
        nonlocal marcas
        inicio, contenido, fin = m.group(1), m.group(2), m.group(3)
        limpio = " ".join(contenido.split())
        if limpio in compendio and not re.search(r"[{}%]", limpio):
            marcas += 1
            antes = contenido[: len(contenido) - len(contenido.lstrip())]
            despues = contenido[len(contenido.rstrip()):]
            return f'{inicio}{antes}{{% translate "{escapar(limpio)}" %}}{despues}{fin}'
        return m.group(0)

    def atributo(m):
        nonlocal marcas
        nombre, valor = m.group(1), m.group(2)
        if valor in compendio:
            marcas += 1
            return f'{nombre}="{{% translate "{escapar(valor)}" %}}"'
        return m.group(0)

    for i, parte in enumerate(partes):
        if i % 2 == 1:  # zona protegida
            continue
        parte = re.sub(r"(>)([^<>]+)(<)", texto_visible, parte)
        parte = re.sub(r'\b(placeholder|aria-label|title|alt)="([^"{}<>]+)"', atributo, parte)
        partes[i] = parte
    nuevo = "".join(partes)
    if marcas and "{% load i18n" not in nuevo and not re.search(r"\{% load [^%]*\bi18n\b", nuevo):
        if nuevo.lstrip().startswith("{% extends"):
            fin_extends = nuevo.index("%}") + 2
            nuevo = nuevo[:fin_extends] + "\n{% load i18n %}" + nuevo[fin_extends:]
        else:
            nuevo = "{% load i18n %}\n" + nuevo
    return nuevo, marcas


if __name__ == "__main__":
    compendio = leer_compendio(RAIZ / "compendio_en.po")
    for ruta in sys.argv[1:]:
        archivo = Path(ruta)
        original = archivo.read_text(encoding="utf-8")
        nuevo, marcas = marcar(original, compendio)
        if nuevo != original:
            archivo.write_text(nuevo, encoding="utf-8")
        print(f"{marcas:4d} marcas  {ruta}")
