"""Pruebas del colector `sec` (registro oficial de la SEC para las fichas de EE. UU.). Sin red.

- Datos simulados con valores conocidos: ventana de doce meses (el día del borde entra, el anterior no), lista cerrada
  de formularios (3, 4, 5, 144, 13D y 13G nunca salen, ni aunque se añadan a la lista por error), apartados de un 8-K
  con su grupo, CIK anterior con fecha de corte (Exxon), duplicados, páginas antiguas cuando la lista reciente no
  llega a la ventana, enlaces, huella estable y que cambia con un formulario nuevo, último dato bueno si una empresa
  falla (código 1), código 2 si la SEC cambia de forma o no responde ninguna.
- Datos reales de la SEC (09/12/2026, recortados) en sec/pruebas_sec/: Apple, Exxon Mobil (las dos CIK), JPMorgan,
  Eli Lilly y Nvidia.
- Control con pandas: el recuento por formulario de cada empresa real coincide con un filtro hecho con pandas sobre
  el mismo JSON.

Uso: python3 sec/pruebas_sec.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import sec  # noqa: E402

FALLOS: list[str] = []
N = 0


def ok(cond: bool, texto: str) -> None:
    global N
    N += 1
    if not cond:
        FALLOS.append(texto)
        print("FALLA  " + texto)


def bloque(filas: list[tuple]) -> dict:
    """filas: (acc, fecha, form, items, reportDate, doc)."""
    return {"accessionNumber": [f[0] for f in filas], "filingDate": [f[1] for f in filas], "form": [f[2] for f in filas],
            "items": [f[3] for f in filas], "reportDate": [f[4] for f in filas], "primaryDocument": [f[5] for f in filas]}


def submission(cik: int, filas: list[tuple], files: list[dict] | None = None) -> dict:
    return {"cik": str(cik), "name": "PRUEBA", "filings": {"recent": bloque(filas), "files": files or []}}


HOY = date(2026, 12, 9)
AHORA = datetime(2026, 12, 9, 22, 25, tzinfo=sec.MADRID)


def pedir_de(mapa: dict):
    def pedir(nombre: str) -> dict:
        if nombre not in mapa:
            raise ConnectionError(nombre)
        v = mapa[nombre]
        if isinstance(v, Exception):
            raise v
        return v
    return pedir


# ------------------------------------------------------------------ 1. datos simulados

A = [("0001-26-000001", "2026-12-08", "8-K", "2.02,9.01", "", "a.htm"),
     ("0001-26-000002", "2026-11-01", "10-Q", "", "2026-09-30", "q3.htm"),
     ("0001-26-000003", "2026-10-01", "4", "", "", "f4.xml"),
     ("0001-26-000004", "2026-09-01", "144", "", "", "f144.xml"),
     ("0001-26-000005", "2026-08-01", "SCHEDULE 13G/A", "", "", "g.htm"),
     ("0001-26-000006", "2026-07-01", "8-K", "5.02", "", "b.htm"),
     ("0001-26-000007", "2026-06-01", "8-K", "9.01", "", "c.htm"),
     ("0001-26-000008", "2026-05-01", "8-K", "7.01,1.01,9.01", "", "d.htm"),
     ("0001-26-000009", "2026-04-01", "DEF 14A", "", "", "p.htm"),
     ("0001-26-000010", "2026-02-15", "10-K", "", "2025-12-31", "k.htm"),
     ("0001-25-000011", "2025-12-09", "8-K", "5.07", "", "e.htm"),        # el día del borde: entra
     ("0001-25-000012", "2025-12-08", "10-Q", "", "2025-09-30", "q.htm"),  # un día antes: fuera
     ("0001-26-000013", "2026-03-01", "424B2", "", "", "n.htm"),
     ("0001-26-000014", "2026-03-02", "25-NSE", "", "", "x.xml"),
     ("0001-26-000015", "2026-12-10", "8-K", "8.01", "", "fut.htm")]      # posterior a hoy: fuera
EMP_A = {"ticker": "AAA", "cik": 1, "nombre": "Alfa", "anteriores": []}
reg = sec.registro(EMP_A, HOY, pedir_de({"CIK0000000001.json": submission(1, A)}))
formas = [e["formulario"] for e in reg]
ok(len(reg) == 8, f"simulado: 8 entradas (hay {len(reg)}: {formas})")
ok(not set(formas) & sec.PROHIBIDOS, "simulado: ningún 4, 144 ni 13G")
ok("424B2" not in formas and "25-NSE" not in formas, "simulado: fuera los folletos y el 25-NSE")
ok(reg[-1]["fecha"] == "2025-12-09" and reg[-1]["grupo"] == "junta", "simulado: el día del borde entra (junta)")
ok(all(e["fecha"] <= "2026-12-09" for e in reg), "simulado: nada posterior a hoy")
ok([e["fecha"] for e in reg] == sorted([e["fecha"] for e in reg], reverse=True), "simulado: de la más reciente a la más antigua")
r0 = reg[0]
ok(r0["titulo"] == "Hecho relevante: resultados" and r0["grupo"] == "resultados", f"8-K 2.02 + 9.01: {r0['titulo']}")
ok(r0["enlace"] == "https://www.sec.gov/Archives/edgar/data/1/000126000001/a.htm", f"enlace: {r0['enlace']}")
q = next(e for e in reg if e["formulario"] == "10-Q")
ok(q["titulo"] == "Informe trimestral, trimestre cerrado el 30/09/2026", q["titulo"])
k = next(e for e in reg if e["formulario"] == "10-K")
ok(k["titulo"] == "Informe anual, ejercicio cerrado el 31/12/2025", k["titulo"])
solo901 = next(e for e in reg if e["accesion"] == "0001-26-000007")
ok(solo901["titulo"] == "Hecho relevante: estados financieros y anexos" and solo901["grupo"] == "otros", solo901["titulo"])
mix = next(e for e in reg if e["accesion"] == "0001-26-000008")
ok(mix["grupo"] == "operaciones" and mix["titulo"] == "Hecho relevante: información difundida al mercado; acuerdo relevante",
   f"7.01 + 1.01: {mix['grupo']} · {mix['titulo']}")
ok(next(e for e in reg if e["accesion"] == "0001-26-000006")["grupo"] == "direccion", "5.02: consejo y dirección")
ok(next(e for e in reg if e["formulario"] == "DEF 14A")["grupo"] == "junta", "DEF 14A: junta")

# Prohibidos aunque alguien los meta en la lista cerrada por error.
sec.FORMULARIOS["4"] = ("Operación de un directivo", "otros")
ok(not any(e["formulario"] == "4" for e in sec.registro(EMP_A, HOY, pedir_de({"CIK0000000001.json": submission(1, A)}))),
   "el formulario 4 no sale ni añadido a la lista")
del sec.FORMULARIOS["4"]
ok(not set(sec.FORMULARIOS) & sec.PROHIBIDOS, "la lista cerrada no lleva formularios con nombres de personas")

# CIK anterior con fecha de corte y duplicados.
NUEVA = [("0009-26-000001", "2026-08-03", "10-Q", "", "2026-06-30", "n.htm"),
         ("0009-26-000002", "2026-07-01", "8-K12B", "1.01,2.01,9.01", "", "h.htm")]
VIEJA = [("0008-26-000001", "2026-08-03", "10-Q", "", "2026-06-30", "v.htm"),     # después del corte: fuera
         ("0008-26-000002", "2026-07-01", "8-K", "3.01,9.01", "", "v2.htm"),      # el día del corte: fuera
         ("0008-26-000003", "2026-05-04", "10-Q", "", "2026-03-31", "v3.htm"),
         ("0009-26-000001", "2026-08-03", "10-Q", "", "2026-06-30", "n.htm")]     # misma accesión: una vez
EMP_X = {"ticker": "XOM", "cik": 9, "nombre": "Exxon", "anteriores": [(8, date(2026, 7, 1))]}
rx = sec.registro(EMP_X, HOY, pedir_de({"CIK0000000009.json": submission(9, NUEVA), "CIK0000000008.json": submission(8, VIEJA)}))
ok([e["accesion"] for e in rx] == ["0009-26-000001", "0009-26-000002", "0008-26-000003"], f"CIK anterior: {[e['accesion'] for e in rx]}")
ok(rx[-1]["cik"] == 8 and "/data/8/" in rx[-1]["enlace"], "la entrada de la CIK anterior enlaza a esa CIK")
ok(rx[1]["titulo"].startswith("Hecho relevante (sucesión de emisor): ") and rx[1]["grupo"] == "operaciones", rx[1]["titulo"])

# La misma accesión dos veces (la lista reciente y una página antigua se solapan): una sola entrada.
DOBLE = [("0007-26-000001", "2026-10-01", "8-K", "8.01", "", "d.htm")] * 2
ok(len(sec.registro({"ticker": "DDD", "cik": 7, "nombre": "D", "anteriores": []}, HOY,
                    pedir_de({"CIK0000000007.json": submission(7, DOBLE)}))) == 1, "accesión repetida: una sola entrada")

# Páginas antiguas: la lista reciente no llega a la ventana.
RECIENTE = [("0002-26-%06d" % i, "2026-11-%02d" % (1 + i % 28), "424B2", "", "", "n.htm") for i in range(30)]
VIEJAS = [("0002-26-900001", "2026-05-05", "10-Q", "", "2026-03-31", "q1.htm"),
          ("0002-25-900002", "2025-10-01", "10-Q", "", "2025-06-30", "q0.htm")]
mapa = {"CIK0000000002.json": submission(2, RECIENTE, [{"name": "CIK0000000002-submissions-001.json", "filingFrom": "2025-01-01", "filingTo": "2026-10-31"},
                                                        {"name": "CIK0000000002-submissions-002.json", "filingFrom": "2010-01-01", "filingTo": "2024-12-31"}]),
        "CIK0000000002-submissions-001.json": bloque(VIEJAS)}
pedidos = []
def pedir_contando(n):
    pedidos.append(n)
    return pedir_de(mapa)(n)
rp = sec.registro({"ticker": "JJJ", "cik": 2, "nombre": "J", "anteriores": []}, HOY, pedir_contando)
ok([e["accesion"] for e in rp] == ["0002-26-900001"], f"páginas antiguas: {[e['accesion'] for e in rp]}")
ok(pedidos == ["CIK0000000002.json", "CIK0000000002-submissions-001.json"], f"solo se pide la página que toca: {pedidos}")

# Forma desconocida.
try:
    sec.registro(EMP_A, HOY, pedir_de({"CIK0000000001.json": {"cik": "1", "filings": {}}}))
    ok(False, "sin 'recent' tiene que ser DatosRaros")
except sec.DatosRaros:
    ok(True, "")
try:
    roto = submission(1, A)
    roto["filings"]["recent"]["form"] = roto["filings"]["recent"]["form"][:-1]
    sec.registro(EMP_A, HOY, pedir_de({"CIK0000000001.json": roto}))
    ok(False, "columnas de distinto largo tiene que ser DatosRaros")
except sec.DatosRaros:
    ok(True, "")

# Huella.
h1 = sec.huella(reg)
ok(h1 == sec.huella(list(reg)) and len(h1) == 12, "huella estable")
mas = sec.registro(EMP_A, HOY, pedir_de({"CIK0000000001.json": submission(1, A + [("0001-26-000099", "2026-12-09", "8-K", "8.01", "", "z.htm")])}))
ok(sec.huella(mas) != h1, "un formulario nuevo cambia la huella")
otro4 = sec.registro(EMP_A, HOY, pedir_de({"CIK0000000001.json": submission(1, A + [("0001-26-000098", "2026-12-09", "4", "", "", "z.xml")])}))
ok(sec.huella(otro4) == h1, "un formulario 4 nuevo no cambia nada")

# ------------------------------------------------------------------ 2. pasada completa: salidas, último dato bueno y códigos
EMPS = [EMP_A, {"ticker": "BBB", "cik": 3, "nombre": "Beta", "anteriores": []}]
B = [("0003-26-000001", "2026-11-20", "10-Q", "", "2026-09-30", "b.htm")]
with tempfile.TemporaryDirectory() as t:
    sal = Path(t)
    m = {"CIK0000000001.json": submission(1, A), "CIK0000000003.json": submission(3, B)}
    ok(sec.pasada(sal, HOY, pedir_de(m), EMPS, AHORA) == 0, "pasada buena: código 0")
    fa = json.loads((sal / "empresas" / "1.json").read_text())
    ok(fa["estado"] == "al_dia" and fa["contrato"] == "1.0" and len(fa["registro_oficial"]) == 8, "ficha JSON de Alfa")
    ok(set(fa) >= {"cik", "ticker", "nombre", "actualizado", "huella", "registro_oficial", "fuente", "licencia", "ventana_desde"},
       "campos del contrato 1.0")
    ok(fa["ventana_desde"] == "2025-12-09", fa["ventana_desde"])
    ht = (sal / "empresas" / "1.html").read_text()
    ok(ht.startswith(f"<!-- sec-ficha:inicio {fa['huella']} -->") and ht.rstrip().endswith("<!-- sec-ficha:fin -->"), "marcas del HTML")
    ok("SEC" in ht and "rel='nofollow noopener'" in ht, "el HTML cita la fuente")
    ind = json.loads((sal / "indice.json").read_text())
    ok([x["cik"] for x in ind["empresas"]] == [1, 3] and ind["empresas"][1]["n"] == 1, "índice")
    ul = json.loads((sal / "datos" / "ultima.json").read_text())
    ok(ul["fallos"] == [] and ul["huella"] == ind["huella"], "ultima.json")
    mt = (sal / "empresas" / "1.json").stat().st_mtime_ns

    # Segunda pasada sin cambios: la ficha no se reescribe.
    ok(sec.pasada(sal, HOY, pedir_de(m), EMPS, datetime(2026, 12, 10, 7, 25, tzinfo=sec.MADRID)) == 0, "segunda pasada")
    ok((sal / "empresas" / "1.json").stat().st_mtime_ns == mt, "sin datos nuevos la ficha no cambia")

    # Beta no responde: conserva el último dato bueno, código 1.
    m2 = {"CIK0000000001.json": submission(1, A), "CIK0000000003.json": ConnectionError("HTTP 503")}
    ok(sec.pasada(sal, HOY, pedir_de(m2), EMPS, AHORA) == 1, "una empresa sin respuesta: código 1")
    fb = json.loads((sal / "empresas" / "3.json").read_text())
    ok(fb["estado"] == "anterior" and len(fb["registro_oficial"]) == 1, "Beta conserva su último dato bueno")
    ul = json.loads((sal / "datos" / "ultima.json").read_text())
    ok([f["ticker"] for f in ul["fallos"]] == ["BBB"], "ultima.json cuenta el fallo")

    # Vuelve: al día.
    ok(sec.pasada(sal, HOY, pedir_de(m), EMPS, AHORA) == 0, "vuelve a responder")
    ok(json.loads((sal / "empresas" / "3.json").read_text())["estado"] == "al_dia", "Beta, al día otra vez")

    # Ninguna responde: error y no se toca nada.
    antes = (sal / "indice.json").read_text()
    try:
        sec.pasada(sal, HOY, pedir_de({}), EMPS, AHORA)
        ok(False, "sin respuesta de ninguna: tiene que ser ConnectionError")
    except ConnectionError:
        ok((sal / "indice.json").read_text() == antes, "sin respuesta de ninguna: no se escribe nada")

# ------------------------------------------------------------------ 3. datos reales (SEC, 09/12/2026) y control con pandas
REAL = AQUI / "pruebas_sec"
pedir_real = sec.pedidor(REAL)
emps = {e["ticker"]: e for e in sec.leer_empresas()}
ok(len(emps) == 31, f"31 empresas de EE. UU. en sec/empresas.csv (hay {len(emps)})")
ok(emps["XOM"]["cik"] == 2115436 and emps["XOM"]["anteriores"] == [(34088, date(2026, 7, 1))], "Exxon: holding y CIK anterior")
desde = HOY.replace(year=HOY.year - 1)
for tk in ("AAPL", "JPM", "LLY", "NVDA"):
    e = emps[tk]
    rr = sec.registro(e, HOY, pedir_real)
    crudo = json.loads((REAL / f"CIK{e['cik']:010d}.json").read_text())["filings"]["recent"]
    df = pd.DataFrame({k: crudo[k] for k in ("accessionNumber", "filingDate", "form")})
    df = df[(df.filingDate >= desde.isoformat()) & (df.filingDate <= HOY.isoformat()) & df.form.isin(list(sec.FORMULARIOS))]
    df = df.drop_duplicates("accessionNumber")
    ok(pd.Series([x["formulario"] for x in rr]).value_counts().sort_index().to_dict() == df.form.value_counts().sort_index().to_dict(),
       f"{tk}: recuento por formulario igual que con pandas")
    ok(not {x["formulario"] for x in rr} & sec.PROHIBIDOS, f"{tk}: sin formularios con nombres de personas")
jpm = sec.registro(emps["JPM"], HOY, pedir_real)
ok(not any(x["formulario"].startswith(("424B", "FWP")) for x in jpm), "JPMorgan: sin sus folletos de emisiones")
aapl = sec.registro(emps["AAPL"], HOY, pedir_real)
ok(not any(x["formulario"] == "25-NSE" for x in aapl), "Apple: el 25-NSE de una emisión de bonos no sale")
q4 = [x for x in aapl if x["formulario"] == "10-K"]
ok(len(q4) == 1 and q4[0]["titulo"].endswith("cerrado el 26/09/2026"), f"Apple: un 10-K del ejercicio cerrado el 26/09/2026 ({[x['titulo'] for x in q4]})")
xom = sec.registro(emps["XOM"], HOY, pedir_real)
ok(sum(1 for x in xom if x["formulario"] == "10-Q" and x["fecha"] == "2026-08-03") == 1, "Exxon: el 10-Q del 03/08/2026 una sola vez (el de la holding)")
ok(any(x["cik"] == 34088 and x["formulario"] == "10-K" for x in xom), "Exxon: el 10-K de febrero, de la CIK anterior")
ok(not any(x["cik"] == 34088 and x["fecha"] >= "2026-07-01" for x in xom), "Exxon: de la CIK anterior, nada desde el 01/07/2026")
nv = sec.registro(emps["NVDA"], HOY, pedir_real)
ok(any(x["formulario"] == "NT 10-Q" for x in nv), "Nvidia: el aviso de retraso del 10-Q (04/12/2026) sale")

print(f"{N - len(FALLOS)}/{N} comprobaciones superadas")
sys.exit(1 if FALLOS else 0)
