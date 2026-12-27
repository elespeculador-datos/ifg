"""Comprobaciones sin red del indicador de posicionamiento especulativo (20a, COT de la CFTC).

  python cot/pruebas_cot.py

JSON simulado con la forma de la API Socrata de la CFTC y valores conocidos: lectura y paradas, neto, variaciones,
índice COT (0 en el mínimo, 100 en el máximo), percentil con caso de control contra scipy, tramos, desfase,
huella, fragmento, JSON y CSV. Desde el 27/12/2026, también el calendario de dos informes por semana que la CFTC
estrenó el 16/12/2026 (lunes y miércoles), con las cifras reales del euro de esos días.
"""
from __future__ import annotations

import re
import json
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cot  # noqa: E402

FALLOS: list[str] = []
N = 0
HOY = date(2026, 11, 14)   # sábado; el informe es del martes 10


def ok(cond: bool, texto: str) -> None:
    global N
    N += 1
    if not cond:
        FALLOS.append(texto)
        print(f"FALLO  {texto}")


def json_simulado(hasta: date = date(2026, 11, 10), semanas: int = 400, sin: str | None = None) -> str:
    """Martes semanales. Euro: neto sube 500 por semana desde 100.000 (mínimo en la primera semana, máximo en la última).
    Oro: neto constante 150.000 salvo la última semana (150.500). VIX: neto 0 (plano). Resto: neto que oscila entre 0 y 60."""
    filas = []
    martes = [hasta - timedelta(weeks=i) for i in range(semanas)][::-1]
    for i, t in enumerate(martes):
        for codigo, (nombre, _) in cot.MERCADOS.items():
            if codigo == sin:
                continue
            if codigo == "099741":
                largo, corto, oi = 400000, 300000 - i * 500, 800000
            elif codigo == "088691":
                largo, corto, oi = (200500 if i == semanas - 1 else 200000), 50000, 500000
            elif codigo == "1170E1":
                largo, corto, oi = 500, 500, 1000
            else:
                largo, corto, oi = 500 + (i % 7) * 10, 500, 1000
            filas.append({"report_date_as_yyyy_mm_dd": t.isoformat() + "T00:00:00.000", "cftc_contract_market_code": codigo,
                          "market_and_exchange_names": nombre.upper() + " - EXCHANGE", "open_interest_all": str(oi), "noncomm_positions_long_all": str(largo),
                          "noncomm_positions_short_all": str(corto), "comm_positions_long_all": "100", "comm_positions_short_all": "300"})
    return json.dumps(filas)


def prueba_lectura():
    df = cot.leer(json_simulado())
    ok(set(df["codigo"]) == set(cot.MERCADOS) and len(df) == 400 * len(cot.MERCADOS), f"leer: mercados y filas: {len(df)}")
    e = df[df["codigo"] == "099741"].sort_values("fecha")
    ok(int(e["neto_nc"].iloc[0]) == 100000 and int(e["neto_nc"].iloc[-1]) == 299500 and int(e["neto_c"].iloc[-1]) == -200, "leer: netos")
    for texto, motivo in (("no json", "no JSON"), ("[]", "vacío"), ('[{"a": 1}]', "sin columnas"),
                          (json_simulado().replace('"open_interest_all": "800000"', '"open_interest_all": "-1"'), "negativo")):
        try:
            cot.leer(texto)
            ok(False, f"leer: aceptado {motivo}")
        except cot.DatosRaros:
            ok(True, "")
    return df


