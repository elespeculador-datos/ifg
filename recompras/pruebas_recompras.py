"""Comprobaciones sin red del lector de filas de recompras (fase 0). Los textos simulados reproducen la
maquetación real (pdftotext -layout) de los informes semanales leídos el 18/11/2026 en la CNMV, con las
cifras recortadas a unas pocas filas; los totales de control son los que declaran los propios documentos."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import filas  # noqa: E402

FALLOS = []
TOTAL = 0


def ok(cond, texto):
    global TOTAL
    TOTAL += 1
    if not cond:
        FALLOS.append(texto)
        print("FALLA:", texto)


# Estilo español, fecha y ticker pegados con un solo espacio, anexo detrás (maqueta Repsol).
REPSOL = """
                                           Centro de      Número de          Precio
          Fecha       Valor   Operación
                                          negociación      acciones        (€/acción)
       11/11/2026 REP.MC       Compra       XMAD           763.405          29,3857
       11/11/2026 REP.MC       Compra        CEUX           151.098         29,3306
       12/11/2026 REP.MC       Compra       XMAD            766.917         29,7240
Se acompaña como anexo información detallada sobre cada una de las operaciones
realizadas durante el período indicado.
                                                                   ANEXO
  Detalle de las operaciones de compra de acciones propias realizadas durante el período
11/11/2026                 REP.MC                     Compra                      CEUX                       1.500                  29,3900
11/11/2026                 REP.MC                     Compra                      XMAD                       1.500                  29,4000
"""

# Estilo inglés: fecha 09-Nov-26, miles con coma, símbolo de moneda delante del precio (maqueta IAG).
IAG = """
                                         Número total de        Precio medio diario
     Fecha            Mercado
                                       acciones adquiridas          (£/€ acción)
   09-Nov-26            LON                  391,656                  £ 4.448
   09-Nov-26            MAD                  458,514                  € 5.340
   10-Nov-26            MAD                  54,513                   € 5.434
Se acompaña a este anuncio un desglose completo de las operaciones individuales
                                   Anexo
     International Consolidated Airlines Group, S.A.   09/11/2026                08:01:00           ES0177542018        XLON    1,200   4.45
"""

# Instrumento delante de la fecha, importe en euros como tercera cifra, centro al final; TOTAL (maqueta CaixaBank).
CAIXABANK = """
    Instrumento                                    Número de    Precio medio      Importe       Centro de
                            Fecha      Operación
     Financiero                                     acciones    ponderado (€)   Compras (€)    negociación
        CABK              30/10/2026    Compra        102.099         11,2048      1.143.996     XMAD
        CABK              30/10/2026    Compra         55.190         11,2040        618.349     CEUX
        CABK              03/11/2026    Compra          9.964         11,1971        111.568     TQEX
                                        TOTAL         167.253         11,2041      1.873.913
Se acompaña como Anexo información detallada sobre cada una de las operaciones realizadas
                          ANEXO
            30/10/2026    09:00:21      CABK        Compra        CEUX          391       11,0000
"""

# Centro de negociación en texto largo, precio con dos decimales, total sin fecha (maqueta Ferrovial).
FERROVIAL = """
                                                                     Número de acciones        Precio medio
     Fecha         Valor           Centro de negociación
                                                                        adquiridas             ponderado (€)
   06/11/2026      FER      Centros de negociación estadounidenses         55.000                  52,64
   09/11/2026      FER      Centros de negociación estadounidenses         55.000                  54,33
     Total                                                                110,000                  53.49
"""

# Precio con tres decimales e intermediario con espacios al final de la fila (maqueta ACS).
ACS = """
    Fecha          Valor    Centro de negociación Número de acciones                    Intermediario
  10/11/2026      ACS.MA           AQEU                 4.218             89,648      SOCIETE GENERALE
  10/11/2026      ACS.MA           CEUX                22.979             89,656      SOCIETE GENERALE
Se acompaña como anexo información detallada sobre cada una de las operaciones realizadas durante el
   10/11/2026              CEUX                 27                   90,000        10/11/2026          XMAD                 11                  89,900
"""

# Sin tabla resumen antes del anexo: se lee todo y se descartan las filas con hora.
SOLO_ANEXO = """
Se acompaña como anexo información detallada.
                                               ANEXO
       09/11/2026           09:00:12            XMAD                682             26,8900
       09/11/2026                               XMAD             59.368             26,8442
       09/11/2026                               CEUX             40.196             26,8747
