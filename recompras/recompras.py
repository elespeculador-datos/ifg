"""Recompras del IBEX 35 (indicador 17): qué empresas comunican compras de acciones propias, cuánto, a qué
precio medio y cuánto llevan ejecutado de su programa.

Fuente: los informes que las empresas envían a la CNMV como «Otra Información Relevante» en cumplimiento del
art. 5 del Reglamento (UE) 596/2014 y del art. 2 del Reglamento Delegado (UE) 2016/1052. El colector `cnmv`
ya los identifica (caja `recompras` de `cnmv/datos/ibex35.csv`); este colector abre cada comunicado nuevo,
descarga su PDF, lee las filas diarias con `filas.py` (fase 0, validado con ocho maquetas distintas) y
extrae del texto el acumulado del programa cuando consta.

Salidas en `--salida` (en el servidor, $ESPEC_DATOS_DIR/recompras/):
  fragmento-wp.html        bloque para la página, entre <!-- recompras:inicio HUELLA --> y <!-- recompras:fin -->
  index.html               página propia
  datos/ultima.json        lo que se publica (versionado)
  datos/informes.csv       estado: un registro por comunicado leído (memoria entre pasadas)
  datos/operaciones.csv    todas las filas diarias leídas (empresa, fecha, centro, acciones, precio)
  datos/semanal.csv        serie semanal del IBEX (acciones e importe estimado) desde la primera pasada

Importes en euros: las filas en libras (IAG en Londres) se convierten con el tipo de referencia del BCE de cada día, que
el colector `divisas` deja en `<datos>/divisas/datos/serie.csv`; las empresas que publican la tabla como imagen (BBVA)
entran con la diferencia entre los importes acumulados que ellas mismas declaran en el texto (desde la versión 1.1.0).

Lee el listado de comunicados de `--cnmv` (por defecto `<datos>/cnmv/datos/ibex35.csv`, donde `--datos` es la
carpeta madre de `--salida`; admite una URL). `--local CARPETA` evita la red: toma `ibex35.csv` y un
`<nreg>.txt` (texto de pdftotext) por comunicado de esa carpeta. Si no hay listado o no tiene comunicados de
recompra, el script se para sin escribir (DatosRaros). Importe estimado = acciones × precio medio ponderado
del informe (estimación de El Especulador; el importe exacto está en cada documento).

Sin personas físicas: no se guarda quién firma el informe. Sin predicción ni recomendación.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import filas  # noqa: E402

VERSION = "1.1.1"
PAGES = os.environ.get("ESPEC_DATOS_BASE", "https://elespeculador-datos.github.io/ifg/").rstrip("/") + "/recompras/"
WEB = "https://elespeculador.com"
CNMV = "https://www.cnmv.es"
CABECERAS = {"User-Agent": "Mozilla/5.0 (El Especulador, datos abiertos; +https://elespeculador.com)", "Accept-Language": "es-ES,es;q=0.9"}
PAUSA = 1.0
MAX_INFORMES = 40
VENTANA_DIAS = 45   # las filas de un informe son de las semanas anteriores al comunicado (siete sesiones, art. 2.3 del RD 2016/1052)
INTENTOS_MAX = 3
LECTOR = "1.1.0"   # lector de tablas: lo leído con otro lector (o sin anotar) «sin filas» o sin coincidir con su total se relee una vez
DIAS_SEMANA = 7
DIAS_EN_CURSO = 45
PCT_PRIMER_INFORME = 30.0   # tope del porcentaje ejecutado con que se da por bueno el primer informe de un tramo
DIAS_TIPO = 7       # antigüedad máxima del tipo del BCE con que se convierte una compra en otra moneda
SEMANAS_TABLA = 8
# Una semana se da por cerrada doce días después de su lunes: es la regla de la tarjeta (tarjetas/LEEME.md, medida del
# 27/12/2026: a los diez días faltaba por comunicar el 12 % del importe de mediana; a los quince, nada). Hasta la 1.1.0
# contaba como completa desde el lunes siguiente, con buena parte de los informes sin llegar: el martes 29/12/2026 la
# página daba la semana del 21/12, con 5 de 9 empresas, como «última semana completa, percentil 2».
DIAS_SEMANA_COMPLETA = 12
SEMANAS_PERCENTIL = 52
AVISOS: list[str] = []

CAMPOS_INFORMES = ["nreg", "isin", "empresa", "fecha_comunicado", "titulo", "enlace", "documento", "estado", "intentos", "filas",
                   "acciones", "precio_medio", "moneda", "importe_estimado_eur", "desde", "hasta", "dias", "centros", "total_declarado",
                   "coincide", "acciones_programa", "importe_programa_eur", "pct_programa", "pct_capital", "finalizado", "leido", "lector", "acumulado_eur"]
CAMPOS_OPERACIONES = ["nreg", "isin", "empresa", "fecha", "centro", "operacion", "acciones", "precio", "moneda"]


class DatosRaros(Exception):
    pass


def aviso(texto: str) -> None:
    AVISOS.append(texto)
    print(f"::warning::{texto}")


# --------------------------------------------------------------------------- lectura del listado y de los documentos
def leer_listado(origen: str) -> list[dict]:
    """Filas de `cnmv/datos/ibex35.csv` con caja `recompras` (ruta local o URL), de la más reciente a la más antigua."""
    if origen.startswith("http"):
        import requests
        r = requests.get(origen, headers=CABECERAS, timeout=60)
        r.raise_for_status()
        texto = r.text
    else:
        ruta = Path(origen)
        if not ruta.exists():
            raise DatosRaros(f"no existe el listado de la CNMV: {origen}")
        texto = ruta.read_text(encoding="utf-8")
    filas_ = [r for r in csv.DictReader(io.StringIO(texto)) if r.get("caja") == "recompras" and r.get("nreg")]
    if not filas_:
        raise DatosRaros("el listado de la CNMV no tiene comunicados de recompra")
    filas_.sort(key=lambda r: (r.get("fecha", ""), r["nreg"]), reverse=True)
    return filas_


ENLACE = re.compile(r'<a[^>]+href="([^"]+)"', re.I)


def enlaces_documentos(pagina: str) -> list[str]:
    """Direcciones absolutas de los documentos del comunicado (`webservices/verdocumento/ver?t=...`), sin repetir y en orden."""
    salida: list[str] = []
    for a in ENLACE.findall(pagina):
        a = html.unescape(a)
        if "verdocumento" not in a.lower():
            continue
        u = a if a.startswith("http") else CNMV + (a if a.startswith("/") else "/" + a)
        if u not in salida:
            salida.append(u)
    return salida


def texto_pdf(contenido: bytes) -> str:
    """Texto de un PDF con `pdftotext -layout` (poppler-utils). Cadena vacía si falla."""
    if not contenido.startswith(b"%PDF"):
        return ""
    try:
        p = subprocess.run(["pdftotext", "-layout", "-", "-"], input=contenido, capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return p.stdout.decode("utf-8", errors="replace") if p.returncode == 0 else ""


# --------------------------------------------------------------------------- lectura del texto
PCT_PROGRAMA = re.compile(r"(\d{1,3}(?:[.,]\d{1,2})?)\s*%\s*(?:del|sobre el)\s+importe\s+(?:monetario\s+)?m[áa]ximo", re.I)
IMPORTE_EUR = re.compile(r"(?:asciende a|alcanzado un importe de|importe(?: total)? de|por (?:un )?importe(?: total)? de)\s+([\d.]{4,}(?:,\d{1,2})?)\s*(?:euros|€|EUR)\b", re.I)
ACCIONES_PROGRAMA = re.compile(r"(?:asciende a|un total de|total de|ya se han adquirido)\s+([\d.]{5,})\s+(?:acciones|que representan|t[íi]tulos)", re.I)
CONTEXTO_PROGRAMA = re.compile(r"programa|hasta la fecha|hasta el d[íi]a|desde el inicio|acumulad|tramo", re.I)


def _con_contexto(plano: str, m: re.Match) -> bool:
    """La frase que rodea la coincidencia habla del programa entero (y no del total de la semana)."""
    ini = max(plano.rfind(". ", 0, m.start()), plano.rfind(": ", 0, m.start()), 0)
    fin = plano.find(". ", m.end())
    frase = plano[ini:fin if fin != -1 else m.end() + 120]
    return bool(CONTEXTO_PROGRAMA.search(frase))
PCT_CAPITAL = re.compile(r"representan?\s+(?:aproximadamente\s+)?el\s+(\d{1,2}(?:[.,]\d{1,2})?)\s*%\s+del\s+capital\s+social", re.I)
# Fin del programa. Manda el título del comunicado; si no dice nada, el texto, y solo con frases que lo dan por hecho: los
# avisos de un programa nuevo hablan de su «finalización» en condicional o citan la del programa anterior (Merlin, 22/12/2026).
TITULO_FIN = re.compile(r" (?:finalizacion|finaliza|finalizad[oa]|terminacion|termina|terminad[oa]|conclusion|concluye|concluid[oa]|completad[oa]|"
                        r"(?:fin|final)(?: del?)? programa) ")
TITULO_FIN_TRAMO = re.compile(r" (?:finalizacion|finaliza|terminacion|conclusion|fin|final)(?: del?)?(?: la ejecucion del?)?(?: \w+)? tramo ")
TITULO_INICIO = re.compile(r" (?:inicio|inicia|lanzamiento|lanza|aprobacion|aprueba|aprobado|terminos|reanudacion|reanuda|puesta en marcha|pone en marcha|nuevo programa) ")
FIN_TEXTO = re.compile(r"programa[^.;]{0,90}?\bha\s+(?:quedado\s+)?finalizado\b|\bha\s+finalizado\s+la\s+ejecuci[óo]n\s+del\s+programa|"
                       r"\bd(?:a|an|ar)\s+por\s+(?:finalizado|terminado|concluido)\s+el\s+programa|"
                       r"\bcomunica(?:mos)?\s+la\s+finalizaci[óo]n\s+del\s+programa|programa[^.;]{0,60}?\bse\s+considera\s+finalizado|"
                       r"programa[^.;]{0,60}?\bqueda\s+(?:\w+\s+){0,4}finalizado|\bse\s+produce\s+su\s+finalizaci[óo]n|"
                       r"programa\s+de\s+recompra\s+ha\s+(?:concluido|terminado)|(?P<fin>\bse\s+pone\s+fin\s+a(?:l|\s+dicho)\s+programa)", re.I)
ALCANZADO = re.compile(r"alcanzado\s+(?:el\s+importe|la\s+inversi[óo]n)(?:\s+monetari[oa])?\s+m[áa]xim[oa]", re.I)


def _llano(t: str) -> str:
    """Minúsculas, sin tildes ni signos, con un espacio a cada lado: para buscar palabras enteras."""
    t = "".join(c for c in unicodedata.normalize("NFKD", t or "") if not unicodedata.combining(c)).lower()
    return " " + re.sub(r"[^a-z0-9]+", " ", t).strip() + " "


def fin_en_titulo(titulo: str) -> bool | None:
    """True si el título dice que el programa ha terminado, False si anuncia uno, None si no dice ni lo uno ni lo otro."""
    t = _llano(titulo)
    if TITULO_FIN.search(t) and not TITULO_FIN_TRAMO.search(t):
        return True
    return False if TITULO_INICIO.search(t) else None


def programa_terminado(titulo: str, texto: str) -> bool:
    """El comunicado da por terminado el programa: por el título o, si calla, por una frase del texto que lo dé por hecho y no
    hable de un tramo (terminar un tramo no es terminar el programa)."""
    dice = fin_en_titulo(titulo)
    if dice is not None:
        return dice
    plano = re.sub(r"\s+", " ", texto or "")
    for m in FIN_TEXTO.finditer(plano):
        frase = plano[max(plano.rfind(". ", 0, m.end()) + 1, 0):m.end()]
        if m.group("fin") or not re.search(r"\btramo\b", frase, re.I):
            return True
    return False


# --------------------------------------------------------------------------- tabla como imagen: periodo y acumulado declarados
MES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9,
       "octubre": 10, "noviembre": 11, "diciembre": 12}
PERIODO = re.compile(r"entre\s+el\s+(\d{1,2})(?:\s+de\s+([a-z]+))?(?:\s+de\s+(\d{4}))?\s+y\s+el\s+(\d{1,2})\s+de\s+([a-z]+)\s+de\s+(\d{4})", re.I)
UN_DIA = re.compile(r"\bel\s+(\d{1,2})\s+de\s+([a-z]+)(?:\s+de\s+(\d{4}))?\s*[:(]", re.I)
ACUMULADO = re.compile(r"acciones\s+(?:compradas|adquiridas)\s+hasta\s+la\s+fecha[^.]{0,200}?\basciende\s+a\s+([\d.]+(?:,\d{1,2})?)\s*(?:euros|€)", re.I)
MAXIMO_ALCANZADO = re.compile(r"alcanzado\s+el\s+importe\s+monetario\s+m[áa]ximo\s+de\s+([\d.]+(?:,\d{1,2})?)\s*(millones\s+de\s+)?(?:euros|€)", re.I)


def acumulado_declarado(texto: str, fecha_comunicado: date | None = None) -> dict | None:
    """Importe de las acciones compradas hasta la fecha y periodo del informe, cuando el texto declara los dos. El último
    informe de un tramo no da el acumulado, sino que se ha alcanzado el importe máximo: vale lo mismo. None si falta algo."""
    plano = re.sub(r"\s+", " ", texto or "")
    a = ACUMULADO.search(plano)
    m = None if a else MAXIMO_ALCANZADO.search(plano)
    if not a and not m:
        return None
    acumulado = _num_es(a.group(1)) if a else _num_es(m.group(1)) * (1e6 if m.group(2) else 1)
    i = plano.lower().find("siguientes operaciones")
    cola = plano[i:] if i >= 0 else plano
    try:
        if p := PERIODO.search(cola):
            d1, m1, a1, d2, m2, a2 = p.groups()
            hasta = date(int(a2), MES[m2.lower()], int(d2))
            mes1 = MES[m1.lower()] if m1 else hasta.month
            desde = date(int(a1) if a1 else hasta.year - (mes1 > hasta.month), mes1, int(d1))
        elif (u := UN_DIA.search(cola)) and (u.group(3) or fecha_comunicado):
            mes = MES[u.group(2).lower()]
            anio = int(u.group(3)) if u.group(3) else fecha_comunicado.year - (mes > fecha_comunicado.month)
            desde = hasta = date(anio, mes, int(u.group(1)))
        else:
            return None
    except (KeyError, ValueError):
        return None
    if not desde <= hasta or (hasta - desde).days > VENTANA_DIAS:
        return None
    return {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "acumulado_eur": round(acumulado, 2)}


def _num_es(t: str) -> float:
    return float(t.replace(".", "").replace(",", "."))


def resumen_programa(texto: str, titulo: str = "") -> dict:
    """Acumulado del programa según el texto del informe: porcentaje ejecutado del importe máximo, importe en euros,
    acciones acumuladas, porcentaje del capital y si el programa ha terminado (programa_terminado). None en lo que no consta."""
    plano = re.sub(r"\s+", " ", texto)
    out = {"pct_programa": None, "importe_programa_eur": None, "acciones_programa": None, "pct_capital": None, "finalizado": False}
    m = PCT_PROGRAMA.search(plano)
    if m:
        out["pct_programa"] = round(float(m.group(1).replace(",", ".")), 2)
    importes = [_num_es(m.group(1)) for m in IMPORTE_EUR.finditer(plano) if _con_contexto(plano, m)]
    importes = [x for x in importes if x >= 100_000]
    if importes:
        out["importe_programa_eur"] = max(importes)
    for m in ACCIONES_PROGRAMA.finditer(plano):
        if _con_contexto(plano, m):
            out["acciones_programa"] = int(_num_es(m.group(1)))
            break
    m = PCT_CAPITAL.search(plano)
    if m:
        out["pct_capital"] = round(float(m.group(1).replace(",", ".")), 2)
    if programa_terminado(titulo, texto):
        out["finalizado"] = True
        if out["pct_programa"] is None and ALCANZADO.search(plano):
            out["pct_programa"] = 100.0
    return out


def analizar(texto: str, fecha_comunicado: date | None = None, titulo: str = "") -> dict:
    """Filas, resumen y acumulado del programa de un informe. `coincide` compara la suma de acciones con el total
    declarado (None si el documento no lo declara). Con `fecha_comunicado`, una fila fuera de la ventana del informe
    (de VENTANA_DIAS días antes del comunicado al propio día) delata una fecha mal leída: si el otro orden de las
    fechas dd/dd/aaaa (mes/día) deja más filas dentro, se lee así; las que sigan fuera se descartan con aviso. También se
    prueba si no ha salido ninguna fila: ArcelorMittal mezcla los dos órdenes en líneas sin hora (comunicado 41723)."""
    f = filas.leer_filas(texto, referencia=fecha_comunicado)
    fuera: list[dict] = []
    if fecha_comunicado is not None:
        def dentro(x):
            return fecha_comunicado - timedelta(days=VENTANA_DIAS) <= date.fromisoformat(x["fecha"]) <= fecha_comunicado
        if not f or not all(dentro(x) for x in f):
            otro = filas.leer_filas(texto, orden="md", referencia=fecha_comunicado)
            if sum(1 for x in otro if dentro(x)) > sum(1 for x in f if dentro(x)):
                f = otro
            fuera = [x for x in f if not dentro(x)]
            f = [x for x in f if dentro(x)]
    r = filas.resumen(f)
    declarados = filas.totales_declarados(texto)
    coincide = None
    if declarados and r["acciones"]:
        coincide = r["acciones"] in declarados
    return {"filas": f, "resumen": r, "declarados": declarados, "coincide": coincide, "programa": resumen_programa(texto, titulo), "fuera": fuera,
            "acumulado": None if f else acumulado_declarado(texto, fecha_comunicado)}


# --------------------------------------------------------------------------- estado entre pasadas
def cargar_estado(carpeta: Path) -> tuple[list[dict], list[dict]]:
    informes, operaciones = [], []
    if (carpeta / "informes.csv").exists():
        with (carpeta / "informes.csv").open(encoding="utf-8", newline="") as fh:
            informes = list(csv.DictReader(fh))
    if (carpeta / "operaciones.csv").exists():
        with (carpeta / "operaciones.csv").open(encoding="utf-8", newline="") as fh:
            operaciones = list(csv.DictReader(fh))
    return informes, operaciones


def fuera_de_plazo(e: dict) -> bool:
    """Informe leído con operaciones fuera de su ventana (antes de VENTANA_DIAS días o después del comunicado): fechas
    mal leídas por una versión anterior del lector. Se relee (con el límite de INTENTOS_MAX)."""
    try:
        c, d0, d1 = (date.fromisoformat(e[k]) for k in ("fecha_comunicado", "desde", "hasta"))
    except (KeyError, TypeError, ValueError):
        return False
    return d0 < c - timedelta(days=VENTANA_DIAS) or d1 > c


def releer(e: dict) -> bool:
    """Leído con otro LECTOR y «sin filas», o con una suma que no coincide con el total que declara, o antes de anotar el lector
    (hasta el 24/11/2026: a ACS 43584 le faltaba el último día): el lector nuevo puede sacar más. Se relee una vez; si la
    descarga falla, lo leído se conserva y se reintenta (hasta 2 × INTENTOS_MAX en total)."""
    lector = e.get("lector") or ""
    return (lector != LECTOR and int(e.get("intentos") or 0) < 2 * INTENTOS_MAX
            and (e.get("estado") == "sin_filas" or e.get("coincide") in (0, "0") or (e.get("estado") == "leido" and not lector)))


def pendientes(listado: list[dict], informes: list[dict]) -> list[dict]:
    """Comunicados del listado sin leer, con error o leídos con fechas fuera de plazo (fuera_de_plazo), con menos de
    INTENTOS_MAX intentos, y los que hay que releer porque ha cambiado el lector (releer), del más reciente al más antiguo."""
    estado = {i["nreg"]: i for i in informes}
    out = []
    for r in listado:
        e = estado.get(r["nreg"])
        quedan = e is not None and int(e.get("intentos") or 0) < INTENTOS_MAX
        if e is None or releer(e) or (quedan and (e.get("estado") == "error" or (e.get("estado") == "leido" and fuera_de_plazo(e)))):
            out.append(r)
    return out


def _informe_base(r: dict) -> dict:
    return {"nreg": r["nreg"], "isin": r.get("isin", ""), "empresa": r.get("empresa", ""), "fecha_comunicado": (r.get("fecha") or "")[:10],
            "titulo": r.get("texto", ""), "enlace": r.get("enlace", ""), "documento": "", "estado": "error", "intentos": 0, "filas": 0,
            "acciones": 0, "precio_medio": "", "moneda": "", "importe_estimado_eur": "", "desde": "", "hasta": "", "dias": 0, "centros": "",
            "total_declarado": "", "coincide": "", "acciones_programa": "", "importe_programa_eur": "", "pct_programa": "", "pct_capital": "",
            "finalizado": "", "leido": "", "lector": LECTOR, "acumulado_eur": ""}


def informe_desde_textos(r: dict, textos: list[tuple[str, str]], hoy: date) -> tuple[dict, list[dict]]:
    """Construye el registro del comunicado a partir de los textos de sus documentos [(url, texto)]. Usa el primer
    documento con filas; si ninguno las tiene, el acumulado del programa del primero con texto (estado `sin_filas`)."""
    inf = _informe_base(r)
    inf["leido"] = hoy.isoformat()
    ops: list[dict] = []
    elegido = None
    try:
        fecha_com = date.fromisoformat((r.get("fecha") or "")[:10])
    except ValueError:
        fecha_com = None
    for url, texto in textos:
        if not texto.strip():
            continue
        a = analizar(texto, fecha_com, r.get("texto", ""))
        if a["filas"] and (elegido is None or not elegido[1]["filas"]):
            elegido = (url, a)
        elif elegido is None:
            elegido = (url, a)
    if elegido is None:
        inf["estado"] = "sin_texto"
        return inf, ops
    url, a = elegido
    inf["documento"] = url
    p = a["programa"]
    for k in ("acciones_programa", "importe_programa_eur", "pct_programa", "pct_capital"):
        inf[k] = "" if p[k] is None else p[k]
    inf["finalizado"] = 1 if p["finalizado"] else 0
    if not a["filas"]:
        inf["estado"] = "sin_filas"
        if a["acumulado"]:
            inf.update(a["acumulado"])
        return inf, ops
    rs = a["resumen"]
    inf["estado"] = "leido"
    inf["filas"] = rs["filas"]
    inf["acciones"] = rs["acciones"]
    monedas = rs["precio_medio"]
    inf["moneda"] = "+".join(sorted(monedas))
    inf["precio_medio"] = monedas.get("EUR", next(iter(monedas.values()), ""))
    eur = [f for f in a["filas"] if f["moneda"] == "EUR" and f["operacion"] == "compra" and not f["detalle"]]
    inf["importe_estimado_eur"] = round(sum(f["acciones"] * f["precio"] for f in eur), 2) if eur else ""
    inf["desde"], inf["hasta"], inf["dias"] = rs["desde"], rs["hasta"], rs["dias"]
    inf["centros"] = "+".join(rs["centros"])
    inf["total_declarado"] = a["declarados"][0] if a["declarados"] else ""
    inf["coincide"] = "" if a["coincide"] is None else (1 if a["coincide"] else 0)
    if a["fuera"]:
        aviso(f"recompras: {inf['empresa']} nreg {inf['nreg']}: {len(a['fuera'])} filas con fecha fuera de la ventana del comunicado "
              f"({', '.join(sorted({x['fecha'] for x in a['fuera']}))}); descartadas")
    if a["coincide"] is False:
        aviso(f"recompras: {inf['empresa']} nreg {inf['nreg']}: la suma de filas ({rs['acciones']}) no coincide con el total declarado {a['declarados']}; a verificar")
    for f in a["filas"]:
        if f["detalle"]:
            continue
        ops.append({"nreg": inf["nreg"], "isin": inf["isin"], "empresa": inf["empresa"], "fecha": f["fecha"], "centro": f["centro"],
                    "operacion": f["operacion"], "acciones": f["acciones"], "precio": f["precio"], "moneda": f["moneda"]})
    return inf, ops


def descargar_textos(sesion, enlace: str) -> list[tuple[str, str]]:
    """Textos de los PDF enlazados desde la página del comunicado en la CNMV (hasta tres documentos)."""
    p = sesion.get(enlace, timeout=60)
    p.raise_for_status()
    textos = []
    for u in enlaces_documentos(p.text)[:3]:
        time.sleep(PAUSA)
        g = sesion.get(u, timeout=120)
        if g.status_code != 200:
            continue
        textos.append((u, texto_pdf(g.content)))
    return textos


def recoger(listado: list[dict], informes: list[dict], operaciones: list[dict], hoy: date, local: Path | None = None,
            maximo: int = MAX_INFORMES, guardar_textos: Path | None = None) -> tuple[list[dict], list[dict], int]:
    """Lee los comunicados pendientes (red, o `<nreg>.txt` de `local`) y actualiza informes y operaciones. Devuelve
    las listas nuevas y cuántos comunicados se han procesado. `guardar_textos` guarda el texto de cada documento
    descargado como `<nreg>[_n].txt` (para depurar maquetas nuevas y construir pruebas)."""
    por_nreg = {i["nreg"]: dict(i) for i in informes}
    ops = [dict(o) for o in operaciones]
    sesion = None
    if local is None:
        import requests
        sesion = requests.Session()
        sesion.headers.update(CABECERAS)
    hechos = 0
    for r in pendientes(listado, informes)[:maximo]:
        previo = por_nreg.get(r["nreg"])
        intentos = int(previo.get("intentos") or 0) + 1 if previo and not releer(previo) else 1
        try:
            if local is not None:
                ruta = local / f"{r['nreg']}.txt"
                textos = [(f"local:{ruta.name}", ruta.read_text(encoding="utf-8"))] if ruta.exists() else []
            else:
                textos = descargar_textos(sesion, r["enlace"])
                time.sleep(PAUSA)
            if guardar_textos is not None:
                guardar_textos.mkdir(parents=True, exist_ok=True)
                for n, (_, t) in enumerate(textos):
                    (guardar_textos / (f"{r['nreg']}.txt" if n == 0 else f"{r['nreg']}_{n}.txt")).write_text(t, encoding="utf-8")
            inf, nuevas = informe_desde_textos(r, textos, hoy)
        except Exception as e:  # red o lectura: se reintenta en la siguiente pasada
            inf = _informe_base(r)
            inf["estado"] = "error"
            aviso(f"recompras: {r.get('empresa', '')} nreg {r['nreg']}: {type(e).__name__}: {str(e)[:120]} (intento {intentos})")
            nuevas = []
        if previo and releer(previo) and inf["estado"] in ("error", "sin_texto"):   # relectura fallida: vale lo que ya había
            previo["intentos"] = int(previo.get("intentos") or 0) + 1
            hechos += 1
            continue
        inf["intentos"] = intentos
        por_nreg[r["nreg"]] = inf
        ops = [o for o in ops if o["nreg"] != r["nreg"]] + nuevas
        hechos += 1
    nuevos = sorted(por_nreg.values(), key=lambda i: (i["fecha_comunicado"], i["nreg"]), reverse=True)
    ops.sort(key=lambda o: (o["fecha"], o["empresa"], o["centro"]), reverse=True)
    return nuevos, ops, hechos


# --------------------------------------------------------------------------- cálculo
def _f(v, default=None):
    try:
        return float(v) if v not in ("", None) else default
    except (TypeError, ValueError):
        return default


def leer_tipos(ruta: Path) -> dict[str, dict[str, float]]:
    """Tipos de referencia del BCE del colector `divisas` (unidades de divisa por euro): {moneda: {fecha: tipo}}. Vacío si no está."""
    tipos: dict[str, dict[str, float]] = {}
    try:
        with ruta.open(encoding="utf-8", newline="") as fh:
            for f in csv.DictReader(fh):
                v = _f(f.get("unidades_por_euro"))
                if f.get("divisa") in ("GBP", "USD") and v:
                    tipos.setdefault(f["divisa"], {})[f["fecha"]] = v
    except OSError:
        aviso(f"recompras: no está {ruta.name} de divisas: las compras en libras quedan fuera del importe en euros")
    return tipos


def en_euros(importe: float, moneda: str, fecha: str, tipos: dict[str, dict[str, float]] | None) -> float | None:
    """Importe en euros. Una moneda distinta se convierte con el tipo del BCE de ese día o el último de los siete anteriores
    (fines de semana y festivos); None si no lo hay."""
    if moneda == "EUR":
        return importe
    serie = (tipos or {}).get(moneda, {})
    d = date.fromisoformat(fecha)
    for k in range(DIAS_TIPO + 1):
        t = serie.get((d - timedelta(days=k)).isoformat())
        if t:
            return importe / t
    return None


def importes_declarados(informes: list[dict]) -> dict[str, dict]:
    """Importe de cada informe con la tabla como imagen (BBVA): la diferencia entre su acumulado declarado y el del informe
    anterior de la misma empresa. {nreg: {isin, empresa, importe_eur, dias}}; `dias`, los días hábiles del periodo.
    - Un acumulado que baja es un programa o un tramo nuevo: su primer informe cuenta entero, salvo que ya lleve más de
      PCT_PRIMER_INFORME del máximo, que delata informes anteriores sin leer.
    - El primer informe leído de una empresa solo sirve de base: puede venir de un tramo empezado antes.
    - El periodo va del día siguiente al informe anterior al último día de este, aunque falte alguno por medio."""
    por_empresa: dict[str, list[dict]] = {}
    for i in informes:
        if i.get("estado") == "sin_filas" and _f(i.get("acumulado_eur")) and i.get("desde") and i.get("hasta"):
            por_empresa.setdefault(i["isin"] or i["empresa"], []).append(i)
    out: dict[str, dict] = {}
    for lista in por_empresa.values():
        lista.sort(key=lambda i: (i["hasta"], i["fecha_comunicado"], i["nreg"]))
        previo = None
        for i in lista:
            acumulado, desde, hasta = _f(i["acumulado_eur"]), date.fromisoformat(i["desde"]), date.fromisoformat(i["hasta"])
            if previo is None:
                importe = 0.0
            elif acumulado >= previo[0]:
                importe, desde = acumulado - previo[0], previo[1] + timedelta(days=1)
            else:
                importe = acumulado if (_f(i.get("pct_programa")) or 0) <= PCT_PRIMER_INFORME else 0.0
            dias = [d for k in range((hasta - desde).days + 1) if (d := desde + timedelta(days=k)).weekday() < 5]
            if importe > 0 and dias:
                out[i["nreg"]] = {"isin": i["isin"], "empresa": i["empresa"], "importe_eur": round(importe, 2), "dias": [d.isoformat() for d in dias]}
            previo = (acumulado, hasta)
    return out


def ultimo_por_empresa(informes: list[dict], desde: str) -> list[dict]:
    """El comunicado más reciente de cada empresa con fecha de comunicado >= desde (cualquier estado salvo error)."""
    vistos = {}
    for i in sorted(informes, key=lambda i: (i["fecha_comunicado"], i["nreg"]), reverse=True):
        if i["fecha_comunicado"] < desde or i.get("estado") in ("error", "sin_texto"):
            continue
        vistos.setdefault(i["isin"] or i["empresa"], i)
    return sorted(vistos.values(), key=lambda i: (-(_f(i.get("importe_estimado_eur"), 0) or 0), i["empresa"]))


def serie_semanal(operaciones: list[dict], tipos: dict | None = None, declarados: dict[str, dict] | None = None) -> list[dict]:
    """Por semana ISO (lunes): empresas, acciones e importe estimado en euros. El importe suma las filas de las tablas (las de
    otra moneda, convertidas con `tipos`) y los importes declarados de las empresas sin tabla legible, repartidos por igual
    entre los días hábiles de su periodo; esas empresas no declaran acciones, así que no suman en esa columna."""
    semanas: dict[str, dict] = {}

    def semana_de(fecha: str) -> dict:
        d = date.fromisoformat(fecha)
        lunes = (d - timedelta(days=d.weekday())).isoformat()
        return semanas.setdefault(lunes, {"semana": lunes, "empresas": set(), "acciones": 0, "importe_estimado_eur": 0.0})

    for o in operaciones:
        if o.get("operacion", "compra") != "compra":
            continue
        s = semana_de(o["fecha"])
        s["empresas"].add(o["isin"] or o["empresa"])
        s["acciones"] += int(float(o["acciones"]))
        s["importe_estimado_eur"] += en_euros(int(float(o["acciones"])) * float(o["precio"]), o.get("moneda") or "EUR", o["fecha"], tipos) or 0.0
    for x in (declarados or {}).values():
        for f in x["dias"]:
            s = semana_de(f)
            s["empresas"].add(x["isin"] or x["empresa"])
            s["importe_estimado_eur"] += x["importe_eur"] / len(x["dias"])
    out = []
    for lunes in sorted(semanas):
        s = semanas[lunes]
        out.append({"semana": lunes, "empresas": len(s["empresas"]), "acciones": s["acciones"], "importe_estimado_eur": round(s["importe_estimado_eur"], 2)})
    return out


def percentil(valor: float, historico: list[float]) -> float | None:
    """Percentil (débil) de `valor` entre `historico`; None con menos de SEMANAS_PERCENTIL observaciones."""
    if len(historico) < SEMANAS_PERCENTIL:
        return None
    return round(100.0 * sum(1 for h in historico if h <= valor) / len(historico), 1)


def importe_informe(i: dict, filas_informe: list[dict], tipos: dict | None, declarados: dict[str, dict]) -> tuple[float | None, str | None]:
    """Importe en euros de un informe y de dónde sale: «tabla», «tabla y tipos del BCE», «tabla, solo euros» (falta el tipo de
    alguna fila) o «acumulado declarado»."""
    if i["nreg"] in declarados:
        return declarados[i["nreg"]]["importe_eur"], "acumulado declarado"
    compras = [o for o in filas_informe if o.get("operacion", "compra") == "compra"]
    if not compras:   # sin sus filas a mano: lo que se anotó al leer, que solo sumaba las de euros
        v = _f(i["importe_estimado_eur"])
        return v, None if v is None else ("tabla, solo euros" if "+" in (i.get("moneda") or "") else "tabla")
    euros = [en_euros(int(float(o["acciones"])) * float(o["precio"]), o.get("moneda") or "EUR", o["fecha"], tipos) for o in compras]
    con = [e for e in euros if e is not None]
    if not con:
        return None, None
    otra = any((o.get("moneda") or "EUR") != "EUR" for o in compras)
    return round(sum(con), 2), "tabla, solo euros" if len(con) < len(euros) else ("tabla y tipos del BCE" if otra else "tabla")


def calcular(informes: list[dict], operaciones: list[dict], hoy: date, tipos: dict | None = None) -> dict:
    # El título manda sobre lo que se anotó al leer: así se corrigen también los informes leídos con la regla anterior.
    informes = [{**i, "finalizado": i.get("finalizado") if (t := fin_en_titulo(i.get("titulo", ""))) is None else int(t)} for i in informes]
    declarados = importes_declarados(informes)
    por_nreg: dict[str, list[dict]] = {}
    for o in operaciones:
        por_nreg.setdefault(o.get("nreg", ""), []).append(o)
    desde_semana = (hoy - timedelta(days=DIAS_SEMANA)).isoformat()
    desde_curso = (hoy - timedelta(days=DIAS_EN_CURSO)).isoformat()
    semana = ultimo_por_empresa(informes, desde_semana)
    en_curso = ultimo_por_empresa(informes, desde_curso)
    serie = serie_semanal(operaciones, tipos, declarados)
    completas = [s for s in serie if s["semana"] <= (hoy - timedelta(days=DIAS_SEMANA_COMPLETA)).isoformat()]
    ultima = completas[-1] if completas else None
    pct = percentil(ultima["importe_estimado_eur"], [s["importe_estimado_eur"] for s in completas]) if ultima else None

    def fila(i: dict) -> dict:
        importe, origen = importe_informe(i, por_nreg.get(i["nreg"], []), tipos, declarados)
        acciones, precio = int(float(i["acciones"] or 0)), _f(i["precio_medio"])
        if origen == "tabla y tipos del BCE" and acciones:   # varias monedas ya en euros: el precio medio de todas las filas
            precio = round(importe / acciones, 4)
        return {"empresa": i["empresa"], "isin": i["isin"], "nreg": i["nreg"], "fecha_comunicado": i["fecha_comunicado"], "titulo": i["titulo"],
                "enlace": i["enlace"], "documento": i["documento"], "estado": i["estado"], "desde": i["desde"] or None, "hasta": i["hasta"] or None,
                "dias": int(i["dias"] or 0), "acciones": acciones, "precio_medio": precio, "moneda": i["moneda"] or None,
                "importe_estimado_eur": importe, "importe_origen": origen, "centros": (i["centros"] or "").split("+") if i["centros"] else [],
                "total_declarado": int(float(i["total_declarado"])) if i["total_declarado"] not in ("", None) else None,
                "coincide": None if i["coincide"] in ("", None) else bool(int(i["coincide"])),
                "pct_programa": _f(i["pct_programa"]), "importe_programa_eur": _f(i["importe_programa_eur"]),
                "acciones_programa": int(float(i["acciones_programa"])) if i["acciones_programa"] not in ("", None) else None,
                "pct_capital": _f(i["pct_capital"]), "finalizado": bool(int(i["finalizado"] or 0))}

    semana_f = sorted((fila(i) for i in semana), key=lambda x: (-(x["importe_estimado_eur"] or 0), x["empresa"]))
    con_compras = [x for x in semana_f if x["importe_estimado_eur"] or x["acciones"]]
    curso_f = [fila(i) for i in en_curso if not int(i.get("finalizado") or 0)]
    terminados = [fila(i) for i in en_curso if int(i.get("finalizado") or 0)]
    leidos = [i for i in informes if i.get("estado") == "leido"]
    return {
        "version": VERSION, "fecha": hoy.isoformat(), "fuente": "CNMV, Otra Información Relevante (informes de operaciones con acciones propias, art. 2 del Reglamento Delegado 2016/1052)",
        "semana": {"desde": desde_semana, "hasta": hoy.isoformat(), "empresas": len(semana_f), "empresas_con_compras": len(con_compras),
                   "acciones": sum(x["acciones"] for x in semana_f), "importe_estimado_eur": round(sum(x["importe_estimado_eur"] or 0 for x in semana_f), 2),
                   "informes": semana_f},
        "en_curso": {"dias": DIAS_EN_CURSO, "empresas": len(curso_f), "programas": curso_f, "terminados": terminados},
        "serie": {"semanas": serie[-SEMANAS_TABLA:], "n_semanas": len(completas), "ultima_completa": ultima, "percentil_ultima": pct,
                  "desde": serie[0]["semana"] if serie else None},
        "cobertura": {"informes_leidos": len(leidos), "informes_sin_filas": sum(1 for i in informes if i.get("estado") == "sin_filas"),
                      "informes_error": sum(1 for i in informes if i.get("estado") == "error"),
                      "coinciden": sum(1 for i in leidos if i.get("coincide") in (1, "1")), "no_coinciden": sum(1 for i in leidos if i.get("coincide") in (0, "0")),
                      "primer_comunicado": min((i["fecha_comunicado"] for i in informes), default=None)},
        "nota": "Importe estimado = acciones × precio medio ponderado del informe (estimación de El Especulador; el importe exacto figura en cada documento). "
                "Las compras en libras se pasan a euros con el tipo de referencia del BCE de cada día. Las empresas que publican la tabla como imagen (BBVA) "
                "entran con la diferencia entre los importes acumulados que declaran, repartida por días hábiles, y no suman en las acciones. "
                "Las filas se leen de la tabla diaria de cada informe y se contrastan con el total que declara el documento cuando lo hay.",
    }


def huella(d: dict) -> str:
    """SHA-256 (12 caracteres) del contenido publicado, sin la fecha de la pasada ni los bordes de la ventana de siete
    días: solo cambia si cambian los comunicados, las operaciones o la serie."""
    base = {k: v for k, v in d.items() if k not in ("fecha", "huella")}
    base["semana"] = {k: v for k, v in d["semana"].items() if k not in ("desde", "hasta")}
    return hashlib.sha256(json.dumps(base, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]


# --------------------------------------------------------------------------- textos y HTML
def _eur(v) -> str:
    if v is None:
        return "—"
    if abs(v) >= 1e6:
        return f"{v / 1e6:.1f}".replace(".", ",") + " M€"
    return f"{v:,.0f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _n(v) -> str:
    return "—" if v is None else f"{int(v):,}".replace(",", ".")


def _precio(v, moneda) -> str:
    if v is None:
        return "—"
    simbolo = {"EUR": "€", "GBP": "£", "USD": "USD"}.get((moneda or "EUR").split("+")[0], "")
    return f"{v:.4f}".replace(".", ",") + f" {simbolo}".rstrip()


def _pct(v) -> str:
    return "—" if v is None else f"{v:.2f}".replace(".", ",") + " %"


def _fecha_es(v) -> str:
    v = (v or "")[:10]
    return f"{v[8:10]}/{v[5:7]}/{v[0:4]}" if len(v) == 10 else "—"


def _periodo(x: dict) -> str:
    if not x["desde"]:
        return "—"
    if x["desde"] == x["hasta"]:
        return _fecha_es(x["desde"])
    return f"{_fecha_es(x['desde'])} – {_fecha_es(x['hasta'])}"


def _lista(nombres: list[str]) -> str:
    """«a», «a y b», «a, b y c»; «e» en vez de «y» ante «i» (Repsol e IAG)."""
    if len(nombres) < 2:
        return "".join(nombres)
    y = "e" if nombres[-1][:1].lower() in ("i", "í") else "y"
    return ", ".join(nombres[:-1]) + f" {y} {nombres[-1]}"


def frase_semana(d: dict) -> str:
    """Qué empresas han comunicado compras en siete días y cuánto suman. Las que han enviado otra cosa (el inicio de un
    programa, un tramo nuevo) van aparte: no han comunicado compras."""
    s = d["semana"]
    con = [x for x in s["informes"] if x["importe_estimado_eur"] or x["acciones"]]
    sin = [x["empresa"] for x in s["informes"] if not (x["importe_estimado_eur"] or x["acciones"])]
    otros = (f" {_lista(sorted(sin))} {'ha' if len(sin) == 1 else 'han'} enviado además otros comunicados sobre su programa, sin una tabla de compras que se pueda leer."
             if sin else "")
    if not con:
        return "Ninguna empresa del IBEX 35 ha comunicado compras de acciones propias en los últimos siete días." + otros.replace(" además", "")
    nombres = [x["empresa"] for x in con]
    lista = _lista(nombres) if len(con) <= 3 else ", ".join(nombres[:3]) + (f" y otras {len(con) - 3}" if len(con) > 4 else " y otra")
    imagen = [x["empresa"] for x in con if not x["acciones"]]
    acciones = (f"{_n(s['acciones'])} acciones" + (f" (sin contar las de {_lista(imagen)}, que publica la tabla como imagen)" if len(imagen) == 1 else
                f" (sin contar las de {_lista(imagen)}, que publican la tabla como imagen)" if imagen else "")) if s["acciones"] else ""
    importe = f"unos {_eur(s['importe_estimado_eur'])} estimados" if s["importe_estimado_eur"] else ""
    return (f"En los últimos siete días, {len(con)} {'empresa' if len(con) == 1 else 'empresas'} del IBEX 35 {'ha' if len(con) == 1 else 'han'} comunicado compras de "
            f"acciones propias ({lista}): " + " y ".join(x for x in (acciones, importe) if x) + "." + otros)


def fragmento(d: dict) -> str:
    e = html.escape
    h = d.get("huella") or huella(d)

    def importe(x):
        if x["importe_estimado_eur"] is None:
            return "—"
        return _eur(x["importe_estimado_eur"]) + {"tabla, solo euros": " (solo euros)", "acumulado declarado": " (declarado)"}.get(x["importe_origen"], "")

    def comunicado(x):
        if x["coincide"] is False:
            return "a verificar"
        if x["estado"] == "sin_filas":
            return "tabla como imagen" if x["importe_origen"] == "acumulado declarado" else "sin tabla de compras legible"
        return _fecha_es(x["fecha_comunicado"])

    filas_semana = "".join(
        f"<tr><td><a href='{e(x['enlace'])}' rel='nofollow noopener'>{e(x['empresa'])}</a></td><td>{e(_periodo(x))}</td>"
        f"<td class='n'>{_n(x['acciones']) if x['acciones'] else '—'}</td><td class='n'>{_precio(x['precio_medio'], x['moneda'])}</td>"
        f"<td class='n'>{importe(x)}</td><td class='n'>{_pct(x['pct_programa'])}</td>"
        f"<td>{comunicado(x)}</td></tr>"
        for x in d["semana"]["informes"])
    filas_curso = "".join(
        f"<tr><td><a href='{e(x['enlace'])}' rel='nofollow noopener'>{e(x['empresa'])}</a></td><td>{_fecha_es(x['fecha_comunicado'])}</td>"
        f"<td class='n'>{_pct(x['pct_programa'])}</td><td class='n'>{_eur(x['importe_programa_eur'])}</td><td class='n'>{_n(x['acciones_programa'])}</td><td class='n'>{_pct(x['pct_capital'])}</td></tr>"
        for x in d["en_curso"]["programas"])
    terminados = ", ".join(f"{e(x['empresa'])} ({_fecha_es(x['fecha_comunicado'])})" for x in d["en_curso"]["terminados"])
    filas_serie = "".join(
        f"<tr><td>{_fecha_es(s['semana'])}</td><td class='n'>{s['empresas']}</td><td class='n'>{_n(s['acciones'])}</td><td class='n'>{_eur(s['importe_estimado_eur'])}</td></tr>"
        for s in reversed(d["serie"]["semanas"]))
    serie = d["serie"]
    if serie["n_semanas"] >= SEMANAS_PERCENTIL and serie["percentil_ultima"] is not None:
        pct_txt = (f"La última semana con los informes ya recibidos, la del {_fecha_es(serie['ultima_completa']['semana'])}, "
                   f"está en el percentil {serie['percentil_ultima']:.0f} de la serie.")
    else:
        pct_txt = (f"La serie empieza el {_fecha_es(serie['desde'])}; el percentil histórico se publicará cuando haya {SEMANAS_PERCENTIL} semanas completas "
                   f"(hay {serie['n_semanas']})." if serie["desde"] else "Todavía no hay semanas completas en la serie.")
    cob = d["cobertura"]
    jsonld = json.dumps({
        "@context": "https://schema.org", "@type": "Dataset", "name": "Recompras de acciones propias del IBEX 35",
        "description": "Compras de acciones propias comunicadas a la CNMV por las empresas del IBEX 35: acciones, precio medio, importe estimado y ejecución del programa, por semana.",
        "url": f"{WEB}/recompras-ibex-35/", "license": "https://www.cnmv.es/portal/aviso-legal.aspx", "isAccessibleForFree": True,
        "creator": {"@type": "Organization", "name": "El Especulador", "url": WEB}, "dateModified": d["fecha"],
        "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{PAGES}datos/ultima.json"},
                         {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{PAGES}datos/operaciones.csv"},
                         {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{PAGES}datos/semanal.csv"}],
        "temporalCoverage": f"{cob['primer_comunicado']}/{d['fecha']}" if cob["primer_comunicado"] else d["fecha"],
    }, ensure_ascii=False)
    frag = f"""<!-- recompras:inicio {h} -->
