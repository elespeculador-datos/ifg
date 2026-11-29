"""Comprobaciones sin red del PIB en tiempo real (indicador 20e, nowcast de AIReF).

  python nowcast/pruebas_nowcast.py

Fichero real de AIReF descargado el 29/11/2026 (`nowcast/pruebas_nowcast/Datos_MIPred-20261120.xlsx`, Excel «Evolución
MIPred» del 20/11/2026), con sus valores conocidos; un Excel simulado con valores conocidos (primera, última, avance,
revisión del INE, siglas combinadas, día de avance); mutaciones que deben parar la publicación (leyenda incoherente,
fechas desordenadas, valores raros, desfase, hojas); textos (atribución a AIReF, origen, fecha, sin predicción);
gráficos; huella y escritura; descarga simulada (enlace, página en inglés, TLS, certificado manipulado); línea de
órdenes, y un control con pandas (lectura del Excel) y numpy (errores medios).
"""
from __future__ import annotations

import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from openpyxl import Workbook
from openpyxl.styles import PatternFill

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import nowcast as n

FIJO = AQUI / "pruebas_nowcast" / "Datos_MIPred-20261120.xlsx"
HOY = date(2026, 11, 29)
FALLOS: list[str] = []
N = 0
FILL = {"I": PatternFill("solid", fgColor="FF4472C4"), "U": PatternFill("solid", fgColor="FFDDEBF7"),
        "E": PatternFill("solid", fgColor="FF92D050"), "O": PatternFill("solid", fgColor="FFFFF2CC")}
LEYENDA = [("I", "Estimación inicial MIPred"), ("U", "Última Estimación de MIPred"), ("E", "Primera Estimación del INE"),
           ("O", "Datos Observados")]
TRIMS = [202301, 202302, 202303, 202304, 202401, 202402, 202403, 202404]


def ok(cond: bool, texto: str) -> None:
    global N
    N += 1
    if cond:
        print(f"ok     {texto}")
    else:
        print(f"FALLA  {texto}")
        FALLOS.append(texto)


def falla(funcion, *args, contiene: str = "") -> bool:
    try:
        funcion(*args)
    except n.DatosRaros as e:
        return contiene in str(e)
    return False


def cerca(a: float, b: float, tol: float = 1e-9) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol


# --------------------------------------------------------------------------- Excel simulado
def escenario(hasta: str | None = None) -> list[tuple[str, str, dict]]:
    """Columnas (fecha, indicadores, {trimestre: (valor, categoría)}) con valores conocidos.
    2023T4: avance en la primera columna; 2024T1: primera estimación ese mismo día (como en el Excel real);
    2024T2 y 2024T3 completos; el INE revisa 2024T1 con la CNTR del 24/06; 2024T4 en curso."""
    estado = {202301: (0.5, "O"), 202302: (0.6, "O"), 202303: (0.4, "O")}
    cols: list[tuple[str, str, dict]] = []

    def col(fecha: str, etiqueta: str, cambios: dict) -> None:
        for q, vc in cambios.items():
            estado[q] = vc
        cols.append((fecha, etiqueta, dict(estado)))
        for q, (v, c) in list(estado.items()):
            estado[q] = (v, "O" if c in ("E", "O") else None)

    col("2024-01-30", "PIB(av)", {202304: (0.70, "E"), 202401: (0.30, "I")})
    col("2024-02-02", "AFI", {202401: (0.35, None)})
    col("2024-02-20", "VGE/RBT", {202401: (0.50, None)})
    col("2024-04-26", "EPA", {202401: (0.55, "U")})
    col("2024-04-30", "PIB(av)", {202401: (0.60, "E")})
    col("2024-05-06", "AFI / PMIS", {202402: (0.80, "I")})
    col("2024-06-04", "IPI", {202402: (0.70, None)})
    col("2024-06-24", "CNTR", {202401: (0.62, "O")})
    col("2024-07-26", "EPA", {202402: (0.65, "U")})
    col("2024-07-30", "PIB(av)", {202402: (0.50, "E")})
    col("2024-08-02", "AFI", {202403: (0.20, "I")})
    col("2024-10-25", "EPA", {202403: (0.40, "U")})
    col("2024-10-30", "PIB(av)", {202403: (0.45, "E")})
    col("2024-11-05", "PMIS /\nIPI", {202404: (0.90, "I")})
    col("2024-11-12", "IASS", {202404: (0.95, None)})
    col("2024-11-19", "IMPB", {202404: (0.85, None)})
    if hasta:
        cols = [c for c in cols if c[0] <= hasta]
    return cols