"""

VENTA = "   12/11/2026      XYZ      Venta        XMAD            1.000          10,50\n"

# --- Lectura de filas -------------------------------------------------------------------------------------
f = filas.leer_filas(REPSOL)
ok(len(f) == 3, "Repsol: tres filas del resumen diario, ninguna del anexo")
ok(f[0]["fecha"] == "2026-11-11" and f[0]["centro"] == "XMAD" and f[0]["acciones"] == 763405, "Repsol: fecha, centro y acciones")
ok(abs(f[0]["precio"] - 29.3857) < 1e-9 and f[0]["moneda"] == "EUR" and f[0]["operacion"] == "compra", "Repsol: precio, moneda y operación")
ok(not any(x["detalle"] for x in f), "Repsol: el resumen diario no lleva hora")
todas = filas.leer_filas(REPSOL, solo_primera_tabla=False)
ok(len(todas) == 5 and todas[-1]["acciones"] == 1500, "Repsol: con solo_primera_tabla=False entran también las filas del anexo")

f = filas.leer_filas(IAG)
ok(len(f) == 3, "IAG: tres filas, el anexo queda fuera")
ok(f[0]["fecha"] == "2026-11-09" and f[0]["centro"] == "XLON" and f[0]["acciones"] == 391656, "IAG: fecha inglesa, LON -> XLON, miles con coma")
ok(abs(f[0]["precio"] - 4.448) < 1e-9 and f[0]["moneda"] == "GBP", "IAG: precio 4.448 en libras (punto decimal, no miles)")
ok(f[1]["centro"] == "XMAD" and f[1]["moneda"] == "EUR" and abs(f[1]["precio"] - 5.34) < 1e-9, "IAG: fila en euros de Madrid")

f = filas.leer_filas(CAIXABANK)
ok(len(f) == 3, "CaixaBank: tres filas; la línea TOTAL (sin fecha) no cuenta")
ok(f[0]["acciones"] == 102099 and abs(f[0]["precio"] - 11.2048) < 1e-9 and f[0]["centro"] == "XMAD", "CaixaBank: acciones y precio son la primera y la segunda cifra, el importe se ignora")
ok(f[2]["centro"] == "TQEX" and f[2]["fecha"] == "2026-11-03", "CaixaBank: centro al final de la fila")

f = filas.leer_filas(FERROVIAL)
ok(len(f) == 2 and all(x["centro"] == "EEUU" for x in f), "Ferrovial: centro en texto largo -> EEUU")
ok(f[0]["acciones"] == 55000 and abs(f[0]["precio"] - 52.64) < 1e-9, "Ferrovial: cifras con el centro en texto por medio")

f = filas.leer_filas(ACS)
ok(len(f) == 2 and f[0]["acciones"] == 4218 and abs(f[0]["precio"] - 89.648) < 1e-9, "ACS: precio con tres decimales (89,648 es precio, no miles)")

f = filas.leer_filas(SOLO_ANEXO)
ok(len(f) == 2 and all(not x["detalle"] for x in f), "Sin tabla resumen: se lee todo y se descartan las filas con hora")
ok(filas.leer_filas(SOLO_ANEXO, solo_primera_tabla=False)[0]["detalle"], "La fila con hora se marca como detalle")

f = filas.leer_filas(VENTA)
ok(len(f) == 1 and f[0]["operacion"] == "venta", "Operación de venta reconocida")
ok(filas.leer_filas("Texto sin filas 12/11/2026 y sin centro 1.000 10,50\n") == [], "Fecha sin centro de negociación no es fila")
ok(filas.leer_filas("   12/11/2026   XMAD   solo una cifra 1.000\n") == [], "Fila con una sola cifra se descarta")
ok(filas.leer_filas("   31/13/2026   XMAD   1.000   10,50\n") == [], "Fecha imposible se descarta")

# --- Números -----------------------------------------------------------------------------------------------
ok(filas._numero("763.405") == 763405 and abs(filas._numero("29,3857") - 29.3857) < 1e-9, "Números en español")
ok(filas._numero("391,656", "en") == 391656 and abs(filas._numero("4.448", "en") - 4.448) < 1e-9, "Números en inglés")
ok(abs(filas._numero("1.143.996,50") - 1143996.5) < 1e-9, "Miles y decimales en español")

# --- Resumen y totales de control --------------------------------------------------------------------------
r = filas.resumen(filas.leer_filas(CAIXABANK))
ok(r["acciones"] == 167253 == filas.totales_declarados(CAIXABANK)[0], "CaixaBank: la suma coincide con el TOTAL declarado")
ok(abs(r["precio_medio"]["EUR"] - 11.2041) < 5e-4, "CaixaBank: precio medio ponderado coincide con el declarado (11,2041)")
ok(r["desde"] == "2026-10-30" and r["hasta"] == "2026-11-03" and r["dias"] == 2 and r["centros"] == ["CEUX", "TQEX", "XMAD"], "CaixaBank: fechas, días y centros")

r = filas.resumen(filas.leer_filas(FERROVIAL))
ok(r["acciones"] == 110000 == filas.totales_declarados(FERROVIAL)[0], "Ferrovial: suma = Total declarado (110,000 en estilo inglés)")
ok(abs(r["precio_medio"]["EUR"] - 53.485) < 1e-6, "Ferrovial: precio medio ponderado 53,485 (el documento redondea a 53.49)")

r = filas.resumen(filas.leer_filas(IAG))
ok(r["acciones"] == 904683 and set(r["precio_medio"]) == {"EUR", "GBP"}, "IAG: un precio medio por moneda")
ok(abs(r["precio_medio"]["GBP"] - 4.448) < 1e-9, "IAG: medio en libras con una sola fila")
esperado_eur = (458514 * 5.340 + 54513 * 5.434) / (458514 + 54513)
ok(abs(r["precio_medio"]["EUR"] - round(esperado_eur, 4)) < 1e-9, "IAG: medio ponderado en euros")

r = filas.resumen(filas.leer_filas(VENTA))
ok(r["filas"] == 0 and r["acciones"] == 0 and r["desde"] is None, "El resumen solo cuenta compras; sin compras, vacío")

# Caso de control frente a una librería de referencia: media ponderada con numpy.
try:
    import numpy as np
    fr = filas.leer_filas(REPSOL)
    ref = float(np.average([x["precio"] for x in fr], weights=[x["acciones"] for x in fr]))
    ok(abs(filas.resumen(fr)["precio_medio"]["EUR"] - round(ref, 4)) < 1e-9, "Control: media ponderada igual que numpy.average")
except ImportError:
    print("aviso: numpy no disponible, control de referencia omitido")

ok(filas.totales_declarados("Total…        3.305.308\n") == [3305308], "Total con puntos suspensivos (Sabadell)")
ok(filas.totales_declarados("TOTAL:   492.309 acciones Precio Medio 26,70\n") == [492309], "TOTAL: con dos puntos (Cellnex)")
ok(filas.totales_declarados("sin totales\n") == [], "Sin línea Total")

# =========================================================================== Colector (fase 1): recompras.py
import json
import tempfile
from datetime import date, timedelta
from pathlib import Path

import recompras  # noqa: E402

HOY = date(2026, 11, 19)

# --- Acumulado del programa según el texto ----------------------------------------------------------------
SABADELL_TXT = """El importe monetario total de las acciones compradas bajo el Programa de Recompra asciende a 313.703.878,75 euros, lo que representa
aproximadamente, el 94,77% del importe monetario máximo del Programa de Recompra, quedando por tanto pendiente de ejecución aproximadamente el 5,23%.
El número total de acciones compradas bajo el actual Programa de Recompra asciende
a 87.683.998 acciones (que representan el 1,84% del capital social actual)."""
pr = recompras.resumen_programa(SABADELL_TXT)
ok(pr["pct_programa"] == 94.77 and pr["importe_programa_eur"] == 313703878.75, "Programa: porcentaje e importe (Sabadell)")
ok(pr["acciones_programa"] == 87683998 and pr["pct_capital"] == 1.84 and pr["finalizado"] is False, "Programa: acciones acumuladas y % del capital (Sabadell)")

BBVA_TXT = "El importe monetario de las acciones compradas hasta la fecha como consecuencia de la\nejecución del Segundo Tramo asciende a 336.983.018,88 euros, que representa,\naproximadamente, el 33,70% del importe monetario máximo del Segundo Tramo."
pr = recompras.resumen_programa(BBVA_TXT)
ok(pr["pct_programa"] == 33.7 and pr["importe_programa_eur"] == 336983018.88 and pr["acciones_programa"] is None, "Programa: BBVA (sin acciones acumuladas)")

CAIXA_TXT = "el número total de acciones adquiridas en el marco del programa de recompras asciende a 29.476.674 que representan un importe de 358.741.361 euros equivalente\n al 71,75 % del importe monetario máximo."
pr = recompras.resumen_programa(CAIXA_TXT)
ok(pr["pct_programa"] == 71.75 and pr["importe_programa_eur"] == 358741361.0 and pr["acciones_programa"] == 29476674, "Programa: CaixaBank (asciende a N que representan un importe de X euros)")

CELLNEX_TXT = "el Programa de Recompra\nha finalizado al haberse alcanzado el importe máximo de 200 millones de euros.\nEn el marco de la ejecución del Programa de Recompra se han adquirido un total de 7.861.372\nacciones propias, que representan el 1,18% del capital social de Cellnex."
pr = recompras.resumen_programa(CELLNEX_TXT)
ok(pr["finalizado"] is True and pr["pct_programa"] == 100.0 and pr["acciones_programa"] == 7861372 and pr["pct_capital"] == 1.18, "Programa: Cellnex terminado al alcanzar el importe máximo")
ok(pr["importe_programa_eur"] is None, "Programa: «200 millones de euros» no se toma como importe (va en millones, no en cifra)")
pr = recompras.resumen_programa("Texto sin cifras del programa.")
ok(all(v is None for k, v in pr.items() if k != "finalizado") and pr["finalizado"] is False, "Programa: sin datos -> None")

# --- Documentos de la página del comunicado -----------------------------------------------------------------
PAGINA = """<a href="/portal/home.aspx">Inicio</a> <a href="https://www.cnmv.es/webservices/verdocumento/ver?t=%7baaa%7d">Informe</a>
<a href="/webservices/verdocumento/ver?t=%7bbbb%7d&amp;x=1">Anexo</a> <a href="/DocPortal/Aviso.pdf">Aviso legal</a>
<a href="https://www.cnmv.es/webservices/verdocumento/ver?t=%7baaa%7d">Informe otra vez</a>"""
docs = recompras.enlaces_documentos(PAGINA)
ok(docs == ["https://www.cnmv.es/webservices/verdocumento/ver?t=%7baaa%7d", "https://www.cnmv.es/webservices/verdocumento/ver?t=%7bbbb%7d&x=1"],
   "Documentos: solo verdocumento, absolutos, sin repetir, entidades HTML deshechas")
ok(recompras.texto_pdf(b"no es un pdf") == "", "texto_pdf: lo que no es PDF devuelve cadena vacía")

# --- Análisis de un informe y registro ----------------------------------------------------------------------
a = recompras.analizar(CAIXABANK)
ok(a["coincide"] is True and a["resumen"]["acciones"] == 167253 and a["programa"]["pct_programa"] is None, "analizar: filas, coincidencia y programa")
a = recompras.analizar(CAIXABANK.replace("TOTAL         167.253", "TOTAL         167.999"))
ok(a["coincide"] is False, "analizar: la suma no coincide con un total declarado distinto")
ok(recompras.analizar(REPSOL)["coincide"] is None, "analizar: sin total declarado, coincide es None")

listado_fila = {"nreg": "43525", "fecha": "2026-11-06T08:59:25", "isin": "ES0140609019", "empresa": "CaixaBank", "texto": "La Sociedad remite información",
                "enlace": "https://www.cnmv.es/portal/otra-informacion-relevante/Resultado-OIR.aspx?nreg=43525", "caja": "recompras"}
recompras.AVISOS.clear()
inf, ops = recompras.informe_desde_textos(listado_fila, [("u1", "sin nada"), ("u2", CAIXABANK + SABADELL_TXT)], HOY)
ok(inf["estado"] == "leido" and inf["documento"] == "u2" and inf["filas"] == 3 and inf["acciones"] == 167253, "Informe: se elige el documento con filas")
ok(abs(float(inf["importe_estimado_eur"]) - (102099 * 11.2048 + 55190 * 11.2040 + 9964 * 11.1971)) < 0.01, "Informe: importe estimado = suma de acciones × precio")
ok(inf["coincide"] == 1 and inf["total_declarado"] == 167253 and inf["pct_programa"] == 94.77 and inf["leido"] == "2026-11-19", "Informe: total declarado, coincidencia, programa y fecha de lectura")
ok(len(ops) == 3 and ops[0]["nreg"] == "43525" and ops[0]["centro"] == "XMAD" and ops[0]["acciones"] == 102099, "Informe: operaciones diarias con nreg y centro")
inf, ops = recompras.informe_desde_textos(listado_fila, [("u1", BBVA_TXT)], HOY)
ok(inf["estado"] == "sin_filas" and inf["pct_programa"] == 33.7 and ops == [], "Informe sin tabla legible: estado sin_filas con el acumulado del texto (BBVA)")
inf, ops = recompras.informe_desde_textos(listado_fila, [], HOY)
ok(inf["estado"] == "sin_texto" and ops == [], "Informe sin documentos: sin_texto")
inf, _ = recompras.informe_desde_textos(listado_fila, [("u", CAIXABANK.replace("TOTAL         167.253", "TOTAL         167.999"))], HOY)
ok(inf["coincide"] == 0 and any("no coincide" in x for x in recompras.AVISOS), "Informe que no coincide: marcado y aviso")

# --- Pendientes y reintentos --------------------------------------------------------------------------------
listado = [{"nreg": "3", "fecha": "2026-11-18"}, {"nreg": "2", "fecha": "2026-11-17"}, {"nreg": "1", "fecha": "2026-11-16"}]
informes = [{"nreg": "1", "estado": "leido", "intentos": "1", "lector": recompras.LECTOR}, {"nreg": "2", "estado": "error", "intentos": "1"}]
ok([r["nreg"] for r in recompras.pendientes(listado, informes)] == ["3", "2"], "Pendientes: los nuevos y los errores con intentos por debajo del máximo")
informes[1]["intentos"] = str(recompras.INTENTOS_MAX)
ok([r["nreg"] for r in recompras.pendientes(listado, informes)] == ["3"], "Pendientes: un error agotado no se reintenta")

# --- Serie semanal y cálculo --------------------------------------------------------------------------------
ops = [{"isin": "A", "empresa": "A", "fecha": "2026-11-09", "centro": "XMAD", "operacion": "compra", "acciones": "100", "precio": "10", "moneda": "EUR"},
       {"isin": "A", "empresa": "A", "fecha": "2026-11-13", "centro": "CEUX", "operacion": "compra", "acciones": "50", "precio": "12", "moneda": "EUR"},
       {"isin": "B", "empresa": "B", "fecha": "2026-11-10", "centro": "XLON", "operacion": "compra", "acciones": "70", "precio": "4", "moneda": "GBP"},
       {"isin": "B", "empresa": "B", "fecha": "2026-11-17", "centro": "XMAD", "operacion": "compra", "acciones": "10", "precio": "5", "moneda": "EUR"},
       {"isin": "C", "empresa": "C", "fecha": "2026-11-12", "centro": "XMAD", "operacion": "venta", "acciones": "999", "precio": "5", "moneda": "EUR"}]
serie = recompras.serie_semanal(ops)
ok([s["semana"] for s in serie] == ["2026-11-09", "2026-11-16"], "Serie: semanas ISO por su lunes")
ok(serie[0] == {"semana": "2026-11-09", "empresas": 2, "acciones": 220, "importe_estimado_eur": 1600.0}, "Serie: acciones de todas las monedas, importe solo de las filas en euros, ventas fuera")
ok(recompras.percentil(5, [1, 2, 3]) is None, "Percentil: None con menos de 52 semanas")
ok(recompras.percentil(3, list(range(1, 53))) == round(100 * 3 / 52, 1), "Percentil débil con 52 observaciones")

base = {"nreg": "1", "isin": "A", "empresa": "Alfa", "fecha_comunicado": "2026-11-17", "titulo": "t", "enlace": "e", "documento": "d", "estado": "leido", "intentos": "1",
        "filas": "2", "acciones": "150", "precio_medio": "10.6667", "moneda": "EUR", "importe_estimado_eur": "1600.0", "desde": "2026-11-09", "hasta": "2026-11-13", "dias": "2",
        "centros": "CEUX+XMAD", "total_declarado": "150", "coincide": "1", "acciones_programa": "", "importe_programa_eur": "", "pct_programa": "40.5", "pct_capital": "", "finalizado": "0", "leido": "2026-11-18"}
viejo = dict(base, nreg="0", fecha_comunicado="2026-11-01", pct_programa="20")
otro = dict(base, nreg="2", isin="B", empresa="Beta", fecha_comunicado="2026-11-10", acciones="80", importe_estimado_eur="280.0", finalizado="1", pct_programa="100")
antiguo = dict(base, nreg="9", isin="C", empresa="Gamma", fecha_comunicado="2026-09-01")
roto = dict(base, nreg="7", isin="D", empresa="Delta", fecha_comunicado="2026-11-18", estado="error", acciones="0", importe_estimado_eur="")
d = recompras.calcular([base, viejo, otro, antiguo, roto], ops, HOY)
ok([x["empresa"] for x in d["semana"]["informes"]] == ["Alfa"] and d["semana"]["acciones"] == 150 and d["semana"]["importe_estimado_eur"] == 1600.0, "Calcular: la semana toma el último informe de cada empresa en siete días; los errores no cuentan")
ok([x["empresa"] for x in d["en_curso"]["programas"]] == ["Alfa"] and [x["empresa"] for x in d["en_curso"]["terminados"]] == ["Beta"], "Calcular: en curso a 45 días, con los terminados aparte y los de hace meses fuera")
ok(d["en_curso"]["programas"][0]["pct_programa"] == 40.5 and d["en_curso"]["programas"][0]["coincide"] is True and d["en_curso"]["programas"][0]["centros"] == ["CEUX", "XMAD"], "Calcular: tipos convertidos en la ficha de cada informe")
# Una semana se da por cerrada doce días después de su lunes (caso real del 29/12/2026: el martes siguiente faltaban informes).
ok(d["serie"]["n_semanas"] == 0 and d["serie"]["ultima_completa"] is None and d["serie"]["percentil_ultima"] is None,
   "Calcular: diez días después de su lunes, la semana del 09/11 todavía no cuenta como completa")
d20 = recompras.calcular([base, viejo, otro, antiguo, roto], ops, date(2026, 11, 20))
d21 = recompras.calcular([base, viejo, otro, antiguo, roto], ops, date(2026, 11, 21))
ok(d20["serie"]["n_semanas"] == 0 and d21["serie"]["n_semanas"] == 1 and d21["serie"]["ultima_completa"]["semana"] == "2026-11-09" and d21["serie"]["percentil_ultima"] is None,
   "Calcular: la semana cuenta desde el día doce, ni uno antes; sin percentil todavía")
ok(recompras.DIAS_SEMANA_COMPLETA == 12 and len(d["serie"]["semanas"]) == len(d21["serie"]["semanas"]) >= 1, "Calcular: la tabla sigue enseñando las semanas recientes aunque no estén cerradas")
# Serie larga: 60 semanas de un informe cada una; la del lunes anterior y la que está en curso quedan fuera del percentil.
lunes0 = date(2025, 10, 6)
ops_largas = [{"nreg": f"L{k}", "isin": "A", "empresa": "Alfa", "fecha": (lunes0 + timedelta(days=7 * k)).isoformat(), "centro": "XMAD", "operacion": "compra", "acciones": str(100 + k),
               "precio": "10", "moneda": "EUR"} for k in range(60)]
martes = lunes0 + timedelta(days=7 * 59 + 1)     # martes de la semana 59: la 58 acaba de terminar y aún llegan informes
dl = recompras.calcular([], ops_largas, martes)
ok(dl["serie"]["n_semanas"] == 58 and dl["serie"]["ultima_completa"]["semana"] == (lunes0 + timedelta(days=7 * 57)).isoformat() and dl["serie"]["percentil_ultima"] == 100.0,
   f"Calcular: el martes, la última semana cerrada es la de hace dos lunes, no la que acaba de terminar ({dl['serie']['n_semanas']}, {dl['serie']['ultima_completa']})")
fl = recompras.fragmento(dict(dl, huella="x"))
ok(f"La última semana con los informes ya recibidos, la del {recompras._fecha_es(dl['serie']['ultima_completa']['semana'])}, está en el percentil 100 de la serie." in fl
   and "se da por cerrada doce días después de su lunes" in fl and "última semana completa" not in fl, "Fragmento: el percentil dice de qué semana es y por qué no es la última")
ok(d["cobertura"] == {"informes_leidos": 4, "informes_sin_filas": 0, "informes_error": 1, "coinciden": 4, "no_coinciden": 0, "primer_comunicado": "2026-09-01"}, "Calcular: cobertura")
h1 = recompras.huella(d)
d2 = recompras.calcular([base, viejo, otro, antiguo, roto], ops, date(2026, 11, 20))
ok(recompras.huella(d2) == h1, "Huella: no cambia con la fecha de la pasada si las ventanas no cambian")
d3 = recompras.calcular([base, viejo, otro, antiguo, roto], ops + [dict(ops[0], fecha="2026-11-18")], HOY)
ok(recompras.huella(d3) != h1, "Huella: cambia con una operación nueva")

# --- Fragmento ---------------------------------------------------------------------------------------------
frag = recompras.fragmento(dict(d, huella=h1))
ok(frag.startswith(f"<!-- recompras:inicio {h1} -->") and frag.rstrip().endswith("<!-- recompras:fin -->"), "Fragmento: marcas con la huella")
ok("Alfa" in frag and "40,50 %" in frag and "1.600 €" in frag and "Programas terminados en el periodo: Beta" in frag, "Fragmento: tabla de la semana, programas y terminados")
ok("$" not in frag and "application/ld+json" in frag and "recomendación" in frag and "Históricamente" in frag, "Fragmento: sin dólar, con JSON-LD y marco educativo")
ok("percentil histórico se publicará cuando haya 52 semanas" in frag, "Fragmento: aviso de serie corta")
ok(recompras.frase_semana(recompras.calcular([antiguo], [], HOY)).startswith("Ninguna empresa"), "Frase: sin comunicados en la semana")
tres = recompras.calcular([base, dict(base, nreg="5", isin="E", empresa="Eps", fecha_comunicado="2026-11-16"), dict(base, nreg="6", isin="F", empresa="Fi", fecha_comunicado="2026-11-15"), dict(base, nreg="8", isin="G", empresa="Ge", fecha_comunicado="2026-11-14")], ops, HOY)
ok("(Alfa, Eps, Fi y otra)" in recompras.frase_semana(tres), "Frase: con cuatro empresas, «y otra»")
cinco = recompras.calcular([dict(base, nreg=str(n), isin=str(n), empresa=e, fecha_comunicado="2026-11-16") for n, e in enumerate(("Alfa", "Eps", "Fi", "Ge", "Hache"))], ops, HOY)
ok("(Alfa, Eps, Fi y otras 2)" in recompras.frase_semana(cinco), "Frase: con más, «y otras N»")
mixto = dict(base, moneda="EUR+GBP")
ok("(solo euros)" in recompras.fragmento(recompras.calcular([mixto], ops, HOY)), "Fragmento: importe parcial marcado cuando hay varias monedas")

# --- Pasada completa sin red (--local) y escritura ------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    local = Path(tmp) / "local"
    local.mkdir()
    cab = "canal,nreg,fecha,emisor,categoria,texto,enlace,isin,empresa,ficha,caja,etiqueta,periodo,grupo\n"
    filas_l = [
        "OIR,43525,2026-11-06T08:59:25,CAIXABANK,Programas de recompra,Informe,https://cnmv/oir/43525,ES0140609019,CaixaBank,caixabank,recompras,Programa de recompra,,",
        "OIR,43664,2026-11-16T10:55:16,BBVA,Programas de recompra,Informe,https://cnmv/oir/43664,ES0113211835,BBVA,bbva,recompras,Programa de recompra,,",
        "OIR,43719,2026-11-18T15:59:48,REPSOL,Programas de recompra,Informe,https://cnmv/oir/43719,ES0173516115,Repsol,repsol,recompras,Programa de recompra,,",
        "OIR,43700,2026-11-18T09:00:00,REPSOL,Programas de recompra,Sin documento,https://cnmv/oir/43700,ES0173516115,Repsol,repsol,recompras,Programa de recompra,,",
        "OIR,43600,2026-11-02T08:00:00,SANTANDER,Dividendos,Dividendo,https://cnmv/oir/43600,ES0113900J37,Santander,santander,dividendos,Dividendo,,",
    ]
    (local / "ibex35.csv").write_text(cab + "\n".join(filas_l) + "\n", encoding="utf-8")
    (local / "43525.txt").write_text(CAIXABANK + "\n" + CAIXA_TXT, encoding="utf-8")
    (local / "43664.txt").write_text(BBVA_TXT, encoding="utf-8")
    (local / "43719.txt").write_text(REPSOL, encoding="utf-8")
    listado = recompras.leer_listado(str(local / "ibex35.csv"))
    ok([r["nreg"] for r in listado] == ["43719", "43700", "43664", "43525"], "Listado: solo caja recompras, del más reciente al más antiguo")
    recompras.AVISOS.clear()
    informes, operaciones, hechos = recompras.recoger(listado, [], [], HOY, local=local)
    est = {i["nreg"]: i["estado"] for i in informes}
    ok(hechos == 4 and est == {"43719": "leido", "43700": "sin_texto", "43664": "sin_filas", "43525": "leido"}, "Recoger: estados por comunicado (leído, sin texto, sin filas)")
    ok(len(operaciones) == 6 and operaciones[0]["fecha"] >= operaciones[-1]["fecha"], "Recoger: operaciones de los informes leídos, de la más reciente a la más antigua")
    informes2, operaciones2, hechos2 = recompras.recoger(listado, informes, operaciones, HOY, local=local)
    ok(hechos2 == 0 and informes2 == informes and operaciones2 == operaciones, "Recoger: segunda pasada sin pendientes no cambia nada")
    d = recompras.calcular(informes, operaciones, HOY)
    ok([x["empresa"] for x in d["semana"]["informes"]] == ["Repsol", "BBVA"] and d["semana"]["informes"][1]["estado"] == "sin_filas", "Pasada local: semana con Repsol y BBVA (sin tabla legible)")
    ok([x["empresa"] for x in d["en_curso"]["programas"]] == ["Repsol", "CaixaBank", "BBVA"], "Pasada local: programas en curso ordenados por importe estimado")
    salida = Path(tmp) / "salida"
    ok(recompras.escribir(salida, d, informes, operaciones) is True, "Escribir: primera pasada escribe")
    ok(all((salida / x).exists() for x in ("fragmento-wp.html", "index.html", "datos/ultima.json", "datos/informes.csv", "datos/operaciones.csv", "datos/semanal.csv")), "Escribir: seis ficheros")
    j = json.loads((salida / "datos/ultima.json").read_text(encoding="utf-8"))
    ok(j["huella"] == (salida / "fragmento-wp.html").read_text(encoding="utf-8").split()[2] and j["version"] == recompras.VERSION, "Escribir: la huella del JSON es la del fragmento")
    ok(recompras.escribir(salida, d, informes, operaciones) is False, "Escribir: sin cambios no reescribe")
    ok(recompras.escribir(salida, d, informes, operaciones, forzar=True) is True, "Escribir: --forzar reescribe")
    inf2, ops2 = recompras.cargar_estado(salida / "datos")
    ok(len(inf2) == 4 and len(ops2) == 6 and inf2[0]["nreg"] == "43719" and ops2[0]["fecha"] == "2026-11-12" and ops2[0]["acciones"] == "766917", "Estado: se recarga del CSV")
    try:
        recompras.leer_listado(str(local / "no_existe.csv"))
        ok(False, "Listado inexistente debe parar")
    except recompras.DatosRaros:
        ok(True, "Listado inexistente: DatosRaros")
    (local / "vacio.csv").write_text(cab + filas_l[-1] + "\n", encoding="utf-8")
    try:
        recompras.leer_listado(str(local / "vacio.csv"))
        ok(False, "Listado sin recompras debe parar")
    except recompras.DatosRaros:
        ok(True, "Listado sin comunicados de recompra: DatosRaros")

# --- Maquetas vistas en la pasada real del 19/11/2026 (ejecución 44466038203) -------------------------------
# IAG del 02/11: fecha inglesa pero cifras en español (miles con punto, decimales con coma).
IAG_ES = """
    26-Oct-26            LON                 807.864                   £ 4,091
    26-Oct-26           MAD                  540.592                   € 4,868
    27-Oct-26            LON                 806.172                   £ 4,102
