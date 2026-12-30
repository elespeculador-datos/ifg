"""Pruebas de vigilancia.py (sin red): empresa sin comunicados, empresa callada más de DIAS_MAX días, listado vacío,
el caso real del 24/11/2026 (Logista y Colonial sin comunicados por sus alias antiguos) y el del 28/12/2026 (Acciona:
151 días sin nada en los recuadros con comunicados de otro tipo doce días antes, que es un aviso y no un fallo).

Uso: python3 vigilancia/pruebas_vigilancia.py
"""
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vigilancia as v  # noqa: E402

fallos = 0
total = 0


def ok(cond: bool, texto: str) -> None:
    global fallos, total
    total += 1
    if not cond:
        fallos += 1
    print(("ok     " if cond else "FALLO  ") + texto)


HOY = date(2026, 11, 25)
EMPRESAS = pd.DataFrame([
    {"isin": "ES0000000001", "nombre": "Alfa", "ficha": "alfa", "patron": "^ALFA"},
    {"isin": "ES0105027009", "nombre": "Logista", "ficha": "logista", "patron": "LOGISTA HOLDINGS"},
    {"isin": "ES0139140174", "nombre": "Colonial", "ficha": "colonial", "patron": r"^INMOBILIARIA COLONIAL\b"},
    {"isin": "ES0000000004", "nombre": "Delta", "ficha": "delta", "patron": "^DELTA"},
])


EMISOR = {"ES0000000001": "ALFA, S.A.", "ES0105027009": "LOGISTA HOLDINGS, S.A.", "ES0139140174": "INMOBILIARIA COLONIAL, SOCIMI, S.A.",
          "ES0000000004": "DELTA, S.A."}


def fila(isin: str, fecha: str) -> dict:
    return {"canal": "OIR", "nreg": "1", "fecha": fecha + "T09:00:00", "emisor": "X", "isin": isin}


def suelto(emisor: str, fecha: str) -> dict:
    """Fila de comunicados.csv: sin ISIN ni recuadro, solo quién firma y cuándo."""
    return {"canal": "OIR", "nreg": "2", "fecha": fecha + "T09:00:00", "emisor": emisor, "categoria": "Otra información relevante", "texto": "x"}


def todos_de(listado: list[dict]) -> list[dict]:
    """comunicados.csv que casa con un listado: los mismos comunicados, firmados con el nombre de cada empresa."""
    return [suelto(EMISOR[r["isin"]], r["fecha"][:10]) for r in listado if r.get("isin") in EMISOR and len(r.get("fecha") or "") >= 10]


# Todo bien: cada empresa con un comunicado reciente.
bien = [fila("ES0000000001", "2026-11-20"), fila("ES0105027009", "2026-11-06"), fila("ES0139140174", "2026-11-12"), fila("ES0000000004", "2026-07-01")]
r = v.revisar(bien, todos_de(bien), EMPRESAS, HOY)
ok(r["problemas"] == [] and r["avisos"] == [] and [f["comunicados"] for f in r["empresas"]] == [1, 1, 1, 1], f"todo bien: sin problemas ni avisos ({r['problemas']})")
delta = next(f for f in r["empresas"] if f["empresa"] == "Delta")
ok(delta["dias"] == 147 and delta["dias_todos"] == 147 and delta["comunicados_todos"] == 1 and delta["ultimo_todos"] == "2026-07-01",
   "días desde el último comunicado, en recuadros y de cualquier tipo (147, por debajo del límite de 150)")

# El caso del 24/11/2026: ni el listado ni el fichero de todos traen nada de Logista ni de Colonial (firman con otro nombre).
caso = [fila("ES0000000001", "2026-11-20"), fila("ES0000000004", "2026-11-18")]
otros = [suelto("LOGISTA INTEGRAL, S.A.", "2026-11-06"), suelto("COLONIAL SFL, SOCIMI, S.A.", "2026-11-12")]
r = v.revisar(caso, todos_de(caso) + otros, EMPRESAS, HOY)
ok(len(r["problemas"]) == 2 and "Logista" in r["problemas"][0] and "LOGISTA HOLDINGS" in r["problemas"][0] and "Colonial" in r["problemas"][1]
   and "Sí firma" not in " ".join(r["problemas"]), f"caso real: avisa de Logista y Colonial con su alias: {r['problemas']}")

# Una empresa callada más de 150 días de verdad (cambio de nombre a mitad del listado): ni recuadros ni nada.
callada = bien[:3] + [fila("ES0000000004", "2026-06-27")]
r = v.revisar(callada, todos_de(callada), EMPRESAS, HOY)
ok(len(r["problemas"]) == 1 and "Delta" in r["problemas"][0] and "151 días" in r["problemas"][0] and "2026-06-27" in r["problemas"][0] and r["avisos"] == [],
   f"empresa callada 151 días: {r['problemas']}")
r = v.revisar(bien[:3] + [fila("ES0000000004", "2026-06-28")], todos_de(bien[:3]) + [suelto("DELTA, S.A.", "2026-06-28")], EMPRESAS, HOY)
ok(r["problemas"] == [] and r["avisos"] == [], "150 días justos: ni problema ni aviso")