<div class="espec-datos espec-recompras">
<p class="espec-resumen">{e(frase_semana(d))}</p>
<h3>Comunicados de los últimos siete días</h3>
<table class="espec-tabla"><thead><tr><th>Empresa</th><th>Periodo del informe</th><th class="n">Acciones</th><th class="n">Precio medio</th><th class="n">Importe estimado</th><th class="n">Programa ejecutado</th><th>Comunicado</th></tr></thead>
<tbody>{filas_semana or '<tr><td colspan="7">Sin comunicados en los últimos siete días.</td></tr>'}</tbody></table>
<h3>Programas en curso (comunicado en los últimos {DIAS_EN_CURSO} días)</h3>
<table class="espec-tabla"><thead><tr><th>Empresa</th><th>Último informe</th><th class="n">Ejecutado del importe máximo</th><th class="n">Importe acumulado</th><th class="n">Acciones acumuladas</th><th class="n">% del capital</th></tr></thead>
<tbody>{filas_curso or '<tr><td colspan="6">Ningún programa con comunicado en el periodo.</td></tr>'}</tbody></table>
{('<p class="espec-nota">Programas terminados en el periodo: ' + terminados + '.</p>') if terminados else ''}
<h3>Ritmo semanal de recompra del IBEX 35 (estimado)</h3>
<table class="espec-tabla"><thead><tr><th>Semana (lunes)</th><th class="n">Empresas</th><th class="n">Acciones</th><th class="n">Importe estimado</th></tr></thead>
<tbody>{filas_serie or '<tr><td colspan="4">Sin operaciones leídas todavía.</td></tr>'}</tbody></table>
<p class="espec-nota">{e(pct_txt)} Las dos semanas más recientes aparecen incompletas: las empresas envían su informe a lo largo de la semana siguiente, y aquí una semana se da por cerrada doce días después de su lunes.</p>
<h3>Cómo se lee</h3>
<p>Cada empresa con un programa de recompra en marcha envía a la CNMV, como «Otra Información Relevante», un informe con las compras de la semana anterior: fecha, centro de negociación, número de acciones y precio medio ponderado (art. 2 del Reglamento Delegado (UE) 2016/1052). El Especulador lee la tabla diaria de cada informe, suma las acciones y las contrasta con el total que declara el propio documento cuando lo hay; si no coinciden, la fila se marca «a verificar». El importe estimado es acciones × precio medio del informe: una estimación, no la cifra oficial. Las compras en libras de IAG en Londres se pasan a euros con el tipo de referencia del Banco Central Europeo de cada día. BBVA publica la tabla como imagen y no se puede leer: su importe sale de restar los acumulados que declara en cada informe («declarado»), se reparte por días hábiles si el periodo abarca dos semanas, y sus acciones no entran en la suma. El porcentaje ejecutado es el que la empresa declara sobre el importe máximo del programa; cuando no lo declara, la casilla queda vacía. Un programa pasa a «terminado» cuando la empresa lo comunica.</p>
<p class="espec-nota">Históricamente, los programas de recompra reducen el número de acciones en circulación; nada de esta página anticipa lo que hará una cotización ni es una recomendación de inversión. Datos reproducidos fielmente de la CNMV y gratuitos en cnmv.es; tipos de cambio del BCE, sin modificar. Informes con tabla leída: {cob['informes_leidos']} (comunicados sin tabla legible: {cob['informes_sin_filas']}; sin coincidir con el total declarado: {cob['no_coinciden']}). Actualizado el {_fecha_es(d['fecha'])}.</p>
</div>
<script type="application/ld+json">{jsonld}</script>
<!-- recompras:fin -->
"""
    assert "$" not in frag  # el reemplazo de Make trata el dólar como carácter especial
    return frag


def pagina(d: dict, frag: str) -> str:
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Recompras de acciones del IBEX 35 | El Especulador</title>
<meta name="description" content="Qué empresas del IBEX 35 comunican compras de acciones propias cada semana, cuántas acciones, a qué precio medio y cuánto llevan ejecutado de su programa.">
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1d2733;max-width:980px;margin:0 auto;padding:16px;line-height:1.5}}
h1{{font-size:1.5rem}} h3{{font-size:1.1rem;margin-top:1.4em}} table{{border-collapse:collapse;font-size:.9rem;width:100%;margin:.5em 0}}
th,td{{text-align:left;padding:5px 8px;border-bottom:1px solid #d7dde5;vertical-align:top}} th{{background:#f6f8fb}} td.n,th.n{{text-align:right;white-space:nowrap}}
.espec-resumen{{font-size:1.05rem}} .espec-nota{{color:#5b6675;font-size:.88rem}} a{{color:#1f4e8c}}
</style></head><body>
<h1>Recompras de acciones propias del IBEX 35</h1>
{frag}
<p class="espec-nota">Datos: <a href="datos/ultima.json">ultima.json</a> · <a href="datos/operaciones.csv">operaciones.csv</a> · <a href="datos/semanal.csv">semanal.csv</a> · <a href="datos/informes.csv">informes.csv</a>. Versión {VERSION}.</p>
</body></html>
"""