Se acompaña a este anuncio un desglose completo de las operaciones individuales
"""
f = filas.leer_filas(IAG_ES)
ok(len(f) == 3 and f[0]["acciones"] == 807864 and abs(f[0]["precio"] - 4.091) < 1e-9 and f[0]["moneda"] == "GBP", "IAG (02/11): fecha inglesa con cifras españolas: las cifras mandan")
ok(f[1]["acciones"] == 540592 and abs(f[1]["precio"] - 4.868) < 1e-9 and f[1]["moneda"] == "EUR", "IAG (02/11): fila en euros")

# Endesa: mes abreviado en español con punto (28-oct.-26) y total de la semana en una frase.
ENDESA = """
                  28-oct.-26            ELE.MC              Compra               AQEU                2.080              42,9351
                  28-oct.-26            ELE.MC              Compra               CEUX                6.158              42,9456
                  28-oct.-26            ELE.MC              Compra               TQEX                1.095              42,9516
                  28-oct.-26            ELE.MC              Compra               XMAD                10.510             42,9379
 El número total de acciones compradas asciende a 19.843 acciones a un precio medio de
 42,94€/acción.
 Se acompaña como anexo información detallada sobre cada una de las operaciones realizadas durante
                                                                     ANEXO
                  28-oct.-26            ELE.MC              Compra               XMAD                500             42,9000