# El caso del 28/12/2026 (incidencia #196, Acciona): 151 días sin nada en los recuadros, pero firma comunicados de otro tipo
# doce días antes. El alias funciona: aviso, no problema.
r = v.revisar(callada, todos_de(callada) + [suelto("DELTA, S.A.", "2026-11-13")], EMPRESAS, HOY)
ok(r["problemas"] == [] and len(r["avisos"]) == 1 and "Delta" in r["avisos"][0] and "151 días" in r["avisos"][0] and "2026-11-13" in r["avisos"][0],
   f"151 días sin recuadros con comunicados recientes de otro tipo: aviso, no problema ({r['problemas']}; {r['avisos']})")
delta = next(f for f in r["empresas"] if f["empresa"] == "Delta")
ok(delta["dias"] == 151 and delta["dias_todos"] == 12 and delta["comunicados_todos"] == 2, "la salida da los dos recuentos y los dos silencios")

# Un comunicado de otro tipo, pero de hace más de 150 días, no salva a nadie.
r = v.revisar(callada, todos_de(bien[:3]) + [suelto("DELTA, S.A.", "2026-06-20"), suelto("DELTA, S.A.", "2026-06-27")], EMPRESAS, HOY)
ok(len(r["problemas"]) == 1 and "Delta" in r["problemas"][0] and r["avisos"] == [], "el silencio se mide con el último comunicado, no con cualquiera")

# El comunicado de otra empresa con un nombre parecido no cuenta (el alias de Delta empieza por DELTA).
r = v.revisar(callada, todos_de(callada) + [suelto("CORPORACION DELTA ENERGIAS, S.A.", "2026-11-13")], EMPRESAS, HOY)
ok(len(r["problemas"]) == 1 and "Delta" in r["problemas"][0], "un emisor que el alias no reconoce no cuenta como comunicado de la empresa")

# Sin nada en el listado pero con comunicados de otro tipo: sigue siendo un problema, y dice que el alias funciona.
r = v.revisar(bien[:3], todos_de(bien[:3]) + [suelto("DELTA, S.A.", "2026-11-13")], EMPRESAS, HOY)
ok(len(r["problemas"]) == 1 and "Delta" in r["problemas"][0] and "Sí firma 1 comunicados de otro tipo" in r["problemas"][0], f"sin recuadros en trece meses: problema, con la pista ({r['problemas']})")

# Los dos ficheros no casan: en el listado, pero nadie firma con ese nombre en el de todos.
r = v.revisar(bien, todos_de(bien[:3]), EMPRESAS, HOY)
ok(len(r["problemas"]) == 1 and "Delta" in r["problemas"][0] and "no casan" in r["problemas"][0], f"listado y fichero de todos que no casan: {r['problemas']}")

# Listado vacío: un solo problema, no 35. Fichero de todos vacío: lo mismo, y no se culpa a cada empresa.
r = v.revisar([], todos_de(bien), EMPRESAS, HOY)
ok(r["problemas"] == ["el listado de la CNMV está vacío"], f"listado vacío: {r['problemas']}")
r = v.revisar(bien, [], EMPRESAS, HOY)
ok(r["problemas"] == ["el fichero con todos los comunicados de la CNMV está vacío"], f"fichero de todos vacío: {r['problemas']}")

# Filas sin ISIN o sin fecha no cuentan; en el fichero de todos, tampoco las que no tienen emisor o fecha.
r = v.revisar([fila("", "2026-11-20"), {"isin": "ES0000000001", "fecha": ""}] + bien[1:], todos_de(bien), EMPRESAS, HOY)
ok(len(r["problemas"]) == 1 and "Alfa" in r["problemas"][0], "filas sin ISIN o sin fecha no cuentan")
r = v.revisar(callada, todos_de(callada) + [suelto("", "2026-11-13"), {"emisor": "DELTA, S.A.", "fecha": ""}], EMPRESAS, HOY)
ok(len(r["problemas"]) == 1 and "Delta" in r["problemas"][0], "filas sin emisor o sin fecha no cuentan en el fichero de todos")
ok(v.de_todos(todos_de(bien) * 2, EMPRESAS)["ES0000000001"] == {"n": 2, "ultimo": "2026-11-20"}, "recuento por empresa del fichero de todos")
ok(v.de_todos([{"emisor": "DELTA, S.A.", "fecha": ""}, {"emisor": "DELTA, S.A."}], EMPRESAS) == {}, "una fila sin fecha no da de alta a la empresa en el fichero de todos")
ok(r["version"] == "1.1.0" and "avisos" in r, "versión 1.1.0: la salida lleva los avisos")