# --------------------------------------------------------------------------- escritura
def _csv(ruta: Path, filas_: list[dict], campos: list[str]) -> None:
    with ruta.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        for f in filas_:
            w.writerow({k: f.get(k, "") for k in campos})


def escribir(salida: Path, d: dict, informes: list[dict], operaciones: list[dict], forzar: bool = False, tipos: dict | None = None) -> bool:
    """Guarda el estado siempre; el fragmento, la página y el JSON solo si cambia la huella (o con --forzar)."""
    datos = salida / "datos"
    datos.mkdir(parents=True, exist_ok=True)
    _csv(datos / "informes.csv", informes, CAMPOS_INFORMES)
    _csv(datos / "operaciones.csv", operaciones, CAMPOS_OPERACIONES)
    _csv(datos / "semanal.csv", serie_semanal(operaciones, tipos, importes_declarados(informes)), ["semana", "empresas", "acciones", "importe_estimado_eur"])
    h = huella(d)
    ruta_json = datos / "ultima.json"
    if ruta_json.exists() and not forzar:
        try:
            if json.loads(ruta_json.read_text(encoding="utf-8")).get("huella") == h:
                return False
        except ValueError:
            pass
    d = dict(d)
    d["huella"] = h
    frag = fragmento(d)
    (salida / "fragmento-wp.html").write_text(frag, encoding="utf-8")
    (salida / "index.html").write_text(pagina(d, frag), encoding="utf-8")
    ruta_json.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