"""
f = filas.leer_filas(ENDESA)
ok(len(f) == 4 and f[0]["fecha"] == "2026-10-28" and f[0]["acciones"] == 2080 and abs(f[0]["precio"] - 42.9351) < 1e-9, "Endesa: fecha 28-oct.-26 y cifras españolas")
ok(filas.resumen(f)["acciones"] == 19843 == filas.totales_declarados(ENDESA)[0], "Endesa: la frase «el número total de acciones compradas asciende a 19.843 acciones» vale como total declarado")
pr = recompras.resumen_programa(ENDESA)
ok(pr["acciones_programa"] is None, "Endesa: el total de la semana no se confunde con el acumulado del programa")

# ArcelorMittal: inglés, sin centro de negociación, miles con espacio, detalle con hora.
ARCELOR = """
Purchases of own shares on 26th October 2026
Aggregate presentation by day and market
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        26/10/2026              LU1598757687                      17 271                  53.1968
Rounded to two digits after the decimal point                                                            TOTAL                         17 271                    53.20
Detail transaction by transaction
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165          Natixis         KX1WK48MPD4Y2NCUIZ63             26/10/2026 09:00:39         LU1598757687        XPAR     300     53.10
Purchases of own shares on 27th October 2026
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        27/10/2026              LU1598757687                      16 500                  52.9000
"""
f = filas.leer_filas(ARCELOR)
ok(len(f) == 2 and f[0]["centro"] == "n/d" and f[0]["acciones"] == 17271 and abs(f[0]["precio"] - 53.1968) < 1e-9, "ArcelorMittal: fila con ISIN y sin centro; miles con espacio; precio con punto")
ok(f[1]["acciones"] == 16500 and f[1]["fecha"] == "2026-10-27", "ArcelorMittal: segundo día")
ok(filas.totales_declarados(ARCELOR) == [17271], "ArcelorMittal: TOTAL con miles por espacio")
ok(all(not x["detalle"] for x in f) and len(filas.leer_filas(ARCELOR, solo_primera_tabla=False)) == 3, "ArcelorMittal: la fila con hora es detalle y queda fuera del resumen")

# Fluidra: comunicado de extensión, sin tabla; acumulado del programa en el texto.
FLUIDRA = ("Conforme al Plan Global, el número máximo de acciones a adquirir al amparo del Programa de Recompra continúa fijado en 500.000 acciones de Fluidra, "
           "representativas de aproximadamente el 0,26% del capital social de la Sociedad, de las que ya se han adquirido 222.878 acciones hasta el día 15 de octubre de 2026 (incluido), "
           "y el importe monetario máximo asignado al Programa de Recompra continúa siendo de 12,5 millones de euros, habiéndose alcanzado un importe de 4.812.981 euros hasta el día 15 de octubre de 2026 (incluido).")
pr = recompras.resumen_programa(FLUIDRA)
ok(pr["importe_programa_eur"] == 4812981.0 and pr["acciones_programa"] == 222878 and pr["pct_programa"] is None, "Fluidra: acumulado del programa en un comunicado de extensión")
ok(filas.leer_filas(FLUIDRA) == [], "Fluidra: sin filas")
ok(abs(filas._numero("54.61", "es") - 54.61) < 1e-9 and abs(filas._numero("42,9351", "en") - 42.9351) < 1e-9 and filas._numero("17 271") == 17271 and filas._numero("1,143,996.50", "es") == 1143996.5, "Números: decimal evidente, miles con espacio, dos separadores")

# Caso de control de la serie semanal frente a pandas.
try:
    import pandas as pd
    df = pd.DataFrame(ops)
    df = df[df["operacion"] == "compra"].copy()
    df["acciones"] = df["acciones"].astype(int)
    df["lunes"] = pd.to_datetime(df["fecha"]).dt.to_period("W-SUN").dt.start_time.dt.strftime("%Y-%m-%d")
    ref = df.groupby("lunes")["acciones"].sum().to_dict()
    ok({s["semana"]: s["acciones"] for s in recompras.serie_semanal(ops)} == ref, "Control: acciones por semana igual que pandas (periodos W-SUN)")
except ImportError:
    print("aviso: pandas no disponible, control de referencia omitido")


# ArcelorMittal, comunicado 43205 (19/10/2026), recorte literal: el resumen diario va en mes/día (10/12/2026 = 12 de
# octubre) y el detalle en día/mes (12/10/2026 09:04:23). Con día/mes forzado salía una sola fila, fechada el
# 10/12/2026 (en el futuro), y se perdían las otras cuatro (25/11/2026).
ARCELOR_MD = """Purchases of own shares on 12th October to 16th October 2026



