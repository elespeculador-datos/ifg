"""Busca nombres de personas físicas en copias antiguas de las salidas de accionistas, sin imprimir ningún nombre.

Para Tecnología, en el servidor (encargo del 08/12/2026, punto 2 de Legal). Recorre ficheros y carpetas (también
.tar, .tar.gz y .tgz) y, por cada fichero con algo sospechoso, da la ruta y cuántos nombres de persona lleva:

  python accionistas/auditar_copias.py /var/www/datos /home/smpro/respaldo /home/smpro/apps

Qué mira: los valores del campo «accionista» (JSON), la columna «accionista» (CSV), las celdas de las tablas HTML y,
en los registros (.log), las líneas de avisos y errores del colector que antes llevaban el nombre del titular.
Un nombre cuenta si `persona_juridica` lo rechaza. Código 0 si no encuentra nada; 1 si encuentra algo.
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from duenos import persona_juridica  # noqa: E402

EXTENSIONES = {".json", ".csv", ".html", ".htm", ".log", ".txt"}
# Avisos y errores del colector que, hasta el 08/12/2026, llevaban el nombre del titular.
AVISOS_VIEJOS = [re.compile(r"[^:]+: (.+?) sin fecha de registro"),
                 re.compile(r"(?:no cuadra con el total en|porcentaje fuera de rango en) (.+?)(?: \(se usan| \(sin datos|['\"\],]|$)")]


def _nombres_json(obj) -> list[str]:
    salida = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "accionista" and isinstance(v, str):
                salida.append(v)
            else:
                salida += _nombres_json(v)
    elif isinstance(obj, list):
        for v in obj:
            salida += _nombres_json(v)
    return salida


def contar(nombre: str, texto: str) -> int:
    """Cuántos nombres de persona física hay en el texto de un fichero (sin devolverlos)."""
    ext = Path(nombre).suffix.lower()
    candidatos: list[str] = []
    if ext == ".json":
        try:
            candidatos = _nombres_json(json.loads(texto))
        except ValueError:
            candidatos = re.findall(r'"accionista"\s*:\s*"([^"]+)"', texto)
    elif ext == ".csv":
        lector = csv.DictReader(io.StringIO(texto))
        if lector.fieldnames and "accionista" in lector.fieldnames:
            candidatos = [f.get("accionista") or "" for f in lector]
    elif ext in (".html", ".htm"):
        candidatos = [re.sub(r"\s+", " ", c).strip() for c in re.findall(r"<td[^>]*>([^<]{3,150})</td>", texto)
                      if re.search(r"[A-Za-z]", c) and not re.search(r"\d", c)]
    else:  # registros: líneas de aviso o error del colector
        for linea in texto.splitlines():
            linea = linea.split("::")[-1]
            for patron in AVISOS_VIEJOS:
                candidatos += [m.strip() for m in patron.findall(linea)]
    return sum(1 for c in candidatos if c and c != "una participación de persona física" and not persona_juridica(c))


def recorrer(rutas: list[str]):
    for r in rutas:
        p = Path(r)
        ficheros = [p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file())
        for f in ficheros:
            nombre = f.name.lower()
            if nombre.endswith((".tar", ".tar.gz", ".tgz")):
                try:
                    with tarfile.open(f) as tar:
                        for m in tar.getmembers():
                            if m.isfile() and Path(m.name).suffix.lower() in EXTENSIONES:
                                datos = tar.extractfile(m)
                                if datos:
                                    yield f"{f}::{m.name}", m.name, datos.read().decode("utf-8", "replace")
                except (tarfile.TarError, OSError) as e:
                    print(f"NO SE PUEDE LEER  {f}: {e.__class__.__name__}")
            elif f.suffix.lower() in EXTENSIONES:
                try:
                    yield str(f), f.name, f.read_text(encoding="utf-8", errors="replace")
                except OSError as e:
                    print(f"NO SE PUEDE LEER  {f}: {e.__class__.__name__}")


def main(rutas: list[str]) -> int:
    hallados = 0
    for ruta, nombre, texto in recorrer(rutas):
        n = contar(nombre, texto)
        if n:
            hallados += 1
            print(f"CON PERSONAS FÍSICAS  {ruta}  ({n})")
    print(f"{hallados} fichero(s) con nombres de personas físicas." if hallados else "Ningún fichero con nombres de personas físicas.")
    return 1 if hallados else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