def excel(cols, trims=TRIMS, leyenda=True, hojas=("MIPRED-2024",), etiqueta_fechas="Fecha de elaborabión de MIPred -->") -> bytes:
    wb = Workbook()
    for k, nombre in enumerate(hojas):
        ws = wb.active if k == 0 else wb.create_sheet()
        ws.title = nombre
        if leyenda:
            for r, (cat, texto) in enumerate(LEYENDA, start=1):
                ws.cell(r, 1).fill = FILL[cat]
                ws.cell(r, 2, texto)
        ws.cell(5, 3, "Tasas de variación intertrimestrales del Producto Interior Bruto en Términos de Volumen")
        ws.cell(6, 2, etiqueta_fechas)
        ws.cell(7, 2, "Indicador que se incorpora a MIPred-->")
        ws.cell(8, 1, "Trimestre de la Contabilidad Nacional Trimestral")
        for i, q in enumerate(trims):
            ws.cell(8 + i, 2, q)
        for j, (fecha, etiqueta, estado) in enumerate(cols):
            c = 3 + j
            ws.cell(6, c, datetime.fromisoformat(fecha) if isinstance(fecha, str) else fecha)
            ws.cell(7, c, etiqueta)
            for i, q in enumerate(trims):
                if q in estado:
                    v, cat = estado[q]
                    ws.cell(8 + i, c, v)
                    if cat in FILL:
                        ws.cell(8 + i, c).fill = FILL[cat]
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def todo(contenido: bytes, hoy: date):
    m = n.leer(contenido)
    mk = n.marcas(m)
    return m, mk, n.calcular(m, mk, hoy)