Aggregate presentation by day and market


                                                                                                                                                        Daily weighted average
                                                  Identity code of the       Day of the       Identity code of the financial   Total daily volume (in                            Market (MIC
                  Name of the Issuer                                                                                                                     purchase price of the                                    Prix
                                                         Issuer             transaction                 instrument              number of shares)                                  Code)
                                                                                                                                                                shares
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/12/2026              LU1598757687                      60 000                  56.6231             XAMS                           22.02                           CHECK - Rentrer à la main
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/13/2026              LU1598757687                      60 000                  56.8254             XAMS
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/14/2026              LU1598757687                      40 000                  56.6717             XAMS
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/15/2026              LU1598757687                      40 000                  55.8801             XAMS
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/16/2026              LU1598757687                      40 000                  57.1068             XAMS
Rounded to two digits after the decimal point                                                            TOTAL                        240 000                    56.64


Detail transaction by transaction




                                                  Identity code of the                                                            Day/Hour of the         Identity code of the    Quantity                                 Identity code of the      Reference number of the
                  Name of the Issuer                                     Name of the Broker   Identity code of the Broker                                                                      Price per unit   Currency                                                       Purpose of the buyback
                                                         Issuer                                                                  transaction (CET)       financial instrument     bought                                          Market                   transaction


                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165          Natixis         KX1WK48MPD4Y2NCUIZ63             12/10/2026 09:02:22         LU1598757687             459           57.36          EUR             XAMS            X0qqC3BORGuWQQEAkmJsGAA           Cancellation
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165          Natixis         KX1WK48MPD4Y2NCUIZ63             12/10/2026 09:04:23         LU1598757687             216           57.22          EUR             XAMS              vZxFfLwZQj6__CejOc05YAA         Cancellation
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165          Natixis         KX1WK48MPD4Y2NCUIZ63             12/10/2026 09:04:23         LU1598757687             210           57.20          EUR             XAMS              4xZxKvBPS_GJcj0Lf8K9UQA         Cancellation
[…]
                                ARCELORMITTAL   2EULGUTUI56JI9SAL165   Natixis   KX1WK48MPD4Y2NCUIZ63   13/10/2026 09:00:47   LU1598757687   234   56.66   EUR   XAMS    0RC8ylQeTAOLCTV_2i-sswA    Cancellation
"""
t1 = filas.primera_tabla(ARCELOR_MD)
ok(filas.orden_fechas(ARCELOR_MD, con_hora=False) == "md" and filas.orden_fechas(ARCELOR_MD, con_hora=True) == "dm" and filas.orden_fechas(ARCELOR_MD) is None,
   "fechas: ArcelorMittal, resumen en mes/día y detalle en día/mes; el texto entero se contradice")
det = [x for x in filas.leer_filas(ARCELOR_MD, solo_primera_tabla=False) if x["detalle"]]
ok(det and all(x["fecha"] in ("2026-10-12", "2026-10-13") for x in det), f"fechas: el detalle se lee en día/mes: {sorted({x['fecha'] for x in det})}")
f = filas.leer_filas(ARCELOR_MD)
ok([x["fecha"] for x in f] == ["2026-10-12", "2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16"]
   and [x["acciones"] for x in f] == [60000, 60000, 40000, 40000, 40000] and abs(f[0]["precio"] - 56.6231) < 1e-9,
   f"ArcelorMittal mes/día: cinco filas del 12 al 16 de octubre: {[(x['fecha'], x['acciones'], x['precio']) for x in f]}")
viejo = filas.leer_filas(ARCELOR_MD, orden="dm")
ok(len(viejo) == 1 and viejo[0]["fecha"] == "2026-12-10", f"control: leído como día/mes sale el error de producción (una fila del 10/12): {[(x['fecha'], x['acciones']) for x in viejo]}")
a = recompras.analizar(ARCELOR_MD, date(2026, 10, 19))
ok(a["coincide"] is True and a["resumen"]["acciones"] == 240000 and a["fuera"] == [] and a["resumen"]["desde"] == "2026-10-12",
   f"ArcelorMittal mes/día: la suma coincide con el TOTAL (240 000): {a['resumen']['acciones']} {a['declarados']}")
ok(filas.orden_fechas("13/10/2026 y 12/10/2026") == "dm" and filas.orden_fechas("10/13/2026") == "md"
   and filas.orden_fechas("13/10/2026 10/13/2026") is None and filas.orden_fechas("05/10/2026") is None, "fechas: orden día/mes o mes/día por el número mayor que 12")
# Fechas ambiguas (ningún número mayor que 12): decide la fecha del comunicado.
AMBIGUO_MD = "\n".join(f"ACME  {d}  XMAD  10 000  5.0000" for d in ("10/05/2026", "10/06/2026", "10/07/2026", "10/08/2026", "10/09/2026")) + "\nTOTAL 50 000\n"
am = recompras.analizar(AMBIGUO_MD, date(2026, 10, 12))
ok([x["fecha"] for x in am["filas"]] == ["2026-10-05", "2026-10-06", "2026-10-07", "2026-10-08", "2026-10-09"] and am["fuera"] == [],
   f"fechas ambiguas en mes/día: las sitúa la fecha del comunicado: {[x['fecha'] for x in am['filas']]}")
AMBIGUO_DM = "\n".join(f"ACME  {d}  XMAD  10.000  5,0000" for d in ("05/10/2026", "06/10/2026", "07/10/2026", "08/10/2026", "09/10/2026")) + "\nTOTAL 50.000\n"
ad = recompras.analizar(AMBIGUO_DM, date(2026, 10, 12))
ok([x["fecha"] for x in ad["filas"]] == ["2026-10-05", "2026-10-06", "2026-10-07", "2026-10-08", "2026-10-09"] and ad["fuera"] == [],
   "fechas ambiguas en día/mes: se quedan como están")
ERRATA = "ACME  05/10/2026  XMAD  10.000  5,0000\nACME  06/10/2027  XMAD  10.000  5,0000\nTOTAL 20.000\n"
ae = recompras.analizar(ERRATA, date(2026, 10, 12))
ok([x["fecha"] for x in ae["filas"]] == ["2026-10-05"] and [x["fecha"] for x in ae["fuera"]] == ["2027-10-06"] and ae["coincide"] is False,
   "fila con fecha imposible (después del comunicado): fuera, y la suma ya no coincide con el total")
ok(recompras.analizar(ARCELOR_MD)["resumen"]["acciones"] == 240000, "sin fecha de comunicado, la lectura no cambia")
# Releer una vez lo leído con fechas fuera de plazo.
inf = {"nreg": "43205", "estado": "leido", "intentos": "1", "lector": recompras.LECTOR, "fecha_comunicado": "2026-10-19", "desde": "2026-12-10", "hasta": "2026-12-10"}
ok(recompras.fuera_de_plazo(inf) and not recompras.fuera_de_plazo({**inf, "desde": "2026-10-12", "hasta": "2026-10-16"}), "fuera de plazo: lo detecta por las fechas del informe")
lst = [{"nreg": "43205"}, {"nreg": "1"}]
ok([r["nreg"] for r in recompras.pendientes(lst, [inf, {"nreg": "1", "estado": "leido", "intentos": "1", "lector": recompras.LECTOR, "fecha_comunicado": "2026-10-19", "desde": "2026-10-12", "hasta": "2026-10-16"}])] == ["43205"]
   and recompras.pendientes(lst[:1], [{**inf, "intentos": str(recompras.INTENTOS_MAX)}]) == [],
   "pendientes: se relee lo leído fuera de plazo, con el límite de intentos")

# ArcelorMittal, comunicados 43124 y 43125 (12/10/2026), recortes literales: fechas en mes/día sin cero delante
# (9/28/2026, 10/5/2026). Antes no se reconocían como fechas y los dos quedaban «sin filas».
ARCELOR_124 = """Déclaration des transactions sur actions propres réalisées du 28/09/2026 au 02/10/2026



Présentation agrégée par jour et marché


                                                                                                                                             Prix moyen pondéré
                                                  Code identifiant de    Jour de la      Code identifiant de     Volume total journalier                              Marché (code
                     Nom de l'émetteur                                                                                                     journalier d'acquisition                                   Prix
                                                     l'émetteur         transaction    l'instrument financier     (en nombre de titres)                                   MIC)
                                                                                                                                                  des actions
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165    9/28/2026         LU1598757687                  20 818                    60.8092               CEUX                         22.02                         CHECK - Rentrer à la main
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165    9/28/2026         LU1598757687                  65 716                    60.8079               XAMS
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165    10/1/2026         LU1598757687                  60 000                    57.5262               XAMS
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165    10/2/2026         LU1598757687                  60 000                    57.0636               XAMS
Arrondi à deux chiffres après la virgule                                                       TOTAL                     206 534                    58.77