# Pasada completa por línea de órdenes, con la composición y los alias reales del IBEX 35: sale con 1 si falta alguna, con 0 si no.
raiz = Path(tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cnmv"))
import comunicados as cn  # noqa: E402
reales = cn.empresas_ibex(pd.Timestamp("2026-11-25"))
miembros = reales["isin"].tolist()
listado, todos = raiz / "ibex35.csv", raiz / "comunicados.csv"
# un nombre de emisor que el alias real de cada empresa reconoce: su nombre con y sin «S.A.», el alias sin anclas o, para
# las que firman con otra forma social, el nombre con el que figuran en la CNMV
FIRMA_REAL = {"Ferrovial": "FERROVIAL N.V.", "Logista": "LOGISTA INTEGRAL, S.A.", "Colonial": "COLONIAL SFL, SOCIMI, S.A."}


def firma(e) -> str:
    for candidato in (FIRMA_REAL.get(e.nombre, ""), e.nombre.upper() + ", S.A.", e.nombre.upper(), e.patron.strip("^$").replace("\\b", "").replace("\\", "")):
        x = cn.identificar(candidato, reales)
        if x is not None and x["isin"] == e.isin:
            return candidato
    return ""
firmas = {e.isin: firma(e) for e in reales.itertuples()}
con_firma = [i for i in miembros if firmas[i]]
ok(len(con_firma) == len(miembros) == 35, f"emisores de prueba que los alias reales reconocen: {len(con_firma)} de {len(miembros)}")


def escribir(fecha_recuadros: dict[str, str], fecha_todos: dict[str, str]) -> None:
    pd.DataFrame([{"canal": "OIR", "nreg": str(i), "fecha": fecha_recuadros[isin] + "T09:00:00", "emisor": "X", "isin": isin}
                  for i, isin in enumerate(miembros) if isin in fecha_recuadros]).to_csv(listado, index=False)
    pd.DataFrame([{"canal": "OIR", "nreg": str(i), "fecha": fecha_todos[isin] + "T09:00:00", "emisor": firmas[isin], "categoria": "c", "texto": "t"}
                  for i, isin in enumerate(con_firma) if isin in fecha_todos]).to_csv(todos, index=False)


base = [sys.executable, str(Path(__file__).resolve().parent / "vigilancia.py"), "--salida", str(raiz / "vigilancia"), "--fecha", "2026-11-25"]
orden = base + ["--cnmv", str(listado)]   # comunicados.csv se busca junto al listado
recientes = {i: "2026-11-20" for i in con_firma}
escribir(recientes, recientes)
p = subprocess.run(orden, capture_output=True, text=True)
j = json.loads((raiz / "vigilancia" / "datos" / "ultima.json").read_text(encoding="utf-8"))
sin_firma = len(miembros) - len(con_firma)
ok(p.returncode == 0 and sin_firma == 0 and len(j["empresas"]) == 35 and j["problemas"] == [] and j["avisos"] == [] and j["version"] == v.VERSION,
   f"pasada completa: 35 empresas, código 0 ({p.returncode}; {p.stdout.strip().splitlines()[0][:160]})")
uno = con_firma[0]
nombre_uno = reales[reales["isin"] == uno]["nombre"].iloc[0]
escribir({**recientes, uno: "2026-06-01"}, recientes)
p = subprocess.run(orden, capture_output=True, text=True)
j = json.loads((raiz / "vigilancia" / "datos" / "ultima.json").read_text(encoding="utf-8"))
ok(p.returncode == 0 and j["problemas"] == [] and len(j["avisos"]) == 1 and nombre_uno in j["avisos"][0] and f"::warning::vigilancia: {nombre_uno}" in p.stdout,
   f"pasada completa con una empresa sin recuadros 177 días pero con comunicados: aviso y código 0 ({p.returncode})")
escribir({**recientes, uno: "2026-06-01"}, {**recientes, uno: "2026-06-01"})
p = subprocess.run(orden, capture_output=True, text=True)
ok(p.returncode == 1 and f"::error::vigilancia: {nombre_uno}" in p.stdout and "177 días" in p.stdout, f"pasada completa con una empresa callada de verdad: código 1 ({p.returncode})")
escribir({i: f for i, f in recientes.items() if i != uno}, {i: f for i, f in recientes.items() if i != uno})
p = subprocess.run(orden, capture_output=True, text=True)
ok(p.returncode == 1 and f"::error::vigilancia: {nombre_uno}" in p.stdout and "ningún comunicado en el listado" in p.stdout, f"pasada completa sin una empresa: código 1 y error con su nombre ({p.returncode})")
escribir(recientes, recientes)
otro = raiz / "otra" / "todos.csv"
otro.parent.mkdir()
todos.rename(otro)
p = subprocess.run(orden, capture_output=True, text=True)
ok(p.returncode == 1 and "::error::vigilancia: FileNotFoundError" in p.stdout, f"sin comunicados.csv junto al listado: código 1, no se pasa por alto ({p.returncode})")
p = subprocess.run(orden + ["--comunicados", str(otro)], capture_output=True, text=True)
ok(p.returncode == 0 and "avisos: 0" in p.stdout, f"--comunicados señala el fichero en otra carpeta ({p.returncode})")

print(f"{total - fallos} de {total} comprobaciones superadas." if not fallos else f"{fallos} de {total} comprobaciones fallan.")
sys.exit(1 if fallos else 0)
