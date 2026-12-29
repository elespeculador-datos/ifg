"""Vigilancia de los comunicados de la CNMV: que ninguna empresa del IBEX 35 se quede sin comunicados.

Motivo (24/11/2026): Logista y Colonial firman hoy en la CNMV como «Logista Integral» y «Colonial SFL», y sus alias
de cnmv/empresas.csv eran los antiguos. El colector `cnmv` siguió terminando en «correcto» y sus fichas salieron
vacías durante trece meses sin que nada avisara. Esta pasada lee los dos ficheros que deja `cnmv`: el listado de los
recuadros (cnmv/datos/ibex35.csv, trece meses de comunicados clasificados de las empresas del IBEX 35 con su ISIN) y
el de todos los comunicados leídos (cnmv/datos/comunicados.csv, de cualquier emisor y sin clasificar). Para con error,
lo que abre la incidencia `vigilancia-fallido`, si alguna empresa del IBEX 35:
  - no tiene ningún comunicado en el listado (alias que no reconoce su nombre actual), o
  - no firma ningún comunicado, de ningún tipo, en los últimos DIAS_MAX días (150: en los catorce meses hasta el
    28/12/2026 el hueco más largo entre dos comunicados de una misma empresa fue de 110 días, el de Puig).

Desde la 1.1.0 (incidencia #196, 28/12/2026) el silencio se mide sobre todos los comunicados y no sobre los de los
recuadros: Acciona llevaba 151 días sin nada en los recuadros (sus cuentas son semestrales y lo demás que publicó
no entra en ninguno) con el alias en regla y su último comunicado doce días antes. Eso ya no para la pasada: queda
como aviso en la salida (`avisos`), porque no es un fallo de lectura sino de lo que enseña la ficha.

No descarga nada ni escribe en las salidas de otros colectores. Salida en --salida (en el servidor,
$ESPEC_DATOS_DIR/vigilancia/): datos/ultima.json, con el recuento y el último comunicado de cada empresa.

Uso: python3 vigilancia/vigilancia.py --salida <carpeta> [--cnmv <ruta o URL de ibex35.csv>] [--fecha AAAA-MM-DD]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cnmv"))
import comunicados as cn  # noqa: E402  (solo lectura: composición del IBEX y alias)

VERSION = "1.1.0"
DIAS_MAX = 150


def leer_listado(origen: str) -> list[dict]:
    """Filas de un CSV de cnmv/datos/ (ibex35.csv o comunicados.csv; ruta local o URL)."""
    if origen.startswith("http"):
        import requests
        r = requests.get(origen, timeout=60)
        r.raise_for_status()
        texto = r.text
    else:
        texto = Path(origen).read_text(encoding="utf-8")
    return list(csv.DictReader(io.StringIO(texto)))


def de_todos(todos: list[dict], empresas: pd.DataFrame) -> dict[str, dict]:
    """Por ISIN, cuántos comunicados de cualquier tipo firma cada empresa (reconocida por su alias) y el último."""
    isin_de: dict[str, str | None] = {}
    out: dict[str, dict] = {}
    for r in todos:
        emisor, f = (r.get("emisor") or "").strip(), (r.get("fecha") or "")[:10]
        if not emisor or len(f) != 10:
            continue
        if emisor not in isin_de:
            e = cn.identificar(emisor, empresas)
            isin_de[emisor] = None if e is None else e["isin"]
        isin = isin_de[emisor]
        if isin is None:
            continue
        x = out.setdefault(isin, {"n": 0, "ultimo": f})
        x["n"] += 1
        x["ultimo"] = max(x["ultimo"], f)
    return out


def revisar(listado: list[dict], todos: list[dict], empresas: pd.DataFrame, hoy: date) -> dict:
    """Recuento y último comunicado por empresa del IBEX 35 (en los recuadros y de cualquier tipo), la lista de
    problemas (vacía si todo está bien) y la de avisos, que no paran la pasada."""
    por_isin: dict[str, dict] = {}
    for r in listado:
        isin, f = (r.get("isin") or "").strip(), (r.get("fecha") or "")[:10]
        if not isin or len(f) != 10:
            continue
        x = por_isin.setdefault(isin, {"n": 0, "ultimo": f})
        x["n"] += 1
        x["ultimo"] = max(x["ultimo"], f)
    por_todos = de_todos(todos, empresas)
    filas, problemas, avisos = [], [], []
    if not listado:
        problemas.append("el listado de la CNMV está vacío")
    if not todos:
        problemas.append("el fichero con todos los comunicados de la CNMV está vacío")
    for e in empresas.itertuples():
        x, t = por_isin.get(e.isin), por_todos.get(e.isin)
        dias_todos = (hoy - date.fromisoformat(t["ultimo"])).days if t else None
        fila = {"isin": e.isin, "empresa": e.nombre, "comunicados": x["n"] if x else 0, "ultimo": x["ultimo"] if x else None, "dias": None,
                "comunicados_todos": t["n"] if t else 0, "ultimo_todos": t["ultimo"] if t else None, "dias_todos": dias_todos}
        filas.append(fila)
        if x is None:
            if listado:
                firma = (f" Sí firma {t['n']} comunicados de otro tipo, el último el {t['ultimo']}: el alias funciona y ninguno entra en un recuadro"
                         if t else "")
                problemas.append(f"{e.nombre} ({e.isin}): ningún comunicado en el listado de la CNMV; revisa su alias en "
                                 f"cnmv/empresas.csv («{e.patron}») frente al nombre con el que firma hoy en la CNMV.{firma}")
            continue
        fila["dias"] = dias = (hoy - date.fromisoformat(x["ultimo"])).days
        if not todos:
            continue
        if t is None:
            problemas.append(f"{e.nombre} ({e.isin}): está en el listado pero no firma ningún comunicado en el fichero de todos los "
                             f"comunicados; los dos ficheros de cnmv no casan")
        elif dias_todos > DIAS_MAX:
            problemas.append(f"{e.nombre} ({e.isin}): último comunicado el {t['ultimo']}, hace {dias_todos} días (más de {DIAS_MAX}); "
                             f"revisa si ha cambiado de nombre en la CNMV")
        elif dias > DIAS_MAX:
            avisos.append(f"{e.nombre} ({e.isin}): nada en los recuadros desde el {x['ultimo']} ({dias} días), aunque su último comunicado "
                          f"a la CNMV es del {t['ultimo']}; el alias funciona: mirar si alguno de los suyos tendría que entrar en un recuadro")
    return {"version": VERSION, "fecha": hoy.isoformat(), "dias_max": DIAS_MAX, "empresas": filas, "problemas": problemas, "avisos": avisos,
            "comprobado": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def main() -> int:
    p = argparse.ArgumentParser(description="Vigilancia: ninguna empresa del IBEX 35 sin comunicados de la CNMV")
    p.add_argument("--salida", required=True)
    p.add_argument("--cnmv", default=None, help="ruta o URL de cnmv/datos/ibex35.csv (por defecto, <carpeta madre de --salida>/cnmv/datos/ibex35.csv)")
    p.add_argument("--comunicados", default=None, help="ruta o URL de cnmv/datos/comunicados.csv (por defecto, junto al listado)")
    p.add_argument("--fecha", default=None)
    a = p.parse_args()
    salida = Path(a.salida)
    hoy = date.fromisoformat(a.fecha) if a.fecha else datetime.now(timezone.utc).astimezone().date()
    origen = a.cnmv or str(salida.resolve().parent / "cnmv" / "datos" / "ibex35.csv")
    origen_todos = a.comunicados or origen.rsplit("/", 1)[0] + "/comunicados.csv"
    try:
        listado = leer_listado(origen)
        todos = leer_listado(origen_todos)
        empresas = cn.empresas_ibex(pd.Timestamp(hoy))
    except Exception as e:  # sin alguno de los dos ficheros o composición vencida: también es un fallo que hay que ver
        print(f"::error::vigilancia: {type(e).__name__}: {e}")
        return 1
    res = revisar(listado, todos, empresas, hoy)
    (salida / "datos").mkdir(parents=True, exist_ok=True)
    (salida / "datos" / "ultima.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    con = [f for f in res["empresas"] if f["comunicados"]]
    print(f"vigilancia: {len(con)} de {len(res['empresas'])} empresas del IBEX 35 con comunicados en el listado "
          f"({len(listado)} filas; {len(todos)} comunicados de cualquier tipo); problemas: {len(res['problemas'])}; avisos: {len(res['avisos'])}")
    for x in res["avisos"]:
        print(f"::warning::vigilancia: {x}")
    for x in res["problemas"]:
        print(f"::error::vigilancia: {x}")
    return 1 if res["problemas"] else 0


if __name__ == "__main__":
    sys.exit(main())
