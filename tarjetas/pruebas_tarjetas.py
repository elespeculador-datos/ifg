"""Comprobaciones sin red de tarjetas.py: un mundo simulado con las salidas de los doce colectores (números inventados, con la
forma real), la tarjeta exacta que sale de cada uno, sus variantes, lo que tiene que parar y la pasada completa.

Control con otra biblioteca: la proporción a trece semanas contra pandas y la cesta de divisas contra numpy.

Uso: python tarjetas/pruebas_tarjetas.py
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tarjetas as tj  # noqa: E402

FALLOS: list[str] = []
TOTAL = 0
HOY = date(2026, 12, 27)
NB = "\u00a0"


def ok(cond, texto: str) -> None:
    global TOTAL
    TOTAL += 1
    if not cond:
        FALLOS.append(texto)
        print("FALLA:", texto)


def igual(a, b, texto: str) -> None:
    ok(a == b, f"{texto}\n   sale:    {a!r}\n   esperado: {b!r}")


def sin(x):
    """Sin espacios duros: los textos esperados se leen mejor."""
    return x.replace(NB, " ") if isinstance(x, str) else x


# --------------------------------------------------------------------------- el mundo simulado
def lunes(n: int, hasta: str = "2026-12-21") -> list[str]:
    fin = date.fromisoformat(hasta)
    return [(fin - timedelta(weeks=n - 1 - i)).isoformat() for i in range(n)]


def meses(n: int, hasta: str) -> list[str]:
    a, m = int(hasta[:4]), int(hasta[5:7])
    t = a * 12 + m - 1
    return [f"{(t - n + 1 + i) // 12}-{(t - n + 1 + i) % 12 + 1:02d}" for i in range(n)]


def real(tipo: float, ipc: float) -> float:
    return round(((1 + tipo / 100) / (1 + ipc / 100) - 1) * 100, 2)


def dias(desde: str, hasta: str, paso: int) -> list[str]:
    a, b, r = date.fromisoformat(desde), date.fromisoformat(hasta), []
    while a < b:
        r.append(a.isoformat())
        a += timedelta(days=paso)
    return r + [hasta]


FX = dias("2025-12-01", "2026-12-24", 7)
TIPOS = {"BRL": [6.5 - 0.01 * i for i in range(len(FX))], "MXN": [21.0 + 0.02 * i for i in range(len(FX))], "TRY": [50.0 + 0.1 * i for i in range(len(FX))]}


def _var(d: str) -> float:
    base = TIPOS[d][max(i for i, x in enumerate(FX) if x <= "2025-12-24")]
    return round((base / TIPOS[d][-1] - 1) * 100, 2)


def _cesta() -> float:
    b = max(i for i, x in enumerate(FX) if x <= "2025-12-24")
    return round((float(np.exp(np.mean([np.log(TIPOS[d][b] / TIPOS[d][-1]) for d in TIPOS]))) - 1) * 100, 2)


SEM_DIR = lunes(60)
COMPRAS = [10 + (i * 7) % 13 for i in range(60)]
VENTAS = [3 + (i * 5) % 9 for i in range(60)]
C13, V13 = sum(COMPRAS[-13:]), sum(VENTAS[-13:])
SEM_REC = lunes(12)
IMPORTES = [300e6, 310e6, 320e6, 330e6, 340e6, 350e6, 360e6, 370e6, 305.7e6, 280.6e6, 150e6, 22.4e6]   # la del 30/11, 305,7; la del 07/12, 280,6
MES_AHO, MES_CIC, MES_MOR = meses(70, "2026-10"), meses(80, "2026-11"), meses(300, "2026-09")

MUNDO: dict[str, object] = {
    "cortos/ultima.json": {
        "fecha_publicacion": "2026-12-24", "posiciones": 12, "emisores": 5,
        "semana": {"desde": "2026-12-17", "hasta": "2026-12-24", "entradas": [{"emisor": "ALFA SOLAR, S.A."}, {"emisor": "ALFA SOLAR, S.A."}], "salidas": [{}, {}, {}], "subidas": 4, "bajadas": 6},
        "sectores": [{"sector": "tecnologia-telecomunicaciones", "nombre": "Tecnología y telecomunicaciones", "emisores": 1, "suma_pct": 0.9},
                     {"sector": "energia-utilities", "nombre": "Energía y utilities", "emisores": 2, "suma_pct": 3.0},
                     {"sector": "consumo", "nombre": "Consumo, medios y ocio", "emisores": 1, "suma_pct": 1.4},
                     {"sector": "sin-sector", "nombre": "Sin sector", "emisores": 1, "suma_pct": 9.9}]},
    "cortos/vigentes.csv": [{"emisor": "ALFA SOLAR, S.A.", "tenedor": "Fondo Beta Capital LLP"}],
    "estres/ultima.json": {"version": "1.0.0", "huella": "aaa", "fecha_publicacion": "2026-12-22",
                           "series": {"es": {"fecha": "2026-12-18", "valor": 0.006, "percentil": 12.4, "tramo": "bajo", "desde": "1991-11-12"}}},
    "estres/serie.csv": [{"fecha": f, "serie": z, "valor": v} for f, z, v in (("2025-12-17", "es", 0.5), ("2025-12-18", "es", 0.02), ("2026-06-01", "es", 0.11), ("2026-06-01", "de", 0.9),
                                                                              ("2026-12-18", "es", 0.0063), ("2026-12-18", "de", 0.8))],
    "ahorro/ultima.json": {"version": "1.0.1", "tipos": {"es_plazo_1a": {"mes_real": "2026-10", "real": real(2.39, 4.9), "racha": "negativa", "racha_meses": 24}}},
    "ahorro/serie.csv": [r for i, m in enumerate(MES_AHO) for t, p in [(2.39 if i == 69 else 2.0, 4.9 if i == 69 else 3.0)]
                         for r in ({"mes": m, "serie": "es_plazo_1a", "valor": t}, {"mes": m, "serie": "ipc", "valor": p}, {"mes": m, "serie": "real_es_plazo_1a", "valor": round(((1 + t / 100) / (1 + p / 100) - 1) * 100, 3)})]
    + [{"mes": "2026-11", "serie": "ipc", "valor": 4.1}],
    "bonos/ultima.json": {"fecha": "2026-12-22", "ultimas": [{"grupo": "bonos", "columna": 10, "medio": 9.9, "fecha": "2026-12-10", "vida_residual": ""},
                                                            {"grupo": "obligaciones", "columna": 10, "medio": 3.842, "fecha": "2026-11-19", "vida_residual": "VR 8a 11m"}],
                          "proximas": [{"subasta": "2026-12-10"}, {"subasta": "2027-01-07"}, {"subasta": "2027-01-21"}]},
    "bonos/subastas_bonos_obligaciones.csv": [dict({"clase": "O", "plazo_anios": "10", "indexado": "0", "verde": "0", "tipo_variable": "0", "sindicacion": "0", "cupon": "3.4"}, fecha=f, rendimiento_medio=v, **x) for f, v, x in (
        ("2026-10-01", 4.176, {}), ("2026-11-05", 3.9, {}), ("2026-11-05", 3.802, {}), ("2026-11-12", 1.0, {"indexado": "1"}), ("2026-11-13", 1.1, {"verde": "1"}), ("2026-11-14", 1.2, {"tipo_variable": "1"}),
        ("2026-11-15", 1.3, {"sindicacion": "1"}), ("2026-11-16", 1.4, {"clase": "B"}), ("2026-11-17", 1.5, {"plazo_anios": "15"}), ("2026-11-18", "", {}), ("2026-11-19", 3.842, {"cupon": "3.2"}))],
    "directivos/ultima.json": {"version": "1.1.3", "huella": "ddd", "fecha": "2026-12-26", "semanas": 13, "percentil_proporcion": 56,
                               "actual": {"compras_n": C13, "ventas_n": V13, "proporcion_compras": round(100 * C13 / (C13 + V13), 1)}},
    "directivos/serie_semanal.csv": [{"semana": s, "compras_n": c, "ventas_n": v} for s, c, v in zip(SEM_DIR, COMPRAS, VENTAS)],
    "directivos/operaciones.csv": [{"emisor": "GAMMA HOTELES, S.A."}],
    "divisas/ultima.json": {"version": "1.0.0", "fecha": "2026-12-24", "cesta": {"divisas": ["BRL", "MXN", "TRY"], "variaciones": {"12 meses": _cesta()}},
                            "divisas": {d: {"nombre": n, "variaciones": {"12 meses": _var(d)}} for d, n in (("BRL", "Real brasileño"), ("MXN", "Peso mexicano"), ("TRY", "Lira turca"))}},
    "divisas/serie.csv": [{"fecha": f, "divisa": d, "unidades_por_euro": TIPOS[d][i]} for i, f in enumerate(FX) for d in TIPOS] + [{"fecha": "2026-12-24", "divisa": "USD", "unidades_por_euro": 1.07}],
    "recompras/ultima.json": {"version": "1.1.0", "huella": "rrr", "fecha": "2026-12-24"},
    "recompras/semanal.csv": [{"semana": s, "empresas": 8, "importe_estimado_eur": v} for s, v in zip(SEM_REC, IMPORTES)],
    "recompras/informes.csv": [{"empresa": "Delta Telecos", "estado": "leido", "lector": "1.0.1", "coincide": "1", "hasta": "2026-12-18", "fecha_comunicado": "2026-12-21"},
                               {"empresa": "Delta Telecos", "estado": "leido", "lector": "1.0.1", "coincide": "", "hasta": "2026-12-11", "fecha_comunicado": "2026-12-14"},
                               {"empresa": "Delta Telecos", "estado": "sin_filas", "lector": "1.1.0", "coincide": "", "hasta": "", "fecha_comunicado": "2026-12-22"}],
    "cot/ultima.json": {"version": "1.1.0", "fecha": "2026-12-21", "mercados": {c: {"fecha": "2026-12-21", "indice_cot_3a": i, "percentil_3a": p, "tramo": t} for c, i, p, t in (
        ("088691", 21.0, 20.9, "corto"), ("084691", 0.0, 0.6, "corto extremo"), ("067651", 0.4, 1.3, "corto extremo"), ("023651", 17.2, 7.7, "corto extremo"), ("099741", 1.0, 1.0, "corto extremo"))}},
    "expectativas/ultima.json": {"version": "1.0.2", "mes": "2026-10", "fichas": {"ES": {v: {"valor": x, "mes": "2026-10"} for v, x in (("C1020", 5.0), ("C1120", 4.0), ("C1220", 3.5))}}, "ipc": {"mes": "2026-10", "valor": 4.9}},
    "expectativas/serie.csv": [{"mes": m, "area": a, "variable": v, "valor": x} for m, a, v, x in (("2026-08", "ES", "C1120", 3.6), ("2026-09", "ES", "C1120", 3.8), ("2026-10", "ES", "C1120", 4.0), ("2026-10", "DE", "C1120", 3.0), ("2026-10", "ES", "C1020", 5.0))],
    "ciclo/ultima.json": {"version": "1.0.0", "fecha_publicacion": "2026-12-09", "zonas": {"ESP": {"mes": "2026-11", "valor": 99.3729, "encima_de_100": False, "sube": False, "fase": "enfriamiento", "meses_en_fase": 6}}},
    "ciclo/serie.csv": [{"mes": m, "zona": "ESP", "valor_ocde": 99.3729 if i == 79 else 101.0 - 0.01 * i} for i, m in enumerate(MES_CIC)] + [{"mes": "2026-11", "zona": "DEU", "valor_ocde": 101.0}],
    "nowcast/ultima.json": {"version": "1.0.0", "ultima_actualizacion": "2026-12-23", "estado": "estimando", "trimestre": "2026T4", "n_estimaciones": 3,
                            "trayectoria": [{"fecha": "2026-11-04", "valor": 0.660181}, {"fecha": "2026-12-22", "valor": 0.604332}, {"fecha": "2026-12-23", "valor": 0.636876}],
                            "actual": {"fecha": "2026-12-23", "valor": 0.636876}, "avance_anterior": {"trimestre": "2026T3", "valor": 0.634718, "dato_actual": 0.700559}},
    "morosidad/ultima.json": {"version": "1.0.0", "mes": "2026-09", "ratio": 2.5, "percentil": 22.4, "tramo": "bajo", "var_12m": -0.37, "desde": "1980-12", "ultima_vez_igual_o_menor": "2008-07", "ultima_vez_igual_o_mayor": "2026-08",
                              "actualizado_bde": {"be0403": "2026-11-24"}, "cita": {"tratados": "Fuente: Elaboración propia con datos extraídos del sitio web del Banco de España (www.bde.es)"}},
    "morosidad/serie.csv": [{"mes": "1970-01", "ratio_dudosidad_pct": ""}] + [{"mes": m, "ratio_dudosidad_pct": 2.5 if i == 299 else 3.0 + 0.01 * i} for i, m in enumerate(MES_MOR)],
}


def escribir(raiz: Path, mundo: dict, solo: str | None = None) -> None:
    for k, v in mundo.items():
        colector, fichero = k.split("/")
        if solo and colector != solo:
            continue
        ruta = raiz / colector / "datos" / fichero
        ruta.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(v, str):
            ruta.write_text(v, encoding="utf-8")
        elif fichero.endswith(".json"):
            ruta.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
        else:
            campos = list(dict.fromkeys(c for r in v for c in r))
            with ruta.open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=campos)
                w.writeheader()
                w.writerows(v)


def con(**cambios) -> dict:
    """Copia del mundo con funciones que modifican ficheros: con(cortos__ultima_json=lambda j: ...)."""
    m = copy.deepcopy(MUNDO)
    for k, fn in cambios.items():
        clave = k.replace("__", "/", 1)
        clave = clave[:-5] + ".json" if clave.endswith("_json") else clave[:-4] + ".csv"
        r = fn(m[clave])
        if r is not None:
            m[clave] = r
    return m


def hacer(ident: str, mundo: dict | None = None, hoy: date = HOY) -> dict:
    with tempfile.TemporaryDirectory() as d:
        escribir(Path(d), mundo or MUNDO, ident)
        return tj.montar(ident, tj.Fuentes(Path(d)), hoy, "2026-12-27T10:00:00+00:00")


def para(ident: str, mundo: dict, contiene: str, texto: str, hoy: date = HOY) -> None:
    try:
        t = hacer(ident, mundo, hoy)
        ok(False, f"{texto}: tenía que parar y sale «{t['cifra']} · {t['lectura']}»")
    except tj.SinTarjeta as e:
        ok(contiene in str(e), f"{texto}: para con otro motivo: {e}")


def fija(j, **kw) -> None:
    j.update(kw)


# --------------------------------------------------------------------------- números, fechas y frases
igual([tj._n(1234.5), tj._n(-0.04), tj._n(-2.39), tj._n(12345678, 0), tj._n(3.842, 3), tj._n(2.5, 2)], ["1.234,5", "0,0", "−2,4", "12.345.678", "3,842", "2,50"], "números en español")
igual([tj._s(0.636, 2), tj._s(-0.82), tj._s(0.004, 2), tj._s(-0.004, 2)], ["+0,64", "−0,8", "0,00", "0,00"], "signo solo si se ve")
igual([tj._lista(["plata"]), tj._lista(["oro", "plata"]), tj._lista(["oro", "plata", "gas"]), tj._lista(["oro", "índice"]), tj._lista(["oro", "hilo"])], ["plata", "oro y plata", "oro, plata y gas", "oro e índice", "oro e hilo"], "listas, con «e» ante i")
igual([sin(tj._rango(date(2026, 12, 7), date(2026, 12, 11))), sin(tj._rango(date(2026, 11, 30), date(2026, 12, 4)))], ["del 7 al 11 de diciembre", "del 30 de noviembre al 4 de diciembre"], "rango de una semana")
igual([tj._fin_de_mes("2026-02"), tj._fin_de_mes("2024-02"), tj._fin_de_mes("2026-12")], [date(2026, 2, 28), date(2024, 2, 29), date(2026, 12, 31)], "fin de mes")
igual([sin(tj._eje("2026-09")), sin(tj._eje("2026-12-08")), tj._meses_entre("2008-07", "2026-09")], ["sept. 2026", "8 dic. 2026", 218], "ejes y meses entre dos fechas")
ok(NB in tj._cuantos(3, "mes", "meses") and tj._cuantos(1, "mes", "meses") == f"1{NB}mes", "la cifra no se separa de su unidad")
for malo in (None, "x", float("nan"), float("inf"), 101):
    try:
        tj._num(malo, "prueba", 0, 100)
        ok(False, f"_num acepta {malo!r}")
    except tj.SinTarjeta:
        ok(True, f"_num rechaza {malo!r}")

# --------------------------------------------------------------------------- las doce tarjetas, tal como salen
ESPERADO = {
    "cortos": ("12", "posiciones en 5 empresas", None, "En la última semana, 6 recortes y 4 aumentos; entran 2 posiciones nuevas y salen 3.", "Publicación del 24/12/2026", "2027-01-03"),
    "estres": ("12", "sobre 100", ("Nivel bajo", "verde"), "En una escala de 0 a 100, más tranquilo que el 88 % de los días desde 1991.", "Dato del 18/12/2026", "2027-01-08"),
    "ahorro": ("−2,4", "% al año", ("Pierde", "rojo"), "Un depósito de hasta un año paga un 2,39 % de media; la inflación, un 4,9 %. Van 24 meses en negativo.", "Datos de octubre de 2026", "2027-02-08"),
    "bonos": ("3,842", "% de media en la subasta", None, "4 puntos básicos más que en la subasta del 5 de noviembre, de otra emisión. La próxima de Bonos y Obligaciones, el 7 de enero.", "Subasta del 19/11/2026", "2027-03-04"),
    "directivos": (str(round(100 * C13 / (C13 + V13))), "% son compras", None, f"{C13} compras y {V13} ventas en trece semanas, dentro de lo habitual desde 2025.", "Trece semanas hasta el 26/12/2026", "2027-01-05"),
    "divisas": (tj._s(_cesta()), "% en doce meses", None, f"Frente al euro: real brasileño, {tj._s(_var('BRL'))} %; peso mexicano, {tj._s(_var('MXN'))} %; lira turca, {tj._s(_var('TRY'))} %.", "Tipos del 24/12/2026", "2027-01-03"),
    "recompras": ("280,6", "millones de euros", ("Estimación", "neutro"), "Semana del 7 al 11 de diciembre, con compras de 8 empresas: 25,1 millones menos que la anterior.", "Semana del 7 al 11 de diciembre de 2026", "2027-01-15"),
    "cot": ("3 de 4", "en un extremo de tres años", None, "La posición neta en plata, petróleo WTI y gas natural está entre las más bajas de los últimos tres años. Un extremo puede durar meses.", "Posiciones del 21/12/2026", "2027-01-11"),
    "expectativas": ("4,0", "% a doce meses", None, "Creen que la inflación del último año ha sido del 5,0 %; la oficial fue del 4,9 %. A tres años esperan un 3,5 %.", "Encuesta de octubre de 2026", "2027-02-08"),
    "ciclo": ("6", "meses en enfriamiento", None, "El indicador adelantado de la OCDE está por debajo de 100 y baja: 99,4 en noviembre.", "Dato de noviembre de 2026", "2027-02-13"),
    "nowcast": ("+0,64", "% trimestral", ("Estimación", "neutro"), "Van 3 estimaciones de la AIReF desde el 4 de noviembre, una con cada dato nuevo. El tercer trimestre: +0,7 %, según el INE.", "Actualizado el 23/12/2026", "2027-01-27"),
    "morosidad": ("2,50", "% del crédito", ("Nivel bajo", "verde"), "0,37 puntos menos que hace un año. Es la más baja desde julio de 2008.", "Dato de septiembre de 2026, publicado el 24/11/2026", "2027-02-02"),
}
DOCE = {i: hacer(i) for i in tj.FICHAS}
igual(list(DOCE), list(ESPERADO), "las doce tarjetas, en su orden")
for i, (cifra, unidad, estado, lectura, fecha, hasta) in ESPERADO.items():
    t = DOCE[i]
    igual((t["cifra"], sin(t["unidad"]), (t["estado"]["texto"], t["estado"]["tono"]) if t["estado"] else None, sin(t["lectura"]), sin(t["fecha_texto"]), t["valida_hasta"]), (cifra, unidad, estado, lectura, fecha, hasta), f"{i}: la tarjeta")
    igual(tj.revisar(t, set()), [], f"{i}: pasa la revisión")
    ok(list(t) == tj.CAMPOS and t["contrato"] == "1.0" and t["aviso"] == tj.AVISO and t["enlace"].startswith("https://elespeculador.com/") and t["enlace"].endswith("/"), f"{i}: campos del contrato, aviso y enlace")
    g = t["grafico"]
    ok(g is not None and g["descripcion"].startswith(g["nombre"]) and (g["tipo"] == "barras" or len(g["puntos"]) >= 2), f"{i}: gráfico con descripción")
igual(DOCE["nowcast"]["pregunta"], "¿Cuánto crece España en el cuarto trimestre?", "nowcast: la pregunta nombra el trimestre que se estima, no «este»")
ok("El Especulador" in DOCE["estres"]["fuente_texto"] and "El Especulador" in DOCE["recompras"]["fuente_texto"], "la fuente dice qué cálculo es nuestro")
igual(DOCE["morosidad"]["fuente_texto"], "Fuente: Elaboración propia con datos extraídos del sitio web del Banco de España (www.bde.es)", "morosidad: la fórmula de cita del Banco de España")
igual(DOCE["nowcast"]["fuente_texto"], "Origen de los datos: AIReF", "nowcast: la fórmula de cita de la AIReF")
ok(DOCE["estres"]["origen"] == {"colector": "estres", "version": "1.0.0", "huella": "aaa", "publicado": "2026-12-22", "pasada": None}, "origen: versión y huella del colector")

# --------------------------------------------------------------------------- gráficos
g = DOCE["estres"]["grafico"]
igual([p for p in g["puntos"]], [["2025-12-18", 0.02], ["2026-06-01", 0.11], ["2026-12-18", 0.0063]], "estres: un año de España, ni antes ni otros países")
igual(sin(g["descripcion"]), "Indicador de estrés de España, último año. Empieza en 0,020 (18 dic. 2025) y acaba en 0,006 (18 dic. 2026). Máximo: 0,110 (1 jun. 2026). Mínimo: 0,006 (18 dic. 2026).", "descripción de una línea")
igual([(x["texto"], x["corto"], x["valor"]) for x in DOCE["cortos"]["grafico"]["filas"]], [("Energía y utilities", "Energía", 2), ("Consumo, medios y ocio", "Consumo", 1), ("Tecnología y telecos", "Tecnología", 1)], "cortos: tres sectores, a igualdad el de más suma, sin «sin sector»")
igual([(x["texto"], x["corto"], x["valor"]) for x in DOCE["cot"]["grafico"]["filas"]], [("Oro", "Oro", 20.9), ("Plata", "Plata", 0.6), ("Petróleo WTI", "Petróleo", 1.3), ("Gas natural", "Gas", 7.7)], "cot: las cuatro materias primas, con su percentil y no con el índice COT")
ok(all((x["valor"] <= 10) == (n in ("Plata", "Petróleo WTI", "Gas natural")) for x in DOCE["cot"]["grafico"]["filas"] for n in [x["texto"]]), "cot: las barras de las que están en un extremo quedan por debajo de las demás")
ok(DOCE["cot"]["grafico"]["maximo"] == 100 and DOCE["cortos"]["grafico"]["maximo"] is None, "barras: el índice COT va sobre 100; las empresas, sobre el mayor")
ok(len(DOCE["ahorro"]["grafico"]["puntos"]) == 60 and DOCE["ahorro"]["grafico"]["referencia"] == {"valor": 0, "texto": f"0{NB}%"}, "ahorro: cinco años y la raya del cero")
ok(len(DOCE["morosidad"]["grafico"]["puntos"]) == 240 and len(DOCE["ciclo"]["grafico"]["puntos"]) == 60, "morosidad: veinte años; ciclo: cinco")
igual([p[0] for p in DOCE["bonos"]["grafico"]["puntos"]], ["2026-10-01", "2026-11-05", "2026-11-19"], "bonos: solo Obligaciones nominales a 10 años subastadas, y una por día")
igual(DOCE["recompras"]["grafico"]["puntos"][-1], ["2026-12-07", 280.6], "recompras: la línea acaba en la semana de la tarjeta, no en la que está a medias")
# Control: ventanas de trece semanas con pandas; cesta geométrica con numpy.
s = pd.DataFrame({"c": COMPRAS, "v": VENTAS}, index=SEM_DIR).rolling(13).sum().dropna()
pp = (100 * s["c"] / (s["c"] + s["v"])).round(4)
igual([(a, b) for a, b in DOCE["directivos"]["grafico"]["puntos"]], [(a, round(float(b), 4)) for a, b in pp.items()], "directivos: ventanas de trece semanas contra pandas")
b0 = max(i for i, x in enumerate(FX) if x <= "2025-12-24")
cesta = 100 * np.exp(np.mean([np.log(np.array(TIPOS[d][b0]) / np.array(TIPOS[d][b0:])) for d in TIPOS], axis=0))
ok([p[0] for p in DOCE["divisas"]["grafico"]["puntos"]] == FX[b0:] and np.allclose([p[1] for p in DOCE["divisas"]["grafico"]["puntos"]], cesta, atol=1e-4), "divisas: cesta geométrica contra numpy, con base en el dato de hace un año")

# --------------------------------------------------------------------------- variantes de cada tarjeta
def lectura(ident: str, mundo: dict) -> str:
    t = hacer(ident, mundo)
    igual(tj.revisar(t, set()), [], f"{ident}: la variante pasa la revisión")
    return sin(t["lectura"])


igual(lectura("cortos", con(cortos__ultima_json=lambda j: j["semana"].update(entradas=[], salidas=[{}], subidas=0, bajadas=1))), "En la última semana, 1 recorte y ningún aumento; no entra ninguna posición nueva y sale 1.", "cortos: singulares y ceros")
igual(lectura("cortos", con(cortos__ultima_json=lambda j: j["semana"].update(entradas=[{}], salidas=[], subidas=1, bajadas=0))), "En la última semana, ningún recorte y 1 aumento; entra 1 posición nueva y no sale ninguna.", "cortos: una entrada y ninguna salida")
para("cortos", con(cortos__ultima_json=lambda j: j["sectores"][0].update(emisores=2)), "suman más empresas", "cortos: los sectores no pueden sumar más empresas que el total")
ok(hacer("cortos", con(cortos__ultima_json=lambda j: fija(j, sectores=None)))["grafico"] is None, "cortos: sin sectores, tarjeta sin gráfico")
igual([x["corto"] for x in hacer("cortos", con(cortos__ultima_json=lambda j: (j["sectores"][0].update(emisores=2), j["sectores"][1].update(emisores=1)) and None))["grafico"]["filas"]], ["Tecnología", "Energía", "Consumo"],
      "cortos: primero el sector con más empresas, aunque sume menos")

for p, tramo, frase, etiqueta in ((73.3, "por encima de lo habitual", "más tensión que el 73 % de los días", ("Sobre lo habitual", "ambar")), (30, "habitual", "más tranquilo que el 70 % de los días", ("Nivel habitual", "verde")),
                                  (80, "alto", "más tensión que el 80 % de los días", ("Nivel alto", "ambar")), (99.8, "muy alto", "más tensión que el 99 % de los días", ("Nivel muy alto", "rojo")),
                                  (0.2, "bajo", "más tranquilo que el 99 % de los días", ("Nivel bajo", "verde")), (50, "por encima de lo habitual", "más tensión que el 50 % de los días", ("Sobre lo habitual", "ambar"))):
    t = hacer("estres", con(estres__ultima_json=lambda j: j["series"]["es"].update(percentil=p, tramo=tramo)))
    igual((sin(t["destacado"]), t["estado"]["texto"], t["estado"]["tono"]), (frase, *etiqueta), f"estres: percentil {p}")
para("estres", con(estres__ultima_json=lambda j: j["series"]["es"].update(percentil=95)), "no casa", "estres: tramo y percentil que se contradicen")
para("estres", con(estres__ultima_json=lambda j: j["series"]["es"].update(tramo="normal")), "tramo desconocido", "estres: tramo nuevo")
para("estres", con(estres__ultima_json=lambda j: j["series"]["es"].update(valor=0.02)), "la serie acaba en", "la cifra y la serie son de pasadas distintas")
para("estres", con(estres__serie_csv=lambda f: f + [f[1]]), "repetidas", "una fecha repetida en la serie")
para("estres", con(estres__ultima_json=lambda j: j["series"]["es"].update(percentil=None)), "no es un número", "un percentil vacío")
para("estres", con(estres__ultima_json=lambda j: j["series"].pop("es") and None), "no tiene la forma esperada", "falta la zona entera")


def ahorro(tipo: float, ipc: float, racha: str, n: int) -> dict:
    def serie(f):
        for r in f:
            if r["mes"] == "2026-10":
                r["valor"] = {"es_plazo_1a": tipo, "ipc": ipc, "real_es_plazo_1a": real(tipo, ipc)}[r["serie"]]
    return con(ahorro__ultima_json=lambda j: j["tipos"]["es_plazo_1a"].update(real=real(tipo, ipc), racha=racha, racha_meses=n), ahorro__serie_csv=serie)


t = hacer("ahorro", ahorro(3.5, 2.0, "positiva", 1))
igual((t["cifra"], t["estado"]["texto"], t["estado"]["tono"], sin(t["lectura"])), ("+1,5", "Gana", "verde", "Un depósito de hasta un año paga un 3,50 % de media; la inflación, un 2,0 %. Es el primer mes en positivo."), "ahorro: cuando gana, y primer mes")
t = hacer("ahorro", ahorro(2.0, 2.02, "negativa", 3))
igual((t["cifra"], t["estado"]["texto"], t["estado"]["tono"]), ("0,0", "Empata", "neutro"), "ahorro: si redondea a cero, ni gana ni pierde")
para("ahorro", con(ahorro__ultima_json=lambda j: j["tipos"]["es_plazo_1a"].update(real=-3.0)), "no sale del depósito", "ahorro: la rentabilidad real se recalcula")
para("ahorro", con(ahorro__serie_csv=lambda f: [r for r in f if not (r["serie"] == "ipc" and r["mes"] == "2026-10")]), "no trae el depósito o el IPC", "ahorro: falta el IPC del mes")
ok("Van" not in hacer("ahorro", con(ahorro__ultima_json=lambda j: j["tipos"]["es_plazo_1a"].update(racha=None, racha_meses=None)))["lectura"], "ahorro: sin racha, no se inventa")


def subasta(medio: float, vr: str = "VR 9a", proximas=(), cupon: str = "3.40") -> dict:
    return con(bonos__ultima_json=lambda j: (j["ultimas"][1].update(medio=medio, vida_residual=vr), fija(j, proximas=list(proximas)))[1], bonos__subastas_bonos_obligaciones_csv=lambda f: f[-1].update(rendimiento_medio=medio, cupon=cupon))


t = hacer("bonos", subasta(3.792))
igual((sin(t["lectura"]), sin(t["nota"])), ("1 punto básico menos que en la subasta del 5 de noviembre.", "Al título subastado le quedaban 9 años de vida."), "bonos: un punto menos, sin próxima y con años enteros")
t = hacer("bonos", subasta(3.803, ""))
igual((sin(t["lectura"]), t["nota"]), ("Lo mismo que en la subasta del 5 de noviembre.", None), "bonos: igual que la anterior y sin vida residual")
igual([sin(hacer("bonos", subasta(3.803, "", cupon=c))["lectura"]) for c in ("3.4", "", "3.25")], ["Lo mismo que en la subasta del 5 de noviembre."] * 2 + ["Lo mismo que en la subasta del 5 de noviembre, de otra emisión."],
      "bonos: «de otra emisión» solo si el cupón es otro (3.4 y 3.40 son el mismo; sin cupón no se afirma)")
ok("7 de enero" in sin(hacer("bonos", None, date(2027, 1, 7))["lectura"]) and "21 de enero" in sin(hacer("bonos", None, date(2027, 1, 8))["lectura"]), "bonos: la próxima subasta cuenta desde hoy")
para("bonos", con(bonos__ultima_json=lambda j: j["ultimas"][1].update(fecha="2026-12-03")), "no es la del resumen", "bonos: resumen e histórico de subastas distintas")
para("bonos", con(bonos__ultima_json=lambda j: fija(j, ultimas=j["ultimas"][:1])), "sin subasta de Obligaciones a 10 años", "bonos: sin la columna de 10 años")

for p, frase in ((25, "menos compras de lo habitual desde 2025"), (26, "dentro de lo habitual desde 2025"), (74, "dentro de lo habitual desde 2025"), (75, "más compras de lo habitual desde 2025")):
    ok(sin(hacer("directivos", con(directivos__ultima_json=lambda j: fija(j, percentil_proporcion=p)))["lectura"]).endswith(f"en trece semanas, {frase}."), f"directivos: percentil {p}")
ok(sin(hacer("directivos", con(directivos__ultima_json=lambda j: fija(j, percentil_proporcion=None)))["lectura"]).endswith("ventas en trece semanas."), "directivos: sin percentil")
hueco = hacer("directivos", con(directivos__serie_semanal_csv=lambda f: [r for r in f if r["semana"] != SEM_DIR[20]]))["grafico"]["puntos"]
ok(SEM_DIR[20 + 12] not in [x[0] for x in hueco] and SEM_DIR[20 + 13] in [x[0] for x in hueco] and len(hueco) == 48 - 13, "directivos: con una semana que falta, sus ventanas no se dibujan")
para("directivos", con(directivos__ultima_json=lambda j: j["actual"].update(proporcion_compras=50.0)), "la serie acaba en", "directivos: la proporción sale de la serie")

para("divisas", con(divisas__ultima_json=lambda j: j["cesta"].update(divisas=["BRL", "MXN"])), "la cesta ha cambiado", "divisas: otra cesta")
para("divisas", con(divisas__ultima_json=lambda j: j["cesta"]["variaciones"].update({"12 meses": 5.0})), "la serie acaba en", "divisas: la variación no casa con la serie")
para("divisas", con(divisas__serie_csv=lambda f: [r for r in f if r["fecha"] >= "2026-02-01"]), "no llega a doce meses", "divisas: menos de un año de serie")

igual([hacer("recompras", con(recompras__ultima_json=lambda j: fija(j, fecha=f)))["fecha_dato"] for f in ("2026-12-19", "2026-12-25", "2026-12-26")], ["2026-12-07", "2026-12-07", "2026-12-14"],
      "recompras: una semana se enseña desde doce días después de su lunes")


def semana(v: float, empresas: int = 8) -> dict:
    return con(recompras__semanal_csv=lambda f: next(r for r in f if r["semana"] == "2026-12-07").update(importe_estimado_eur=v, empresas=empresas))


igual(lectura("recompras", semana(320e6, 1)), "Semana del 7 al 11 de diciembre, con compras de 1 empresa: 14,3 millones más que la anterior.", "recompras: más que la anterior, una empresa")
igual(lectura("recompras", semana(305.72e6)), "Semana del 7 al 11 de diciembre, con compras de 8 empresas: lo mismo que la anterior.", "recompras: si se ven iguales, lo mismo")
casi = con(recompras__semanal_csv=lambda f: [r.update(importe_estimado_eur={"2026-11-30": 305.66e6, "2026-12-07": 280.64e6}.get(r["semana"], r["importe_estimado_eur"])) for r in f] and None)
ok("25,1 millones menos" in sin(hacer("recompras", casi)["lectura"]), "recompras: la diferencia es la de las cifras que se ven (305,7 − 280,6), no la de los decimales ocultos (25,0)")
anio = con(recompras__ultima_json=lambda j: fija(j, fecha="2027-01-12"), recompras__semanal_csv=lambda f: f + [{"semana": "2026-12-28", "empresas": 3, "importe_estimado_eur": 10e6}])
igual((lectura("recompras", anio), sin(hacer("recompras", anio)["fecha_texto"])), ("Semana del 28 de diciembre al 1 de enero, con compras de 3 empresas: 12,4 millones menos que la anterior.", "Semana del 28 de diciembre al 1 de enero de 2027"), "recompras: la semana que cruza el año")
for v in ("1.0.1", "0.9.9", None):
    para("recompras", con(recompras__ultima_json=lambda j: fija(j, version=v)), "salía corto", f"recompras: versión {v}")
ok(hacer("recompras", con(recompras__ultima_json=lambda j: fija(j, version="1.10.0")))["cifra"] == "280,6", "recompras: 1.10.0 es posterior a 1.1.0")
para("recompras", con(recompras__semanal_csv=lambda f: [r for r in f if r["semana"] != "2026-11-30"]), "falta la semana anterior", "recompras: sin la semana anterior no hay comparación")


def dudoso(**kw) -> dict:
    return con(recompras__informes_csv=lambda f: f + [{"empresa": "Delta Telecos", "estado": "leido", "lector": "1.0.1", "coincide": "", "hasta": "", "fecha_comunicado": "2026-10-15", **kw}])


ok(len(hacer("recompras", dudoso())["grafico"]["puntos"]) == 10, "recompras: un informe leído y sin total no se relee: la línea entera")
for que, kw in (("sin filas", {"estado": "sin_filas"}), ("que no suma su total", {"coincide": "0"}), ("sin lector anotado", {"lector": ""})):
    igual([p[0] for p in hacer("recompras", dudoso(**kw))["grafico"]["puntos"]][0], "2026-10-19", f"recompras: la línea empieza después del último informe por releer ({que})")
ok(len(hacer("recompras", dudoso(estado="sin_filas", lector="1.1.0"))["grafico"]["puntos"]) == 10, "recompras: lo ya releído sin filas no corta la línea")
ok(hacer("recompras", dudoso(estado="sin_filas", fecha_comunicado="2026-10-20"))["grafico"] is None, "recompras: con menos de ocho semanas, sin gráfico")
para("recompras", dudoso(estado="sin_filas", hasta="2026-12-04"), "no hay dos semanas completas", "recompras: un informe por releer en la semana anterior")


def tramos(**kw) -> dict:
    nombres = {"oro": "088691", "plata": "084691", "wti": "067651", "gas": "023651"}
    return con(cot__ultima_json=lambda j: [j["mercados"][c].update(tramo=kw.get(n, "zona media")) for n, c in nombres.items()] and None)


igual((hacer("cot", tramos())["cifra"], lectura("cot", tramos())), ("0 de 4", "La posición neta en oro, plata, petróleo WTI y gas natural está lejos de sus extremos de tres años."), "cot: sin extremos")
igual((hacer("cot", tramos(oro="largo extremo"))["cifra"], lectura("cot", tramos(oro="largo extremo"))), ("1 de 4", "La posición neta en oro está entre las más altas de los últimos tres años. Un extremo puede durar meses."), "cot: solo arriba")
igual(lectura("cot", tramos(oro="largo extremo", plata="corto extremo", gas="corto extremo")), "La posición neta está entre las más bajas de los últimos tres años en plata y gas natural, y entre las más altas en oro.", "cot: arriba y abajo")
para("cot", con(cot__ultima_json=lambda j: j["mercados"]["088691"].update(fecha="2026-12-16")), "sin informe del 2026-12-21 para oro", "cot: un mercado con otro informe")
para("cot", con(cot__ultima_json=lambda j: j["mercados"].pop("023651") and None), "para gas natural", "cot: falta un mercado")

igual(lectura("expectativas", con(expectativas__ultima_json=lambda j: j["ipc"].update(mes="2026-09"))), "Creen que la inflación del último año ha sido del 5,0 %. A tres años esperan un 3,5 %.", "expectativas: el IPC de otro mes no se compara")
para("expectativas", con(expectativas__ultima_json=lambda j: j["fichas"]["ES"]["C1220"].update(mes="2026-09")), "no son del mismo mes", "expectativas: variables de meses distintos")

for encima, sube, fase, frase in ((True, True, "expansión", "por encima de 100 y sube"), (True, False, "desaceleración", "por encima de 100 y baja"), (False, True, "recuperación", "por debajo de 100 y sube")):
    t = hacer("ciclo", con(ciclo__ultima_json=lambda j: j["zonas"]["ESP"].update(encima_de_100=encima, sube=sube, fase=fase, meses_en_fase=1)))
    igual((t["unidad"], sin(t["destacado"]), t["cifra"]), (f"mes en {fase}", frase, "1"), f"ciclo: {fase}, primer mes")
para("ciclo", con(ciclo__ultima_json=lambda j: j["zonas"]["ESP"].update(fase="expansión")), "no casa con el nivel", "ciclo: la fase contradice al indicador")


def avance(j):
    j.update(estado="avance", avance={"fecha": "2027-01-29", "valor": 0.5812}, ultima_mipred={"fecha": "2027-01-28", "valor": 0.636876}, avance_anterior=None, ultima_actualizacion="2027-01-29")


t = hacer("nowcast", con(nowcast__ultima_json=avance))
igual((t["cifra"], t["decimales"], t["estado"]["texto"], sin(t["lectura"])), ("+0,6", 1, "Avance del INE", "Avance del INE: +0,6 %. La última estimación de la AIReF antes del dato era +0,64 %."), "nowcast: el día del avance manda el INE, con un decimal")
igual(tj.revisar(t, set()), [], "nowcast: el avance pasa la revisión")
uno = con(nowcast__ultima_json=lambda j: j.update(n_estimaciones=1, trayectoria=[{"fecha": "2027-02-03", "valor": -0.2}], actual={"fecha": "2027-02-03", "valor": -0.2}, trimestre="2027T1", avance_anterior=None))
t = hacer("nowcast", uno)
igual((t["cifra"], sin(t["lectura"]), t["grafico"], t["pregunta"]), ("−0,20", "Es la primera estimación de la AIReF, del 3 de febrero.", None, "¿Cuánto crece España en el primer trimestre?"), "nowcast: primera estimación, sin línea")
para("nowcast", con(nowcast__ultima_json=lambda j: fija(j, estado="pausa")), "estado desconocido", "nowcast: estado nuevo")
para("nowcast", con(nowcast__ultima_json=lambda j: fija(j, trimestre="T4 2026")), "trimestre con otra forma", "nowcast: trimestre con otra forma")

for cambio, frase in (({"var_12m": 0.2}, "0,20 puntos más que hace un año. Es la más baja desde julio de 2008."), ({"var_12m": 0.0}, "Igual que hace un año. Es la más baja desde julio de 2008."),
                      ({"ultima_vez_igual_o_menor": "2026-08", "ultima_vez_igual_o_mayor": "2020-01"}, "0,37 puntos menos que hace un año. Es la más alta desde enero de 2020."),
                      ({"ultima_vez_igual_o_menor": "2024-10"}, "0,37 puntos menos que hace un año. Más baja que el 78 % de los meses desde 1980."), ({"ultima_vez_igual_o_menor": "2024-09"}, "0,37 puntos menos que hace un año. Es la más baja desde septiembre de 2024."),
                      ({"ultima_vez_igual_o_menor": None, "ultima_vez_igual_o_mayor": None, "percentil": 60, "tramo": "por encima de lo habitual"}, "0,37 puntos menos que hace un año. Más alta que el 60 % de los meses desde 1980.")):
    igual(lectura("morosidad", con(morosidad__ultima_json=lambda j: j.update(cambio))), frase, f"morosidad: {cambio}")
igual(sin(hacer("morosidad", con(morosidad__ultima_json=lambda j: fija(j, actualizado_bde=None)))["fecha_texto"]), "Dato de septiembre de 2026", "morosidad: sin fecha de publicación")

# --------------------------------------------------------------------------- revisión: lo que no puede salir
with tempfile.TemporaryDirectory() as d:
    escribir(Path(d), MUNDO)
    NOMBRES = tj.nombres(tj.Fuentes(Path(d)))
    NOMBRES_SIN = tj.nombres(tj.Fuentes(Path(d) / "vacio"))
ok({" ALFA SOLAR ", " FONDO BETA CAPITAL ", " GAMMA HOTELES ", " DELTA TELECOS ", " INDITEX ", " ENAGAS "} <= NOMBRES, "nombres: emisores, tenedores, empresas y nombres cortos del IBEX, sin forma jurídica")
ok(" INDITEX " in NOMBRES_SIN and " ALFA SOLAR " not in NOMBRES_SIN, "nombres: sin colectores quedan los del IBEX")
ok(all(tj.revisar(t, NOMBRES) == [] for t in DOCE.values()), "ninguna de las doce nombra a nadie")


def con_texto(**kw) -> list[str]:
    return tj.revisar({**DOCE["estres"], **kw}, NOMBRES)


for que, kw, contiene in (
        ("una empresa", {"nota": "La mayor es Alfa Solar, con dos posiciones."}, "ALFA SOLAR"), ("un tenedor", {"nota": "Mayor tenedor: FONDO BETA CAPITAL."}, "FONDO BETA"), ("una empresa del IBEX con tilde", {"nota": "La primera es Enagás."}, "ENAGAS"),
        ("una recomendación", {"nota": "Es una oportunidad."}, "vetado"), ("un pronóstico", {"nota": "La prima subirá."}, "vetado"), ("otro pronóstico", {"nota": "Los tipos bajarán."}, "vetado"), ("un consejo", {"nota": "Conviene esperar."}, "vetado"),
        ("un hueco", {"nota": "Dato del None."}, "mal formado"), ("un decimal inglés", {"nota": "Sube un 3.5 %."}, "mal formado"), ("HTML", {"nota": "<b>12</b>"}, "mal formado"), ("dos espacios", {"nota": "Dato  viejo."}, "mal formado"),
        ("un espacio antes de la coma", {"nota": "Dato , viejo."}, "mal formado"), ("un texto largo", {"lectura": "más tranquilo que el 88\u00a0% de los días " * 5}, "más de 160"), ("una lectura vacía", {"lectura": "", "destacado": None}, "vacío"),
        ("un destacado que no está", {"destacado": "otra cosa"}, "destacado"), ("un tono sin color", {"estado": {"texto": "Nivel bajo", "tono": "azul"}}, "etiqueta"), ("una etiqueta larga", {"estado": {"texto": "Por encima de lo habitual", "tono": "ambar"}}, "etiqueta"),
        ("una etiqueta con un nombre", {"estado": {"texto": "Inditex", "tono": "neutro"}}, "INDITEX"), ("un hueco en la serie", {"grafico": {**DOCE["estres"]["grafico"], "puntos": [["2026-12-18", float("nan")]]}}, "huecos"),
        ("un pie largo en las barras", {"grafico": {**DOCE["cot"]["grafico"], "nombre": "x" * 56}}, "pie de las barras"), ("un nombre en las barras", {"grafico": {**DOCE["cot"]["grafico"], "filas": [{"texto": "Gamma Hoteles", "corto": "G", "valor": 1}]}}, "GAMMA HOTELES")):
    mal = con_texto(**kw)
    ok(mal and any(contiene in m for m in mal), f"revisión: no deja pasar {que} ({mal})")
ok(any("contrato" in m for m in tj.revisar({k: v for k, v in list(DOCE["estres"].items())[::-1]}, set())), "revisión: los campos, y en su orden")
igual(con_texto(nota="Entre 1.234 y 12.345.678 euros; EE. UU. y www.bde.es."), [], "revisión: ni los miles, ni EE. UU., ni la web del banco son errores")

# --------------------------------------------------------------------------- la pasada completa
GUION = Path(tj.__file__)


def pasada(raiz: Path, *extra: str) -> tuple[int, str, dict]:
    r = subprocess.run([sys.executable, str(GUION), "--salida", str(raiz / "tarjetas"), "--fecha", "2026-12-27", *extra], capture_output=True, text=True)
    ruta = raiz / "tarjetas" / "datos" / "ultima.json"
    return r.returncode, r.stdout + r.stderr, json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def marcas(raiz: Path) -> str:
    return hashlib.sha256(b"".join(str(p.relative_to(raiz)).encode() + p.read_bytes() for p in sorted(raiz.rglob("*")) if p.is_file() and "tarjetas" not in p.parts)).hexdigest()


with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    escribir(raiz, MUNDO)
    (raiz / "estado").mkdir()
    (raiz / "estado" / "estres.json").write_text('{"colector":"estres","fin":"2026-12-25T11:20:18Z","resultado":"correcto","codigo":0}', encoding="utf-8")
    antes = marcas(raiz)
    rc, salida, j = pasada(raiz)
    ok(rc == 0 and "12 de 12, 12 con cambios; fallos: 0" in salida, f"pasada: doce tarjetas y código 0 ({salida.strip()[:200]})")
    ok(j["contrato"] == "1.0" and j["fecha"] == "2026-12-27" and [t["id"] for t in j["tarjetas"]] == list(tj.FICHAS) and j["fallos"] == [], "pasada: ultima.json con las doce en orden y sin fallos")
    datos = raiz / "tarjetas" / "datos"
    igual(sorted(p.name for p in datos.iterdir()), sorted([f"{i}.json" for i in tj.FICHAS] + ["ultima.json"]), "pasada: un fichero por tarjeta, el conjunto y ningún temporal")
    ok(all(json.loads((datos / f"{t['id']}.json").read_text(encoding="utf-8")) == t for t in j["tarjetas"]), "pasada: cada fichero es la misma tarjeta que en el conjunto")
    ok(marcas(raiz) == antes, "pasada: no toca las salidas de los demás")
    igual(j["tarjetas"][1]["origen"]["pasada"], {"fin": "2026-12-25T11:20:18Z", "resultado": "correcto"}, "pasada: anota la última pasada del colector")

    # Segunda pasada sin cambios: misma huella y misma fecha de construcción.
    for t in j["tarjetas"]:
        t["construida"] = "2026-12-20T00:00:00+00:00"
        (datos / f"{t['id']}.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    rc, salida, k = pasada(raiz)
    ok(rc == 0 and "0 con cambios" in salida and {t["construida"] for t in k["tarjetas"]} == {"2026-12-20T00:00:00+00:00"} and [t["huella"] for t in k["tarjetas"]] == [t["huella"] for t in j["tarjetas"]],
       "segunda pasada: si no cambia nada, conserva huella y fecha de construcción")
    ok(tj.huella({**k["tarjetas"][0], "origen": {}, "construida": "otra"}) == k["tarjetas"][0]["huella"] != tj.huella({**k["tarjetas"][0], "nota": "otra"}), "huella: solo cuenta lo que se ve")

    # Cambia un colector y se rompe otro: el primero se renueva, el segundo conserva su tarjeta y la pasada avisa.
    escribir(raiz, con(directivos__ultima_json=lambda j: fija(j, percentil_proporcion=80)), "directivos")
    (raiz / "estres" / "datos" / "ultima.json").write_text('{"series": ', encoding="utf-8")
    (raiz / "ciclo" / "datos" / "serie.csv").unlink()
    rc, salida, k = pasada(raiz)
    por = {t["id"]: t for t in k["tarjetas"]}
    ok(rc == 1 and "12 de 12, 1 con cambios; fallos: 2" in salida and [x["id"] for x in k["fallos"]] == ["estres", "ciclo"], f"fallo parcial: código 1 y los dos fallos, con nombre ({salida.strip()[:300]})")
    ok(por["estres"]["construida"] == por["ciclo"]["construida"] == "2026-12-20T00:00:00+00:00" == k["fallos"][0]["queda_la_del"], "fallo parcial: quedan las tarjetas anteriores")
    ok("más compras de lo habitual" in por["directivos"]["lectura"] and por["directivos"]["construida"] > "2026-12-20T00:00:00+00:00", "fallo parcial: las demás se renuevan")
    ok(salida.count("::error::tarjetas: ") == 2 and "no se puede leer" in salida and "no existe ciclo/datos/serie.csv" in salida, "fallo parcial: el registro dice qué falta")

    # Una tarjeta anterior ilegible o de otro contrato no cuenta.
    (datos / "estres.json").write_text("{", encoding="utf-8")
    vieja = {**por["ciclo"], "contrato": "0.9"}
    (datos / "ciclo.json").write_text(json.dumps(vieja, ensure_ascii=False), encoding="utf-8")
    rc, salida, k = pasada(raiz)
    ok(rc == 1 and len(k["tarjetas"]) == 10 and all(x["queda_la_del"] is None for x in k["fallos"]) and salida.count("sin tarjeta anterior") == 2, "sin tarjeta anterior que valga, esa no sale")

with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    escribir(raiz, MUNDO)
    r = subprocess.run([sys.executable, str(GUION), "--salida", str(raiz / "tarjetas"), "--fecha", "2027-01-04"], capture_output=True, text=True)
    k = json.loads((raiz / "tarjetas" / "datos" / "ultima.json").read_text(encoding="utf-8"))
    ok(r.returncode == 1 and [x["id"] for x in k["fallos"]] == ["cortos", "divisas"] and all("caducada: valía hasta el 2027-01-03" in x["motivo"] for x in k["fallos"]), "caducada: un colector parado abre incidencia")
    ok(len(k["tarjetas"]) == 12 and k["tarjetas"][0]["valida_hasta"] == "2027-01-03", "caducada: la tarjeta sigue en el fichero y su fecha le dice a la web que no la enseñe")
    rc, _, k = pasada(raiz, "--fecha", "2027-01-03")
    ok(rc == 0, "el último día de validez todavía vale")

with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    escribir(raiz, con(cortos__ultima_json=lambda j: j["sectores"][1].update(nombre="Alfa Solar")))
    rc, salida, k = pasada(raiz)
    ok(rc == 1 and "nombra a «ALFA SOLAR»" in salida and "cortos" not in [t["id"] for t in k["tarjetas"]], "un nombre de empresa no llega a la web ni siquiera por el gráfico")
    rc, salida, k = pasada(raiz / "otra", "--datos", str(raiz))
    ok(rc == 1 and len(k["tarjetas"]) == 11, "--datos: la carpeta de los colectores puede ser otra")

codigo = GUION.read_text(encoding="utf-8")
ok(not re.search(r"^\s*(import|from)\s+(requests|urllib|http|socket|subprocess)", codigo, re.M), "el módulo no tiene con qué salir a la red")

print(f"{TOTAL - len(FALLOS)}/{TOTAL} comprobaciones superadas")
sys.exit(1 if FALLOS else 0)