"""
ARCELOR_125 = """Purchases of own shares on 5th October to 9th October 2026



Aggregate presentation by day and market


                                                                                                                                                        Daily weighted average
                                                  Identity code of the       Day of the       Identity code of the financial   Total daily volume (in                            Market (MIC
                  Name of the Issuer                                                                                                                     purchase price of the                                    Prix
                                                         Issuer             transaction                 instrument              number of shares)                                  Code)
                                                                                                                                                                shares
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/5/2026               LU1598757687                      60 000                  56.8507             XAMS                           22.02                           CHECK - Rentrer à la main
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/6/2026               LU1598757687                      60 000                  58.5122             XAMS
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/7/2026               LU1598757687                      60 000                  56.3312             XAMS
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/8/2026               LU1598757687                      60 000                  54.1702             XAMS
                                 ARCELORMITTAL   2EULGUTUI56JI9SAL165        10/9/2026               LU1598757687                      60 000                  57.0835             XAMS
Rounded to two digits after the decimal point                                                            TOTAL                        300 000                    56.59

"""
a124 = recompras.analizar(ARCELOR_124, date(2026, 10, 12))
ok([x["fecha"] for x in a124["filas"]] == ["2026-09-28", "2026-09-28", "2026-10-01", "2026-10-02"] and a124["coincide"] is True and a124["resumen"]["acciones"] == 206534,
   f"ArcelorMittal 43124: fechas sin cero en mes/día (9/28/2026); coincide con el TOTAL: {[x['fecha'] for x in a124['filas']]} {a124['resumen']['acciones']}")
a125 = recompras.analizar(ARCELOR_125, date(2026, 10, 12))
ok([x["fecha"] for x in a125["filas"]] == ["2026-10-05", "2026-10-06", "2026-10-07", "2026-10-08", "2026-10-09"] and a125["coincide"] is True,
   f"ArcelorMittal 43125: fechas ambiguas (10/5/2026), situadas por la fecha del comunicado: {[x['fecha'] for x in a125['filas']]}")
viejo = {"nreg": "43124", "estado": "sin_filas", "intentos": "1", "leido": "2026-11-24", "fecha_comunicado": "2026-10-12", "desde": "", "hasta": ""}
ok([r["nreg"] for r in recompras.pendientes([{"nreg": "43124"}], [viejo])] == ["43124"]
   and recompras.pendientes([{"nreg": "43124"}], [{**viejo, "lector": recompras.LECTOR}]) == []
   and [r["nreg"] for r in recompras.pendientes([{"nreg": "43124"}], [{**viejo, "intentos": str(recompras.INTENTOS_MAX)}])] == ["43124"]
   and recompras.pendientes([{"nreg": "43124"}], [{**viejo, "intentos": str(2 * recompras.INTENTOS_MAX)}]) == [],
   "pendientes: lo leído «sin filas» con un lector anterior se relee una vez, con tope de intentos")

# --- 1.1.0 (27/12/2026): maquetas que no se leían ------------------------------------------------------------
# Fragmentos reales de los comunicados (pdftotext -layout), con el detalle recortado.
ENDESA_UN_DIGITO = """
                    Fecha                Valor           Operación
                                                                            negociación            Acciones           (€/acción)
                  2-nov.-26             ELE.MC              Compra               CEUX                   97              43,0000
                  2-nov.-26             ELE.MC              Compra               TQEX                  135              43,0000
                  2-nov.-26             ELE.MC              Compra               XMAD                  474              43,0000

 El número total de acciones compradas asciende a 706 acciones a un precio medio de 43,00€/acción.
"""
COLONIAL = """
         Fecha           Valor     Operación                Nº. de acciones
                                                negociación                   ponderado (€)
       29/04/26       COL SM         Compra           XMAD         200.000          5,4007
       30/04/26       COL SM         Compra           XMAD         187.000          5,4146
       04/05/26       COL SM         Compra           XMAD         187.000          5,4475
       05/05/26       COL SM         Compra           XMAD         187.000          5,4421
                                                     TOTAL         761.000

Se acompaña como Anexo el detalle de las operaciones realizadas durante el mencionado
"""
AMADEUS = """
de junio de 2026, la Sociedad ha llevado a cabo las siguientes operaciones sobre sus propias acciones
Fecha         Valor                  Operación      Número de acciones           Precio €

19/06/26      AMS/AC A               Compra                357.892               51,2508

Número total de acciones adquiridas bajo el Programa hasta el 19 de junio de 2026, inclusive:
2.884.293 acciones.
Igualmente se comunica que, con las operaciones de recompra realizadas, se ha alcanzado la inversión
máxima prevista para el segundo tramo de ejecución del Programa de Recompra, esto es, 150.000.000
euros, por lo que se pone fin a dicho Programa de Recompra.
                     INFORMACIÓN DESAGREGADA DE OPERACIONES POR FECHA DE NEGOCIACIÓN
     19/06/2026   9:05:07   CEUX   297   51,1600   1VUV7VQFKUOQSJ21A208
     19/06/2026   9:05:41   CEUX   78   51,0600   1VUV7VQFKUOQSJ21A208
"""
FLUIDRA = """
2 del Reglamento Delegado (UE) 2016/1052 de la Comisión, de 8 de marzo de 2016,
  1.      Operaciones presentadas de forma agregada:

           OPERACIÓN FECHA TITULOS PRECIO
            COMPRA 15/12/2026 6.635 18,51766

  2.      Operaciones presentadas de forma detallada:

          OPERACIÓN FECHA    TITULOS                 PRECIO
           COMPRA 15/12/2026      136                   18,50
           COMPRA 15/12/2026      6.499                 18,52
"""
INDITEX = """
  Fecha              Valor                                                 Operación
  11-jun    ES0148396007                            XMAD                      Compra                    65.543                      55,5033
  12-jun    ES0148396007                            CEUX                      Compra                    36.958                      56,1199
  17-jun    ES0148396007                            CEUX                      Compra                     5.000                      55,9340
                                   ANEXO
11-jun.   09:02:56   ES0148396007     XMAD         Compra          180           54,76
"""
ARCELOR_MEZCLA = """
Statement of transactions in own shares from 29/06/2026 to 29/06/2026

  ARCELORMITTAL           2EULGUTUI56JI9SAL165                   6/29/2026                 LU1598757687                     153,085                      52.1741                     XAMS              941
  ARCELORMITTAL           2EULGUTUI56JI9SAL165                   6/29/2026                 LU1598757687                      75,000                      52.3756                     CEUX              723
  ARCELORMITTAL           2EULGUTUI56JI9SAL165                   6/29/2026                 LU1598757687                      12,000                      52.7477                     TQEX              353
  ARCELORMITTAL           2EULGUTUI56JI9SAL165                   6/29/2026                 LU1598757687                       6,300                      52.7577                     AQEU              221
  ARCELORMITTAL   2EULGUTUI56JI9SAL165   Kepler Cheuvreux SA   9695005EOZG9X8IRJD84   29/06/2026 09:25:53   LU1598757687   52.6400   EUR   100   CEUX