def main() -> None:
    # ------------------------------------------------------------------- utilidades
    ok(n.siglas("PMIS /\nIPI") == ["PMIS", "IPI"] and n.siglas("AFI / PMIS") == ["AFI", "PMIS"] and n.siglas("PIB(av)") == ["PIB(av)"],
       "siglas combinadas de AIReF («PMIS /\\nIPI», «AFI / PMIS», «PIB(av)»)")
    ok(n.con_datos(["AFI", "PMIS"]) == "con los datos de la afiliación a la Seguridad Social (AFI) y del PMI de servicios (PMIS)"
       and n.con_datos(["IASS"]) == "con el dato de la cifra de negocios de los servicios (IASS)",
       "frases con artículo: «con el dato de la…», «con los datos de la… y del…»")
    ok(n.nombre_indicadores(["VGE", "RBT"]) == "Ventas y retribuciones de las grandes empresas (VGE y RBT)"
       and n.nombre_indicadores(["PIB(av)"]) == "Avance del PIB" and n.nombre_indicadores(["XYZ"]) == "XYZ"
       and n.nombre_indicadores(["A<B&C"]) == "A&lt;B&amp;C",
       "nombres para tablas (VGE y RBT juntos, avance sin sigla, sigla desconocida tal cual)")
    ok(n._p(-0.344) == "−0,34" and n._dif(0.0001) == "0,00" and n._dif(0.15) == "+0,15" and n._dif(-0.05) == "−0,05",
       "formato español con signo menos tipográfico")
    ok(n.trim_largo(202604) == "cuarto trimestre de 2026" and n.trim_largo(202601) == "primer trimestre de 2026"
       and n.trim_codigo(202603) == "2026T3" and n._q_sig(202604) == 202701 and n._q_ant(202701) == 202604,
       "nombres y aritmética de trimestres")
    ok(n._ejes_y(0.66, 0.77)[2] == [0.65, 0.7, 0.75, 0.8] and n._ejes_y(0.66, 0.77)[3] == 2
       and n._ejes_y(0.27, 0.96)[2] == [0.2, 0.4, 0.6, 0.8, 1.0] and n._ejes_y(0.27, 0.96)[3] == 1
       and len(n._ejes_y(0.5, 0.5)[2]) >= 2, "ejes con límites redondos y los mismos decimales en todo el eje")

    # ------------------------------------------------------------------- Excel simulado: valores conocidos
    n.AVISOS.clear()
    m, mk, r = todo(excel(escenario()), date(2024, 11, 20))
    ok(m["hoja"] == "MIPRED-2024" and len(m["fechas"]) == 16 and m["trimestres"] == TRIMS, "simulado: hoja, 16 actualizaciones y 8 trimestres")
    ok(m["indicadores"][13] == ["PMIS", "IPI"] and m["indicadores"][5] == ["AFI", "PMIS"] and m["indicadores"][2] == ["VGE", "RBT"],
       "simulado: siglas combinadas leídas como listas")
    esperado = {202304: {"E": 0}, 202401: {"I": 0, "U": 3, "E": 4}, 202402: {"I": 5, "U": 8, "E": 9},
                202403: {"I": 10, "U": 11, "E": 12}, 202404: {"I": 13}}
    ok(n.marcas_logica(m) == esperado, "simulado: marcas deducidas de las fechas de los avances (también el avance del primer día)")
    ok(n.marcas_color(m) == esperado and mk == esperado, "simulado: las marcas de los colores coinciden con las de la lógica")
    ok(r["estado"] == "estimando" and r["trimestre"] == "2024T4" and cerca(r["actual"]["valor"], 0.85)
       and r["actual"]["fecha"] == "2024-11-19" and r["actual"]["indicadores"] == ["IMPB"], "simulado: estimación vigente 0,85 % del 19/11 (IMPB)")
    ok(cerca(r["inicial"]["valor"], 0.90) and cerca(r["anterior"]["valor"], 0.95) and r["n_estimaciones"] == 3
       and cerca(r["trayectoria"][-1]["cambio"], -0.10), "simulado: primera 0,90, anterior 0,95, tres estimaciones, cambio −0,10")
    ok(r["avance_anterior"]["trimestre"] == "2024T3" and cerca(r["avance_anterior"]["valor"], 0.45), "simulado: avance del trimestre anterior (0,45)")
    h = {x["trimestre"]: x for x in r["historial"]}
    ok(list(h) == ["2024T1", "2024T2", "2024T3"], "simulado: historial de tres trimestres (2023T4 sin estimaciones queda fuera)")
    ok(cerca(h["2024T1"]["inicial"]["valor"], 0.30) and cerca(h["2024T1"]["ultima"]["valor"], 0.55) and cerca(h["2024T1"]["avance"]["valor"], 0.60)
       and cerca(h["2024T1"]["dato_actual"], 0.62) and cerca(h["2024T1"]["revision_ine"], 0.02) and h["2024T1"]["n_estimaciones"] == 4,
       "simulado 2024T1: 0,30 / 0,55 / avance 0,60 / dato actual revisado 0,62 / cuatro estimaciones")
    ok(cerca(h["2024T2"]["dif_inicial"], 0.30) and cerca(h["2024T2"]["dif_ultima"], 0.15) and h["2024T2"]["n_estimaciones"] == 4,
       "simulado 2024T2: diferencias +0,30 y +0,15 (la CNTR cuenta como estimación sin cambio)")
    e = r["errores"]
    ok(e["n"] == 3 and cerca(e["mae_ultima"], 0.25 / 3) and cerca(e["mae_inicial"], 0.85 / 3) and cerca(e["sesgo_ultima"], 0.05 / 3)
       and cerca(e["rmse_ultima"], math.sqrt(0.0275 / 3)) and e["max_ultima"]["trimestre"] == "2024T2" and cerca(e["mae_revision_ine"], 0.02 / 3),
       "simulado: errores medios recuperan los valores calculados a mano")
    ok(r["actualizaciones_12m"] == 16 and r["desfase_dias"] == 1 and not n.AVISOS, "simulado: actualizaciones en doce meses, desfase y sin avisos")

    # día de avance: la última columna es el avance del INE y AIReF aún no estima el trimestre siguiente
    m2, mk2, r2 = todo(excel(escenario(hasta="2024-10-30")), date(2024, 10, 31))
    ok(r2["estado"] == "avance" and r2["trimestre"] == "2024T3" and cerca(r2["avance"]["valor"], 0.45)
       and cerca(r2["ultima_mipred"]["valor"], 0.40) and r2["siguiente"] == "2024T4" and len(r2["trayectoria"]) == 2,
       "día de avance: estado «avance», última de MIPred 0,40 frente a 0,45 y trayectoria hasta la última")
    f2 = n.frase(r2)
    ok("El INE publicó el 30/10/2024 el avance del PIB del tercer trimestre de 2024" in f2 and "aún no ha publicado su primera estimación del cuarto trimestre de 2024" in f2
       and "−0,05 puntos respecto al avance" in f2, "día de avance: la frase cuenta el avance y la última estimación")

    # ------------------------------------------------------------------- mutaciones que deben parar
    base = escenario()
    ok(falla(n.leer, b"no es un zip"), "para: el fichero no es un xlsx")
    ok(falla(n.leer, excel(base, hojas=("Hoja1",)), contiene="ninguna hoja MIPRED"), "para: sin hoja MIPRED")
    ok(falla(n.leer, excel(base, etiqueta_fechas="Otra cosa"), contiene="Fecha de elaboración"), "para: sin la fila de fechas")
    mal = list(base); mal[4], mal[5] = mal[5], mal[4]
    ok(falla(n.leer, excel(mal), contiene="desordenadas"), "para: fechas desordenadas")
    rep = list(base); rep[6] = (rep[5][0], rep[6][1], rep[6][2])
    ok(falla(n.leer, excel(rep), contiene="desordenadas o repetidas"), "para: fecha repetida")
    raro = list(base); raro[7] = (raro[7][0], raro[7][1], {**raro[7][2], 202402: ("n.d.", None)})
    ok(falla(n.leer, excel(raro), contiene="no numérico"), "para: valor no numérico")
    lejos = list(base); lejos[7] = (lejos[7][0], lejos[7][1], {**lejos[7][2], 202402: (55.0, None)})
    ok(falla(n.leer, excel(lejos), contiene="fuera de rango"), "para: valor fuera de rango (55 %)")
    ok(falla(n.leer, excel(base, trims=[202301, 202302, 202303, 202304, 202401, 202402, 202404, 202501]), contiene="no consecutivos"),
       "para: trimestres no consecutivos")
    vacia = list(base); vacia[8] = (vacia[8][0], vacia[8][1], {})
    ok(falla(n.leer, excel(vacia), contiene="no trae ningún valor"), "para: actualización sin valores")
    sin_ind = list(base); sin_ind[3] = (sin_ind[3][0], None, sin_ind[3][2])
    ok(falla(n.leer, excel(sin_ind), contiene="no dice qué indicador"), "para: actualización sin indicador")
    corta = escenario()[:6]
    ok(falla(n.leer, excel(corta), contiene="al menos"), "para: menos de diez actualizaciones")
    # colores incoherentes: AIReF marcaría la última de 2024T2 una columna antes
    cu = list(base)
    cu[7] = (cu[7][0], cu[7][1], {**cu[7][2], 202402: (cu[7][2][202402][0], "U")})
    cu[8] = (cu[8][0], cu[8][1], {**cu[8][2], 202402: (cu[8][2][202402][0], None)})
    mm = n.leer(excel(cu))
    ok(falla(n.marcas, mm, contiene="los colores de AIReF marcan"), "para: los colores de AIReF y las fechas de los avances no coinciden")
    dos = list(base); dos[1] = (dos[1][0], dos[1][1], {**dos[1][2], 202401: (0.35, "I")})
    ok(falla(n.marcas, n.leer(excel(dos)), contiene="dos celdas marcadas"), "para: dos celdas marcadas como primera estimación")
    # sin leyenda: sigue con la lógica y avisa
    n.AVISOS.clear()
    ms = n.leer(excel(base, leyenda=False))
    ok(ms["colores"] is None and n.marcas(ms) == esperado and any("leyenda" in a for a in n.AVISOS),
       "sin leyenda de colores: marcas por la lógica y aviso")
    # sigla nueva: aviso y se muestra tal cual
    n.AVISOS.clear()
    nueva = list(base); nueva[14] = (nueva[14][0], "XYZ", nueva[14][2])
    n.leer(excel(nueva))
    ok(any("sigla nueva de AIReF «XYZ»" in a for a in n.AVISOS), "sigla nueva: aviso para completar el glosario")
    # dos hojas: la del año más reciente, con aviso
    n.AVISOS.clear()
    md = n.leer(excel(base, hojas=("MIPRED-2024", "MIPRED-2027")))
    ok(md["hoja"] == "MIPRED-2027" and any("2 hojas MIPRED" in a for a in n.AVISOS), "dos hojas MIPRED: usa la más reciente y avisa")
    # desfase
    n.AVISOS.clear()
    ok(falla(n.calcular, m, mk, date(2024, 11, 19).fromordinal(date(2024, 11, 19).toordinal() + 36), contiene="días sin datos nuevos"),
       "para: más de 35 días sin actualización de MIPred")
    n.calcular(m, mk, date.fromordinal(date(2024, 11, 19).toordinal() + 25))
    ok(any("25 días" in a for a in n.AVISOS), "aviso: más de 21 días sin actualización")
    ok(falla(n.calcular, m, mk, date(2024, 11, 10), contiene="posterior a hoy"), "para: actualización con fecha futura")

    # ------------------------------------------------------------------- Excel real de AIReF (20/11/2026)
    n.AVISOS.clear()
    contenido = FIJO.read_bytes()
    mr = n.leer(contenido)
    mkr = n.marcas(mr)
    rr = n.calcular(mr, mkr, HOY)
    ok(mr["hoja"] == "MIPRED-2024" and len(mr["fechas"]) == 225 and mr["fechas"][0] == date(2024, 1, 30) and mr["fechas"][-1] == date(2026, 11, 20)
       and mr["trimestres"][0] == 201701 and mr["trimestres"][-1] == 202701, "real: hoja MIPRED-2024, 225 actualizaciones del 30/01/2024 al 20/11/2026")
    ok(mr["colores"] is not None and n.marcas_logica(mr) == n.marcas_color(mr), "real: las marcas de los colores de AIReF (tema) coinciden con la lógica")
    ok(rr["estado"] == "estimando" and rr["trimestre"] == "2026T4" and cerca(rr["actual"]["valor"], 0.769842, 1e-6)
       and rr["actual"]["indicadores"] == ["IASS"], "real: 2026T4, 0,769842 % el 20/11/2026 con IASS")
    ok(cerca(rr["inicial"]["valor"], 0.660181, 1e-6) and rr["inicial"]["fecha"] == "2026-11-04" and rr["n_estimaciones"] == 6
       and cerca(rr["anterior"]["valor"], 0.747313, 1e-6), "real: primera 0,660181 el 04/11 (PMIS), seis estimaciones, anterior 0,747313")
    ok(rr["avance_anterior"]["trimestre"] == "2026T3" and cerca(rr["avance_anterior"]["valor"], 0.634718, 1e-6)
       and rr["avance_anterior"]["fecha"] == "2026-10-30", "real: avance del INE de 2026T3, 0,634718 el 30/10/2026")
    hr = {x["trimestre"]: x for x in rr["historial"]}
    ok(len(hr) == 11 and list(hr)[0] == "2024T1" and list(hr)[-1] == "2026T3", "real: historial de 11 trimestres (2024T1 a 2026T3)")
    ok(hr["2024T1"]["inicial"]["fecha"] == "2024-01-30" and hr["2024T1"]["ultima"]["fecha"] == "2024-04-26"
       and hr["2024T1"]["avance"]["fecha"] == "2024-04-30" and cerca(hr["2024T1"]["avance"]["valor"], 0.7281, 1e-4),
       "real 2024T1: primera el 30/01, última el 26/04 y avance el 30/04 (0,7281)")
    ok(cerca(hr["2026T1"]["ultima"]["valor"], 0.269, 1e-3) and cerca(hr["2026T1"]["avance"]["valor"], 0.6139, 1e-4)
       and rr["errores"]["max_ultima"]["trimestre"] == "2026T1", "real: la mayor diferencia de la última es la de 2026T1 (0,269 frente a 0,6139)")
    ok(rr["actualizaciones_12m"] == 82 and rr["desfase_dias"] == 9 and not n.AVISOS, "real: 82 actualizaciones en doce meses, 9 días de desfase, sin avisos")

    # control 1: pandas lee el mismo bloque de números
    df = pd.read_excel(FIJO, sheet_name="MIPRED-2024", header=None)
    bloque = df.iloc[7:48, 2:227]
    iguales = all((pd.isna(bloque.iat[i, j]) and mr["valores"][q][j] is None) or
                  (not pd.isna(bloque.iat[i, j]) and mr["valores"][q][j] is not None and abs(float(bloque.iat[i, j]) - mr["valores"][q][j]) < 1e-12)
                  for i, q in enumerate(mr["trimestres"]) for j in range(225))
    ok(bloque.shape == (41, 225) and iguales, "control con pandas: los 41 × 225 valores leídos coinciden con read_excel")
    ok([pd.Timestamp(x).date() for x in df.iloc[5, 2:227]] == mr["fechas"], "control con pandas: las 225 fechas coinciden")
    # control 2: numpy recalcula los errores desde los valores de las marcas
    I = np.array([mr["valores"][q][mkr[q]["I"]] for q in mr["trimestres"] if all(k in mkr.get(q, {}) for k in "IUE")])
    U = np.array([mr["valores"][q][mkr[q]["U"]] for q in mr["trimestres"] if all(k in mkr.get(q, {}) for k in "IUE")])
    E = np.array([mr["valores"][q][mkr[q]["E"]] for q in mr["trimestres"] if all(k in mkr.get(q, {}) for k in "IUE")])
    er = rr["errores"]
    ok(len(E) == 11 and cerca(er["mae_ultima"], float(np.mean(np.abs(U - E))), 1e-12) and cerca(er["rmse_ultima"], float(np.sqrt(np.mean((U - E) ** 2))), 1e-12)
       and cerca(er["sesgo_ultima"], float(np.mean(U - E)), 1e-12) and cerca(er["mae_inicial"], float(np.mean(np.abs(I - E))), 1e-12),
       f"control con numpy: error medio absoluto {er['mae_ultima']:.4f}, raíz del cuadrático {er['rmse_ultima']:.4f}, sesgo {er['sesgo_ultima']:.4f}")

    # ------------------------------------------------------------------- textos
    huella = n.huella(mr)
    fichero = {"url": "https://www.airef.es/wp-content/uploads/2026/11/MIPRED/Datos_MIPred-20261120.xlsx", "nombre": "Datos_MIPred-20261120.xlsx",
               "fecha": "2026-11-20", "pagina": n.PAGINA_AIREF, "ultima_modificacion": None}
    frag = n.fragmento(rr, huella, "2026-11-29", "2026-11-29", fichero)
    ok(frag.startswith(f"<!-- nowcast:inicio {huella} -->") and frag.endswith("<!-- nowcast:fin -->")
       and frag.count("nowcast:inicio") == 1 and frag.count("nowcast:fin") == 1 and "$" not in frag, "fragmento: marcas únicas con la huella y sin «$»")
    ok("AIReF estima que el PIB de España crece un <strong>0,77 %</strong> en el cuarto trimestre de 2026" in frag and "(0,8 % con un decimal)" in frag
       and "con el dato de la cifra de negocios de los servicios (IASS)" in frag and "Es la sexta estimación del trimestre" in frag,
       "fragmento: estimación atribuida a AIReF, con un decimal, el dato que incorpora y el número de estimación")
    ok("Origen de los datos: Autoridad Independiente de Responsabilidad Fiscal" in frag and "Excel del 20/11/2026" in frag
       and "AIReF no participa en esta página, ni la patrocina ni la respalda" in frag and n.AVISO_LEGAL in frag,
       "fragmento: origen, fecha de actualización del fichero, sin respaldo de AIReF y enlace al aviso legal (condiciones de reutilización)")
    ok("no es asesoramiento financiero ni recomendación de inversión" in frag and "Lectura histórica, sin predicción" in frag
       and "no dicen cuánto se desviará la estimación esta vez" in frag, "fragmento: sin asesoramiento y sin predicción")
    prohibido = re.findall(r"\b(crecerá|se moverá|subirá|bajará|recomendamos|compre|venda|oportunidad)\b", re.sub(r"<[^>]+>", " ", frag), re.I)
    ok(not prohibido, f"fragmento: sin verbos de predicción ni de recomendación propios ({prohibido})")
    ok("0,19 puntos" in frag and "0,11 puntos" in frag and "−0,34 puntos (por debajo del avance), en el primer trimestre de 2026" in frag,
       "fragmento: historial con los errores medios y la mayor diferencia")
    ok(frag.count("<tr>") == 1 + 6 + 1 + 11 + 1 + 3, "fragmento: tablas de la evolución (6), del historial (11) y de errores (3)")
    ok(all(s in frag for s in n.INDICADORES) and "(S&amp;P Global)" in frag and not re.search(r"&(?!amp;|#\d+;|[a-z]+;)", frag),
       "fragmento: glosario con todas las siglas y sin «&» sin escapar (WordPress no tiene nada que cambiar al guardar)")
    ld = n.ld_wp("2026-11-29")
    datos_ld = json.loads(ld.split(">", 1)[1].rsplit("<", 1)[0])
    ok(datos_ld["@type"] == "Dataset" and datos_ld["url"] == n.PAGINA_WP and "AIReF" in datos_ld["creditText"], "JSON-LD válido, con la página y el crédito")

    # ------------------------------------------------------------------- gráficos
    g1 = n.grafico_trayectoria(rr["trayectoria"], "cuarto trimestre de 2026")
    g2 = n.grafico_historial(rr["historial"])
    for nombre, g in (("evolución", g1), ("historial", g2)):
        try:
            ET.fromstring(g)
            bien = True
        except ET.ParseError:
            bien = False
        ok(bien and 'role="img"' in g and "aria-label=" in g and "<title>" in g, f"gráfico de {nombre}: SVG bien formado, accesible y con títulos al pasar")
        ok(set(re.findall(r'class="([^"]+)"', g)) <= {"nc-ej", "nc-ley", "nc-fin"} and ".ej{" not in g,
           f"gráfico de {nombre}: clases con prefijo propio (el estilo de un SVG en línea vale para toda la página)")
    ok(g1.count('r="4.5"') == 6 and "0,77 %" in g1, "gráfico de evolución: un punto por estimación y el último valor rotulado")
    ok(g2.count(f'fill="{n.NARANJA}"') == 11 + 2 and g2.count(f'fill="{n.AGUA}"') == 11 + 2, "gráfico de historial: 11 avances y 11 primeras (más leyenda y etiqueta)")
    ok(n.grafico_trayectoria(rr["trayectoria"][:1], "x") == "" and n.grafico_historial(rr["historial"][:1]) == "", "gráficos vacíos con menos de dos puntos")

    # ------------------------------------------------------------------- huella y escritura
    ok(n.huella(mr) == n.huella(n.leer(contenido)), "huella estable con el mismo fichero")
    otra = n.leer(excel(base))
    otra2 = n.leer(excel(base[:-1] + [(base[-1][0], base[-1][1], {**base[-1][2], 202404: (0.86, None)})]))
    ok(n.huella(otra) != n.huella(otra2), "la huella cambia si cambia un valor")
    with tempfile.TemporaryDirectory() as tmp:
        sal = Path(tmp) / "nowcast"
        ok(n.escribir(mr, mkr, rr, fichero, HOY, sal) is True, "escritura: primera pasada con datos nuevos")
        frag_disco = (sal / "fragmento-wp.html").read_text(encoding="utf-8")
        ok('<script type="application/ld+json">' in frag_disco and frag_disco.endswith("<!-- nowcast:fin -->"), "escritura: JSON-LD dentro de las marcas")
        ok(n.escribir(mr, mkr, rr, fichero, HOY, sal) is False, "escritura: segunda pasada sin cambios no reescribe")
        js = json.loads((sal / "datos" / "ultima.json").read_text(encoding="utf-8"))
        ok(js["version"] == n.VERSION and js["huella"] == huella and js["trimestre"] == "2026T4" and js["fichero"]["fecha"] == "2026-11-20"
           and "Origen de los datos" in js["fuente"], "ultima.json: versión, huella, trimestre, fichero de AIReF y origen")
        tri = list(csv_lineas(sal / "datos" / "trimestres.csv"))
        est = list(csv_lineas(sal / "datos" / "estimaciones.csv"))
        ok(len(tri) == 12 and tri[1][0] == "2024T1" and tri[-1][0] == "2026T3", "trimestres.csv: once trimestres")
        tipos = {f[4] for f in est[1:]}
        ok(tipos == set(n.TIPOS.values()) and all(f[5] == "Datos_MIPred-20261120.xlsx" and f[7] == n.ORIGEN for f in est[1:]),
           "estimaciones.csv: los cuatro tipos, el fichero de AIReF y el origen en cada fila")
        cuenta = sum(1 for f in est[1:] if f[2] == "2026T4")
        ok(cuenta == 6 and sum(1 for f in est[1:] if f[4] == n.TIPOS["E"]) == 11, "estimaciones.csv: seis de 2026T4 y once avances")
        (sal / "index.html").unlink()
        ok(n.escribir(mr, mkr, rr, fichero, HOY, sal) is False and (sal / "index.html").exists(), "escritura: rehace lo que falta sin cambiar la huella")

    # ------------------------------------------------------------------- descarga simulada y certificado
    html_es = ('<a href="/wp-content/uploads/2026/11/MIPRED/Datos_MIPred-20261104.xlsx">viejo</a>'
               '<a href="https://www.airef.es/wp-content/uploads/2026/11/MIPRED/Datos_MIPred-20261120.xlsx">Excel evolución MIPred</a>')
    ok(n.enlace_excel(html_es) == ("https://www.airef.es/wp-content/uploads/2026/11/MIPRED/Datos_MIPred-20261120.xlsx", date(2026, 11, 20))
       and n.enlace_excel("<a href='/x.pdf'>pdf</a>") is None, "enlace: el Excel más reciente por la fecha del nombre; ninguno si no hay")
    ok(n.enlace_excel("<a href='/wp-content/uploads/2026/11/MIPRED/Datos_MIPred-20261104.xlsx'>x</a>")[0].startswith("https://www.airef.es/wp-content/"),
       "enlace relativo convertido en absoluto")
    ca = n.paquete_ca()
    ok(Path(ca).exists() and "MIIG1jCCBL6gAwIBAgIQNMarBE42mRJRyCULbJTWwDANBgkqhkiG9w0BAQsFADA7" in Path(ca).read_text(encoding="utf-8"),
       "certificados: certifi más el intermedio de la FNMT comprobado")
    with tempfile.TemporaryDirectory() as tmp:
        malo = Path(tmp) / "fnmt.pem"
        texto = n.PEM.read_text(encoding="ascii")
        lineas = texto.splitlines()
        lineas[5] = lineas[5][:10] + ("A" if lineas[5][10] != "A" else "B") + lineas[5][11:]
        malo.write_text("\n".join(lineas) + "\n", encoding="ascii")
        guardado = n.PEM
        n.PEM = malo
        try:
            ok(falla(n.paquete_ca, contiene="no es el intermedio comprobado"), "para: intermedio de la FNMT manipulado (huella distinta)")
        finally:
            n.PEM = guardado

    class Resp:
        def __init__(self, estado=200, texto="", contenido=b"", cab=None):
            self.status_code, self.text, self.content, self.headers = estado, texto, contenido, cab or {}

    llamadas = []
    real_get = n.requests.get

    def falso_ok(url, **kw):
        llamadas.append((url, kw.get("verify")))
        if url == n.PAGINA_AIREF:
            return Resp(texto=html_es)
        if url.endswith("Datos_MIPred-20261120.xlsx"):
            return Resp(contenido=contenido, cab={"last-modified": "Fri, 20 Nov 2026 11:07:39 GMT"})
        return Resp(404)

    def falso_en(url, **kw):
        if url == n.PAGINA_AIREF:
            return Resp(404)
        if url == n.PAGINA_AIREF_EN:
            return Resp(texto=html_es)
        return falso_ok(url, **kw)

    def falso_tls(url, **kw):
        raise requests.exceptions.SSLError("certificate verify failed: unable to get local issuer certificate")

    def falso_sin_enlace(url, **kw):
        return Resp(texto="<html>sin enlaces</html>")

    try:
        n.requests.get = falso_ok
        n.AVISOS.clear()
        cont, fich = n.descargar(esperas=[], dormir=lambda s: None)
        ok(cont == contenido and fich["fecha"] == "2026-11-20" and fich["ultima_modificacion"].startswith("Fri, 20 Nov")
           and all(v == ca for _, v in llamadas) and not n.AVISOS, "descarga simulada: página, enlace y Excel, siempre con el paquete de certificados")
        n.requests.get = falso_en
        n.AVISOS.clear()
        cont, fich = n.descargar(esperas=[], dormir=lambda s: None)
        ok(fich["pagina"] == n.PAGINA_AIREF_EN and any("página en inglés" in a for a in n.AVISOS), "descarga simulada: si falla la página en castellano, la inglesa con aviso")
        n.requests.get = falso_tls
        ok(falla(n.descargar, [], lambda s: None, contiene="TLS"), "para: error de certificado (TLS), sin reintentos ni verificación desactivada")
        n.requests.get = falso_sin_enlace
        ok(falla(n.descargar, [], lambda s: None, contiene="no se encontró el Excel"), "para: ninguna página enlaza el Excel")
    finally:
        n.requests.get = real_get

    # ------------------------------------------------------------------- línea de órdenes
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run([sys.executable, str(AQUI / "nowcast.py"), "--salida", str(Path(tmp) / "nc"), "--local", str(FIJO), "--fecha", "2026-11-29"],
                           capture_output=True, text=True, check=False)
        ok(r.returncode == 0 and "Nowcast 2026T4 (estimando): 0.7698 % el 2026-11-20 (IASS), 6 estimaciones; historial de 11 trimestres" in r.stdout
           and "Datos nuevos." in r.stdout, "línea de órdenes con --local")
        r = subprocess.run([sys.executable, str(AQUI / "nowcast.py"), "--salida", str(Path(tmp) / "nc"), "--local", str(FIJO), "--fecha", "2026-11-29"],
                           capture_output=True, text=True, check=False)
        ok(r.returncode == 0 and "Sin cambios." in r.stdout, "línea de órdenes: segunda pasada sin cambios")
        copia = Path(tmp) / "otro.xlsx"
        shutil.copy(FIJO, copia)
        r = subprocess.run([sys.executable, str(AQUI / "nowcast.py"), "--salida", str(Path(tmp) / "nc2"), "--local", str(copia)],
                           capture_output=True, text=True, check=False)
        ok(r.returncode == 1 and "::error::nowcast:" in r.stdout, "fichero con otro nombre: sale con 1 y un error (incidencia en el servidor)")
        r = subprocess.run([sys.executable, str(AQUI / "nowcast.py"), "--salida", str(Path(tmp) / "nc3"), "--local", str(FIJO), "--fecha", "2027-02-01"],
                           capture_output=True, text=True, check=False)
        ok(r.returncode == 1 and "días sin datos nuevos" in r.stdout, "fecha muy posterior: sale con 1 (AIReF sin actualizar)")

    if FALLOS:
        print(f"{len(FALLOS)} de {N} comprobaciones fallan.")
        sys.exit(1)
    print(f"Todas las comprobaciones pasan ({N}).")


def csv_lineas(ruta: Path):
    import csv
    with ruta.open(encoding="utf-8", newline="") as f:
        yield from csv.reader(f)


if __name__ == "__main__":
    main()