def prueba_calculo(df):
    cot.AVISOS.clear()
    res = cot.calcular(df, HOY)
    e = res["mercados"]["099741"]
    ok(res["fecha"] == "2026-11-10" and res["desfase_dias"] == 4 and not cot.AVISOS, f"calcular: fecha y desfase: {res['fecha']} {res['desfase_dias']} {cot.AVISOS}")
    ok(e["neto_especuladores"] == 299500 and e["variacion_semana"] == 500 and e["variacion_4_semanas"] == 2000, f"calcular: euro: {e}")
    ok(e["indice_cot_3a"] == 100.0 and e["percentil_3a"] == 100.0 and e["tramo"] == "largo extremo" and e["semanas_3a"] == 156, f"calcular: euro en máximo de tres años: {e}")
    ok(e["neto_sobre_oi"] == 37.4 and e["neto_comerciales"] == -200, f"calcular: neto sobre OI y comerciales: {e['neto_sobre_oi']}")
    ok(e["min_3a"] == 299500 - 155 * 500 and e["fecha_min_3a"] == (date(2026, 11, 10) - timedelta(weeks=155)).isoformat(), f"calcular: mínimo de la ventana: {e['min_3a']} {e['fecha_min_3a']}")
    g = res["mercados"]["088691"]
    ok(g["neto_especuladores"] == 150500 and g["variacion_semana"] == 500 and g["indice_cot_3a"] == 100.0 and g["tramo"] == "largo extremo", f"calcular: oro: {g}")
    z = res["mercados"]["1170E1"]
    ok(z["neto_especuladores"] == 0 and z["indice_cot_3a"] is None and z["tramo"] == "sin historial suficiente", f"calcular: serie plana sin índice: {z}")
    ok(res["mas_largos"][:2] == ["Euro (EUR/USD)", "Oro"] and ("Euro (EUR/USD)", "largo extremo") in res["extremos"], f"calcular: más largos y extremos: {res['mas_largos']} {res['extremos']}")
    ok(cot.tramo(50, 50) == "zona media" and cot.tramo(80, 60) == "largo" and cot.tramo(5, 30) == "corto extremo" and cot.tramo(20, 20) == "corto" and cot.tramo(None, None) == "sin historial suficiente", "tramos")
    ok(cot.indice_cot(pd.Series([1.0, 2.0, 3.0] * 20), 2.0) == 50.0 and cot.indice_cot(pd.Series([1.0] * 60), 1.0) is None and cot.indice_cot(pd.Series([1.0, 2.0]), 1.5) is None, "índice COT: mitad del rango; plano o corto, nada")
    try:
        from scipy import stats
        s = df[df["codigo"] == "099741"]["neto_nc"].tail(156)
        v = float(s.iloc[-50])
        ok(abs(cot.percentil(s, v) - stats.percentileofscore(s, v, kind="weak")) < 1e-9, "percentil: coincide con scipy (weak)")
    except ImportError:
        print("aviso: scipy no está; caso de control no ejecutado")
    cot.AVISOS.clear()
    cot.calcular(cot.leer(json_simulado(hasta=date(2026, 10, 27))), HOY)
    ok(any("18 días" in a for a in cot.AVISOS), f"calcular: aviso con 18 días: {cot.AVISOS}")
    try:
        cot.calcular(cot.leer(json_simulado(hasta=date(2026, 10, 6))), HOY)
        ok(False, "calcular: 39 días aceptados")
    except cot.DatosRaros:
        ok(True, "")
    cot.AVISOS.clear()
    res_sin = cot.calcular(cot.leer(json_simulado(sin="1170E1")), HOY)
    ok("1170E1" not in res_sin["mercados"] and any("VIX" in a for a in cot.AVISOS), "calcular: mercado ausente, aviso y sigue")
    res["huella"] = cot.huella(res)
    ok(len(res["huella"]) == 12 and res["huella"] == cot.huella(res), "huella: estable")
    res2 = cot.calcular(df, HOY)
    res2["mercados"]["099741"]["neto_especuladores"] += 1
    ok(cot.huella(res2) != res["huella"], "huella: cambia con el neto")
    return res


# Informes reales del euro (código 099741) en la API de la CFTC, leídos el 27/12/2026: fecha, largos y cortos de los no comerciales.
EURO_REAL = [("2026-11-17", 230074, 372784), ("2026-11-24", 233159, 356063), ("2026-12-01", 237157, 332251), ("2026-12-08", 216989, 299505),
             ("2026-12-14", 229396, 305151), ("2026-12-16", 219041, 299335), ("2026-12-21", 219442, 302521)]


def _serie(pares) -> pd.Series:
    return pd.Series([float(v) for _, v in pares], index=pd.to_datetime([f for f, _ in pares]))