def main() -> int:
    p = argparse.ArgumentParser(description="Recompras del IBEX 35 (indicador 17)")
    p.add_argument("--salida", default="docs/recompras")
    p.add_argument("--datos", default=None, help="raíz con las salidas de los demás colectores (por defecto, la carpeta madre de --salida)")
    p.add_argument("--cnmv", default=None, help="ruta o URL de cnmv/datos/ibex35.csv (por defecto, <datos>/cnmv/datos/ibex35.csv)")
    p.add_argument("--local", default=None, help="carpeta con ibex35.csv y <nreg>.txt: sin red")
    p.add_argument("--fecha", default=None)
    p.add_argument("--max", type=int, default=MAX_INFORMES, help="comunicados nuevos por pasada")
    p.add_argument("--forzar", action="store_true")
    p.add_argument("--guardar-textos", default=None, help="carpeta donde guardar el texto de cada documento leído (depuración)")
    a = p.parse_args()
    salida = Path(a.salida)
    raiz = Path(a.datos) if a.datos else salida.resolve().parent
    hoy = date.fromisoformat(a.fecha) if a.fecha else datetime.now(timezone.utc).astimezone().date()
    local = Path(a.local) if a.local else None
    origen = a.cnmv or (str(local / "ibex35.csv") if local else str(raiz / "cnmv" / "datos" / "ibex35.csv"))
    try:
        listado = leer_listado(origen)
        informes, operaciones = cargar_estado(salida / "datos")
        informes, operaciones, hechos = recoger(listado, informes, operaciones, hoy, local=local, maximo=a.max,
                                                guardar_textos=Path(a.guardar_textos) if a.guardar_textos else None)
        if not any(i.get("estado") in ("leido", "sin_filas") for i in informes):
            raise DatosRaros("ningún comunicado de recompra se ha podido leer")
        tipos = leer_tipos(raiz / "divisas" / "datos" / "serie.csv")
        d = calcular(informes, operaciones, hoy, tipos)
        cambia = escribir(salida, d, informes, operaciones, a.forzar, tipos)
    except DatosRaros as e:
        print(f"::error::recompras: {e}")
        return 1
    print(f"recompras: {len(listado)} comunicados en el listado, {hechos} procesados en esta pasada, {d['cobertura']['informes_leidos']} leídos en total; "
          f"semana: {d['semana']['empresas']} empresas, {d['semana']['acciones']:,} acciones; {'salida nueva' if cambia else 'sin cambios'}; avisos: {len(AVISOS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