"""


def leido(texto, fecha, titulo=""):
    a = recompras.analizar(texto, fecha, titulo)
    return a, sorted({x["fecha"] for x in a["filas"]}), a["resumen"]["acciones"]


a, f, n = leido(ENDESA_UN_DIGITO, date(2026, 11, 9))
ok(f == ["2026-11-02"] and n == 706 and a["coincide"] is True, f"Endesa 43552: día de una cifra (2-nov.-26): {f} {n} {a['coincide']}")
a, f, n = leido(COLONIAL, date(2026, 5, 6))
ok(f == ["2026-04-29", "2026-04-30", "2026-05-04", "2026-05-05"] and n == 761000 and a["coincide"] is True, f"Colonial 40693: año en dos cifras: {f} {n}")
a, f, n = leido(AMADEUS, date(2026, 6, 22), "Operaciones recurrentes con autocartera al amparo del programa de recompra de acciones propias")
ok(f == ["2026-06-19"] and n == 357892 and a["filas"][0]["centro"] == "n/d" and a["programa"]["finalizado"] is True, f"Amadeus 41477: fila sin centro, detalle fuera y fin del programa en el texto: {f} {n} {a['programa']}")
a, f, n = leido(FLUIDRA, date(2026, 12, 23))
ok(f == ["2026-12-15"] and n == 6635 and abs(a["filas"][0]["precio"] - 18.51766) < 1e-9, f"Fluidra 44216: solo la tabla agregada, sin sumar otra vez el detalle: {f} {n}")
a, f, n = leido(INDITEX, date(2026, 6, 17))
ok(f == ["2026-06-11", "2026-06-12", "2026-06-17"] and n == 107501, f"Inditex 41407: fecha sin año, con el del comunicado: {f} {n}")
a, f, n = leido(ARCELOR_MEZCLA, date(2026, 7, 5))
ok(f == ["2026-06-29"] and n == 246385, f"ArcelorMittal 41723: cabecera en día/mes y filas en mes/día: {f} {n}")
ok(filas.leer_filas("Compra de 1.000 acciones el 15/12/2026 en el marco del programa por 18,50 euros") == [], "Filas: una frase con fecha, «compra» y dos cifras no es una fila de la tabla")
ok(filas._fecha("28-dic ES0148396007 XMAD Compra 10 5,00", referencia=date(2027, 1, 4))[0] == "2026-12-28", "Fecha sin año: la última posible antes del comunicado, también al cambiar de año")
ok(filas._fecha("11-jun ES0148396007 XMAD Compra 10 5,00")[0] is None, "Fecha sin año: sin la fecha del comunicado no se inventa")
ok(filas._fecha("2-nov.-26 ELE.MC Compra CEUX 97 43,0000")[0] == "2026-11-02" and filas._fecha("2-nov.-26 ELE.MC Compra CEUX 97 43,0000", referencia=date(2027, 11, 9))[0] == "2026-11-02",
   "Fecha con día de una cifra: el año escrito manda sobre el del comunicado")

# --- 1.1.0: fin del programa ---------------------------------------------------------------------------------
FINES = [  # (nreg y empresa, título, frase del texto)
    ("44204 CaixaBank", "La Sociedad comunica la finalización de su Programa de recompra de acciones propias y últimas operaciones ejecutadas conforme al Programa.",
     "Como consecuencia de lo anterior el Programa de Recompra ha quedado finalizado."),
    ("44173 Repsol", "Finalización del Programa de Recompra de acciones de Repsol, S.A. y ejecución de una reducción de capital mediante la amortización de 32.846.678 acciones propias",
     "se ha cumplido la finalidad del Programa de Recompra y que, por tanto, se produce su finalización con anterioridad a la fecha límite de vigencia"),
    ("43158 Indra", "Operaciones realizadas de recompra de acciones y finalización de programa", "se procede a dar por finalizado el Programa con anterioridad a la fecha límite de vigencia"),
    ("42015 Redeia", "Operaciones programa recompra acciones. Final Programa", "se da por finalizado el Programa de Recompra, alcanzándose el importe de 19.988.061,25 de euros"),
    ("43799 Sabadell", "Banco Sabadell informa de la finalización del programa de recompra y de las operaciones sobre acciones propias realizadas entre 16 y 20 de noviembre de 2026 bajo dicho programa.",
     "ha finalizado la ejecución del Programa de Recompra al haberse alcanzado el importe monetario máximo"),
    ("43758 Técnicas Reunidas", "Finalización del Programa de Recompra y operaciones realizadas entre el 12 y el 17 de noviembre de 2026", "el Programa de Recompra ha finalizado al haberse alcanzado el importe monetario máximo"),
    ("41655 Inditex", "La sociedad remite información de operaciones y finalización del programa de recompra.",
     "En consecuencia, el Programa de Recompra de Acciones queda íntegramente ejecutado y finalizado en el día de hoy"),
    ("40794 Amadeus", "Operaciones recurrentes con autocartera al amparo del programa de recompra de acciones propias", "por lo que se pone fin a dicho Programa de Recompra."),
    ("40950 Colonial", "La Sociedad comunica la finalización del programa de recompra de acciones", "la Sociedad comunica la finalización del Programa de Recompra al haberse adquirido el número máximo de acciones propias"),
]
NO_FINES = [
    ("44185 Merlin", "MERLIN - Programa de recompra de acciones para el vigente sistema de retribución",
     "La Sociedad se reserva el derecho a finalizar el Programa si concurriera otra circunstancia. La aprobación, modificación o prórroga, en su caso, interrupción y finalización del Programa de Recompra serán debidamente comunicadas a la CNMV."),
    ("41457 Amadeus", "Operaciones recurrentes con autocartera al amparo del programa de recompra de acciones propias",
     "previo acuerdo de la Junta General Ordinaria de Accionistas que se celebre con posterioridad a la finalización del Programa de Recompra"),
    ("44199 Endesa", "Programa de recompra de acciones Séptimo Tramo", "así como la finalización o, en su caso, la interrupción de la ejecución del Séptimo Tramo, serán debidamente comunicadas"),
    ("3336 Santander", "Banco Santander comunica el inicio de un programa de recompra de acciones propias",
     "La ejecución del Programa de Recompra comenzará el primer día de negociación posterior a la finalización efectiva del programa de recompra actualmente ejecutado"),
    ("40911 IAG", "Lanzamiento de un programa de recompra de acciones de 500 millones de euros", "tras la finalización del programa inicial de recompra de acciones de 500 millones de euros"),
    ("3244 Sabadell", "Banco Sabadell informa de los términos y el inicio de un programa de recompra de acciones propias.", "tras haberse concluido el primer programa de recompra de acciones propias"),
    ("42985 BBVA", "La Sociedad comunica información relativa a la ejecución del programa de recompra de acciones",
     "BBVA comunica la finalización de la ejecución del Primer Tramo del Nuevo Programa Marco al haberse alcanzado el importe monetario máximo de 1.000 millones de euros"),
    ("44205 Ferrovial", "Operaciones efectuadas por Ferrovial al amparo de su programa de recompra de acciones propias entre el 14 y el 18 de diciembre de 2026",
     "En el marco del Programa, desde su inicio y hasta el 18 de diciembre de 2026 inclusive, la Sociedad ha adquirido un total de 9.690.574 acciones"),
]
for que, titulo, texto in FINES:
    ok(recompras.programa_terminado(titulo, texto), f"Fin del programa: {que}")
    ok(recompras.programa_terminado("Operaciones al amparo del programa de recompra", texto), f"Fin del programa, solo por el texto: {que}")
for que, titulo, texto in NO_FINES:
    ok(not recompras.programa_terminado(titulo, texto), f"Programa en curso o recién empezado: {que}")
ok(not recompras.programa_terminado("Lanzamiento de un nuevo programa de recompra de acciones", "El programa de recompra anterior ha finalizado el 14 de mayo de 2026."),
   "Anuncio de un programa que da por terminado el anterior: el título manda")
ok(not recompras.programa_terminado("Informe semanal", "La ejecución del Segundo Tramo del programa de recompra ha finalizado."), "Fin de un tramo: no es el fin del programa (texto)")
ok(not recompras.programa_terminado("Finalización del segundo tramo del programa de recompra", ""), "Fin de un tramo: no es el fin del programa (título)")
ok(recompras.resumen_programa("se ha alcanzado la inversión máxima de 500 millones de euros prevista en el Programa", "Finalización del programa")["pct_programa"] == 100.0, "Fin por inversión máxima alcanzada: 100 % ejecutado")
guardados = [dict(base, nreg="11", isin="R", empresa="Repsol", titulo=FINES[1][1], finalizado="0"), dict(base, nreg="12", isin="S", empresa="Sabadell", titulo=NO_FINES[5][1], finalizado="1"),
             dict(base, nreg="13", isin="T", empresa="Otra", titulo="Informe semanal", finalizado="1")]
d = recompras.calcular(guardados, [], HOY)
ok([x["empresa"] for x in d["en_curso"]["programas"]] == ["Sabadell"] and sorted(x["empresa"] for x in d["en_curso"]["terminados"]) == ["Otra", "Repsol"],
   "Estado guardado con la regla anterior: el título lo corrige sin releer; sin pista en el título, vale lo anotado")

# --- 1.1.0: importes en libras y tabla como imagen ------------------------------------------------------------
TIPOS = {"GBP": {"2026-12-18": 0.84, "2026-12-14": 0.80}}
ok(recompras.en_euros(84.0, "GBP", "2026-12-18", TIPOS) == 100.0 and recompras.en_euros(5.0, "EUR", "2026-12-18", None) == 5.0, "Libras a euros con el tipo del BCE del día")
ok(abs(recompras.en_euros(84.0, "GBP", "2026-12-20", TIPOS) - 100.0) < 1e-9 and recompras.en_euros(84.0, "GBP", "2026-12-26", TIPOS) is None and recompras.en_euros(1.0, "USD", "2026-12-18", TIPOS) is None,
   "Libras a euros: sin tipo ese día, el último de los siete anteriores; más allá, o sin serie de esa moneda, nada")
iag = [{"nreg": "44191", "isin": "I", "empresa": "IAG", "fecha": "2026-12-14", "centro": "XLON", "operacion": "compra", "acciones": "1000", "precio": "4", "moneda": "GBP"},
       {"nreg": "44191", "isin": "I", "empresa": "IAG", "fecha": "2026-12-14", "centro": "XMAD", "operacion": "compra", "acciones": "1000", "precio": "6", "moneda": "EUR"}]
ok(recompras.serie_semanal(iag, TIPOS)[0]["importe_estimado_eur"] == 11000.0 and recompras.serie_semanal(iag)[0]["importe_estimado_eur"] == 6000.0, "Serie: con tipos, las libras entran en euros; sin ellos, solo los euros")
inf_iag = dict(base, nreg="44191", isin="I", empresa="IAG", fecha_comunicado="2026-12-22", acciones="2000", precio_medio="6", moneda="EUR+GBP", importe_estimado_eur="6000", coincide="")
H2 = date(2026, 12, 24)
x = recompras.calcular([inf_iag], iag, H2, TIPOS)["semana"]["informes"][0]
ok(x["importe_estimado_eur"] == 11000.0 and x["importe_origen"] == "tabla y tipos del BCE" and x["precio_medio"] == 5.5, f"IAG: importe y precio medio de todas las filas, en euros: {x['importe_estimado_eur']} {x['precio_medio']}")
x = recompras.calcular([inf_iag], iag, H2)["semana"]["informes"][0]
ok(x["importe_estimado_eur"] == 6000.0 and x["importe_origen"] == "tabla, solo euros", "IAG sin tipos del BCE: importe parcial y marcado")

BBVA_INFORME = ("BBVA informa que ha realizado las siguientes operaciones sobre las acciones de BBVA en ejecución del Segundo Tramo entre el {} (ambos incluidos): El importe monetario "
                "de las acciones compradas hasta la fecha como consecuencia de la ejecución del Segundo Tramo asciende a {} euros, que representa, aproximadamente, el {}% del importe monetario máximo del Segundo Tramo.")
BBVA_CIERRE = ("BBVA comunica la finalización de la ejecución del Primer Tramo del Nuevo Programa Marco1 al haberse alcanzado el importe monetario máximo de 1.000 millones de euros. "
               "BBVA informa que ha realizado las siguientes operaciones sobre sus acciones propias en ejecución del Primer Tramo el 1 de octubre: 1 Los términos")
ok(recompras.acumulado_declarado(BBVA_INFORME.format("14 de diciembre y el 18 de diciembre de 2026", "754.791.461,90", "75,48")) == {"desde": "2026-12-14", "hasta": "2026-12-18", "acumulado_eur": 754791461.9},
   "BBVA 44166: periodo y acumulado declarados")
ok(recompras.acumulado_declarado(BBVA_CIERRE, date(2026, 10, 2)) == {"desde": "2026-10-01", "hasta": "2026-10-01", "acumulado_eur": 1000000000.0}, "BBVA 42985: el cierre de un tramo equivale a su importe máximo; un solo día, sin año")
ok(recompras.acumulado_declarado(BBVA_INFORME.format("22 y el 30 de junio de 2026", "1.000", "1"))["desde"] == "2026-06-22" and
   recompras.acumulado_declarado(BBVA_INFORME.format("30 de diciembre y el 5 de enero de 2027", "1.000", "1"))["desde"] == "2026-12-30", "Periodo: mes una sola vez y cambio de año")
ok(recompras.acumulado_declarado("El importe monetario máximo conjunto será de hasta 1.000 millones de euros. La ejecución dará comienzo el 14 de octubre de 2026.") is None, "Anuncio de un tramo: ni acumulado ni periodo")


def imagen(nreg, fecha, periodo, acumulado, pct):
    inf, _ = recompras.informe_desde_textos({"nreg": nreg, "isin": "ES0113211835", "empresa": "BBVA", "fecha": fecha, "texto": "La Sociedad comunica información relativa a la ejecución del programa", "enlace": "e"},
                                            [("u", BBVA_CIERRE if periodo is None else BBVA_INFORME.format(periodo, acumulado, pct))], H2)
    return inf


serie_bbva = [imagen("42954", "2026-09-30", "21 de septiembre y el 30 de septiembre de 2026", "937.716.638,05", "93,77"), imagen("42985", "2026-10-02", None, None, None),
              imagen("43208", "2026-10-19", "14 de octubre y el 16 de octubre de 2026", "79.043.373,31", "7,90"), imagen("43292", "2026-10-26", "19 de octubre y el 23 de octubre de 2026", "151.046.284,95", "15,10"),
              imagen("43872", "2026-11-30", "23 de noviembre y el 27 de noviembre de 2026", "477.606.550,43", "47,76"), imagen("43956", "2026-12-09", "30 de noviembre y el 8 de diciembre de 2026", "581.280.004,96", "58,13")]
ok(all(i["estado"] == "sin_filas" and i["acumulado_eur"] and i["finalizado"] == 0 for i in serie_bbva), "BBVA: sigue «sin filas», con el acumulado y el periodo guardados")
dec = recompras.importes_declarados(serie_bbva)
ok("42954" not in dec, "Importe declarado: el primer informe leído solo sirve de base")
ok(dec["42985"]["importe_eur"] == 62283361.95 and dec["42985"]["dias"] == ["2026-10-01"], f"Importe declarado: cierre del tramo, lo que faltaba hasta el máximo: {dec['42985']}")
ok(dec["43208"]["importe_eur"] == 79043373.31 and dec["43292"]["importe_eur"] == 72002911.64, "Importe declarado: tramo nuevo, cuenta entero; el siguiente, la diferencia")
ok(len(dec["43872"]["dias"]) == 25 and dec["43872"]["dias"][0] == "2026-10-26", "Importe declarado: si faltan informes por medio, la diferencia se reparte desde el anterior")
sem = {x["semana"]: x for x in recompras.serie_semanal([], None, {"43956": dec["43956"]})}
ok(sorted(sem) == ["2026-11-30", "2026-12-07"] and abs(sem["2026-11-30"]["importe_estimado_eur"] - 103673454.53 * 5 / 7) < 0.01 and sem["2026-12-07"]["acciones"] == 0 and sem["2026-12-07"]["empresas"] == 1,
   f"Serie: un periodo de dos semanas se reparte por días hábiles, sin acciones: {sem}")
salto = [serie_bbva[0], dict(serie_bbva[3], pct_programa="61.5")]
ok(recompras.importes_declarados(salto) == {}, "Importe declarado: un tramo nuevo que aparece muy avanzado no se carga entero a una semana")

# --- 1.1.0: la frase de la semana y la relectura --------------------------------------------------------------
merlin = dict(base, nreg="44185", isin="M", empresa="Merlin Properties", fecha_comunicado="2026-12-22", estado="sin_filas", acciones="0", precio_medio="", moneda="", importe_estimado_eur="", desde="", hasta="",
              dias="0", centros="", total_declarado="", coincide="", pct_programa="", finalizado="0", titulo=NO_FINES[0][1])
endesa = dict(merlin, nreg="44199", isin="N", empresa="Endesa", titulo=NO_FINES[2][1])
bb = imagen("44166", "2026-12-21", "14 de diciembre y el 18 de diciembre de 2026", "754.791.461,90", "75,48")
bb0 = imagen("44038", "2026-12-14", "9 de diciembre y el 11 de diciembre de 2026", "665.161.626,18", "66,52")
d = recompras.calcular([inf_iag, merlin, endesa, bb, bb0], iag, H2, TIPOS)
frase = recompras.frase_semana(d)
ok(frase == ("En los últimos siete días, 2 empresas del IBEX 35 han comunicado compras de acciones propias (BBVA e IAG): 2.000 acciones (sin contar las de BBVA, que publica la tabla como imagen) "
             "y unos 89,6 M€ estimados. Endesa y Merlin Properties han enviado además otros comunicados sobre su programa, sin una tabla de compras que se pueda leer."), f"Frase: solo cuenta quien ha comprado: {frase}")
ok(d["semana"]["empresas"] == 4 and d["semana"]["empresas_con_compras"] == 2, "JSON: comunicados de la semana y, aparte, empresas con compras")
frag = recompras.fragmento(dict(d, huella="x"))
ok("89,6 M€ (declarado)" in frag and "14/12/2026 – 18/12/2026" in frag and "tabla como imagen" in frag and "sin tabla de compras legible" in frag, "Fragmento: BBVA con su periodo e importe declarado; Endesa y Merlin, sin compras")
with tempfile.TemporaryDirectory() as tmp:
    antes = [dict(base, nreg="43055", isin="E", empresa="Endesa", fecha_comunicado="2026-10-05", desde="2026-09-28", hasta="2026-09-30", coincide="0", lector="1.0.1", intentos="1")]
    ops_antes = [{"nreg": "43055", "isin": "E", "empresa": "Endesa", "fecha": "2026-09-28", "centro": "XMAD", "operacion": "compra", "acciones": "330847", "precio": "40", "moneda": "EUR"}]
    fila_l = [{"nreg": "43055", "fecha": "2026-10-05", "isin": "E", "empresa": "Endesa", "texto": "Programa", "enlace": "e"}]
    ok([r["nreg"] for r in recompras.pendientes(fila_l, antes)] == ["43055"] and recompras.pendientes(fila_l, [dict(antes[0], coincide="1")]) == [], "Relectura: también lo que no coincidía con su total; lo que coincidía, no")
    ok([r["nreg"] for r in recompras.pendientes(fila_l, [dict(antes[0], coincide="1", lector="")])] == ["43055"], "Relectura: también lo leído antes de anotar el lector (ACS 43584 había perdido un día)")
    i2, o2, _ = recompras.recoger(fila_l, antes, ops_antes, H2, local=Path(tmp))
    ok(i2[0]["estado"] == "leido" and i2[0]["lector"] == "1.0.1" and i2[0]["intentos"] == 2 and o2 == ops_antes, "Relectura fallida: se conserva lo que ya se había leído")
    (Path(tmp) / "43055.txt").write_text(ENDESA_UN_DIGITO, encoding="utf-8")
    i3, o3, _ = recompras.recoger([dict(fila_l[0], fecha="2026-11-09")], i2, o2, H2, local=Path(tmp))
    ok(i3[0]["lector"] == recompras.LECTOR and i3[0]["intentos"] == 1 and i3[0]["coincide"] == 1 and sorted(o["acciones"] for o in o3) == [97, 135, 474], "Relectura correcta: sustituye las filas viejas")
    recompras.AVISOS.clear()
    ok(recompras.leer_tipos(Path(tmp) / "no_esta.csv") == {} and any("libras" in x for x in recompras.AVISOS), "Tipos del BCE: si no están, aviso y sigue")
    (Path(tmp) / "t.csv").write_text("fecha,divisa,unidades_por_euro\n2026-12-18,GBP,0.84\n2026-12-18,BRL,6.1\n", encoding="utf-8")
    ok(recompras.leer_tipos(Path(tmp) / "t.csv") == {"GBP": {"2026-12-18": 0.84}}, "Tipos del BCE: solo las monedas en que se compra")

print(f"{TOTAL - len(FALLOS)}/{TOTAL} comprobaciones superadas")
sys.exit(1 if FALLOS else 0)