def prueba_dos_por_semana():
    real = _serie([(f, largo - corto) for f, largo, corto in EURO_REAL])
    f = pd.Timestamp("2026-12-21")
    ok(cot.variacion(real, f, 7) == (-7324.0, "2026-12-14"), f"dos por semana: a una semana, contra el lunes anterior y no contra el miércoles: {cot.variacion(real, f, 7)}")
    ok(cot.variacion(real, f, 28) == (39825.0, "2026-11-24"), f"dos por semana: a cuatro semanas, contra el informe de 27 días antes y no el de 34: {cot.variacion(real, f, 28)}")
    ok(cot.variacion(real, pd.Timestamp("2026-12-16"), 7) == (2222.0, "2026-12-08"), "dos por semana: el primer miércoles, contra el martes de ocho días antes")
    ok(cot.variacion(real, pd.Timestamp("2026-12-14"), 7) == (6761.0, "2026-12-08"), "dos por semana: el primer lunes, contra el martes de seis días antes")
    ok(cot.variacion(real, pd.Timestamp("2026-11-17"), 7) is None, "variación: sin informes anteriores, nada")
    hueco = _serie([("2026-11-10", 5), ("2026-11-24", 9)])
    ok(cot.variacion(hueco, pd.Timestamp("2026-11-24"), 7) is None, "variación: si falta el informe de esa semana, nada (no la de 14 días con el nombre de una semana)")
    empate = _serie([("2026-11-10", 1), ("2026-11-12", 2), ("2026-11-18", 7)])
    ok(cot.variacion(empate, pd.Timestamp("2026-11-18"), 7) == (6.0, "2026-11-10"), "variación: a igual distancia, el informe más antiguo")

    sem = cot.semanal(real)
    ok([d.date().isoformat() for d in sem.index] == ["2026-11-17", "2026-11-24", "2026-12-01", "2026-12-08", "2026-12-16", "2026-12-21"], f"semanal: el último informe de cada semana: {list(sem.index)}")
    fin = _serie([("2026-12-28", 1), ("2026-12-30", 2), ("2027-01-04", 3), ("2027-01-06", 4)])
    ok(list(cot.semanal(fin)) == [2.0, 4.0], "semanal: el cambio de año no parte ni junta semanas")
    ok(list(cot.semanal(fin.sample(frac=1, random_state=3))) == [2.0, 4.0], "semanal: no depende del orden de entrada")

    # Tres años de martes y, desde el 14/12/2026, lunes y miércoles. El lunes marca un pico que el miércoles deshace.
    martes = [date(2026, 12, 8) - timedelta(weeks=i) for i in range(300)][::-1]
    dobles = [date(2026, 12, 14) + timedelta(weeks=i, days=j) for i in range(20) for j in (0, 2)]
    netos = [1000 + (i * 37) % 211 for i in range(300)] + [(5000 if j % 2 == 0 else 1000 + (j * 53) % 211) for j in range(40)]
    df = pd.DataFrame({"fecha": pd.to_datetime(martes + dobles), "codigo": "099741", "mercado": "EURO", "oi": 10000.0, "nc_largo": [float(x) for x in netos],
                       "nc_corto": 0.0, "c_largo": 0.0, "c_corto": 0.0, "neto_nc": [float(x) for x in netos], "neto_c": 0.0})
    cot.AVISOS.clear()
    res = cot.calcular(df, dobles[-1] + timedelta(days=2))
    e = res["mercados"]["099741"]
    control = df.set_index("fecha")["neto_nc"].resample("W-SUN").last().dropna().tail(156)
    v = float(control.iloc[-1])
    ok(e["semanas_3a"] == 156 and e["max_3a"] == int(control.max()) < 5000, f"ventana: 156 semanas, sin el pico que el propio informe del miércoles deshace: {e['semanas_3a']} {e['max_3a']}")
    ok(e["percentil_3a"] == round(float((control <= v).mean() * 100), 1), f"percentil: el de la serie semanal de pandas (W-SUN): {e['percentil_3a']}")
    ok(e["indice_cot_3a"] == round((v - control.min()) / (control.max() - control.min()) * 100, 1), f"índice COT: el de la misma serie semanal: {e['indice_cot_3a']}")
    ok(e["variacion_semana_desde"] == (dobles[-1] - timedelta(days=7)).isoformat() and e["variacion_4_semanas_desde"] == (dobles[-1] - timedelta(days=28)).isoformat(),
       f"JSON: con qué informe se compara cada variación: {e['variacion_semana_desde']} {e['variacion_4_semanas_desde']}")

    lunes = cot.calcular(df[df["fecha"] <= pd.Timestamp(dobles[-2])], dobles[-2] + timedelta(days=2))["mercados"]["099741"]
    ok(lunes["fecha"] == dobles[-2].isoformat() and lunes["semanas_3a"] == 156, f"ventana: con un lunes como último informe, también 156 semanas: {lunes['semanas_3a']}")

    # Página con los informes reales: día de la semana, fechas de comparación y calendario nuevo.
    filas = [{"report_date_as_yyyy_mm_dd": d + "T00:00:00.000", "cftc_contract_market_code": "099741", "market_and_exchange_names": "EURO FX - CHICAGO MERCANTILE EXCHANGE",
              "open_interest_all": "849851", "noncomm_positions_long_all": str(a), "noncomm_positions_short_all": str(b), "comm_positions_long_all": "0", "comm_positions_short_all": "0"}
             for d, a, b in EURO_REAL]
    dr = cot.leer(json.dumps(filas))
    cot.AVISOS.clear()
    r = cot.calcular(dr, date(2026, 12, 26))
    r["huella"] = cot.huella(r)
    frag = cot.fragmento(r, dr, "2026-12-26")
    ok("con las posiciones del lunes 21/12/2026" in frag and "martes 21/12/2026" not in frag and "viernes siguiente" not in frag, "fragmento: el día de la semana sale de la fecha")
    ok("(en este, el del 14/12/2026 y el del 24/11/2026)" in frag, "fragmento: dice con qué informes se compara")
    ok("<td>−83.079</td><td>−7.324</td><td>+39.825</td>" in frag, "fragmento: las variaciones reales del euro")
    ok("Desde el 16 de diciembre de 2026 lo hace dos veces por semana" in frag and "Cada viernes la CFTC publica" not in frag, "fragmento: explica el calendario nuevo")
    solo = cot.calcular(dr[dr["fecha"] >= "2026-12-21"], date(2026, 12, 26))
    solo["huella"] = "x"
    fs = cot.fragmento(solo, dr, "2026-12-26")
    ok(solo["mercados"]["099741"]["variacion_semana"] is None and "<td>−83.079</td><td>—</td><td>—</td>" in fs and "(en este," not in fs, "fragmento: sin informe con que comparar, raya y sin fechas")


def prueba_escribir(df, res):
    raiz = Path(tempfile.mkdtemp())
    salida = raiz / "cot"
    ok(cot.escribir(df, res, HOY, salida), "escribir: primera vez")
    frag = (salida / "fragmento-wp.html").read_text(encoding="utf-8")
    ok(frag.startswith(f"<!-- cot:inicio {res['huella']} -->") and frag.rstrip().endswith("<!-- cot:fin -->"), "fragmento: marcas")
    ok("martes 10/11/2026" in frag and "frente a sus últimos tres años, los grandes especuladores están más largos en euro" in frag
       and re.search(r"Están en un extremo largo de tres años en euro(, | y | e )[^.]*oro", frag) is not None, "fragmento: frase")
    ok("(largo extremo)" not in frag.split("<h2>")[0] and "en términos de tres años" not in frag and "Euro (EUR/USD)," not in frag.split("<h2>")[0],
       "fragmento: la frase usa los nombres en minúscula y une las listas con «y»")
    ok(cot._lista(["oro"]) == "oro" and cot._lista(["oro", "plata"]) == "oro y plata" and cot._lista(["yen", "índice dólar"]) == "yen e índice dólar"
       and cot._lista(["euro", "plata", "platino"]) == "euro, plata y platino" and cot._lista(["euro", "hielo"]) == "euro y hielo",
       "lista: comas, «y» final y «e» ante «i»")
    ok(all(c in cot.EN_FRASE for c in cot.MERCADOS), "lista: cada mercado tiene su nombre para la frase")
    ok("<strong>Euro (EUR/USD)</strong></td><td>299.500</td><td>+500</td><td>+2.000</td><td>+37,4 %</td><td>100</td><td>100</td><td>largo extremo</td><td>−200</td>" in frag, "fragmento: fila del euro")
    ok(frag.count("<svg") == 4 and "miles de contratos netos" in frag, "fragmento: cuatro gráficos")
    ok("no es una señal de compra ni de venta" in frag and "no es asesoramiento" in frag and '<script type="application/ld+json">' in frag, "fragmento: avisos y JSON-LD")
    ok("combustible" not in frag and "históricamente" not in frag.lower(), "fragmento: sin relacionar los extremos con lo que hará el precio")
    j = json.loads((salida / "datos" / "ultima.json").read_text(encoding="utf-8"))
    ok(j["version"] == cot.VERSION and j["huella"] == res["huella"] and len(j["mercados"]) == len(cot.MERCADOS), "JSON")
    serie = pd.read_csv(salida / "datos" / "serie.csv")
    ok(list(serie.columns) == ["fecha", "codigo", "nombre", "oi", "nc_largo", "nc_corto", "neto_nc", "c_largo", "c_corto", "neto_c"] and len(serie) == len(df), "CSV largo")
    ok(not cot.escribir(df, res, HOY + timedelta(days=1), salida), "escribir: misma huella, no reescribe")


if __name__ == "__main__":
    df = prueba_lectura()
    res = prueba_calculo(df)
    prueba_dos_por_semana()
    prueba_escribir(df, res)
    if FALLOS:
        print(f"{len(FALLOS)} de {N} comprobaciones fallan.")
        sys.exit(1)
    print(f"Todas las comprobaciones pasan ({N}).")
