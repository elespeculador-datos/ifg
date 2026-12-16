"""Los dueños del IBEX 35: los accionistas significativos de cada empresa, según la CNMV.

Fuente: el registro de participaciones significativas de la CNMV («Notificaciones de
derechos de voto e instrumentos financieros» de cada emisor), que recoge la última
notificación de cada accionista obligado a comunicar (Real Decreto 1362/2007). La lista
de las 35 del índice sale de la lista de cotizadas de BME (campo de índices).

Cómo se llega a cada ficha: la CNMV no admite enlaces fijos por NIF; hay que buscar la
entidad por su nombre (formulario ASP.NET), elegirla si salen varias y seguir el enlace de
la ficha, que lleva un identificador de un solo uso. Por eso se busca cada vez.

Comprobaciones antes de publicar:
- cada empresa española del IBEX debe devolver la tabla de accionistas; si la CNMV falla con
  alguna, se usan sus datos de la última consulta buena y el flujo avisa; con más de 5 fallos,
  no se publica nada;
- los porcentajes deben ser números entre 0 y 100 y el total (A+B) cuadrar con A + B;
- las empresas con domicilio fuera de España (Ferrovial, ArcelorMittal) no se toman de la
  CNMV: sus participaciones se comunican al supervisor de su país y la tabla de la CNMV
  estaría incompleta.

Los nombres de los accionistas se reproducen tal y como los publica la CNMV, pero **solo los de personas jurídicas**
(empresas, fondos, bancos, fundaciones, administraciones y acciones concertadas). Las participaciones de personas
físicas se cuentan y no se muestran ni se guardan (decisión de Federico del 18/11/2026: indicador 13, solo
personas jurídicas; regla 2 del catálogo). La clasificación es por la forma del nombre (ver persona_juridica).

Uso:
  python accionistas/duenos.py --salida docs/accionistas
  python accionistas/duenos.py --salida DIR --local consulta.json     (sin red, para probar)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

# BME: ya no se consulta (ver lista_ibex)
CAB_BME = {"User-Agent": "Mozilla/5.0 (El Especulador, datos abiertos)", "Referer": "https://www.bolsasymercados.es/",
           "Origin": "https://www.bolsasymercados.es"}
CNMV_BUSQUEDA = "https://www.cnmv.es/portal/Consultas/Busqueda?id=7"
CNMV_FICHA = "https://www.cnmv.es/portal/consultas/DerechosVoto/Notificaciones-Participaciones.aspx?qS="
CAB_CNMV = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/124 Safari/537.36 (El Especulador, datos abiertos)", "Accept-Language": "es-ES,es;q=0.9"}
PAGINA_WP = "https://elespeculador.com/accionistas-ibex-35/"
METODOLOGIA = PAGINA_WP + "#como-se-hace"
# Dirección pública de esta salida. Por defecto, GitHub Pages; en el servidor
# smpro-datos-1, la variable de entorno ESPEC_DATOS_BASE vale
# "https://datos.elespeculador.com/". Siempre termina en barra.
PAGES = os.environ.get("ESPEC_DATOS_BASE", "https://elespeculador-datos.github.io/ifg/").rstrip("/") + "/accionistas/"
MAX_FALLOS = 5
PAUSA = 2.0  # segundos entre consultas a la CNMV
DIAS_RECIENTES = 30  # ventana de la tabla de notificaciones recientes
MOSTRAR_RECIENTES = False  # tabla de notificaciones recientes: apagada hasta que se decida si se publica
SOLO_JURIDICAS = True  # las personas físicas se cuentan, no se publican ni se guardan (regla de Legal, 08/12/2026)
# Lista cerrada de titulares que una persona ha revisado y son personas jurídicas. Un titular que no está en ella
# no se publica (se cuenta como pendiente de revisión) y la pasada termina con código 1 para que se abra la incidencia.
REVISADOS = Path(__file__).resolve().parent / "titulares_revisados.csv"
CODIGO_PENDIENTES = 1  # salidas escritas sin los titulares nuevos; hay que revisarlos
CODIGO_BARRERA = 4  # la barrera ha encontrado una posible persona física: no se escribe nada

# Formas societarias. Tras la coma de la CNMV («PONTEGADEA INVERSIONES, S.L.») son la única prueba de entidad;
# sin coma, las que coinciden con apellidos o partículas (SÁ, AS, SE, CO…) solo cuentan si cierran el nombre.
FORMAS = {"SA", "SAU", "SL", "SLU", "SRL", "SARL", "SAS", "SPA", "SRO", "BV", "NV", "CV", "LTD", "LIMITED", "INC", "LLC", "LP",
          "LLP", "PLC", "GMBH", "AG", "KG", "SE", "OY", "AB", "AS", "ASA", "APS", "CORP", "CO", "SCA", "SCS", "PTY", "ICAV",
          "SICAV", "SICAF", "SOCIMI", "SME", "RL", "QCSC", "AIE", "SCOOP", "SGIIC", "SGR", "SGEIC"}
FORMAS_AMBIGUAS = {"SA", "AS", "SE", "CO", "AB", "OY", "AG", "KG", "CV", "LP", "SL", "APS", "ASA", "SAS", "SPA", "SRO", "RL",
                   "SME", "SCA", "SCS", "AIE"}

# Palabras (o siglas) que solo aparecen en nombres de personas jurídicas. Se comparan sin tildes, sin puntos y
# por palabra entera. Si un nombre no lleva ninguna y tiene la forma «APELLIDOS , NOMBRE» de la CNMV, o no
# lleva ninguna y no está en CONOCIDAS, se trata como persona física (se excluye): mejor perder cobertura que
# publicar a una persona. «REAL» no está: es apellido («REAL ESTATE» ya entra por ESTATE).
PALABRAS_JURIDICAS = {
    "SA", "SAU", "SL", "SLU", "SRL", "SAS", "SARL", "SPA", "SRO", "BV", "NV", "CV", "LTD", "LIMITED", "INC", "LLC", "LP", "LLP",
    "PLC", "GMBH", "AG", "KG", "SE", "OY", "AB", "AS", "ASA", "APS", "CORP", "CORPORATION", "CORPORACION", "COMPANY", "COMPAÑIA",
    "CO", "GROUP", "GRUPO", "HOLDING", "HOLDINGS", "FUND", "FUNDS", "FONDS", "FONDO", "FONDOS", "SICAV", "SICAF", "FCP", "TRUST",
    "BANK", "BANCO", "BANQUE", "BANCA", "CAPITAL", "PARTNERS", "INVESTMENT", "INVESTMENTS", "INVESTERING", "INVERSIONES",
    "INVERSORA", "FUNDACION", "FUNDACIO", "FOUNDATION", "STICHTING", "SOCIEDAD", "SOCIETE", "SOCIETA", "ESTATAL", "GOVERNMENT",
    "AUTHORITY", "MANAGEMENT", "ASSET", "ASSETS", "ADVISORS", "ADVISERS", "ASSOCIATES", "INTERNATIONAL", "GLOBAL", "EUROPE",
    "EUROPEAN", "EUROPESE", "CAJA", "CAIXA", "KUTXA", "MUTUA", "MUTUAL", "COOPERATIVA", "SOCIMI", "PENSIONES", "PENSIONS",
    "SEGUROS", "INSURANCE", "ASSURANCE", "ASSICURAZIONI", "INDUSTRIAL", "INDUSTRIES", "FINANCIERA", "FINANCIAL", "FINANCE",
    "ENTERPRISES", "VENTURES", "EQUITY", "PARTNERSHIP", "ASOCIACION", "ASSOCIATION", "INSTITUTE", "INSTITUTO", "UNIVERSITY",
    "ENAIRE", "SEPI", "CONCERTADA", "KINGDOM", "REPUBLIC", "ESTADO", "STATE", "TESORO", "TREASURY", "INVESTORS", "SECURITIES",
    "TRUSTEES", "PATRIMONIO", "PARTICIPACIONES", "GESTION", "GESTORA", "ENERGIA", "ENERGY", "TELECOM", "AIRLINES", "PROPERTIES",
    "INMOBILIARIA", "ESTATE", "SERVICIOS", "SERVICES", "SYSTEMS", "TECHNOLOGIES", "RENOVABLES", "RENEWABLES",
    "CONSTRUCCION", "ACTIVIDADES", "PRIVADA", "BANCARIA", "ESTALVIS", "CORPORATIVA", "EMPRESARIAL", "MASTER", "PORTFOLIO",
    "STRATEGIES", "OPPORTUNITIES", "FFI", "ETF", "UCITS", "PENSION", "RETIREMENT", "SOVEREIGN", "WEALTH", "AUTONOMA",
    "GOBIERNO", "MINISTERIO", "REINO", "GENERALITAT", "COMUNIDAD", "AYUNTAMIENTO", "DIPUTACION", "CONSORCIO", "AGENCIA",
}
# Entidades conocidas cuyo nombre en la CNMV no lleva ninguna de las palabras anteriores.
CONOCIDAS = {"BLACKROCK", "VANGUARD", "NORGES", "BARCLAYS", "UBS", "HSBC", "CITADEL", "AMUNDI", "JPMORGAN", "MORGAN STANLEY",
             "GOLDMAN SACHS", "CREDIT AGRICOLE", "BNP PARIBAS", "DEUTSCHE", "SOCIETE GENERALE", "ALLIANZ", "AXA", "FIDELITY",
             "INVESCO", "DODGE & COX", "WELLINGTON", "STATE STREET", "MFS", "T. ROWE PRICE", "FRANKLIN", "SCHRODERS", "ABERDEEN",
             "LAZARD", "PICTET", "LYXOR", "DWS", "NORDEA", "ING", "KUTXABANK", "CRITERIA", "PONTEGADEA", "TCI", "ELLIOTT",
             "MILLENNIUM", "CAPITAL RESEARCH", "QATAR", "TEMASEK", "GIC", "ADIA", "MUBADALA", "PIF", "BBVA", "CAIXABANK",
             "BANKINTER", "UNICAJA", "MAPFRE", "IBERDROLA", "REPSOL", "TELEFONICA", "NATURGY", "ENDESA", "ENEL", "ENGIE", "EDP",
             "ACCIONA", "FERROVIAL", "SACYR", "OHLA", "FCC", "ACERINOX", "ARCELORMITTAL", "AMADEUS", "CELLNEX", "INDITEX", "ROVI",
             "FLUIDRA", "COLONIAL", "MERLIN", "LOGISTA", "IMPERIAL BRANDS", "SOLARIA", "INDRA", "REDEIA", "ENAGAS", "AENA",
             "MUTUALIDAD", "SINGAPORE", "ABU DHABI", "GPIF", "FROB", "SONATRACH", "ENAIRE", "SEPI", "ICO", "COFIDES"}
# Los apellidos que coinciden con marcas (Santander, Sabadell, Grifols, Puig, Meliá...) no van en CONOCIDAS: esas
# entidades llevan S.A. en la CNMV y la persona física se reconoce por la forma «APELLIDOS , NOMBRE».
FORMA_PERSONA = re.compile(r"^[A-Z'. -]+ ?, ?[A-Z'. -]+$")


def _normal(nombre: str) -> str:
    """Mayúsculas sin tildes, sin puntos (S.A. -> SA) y solo letras, cifras y &, separado por espacios simples."""
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9& ]", " ", _sin_tildes(nombre).replace("&AMP;", "&").replace(".", ""))).strip()


def _tras_la_coma_es_forma(nombre: str) -> bool:
    """En la forma «X , Y» de la CNMV, True solo si Y es una forma societaria (S.A., B.V., INC…), no un nombre de pila."""
    tras = _normal(_sin_tildes(nombre).rsplit(",", 1)[1]).split()
    return bool(tras) and all(p in FORMAS for p in tras)


def persona_juridica(nombre: str) -> bool:
    """True si el nombre tiene la forma de una entidad (y no de una persona física). Compara palabras enteras.

    1. Forma «APELLIDOS , NOMBRE» (una coma, sin cifras): entidad solo si tras la coma hay una forma societaria.
    2. Sin esa forma: entidad si lleva una palabra de entidad, o una forma societaria ambigua al final del nombre.
    3. Si no, entidad solo si está en la lista corta CONOCIDAS. En la duda, persona física (se excluye)."""
    n = _normal(nombre)
    palabras = n.split()
    if FORMA_PERSONA.match(_sin_tildes(nombre).strip()):
        return _tras_la_coma_es_forma(nombre)
    if set(palabras) & (PALABRAS_JURIDICAS - FORMAS_AMBIGUAS):
        return True
    if palabras and palabras[-1] in FORMAS:
        return True
    return any(re.search(r"(?<![A-Z0-9])" + re.escape(_normal(c)) + r"(?![A-Z0-9])", n) for c in CONOCIDAS)


def _quien(f: dict) -> str:
    """Cómo se nombra una fila en avisos y errores: nunca con el nombre de una persona física (los registros del
    servidor acaban en incidencias públicas de GitHub)."""
    return f["accionista"] if persona_juridica(f["accionista"]) else "una participación de persona física"


def filtrar_empresa(e: dict) -> dict:
    """Deja en la empresa solo las participaciones de personas jurídicas y suma las excluidas a la cuenta (sin
    guardarlas). La «información adicional» de la CNMV se vacía: puede nombrar a la persona que controla una
    sociedad o a los miembros de una acción concertada. Idempotente: una segunda pasada suma 0."""
    if e.get("fuera"):
        return e
    filas = e.get("accionistas", [])
    juridicas = [{**f, "info": ""} for f in filas if persona_juridica(f["accionista"])]
    e["fisicas_excluidas"] = e.get("fisicas_excluidas", 0) + len(filas) - len(juridicas)
    e["accionistas"] = juridicas
    return e


def solo_juridicas(datos: dict) -> dict:
    """Aplica filtrar_empresa a todas las empresas."""
    for e in datos.get("empresas", []):
        filtrar_empresa(e)
    return datos


def cargar_revisados(ruta: Path = REVISADOS) -> set[str]:
    """Titulares revisados a mano (personas jurídicas). Sin el fichero no se publica nada: falla cerrado."""
    if not ruta.exists():
        raise PersonaFisicaEnSalida(f"falta {ruta.name}: sin lista de titulares revisados no se publica nada")
    with ruta.open(encoding="utf-8", newline="") as fh:
        nombres = {r["titular"].strip() for r in csv.DictReader(fh) if r.get("titular", "").strip()}
    if not nombres:
        raise PersonaFisicaEnSalida(f"{ruta.name} está vacío")
    return nombres


def retener_no_revisados(datos: dict, revisados: set[str]) -> int:
    """Saca de la salida los titulares que nadie ha revisado todavía (no se guardan ni se nombran en el registro) y los
    cuenta por empresa en `pendientes_revision`. Devuelve cuántos hay en total."""
    total = 0
    for e in datos.get("empresas", []):
        if e.get("fuera"):
            continue
        filas = e.get("accionistas", [])
        quedan = [f for f in filas if f["accionista"].strip() in revisados]
        n = len(filas) - len(quedan)
        if n:
            e["pendientes_revision"] = e.get("pendientes_revision", 0) + n
            e["accionistas"] = quedan
            AVISOS.append(f"{e['empresa']}: {n} titular{'es' if n > 1 else ''} nuevo{'s' if n > 1 else ''} sin revisar; "
                          "no se publica hasta que alguien lo revise en la ficha de la CNMV y lo añada a titulares_revisados.csv")
        total += e.get("pendientes_revision", 0)
    return total


def comprobar_publicable(datos: dict, revisados: set[str]) -> None:
    """Barrera antes de escribir nada. Comprobaciones independientes del filtro: si alguna falla, se lanza
    PersonaFisicaEnSalida y no se escribe ningún fichero (se queda la última salida buena)."""
    problemas = []
    for e in datos.get("empresas", []):
        if e.get("fuera"):
            continue
        for i, f in enumerate(e.get("accionistas", []), 1):
            nombre = f.get("accionista", "")
            st = _sin_tildes(nombre).strip()
            if FORMA_PERSONA.match(st) and not _tras_la_coma_es_forma(nombre):
                problemas.append(f"{e['empresa']}, fila {i}: forma «APELLIDOS , NOMBRE»")
            elif not persona_juridica(nombre):
                problemas.append(f"{e['empresa']}, fila {i}: el clasificador no la reconoce como entidad")
            elif nombre.strip() not in revisados:
                problemas.append(f"{e['empresa']}, fila {i}: titular sin revisar")
            if (f.get("info") or "").strip():
                problemas.append(f"{e['empresa']}, fila {i}: lleva información adicional de la CNMV")
            if set(f) - CAMPOS_FILA:
                problemas.append(f"{e['empresa']}, fila {i}: campos inesperados {sorted(set(f) - CAMPOS_FILA)}")
    if problemas:
        raise PersonaFisicaEnSalida(f"{len(problemas)} fila(s) no publicables; no se escribe nada: " + "; ".join(problemas[:10]))


CAMPOS_FILA = {"accionista", "acciones", "directo", "indirecto", "instrumentos", "total", "fecha", "info"}

# ISIN -> (nombre corto, texto que se busca en la CNMV, comienzo del nombre en la CNMV)
EMPRESAS = {
    "ES0125220311": ("Acciona", "ACCIONA", "ACCIONA, S.A."),
    "ES0105563003": ("Acciona Energía", "ACCIONA ENERGIAS", "CORPORACION ACCIONA ENERGIAS RENOVABLES"),
    "ES0132105018": ("Acerinox", "ACERINOX", "ACERINOX, S.A."),
    "ES0167050915": ("ACS", "ACTIVIDADES DE CONSTRUCCION", "ACS, ACTIVIDADES DE CONSTRUCCION Y SERVICIOS"),
    "ES0105046017": ("Aena", "AENA", "AENA, S.M.E., S.A."),
    "ES0109067019": ("Amadeus", "AMADEUS", "AMADEUS IT GROUP"),
    "ES0113860A34": ("Banco Sabadell", "BANCO DE SABADELL", "BANCO DE SABADELL, S.A."),
    "ES0113900J37": ("Banco Santander", "BANCO SANTANDER, S.A.", "BANCO SANTANDER, S.A."),
    "ES0113679I37": ("Bankinter", "BANKINTER", "BANKINTER, S.A."),
    "ES0113211835": ("BBVA", "BANCO BILBAO VIZCAYA", "BANCO BILBAO VIZCAYA ARGENTARIA"),
    "ES0140609019": ("CaixaBank", "CAIXABANK, S.A.", "CAIXABANK, S.A."),
    "ES0105066007": ("Cellnex", "CELLNEX", "CELLNEX TELECOM"),
    "ES0139140174": ("Colonial", "COLONIAL SFL", "COLONIAL SFL"),
    "ES0130960018": ("Enagás", "ENAGAS, S.A.", "ENAGAS, S.A."),
    "ES0130670112": ("Endesa", "ENDESA", "ENDESA, S.A."),
    "ES0137650018": ("Fluidra", "FLUIDRA", "FLUIDRA, S.A."),
    "ES0171996087": ("Grifols", "GRIFOLS, S.A.", "GRIFOLS, S.A."),
    "ES0177542018": ("IAG", "INTERNATIONAL CONSOLIDATED", "INTERNATIONAL CONSOLIDATED AIRLINES"),
    "ES0144580Y14": ("Iberdrola", "IBERDROLA, S.A.", "IBERDROLA, S.A."),
    "ES0148396007": ("Inditex", "TEXTIL", "INDUSTRIA DE DISE"),
    "ES0118594417": ("Indra", "INDRA", "INDRA SISTEMAS"),
    "ES0105027009": ("Logista", "LOGISTA", "LOGISTA INTEGRAL"),
    "ES0124244E34": ("Mapfre", "MAPFRE, S.A.", "MAPFRE, S.A."),
    "ES0105025003": ("Merlin Properties", "MERLIN PROPERTIES, SOCIMI, S.A.", "MERLIN PROPERTIES"),
    "ES0116870314": ("Naturgy", "NATURGY ENERGY GROUP, S.A.", "NATURGY ENERGY GROUP"),
    "ES0105777017": ("Puig", "PUIG", "PUIG BRANDS"),
    "ES0173093024": ("Redeia", "REDEIA CORPORACION, S.A.", "REDEIA CORPORACION"),
    "ES0173516115": ("Repsol", "REPSOL, S.A.", "REPSOL, S.A."),
    "ES0157261019": ("Rovi", "LABORATORIOS FARMACEUTICOS ROVI, S.A.", "LABORATORIOS FARMACEUTICOS ROVI"),
    "ES0182870214": ("Sacyr", "SACYR, S.A.", "SACYR, S.A."),
    "ES0165386014": ("Solaria", "SOLARIA", "SOLARIA ENERGIA"),
    "ES0178165017": ("Técnicas Reunidas", "TECNICAS REUNIDAS", "TECNICAS REUNIDAS"),  # en el IBEX 35 desde el 21/12/2026
    "ES0178430E18": ("Telefónica", "TELEFONICA, S.A.", "TELEFONICA, S.A."),
    "ES0180907000": ("Unicaja", "UNICAJA BANCO, S.A.", "UNICAJA BANCO"),
}
# Domicilio social fuera de España: sus participaciones significativas se comunican al supervisor de su país.
FUERA = {
    "NL0015001FS8": ("Ferrovial", "Países Bajos", "la AFM, el supervisor neerlandés"),
    "LU1598757687": ("ArcelorMittal", "Luxemburgo", "la CSSF, el supervisor luxemburgués"),
}
COLUMNAS = {"Denominación": "accionista", "% Total (A)": "acciones", "% Directo": "directo", "% Indirecto": "indirecto",
            "% (B)": "instrumentos", "(A+B)": "total", "F.Registro Entrada CNMV": "fecha", "Información adicional": "info"}


class DatosRaros(Exception):
    pass


class PersonaFisicaEnSalida(Exception):
    """La barrera ha encontrado algo que podría ser una persona física: no se escribe nada."""


AVISOS: list[str] = []


def _limpiar(x: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def _sin_tildes(x: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", x.upper()) if unicodedata.category(c) != "Mn")


def _num_cnmv(x: str) -> float | None:
    x = (x or "").strip()
    if not x:
        return None
    if not re.fullmatch(r"\d{1,3},\d{1,4}", x):
        raise DatosRaros(f"porcentaje con formato inesperado: {x!r}")
    return float(x.replace(",", "."))


def _pct(x: float | None, dec: int = 3) -> str:
    return "—" if x is None else f"{x:.{dec}f}".replace(".", ",") + " %"


def _iso(d: str) -> str:
    """DD/MM/AAAA -> AAAA-MM-DD."""
    return f"{d[6:10]}-{d[3:5]}-{d[0:2]}" if re.fullmatch(r"\d\d/\d\d/\d{4}", d or "") else ""


def _f(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso else ""


# --------------------------------------------------------------------------- descargas
def lista_ibex() -> list[dict]:
    """Composición del IBEX 35 desde dividendos/ibex35.csv (mantenida a mano, sin consultar a BME:
    las webs de BME reservan su información al uso interno)."""
    ruta = Path(__file__).resolve().parent.parent / "dividendos" / "ibex35.csv"
    with open(ruta, encoding="utf-8", newline="") as fh:
        ibex = [{"isin": r["isin"].strip(), "nombre_bme": r["nombre"].strip()} for r in csv.DictReader(fh) if r.get("isin")]
    if not 33 <= len(ibex) <= 37:
        raise DatosRaros(f"{ruta} da {len(ibex)} valores del IBEX 35")
    return ibex


def _pedir(s: requests.Session, metodo: str, url: str, **kw) -> requests.Response | None:
    for i in range(3):
        try:
            r = s.request(metodo, url, timeout=90, **kw)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(8 * (i + 1))
    return None


def _ocultos(t: str) -> dict:
    return {m.group(1): html.unescape(m.group(2))
            for m in re.finditer(r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"', t)}


def _guid(t: str) -> str | None:
    m = re.search(r'Notificaciones-Participaciones\.aspx\?qS=(\{[0-9a-fA-F-]+\})', t)
    return m.group(1) if m else None


def _subtitulo(t: str) -> str:
    m = re.search(r'id="ctl00_lblSubtitulo">(.*?)<', t, re.S)
    return _limpiar(m.group(1)) if m else ""


def buscar(s: requests.Session, termino: str, prefijo: str) -> tuple[str, str]:
    """Devuelve (guid de la ficha, nombre en la CNMV)."""
    g = _pedir(s, "GET", CNMV_BUSQUEDA)
    if g is None:
        raise DatosRaros("la CNMV no responde al formulario")
    datos = _ocultos(g.text)
    datos.update({"ctl00$ContentPrincipal$wNombreEntidad$txtDenominacion": termino, "ctl00$ContentPrincipal$btnOk": "Buscar"})
    time.sleep(PAUSA)
    p = _pedir(s, "POST", CNMV_BUSQUEDA, data=datos, headers={"Referer": CNMV_BUSQUEDA})
    if p is None:
        raise DatosRaros("la CNMV no responde a la búsqueda")
    pre = _sin_tildes(prefijo)
    if _guid(p.text):
        nombre = _subtitulo(p.text)
        if not _sin_tildes(nombre).startswith(pre):
            raise DatosRaros(f"la búsqueda «{termino}» lleva a {nombre!r}")
        return _guid(p.text), nombre
    sel = re.search(r'<select name="ctl00\$ContentPrincipal\$wbusqueda\$lstSeleccion".*?</select>', p.text, re.S)
    opciones = [(m.group(1), _limpiar(m.group(2)))
                for m in re.finditer(r'<option[^>]*value="([^"]+)"[^>]*>(.*?)</option>', sel.group(0) if sel else "", re.S)]
    elegidas = [o for o in opciones if _sin_tildes(o[1]).startswith(pre)]
    if len(elegidas) != 1:
        raise DatosRaros(f"la búsqueda «{termino}» da {len(opciones)} entidades y {len(elegidas)} encajan")
    datos = _ocultos(p.text)
    datos.update({"ctl00$ContentPrincipal$wNombreEntidad$txtDenominacion": termino,
                  "ctl00$ContentPrincipal$wbusqueda$lstSeleccion": elegidas[0][0],
                  "ctl00$ContentPrincipal$wbusqueda$btnSeleccionar": "Seleccionar"})
    time.sleep(PAUSA)
    q = _pedir(s, "POST", p.url, data=datos, headers={"Referer": p.url})
    if q is None or not _guid(q.text):
        raise DatosRaros(f"no se pudo abrir la ficha de {elegidas[0][1]}")
    return _guid(q.text), _subtitulo(q.text) or elegidas[0][1]


def ficha(s: requests.Session, guid: str) -> dict:
    r = _pedir(s, "GET", CNMV_FICHA + guid)
    if r is None:
        raise DatosRaros("la CNMV no devuelve la ficha")
    t = r.text
    tabla = re.search(r'<table[^>]+id="ctl00_ContentPrincipal_gridAccionistasSignificativos".*?</table>', t, re.S)
    if not tabla:
        raise DatosRaros("la ficha no trae la tabla de accionistas significativos")
    filas = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabla.group(0), re.S):
        celdas = {re.sub(r"\s+", " ", m.group(1)).strip(): _limpiar(m.group(2))
                  for m in re.finditer(r'<td[^>]*data-th="([^"]+)"[^>]*>(.*?)</td>', tr, re.S)}
        if not celdas.get("Denominación"):
            continue
        f = {v: celdas.get(k, "") for k, v in COLUMNAS.items()}
        for k in ("acciones", "directo", "indirecto", "instrumentos", "total"):
            f[k] = _num_cnmv(f[k])
        f["fecha"] = _iso(f["fecha"])
        filas.append(f)
    plano = _limpiar(t)
    tot = re.search(r"Número total de derechos de voto.*?(\d{1,3}(?:\.\d{3})+)", plano)
    fmod = re.search(r"Fecha de última modificación del número de derechos de voto:\s*(\d\d/\d\d/\d{4})", plano)
    return {"accionistas": filas, "derechos_voto": int(tot.group(1).replace(".", "")) if tot else None,
            "fecha_derechos_voto": _iso(fmod.group(1)) if fmod else ""}


def revisar_filas(filas: list[dict], empresa: str) -> None:
    for f in filas:
        for k in ("acciones", "directo", "indirecto", "instrumentos", "total"):
            if f[k] is not None and not 0 <= f[k] <= 100:
                raise DatosRaros(f"{empresa}: porcentaje fuera de rango en {_quien(f)}")
        a, b, t = f["acciones"] or 0, f["instrumentos"] or 0, f["total"]
        if t is None or abs(a + b - t) > 0.0015:
            raise DatosRaros(f"{empresa}: A + B no cuadra con el total en {_quien(f)}")
        if not f["fecha"]:
            AVISOS.append(f"{empresa}: {_quien(f)} sin fecha de registro")


def consultar(anterior: dict) -> dict:
    ibex = lista_ibex()
    s = requests.Session()
    s.headers.update(CAB_CNMV)
    empresas, fallos = [], []
    previas = {e["isin"]: e for e in anterior.get("empresas", [])}
    for v in ibex:
        isin = v["isin"]
        if isin in FUERA:
            corto, pais, supervisor = FUERA[isin]
            empresas.append({"isin": isin, "empresa": corto, "fuera": True, "pais": pais, "supervisor": supervisor})
            continue
        corto, termino, prefijo = EMPRESAS.get(isin, (None, v["nombre_bme"], v["nombre_bme"]))
        if corto is None:
            corto = v["nombre_bme"].title()
            AVISOS.append(f"Valor nuevo en el IBEX 35 sin entrada en EMPRESAS: {isin} {v['nombre_bme']}")
        try:
            guid, nombre_cnmv = buscar(s, termino, prefijo)
            time.sleep(PAUSA)
            d = ficha(s, guid)
            revisar_filas(d["accionistas"], corto)
            if not d["accionistas"]:
                raise DatosRaros("la tabla de accionistas viene vacía")
            # Las filas de personas físicas no salen de aquí: se cuentan y se descartan antes de guardar nada.
            empresas.append(filtrar_empresa({"isin": isin, "empresa": corto, "nombre_cnmv": nombre_cnmv, "fuera": False,
                                             "consulta": datetime.now(timezone.utc).date().isoformat(), **d}))
        except DatosRaros as e:
            fallos.append(f"{corto}: {e}")
            if isin in previas and not previas[isin].get("fuera"):
                empresas.append({**previas[isin], "de_consulta_anterior": True})
            AVISOS.append(f"{corto}: {e} (se usan los datos de la consulta anterior)" if isin in previas else f"{corto}: {e} (sin datos)")
        time.sleep(PAUSA)
    if len(fallos) > MAX_FALLOS:
        raise DatosRaros(f"la CNMV ha fallado con {len(fallos)} empresas: {fallos}")
    return {"empresas": sorted(empresas, key=lambda e: _sin_tildes(e["empresa"]))}


# --------------------------------------------------------------------------- cálculo y textos
def principal(e: dict) -> list[dict]:
    """El accionista o los accionistas con más derechos de voto por acciones (A)."""
    filas = [f for f in e["accionistas"] if (f["acciones"] or 0) > 0]
    if not filas:
        return []
    m = max(f["acciones"] for f in filas)
    return [f for f in filas if abs(f["acciones"] - m) < 1e-9]


def frase_empresa(e: dict) -> str:
    p = principal(e)
    n = len(e["accionistas"])
    if not p:
        x = e.get("fisicas_excluidas", 0)
        if n == 0:
            return ("<p>La CNMV no recoge participaciones significativas de personas jurídicas"
                    + (f"; las {x} que recoge son de personas físicas y no se muestran aquí" if x else "") + "."
                    + _frase_pendientes(e) + "</p>")
        return (f"<p>La CNMV recoge {n} {'participación' if n == 1 else 'participaciones'} de personas jurídicas, solo a través de "
                "instrumentos financieros" + (f"; además, {x} de personas físicas, que no se muestran" if x else "") + "."
                + _frase_pendientes(e) + "</p>")
    nom = lambda f: html.escape(f["accionista"])  # noqa: E731
    # Sin deducir relaciones de control: dos filas con el mismo porcentaje pueden ser dos accionistas distintos
    # o la misma participación, directa e indirecta (Criteria y la Fundación).
    if len(p) == 1:
        t = f"La mayor participación por acciones es la de {nom(p[0])}, con el {_pct(p[0]['acciones'])} de los derechos de voto."
    else:
        cuantas = {2: "dos", 3: "tres", 4: "cuatro"}.get(len(p), str(len(p)))
        t = (f"El porcentaje más alto por acciones, el {_pct(p[0]['acciones'])} de los derechos de voto, figura en {cuantas} filas, "
             "a nombre de " + ", ".join(nom(f) for f in p[:-1]) + f" y de {nom(p[-1])}.")
    resto = n - len(p)
    if resto:
        t += f" En total, la CNMV recoge {n} participaciones significativas de personas jurídicas."
    x = e.get("fisicas_excluidas", 0)
    if x:
        t += (f" Además recoge {x} participación de una persona física, que no se muestra aquí." if x == 1
              else f" Además recoge {x} participaciones de personas físicas, que no se muestran aquí.")
    return f"<p>{t}{_frase_pendientes(e)}</p>"


def _frase_pendientes(e: dict) -> str:
    n = e.get("pendientes_revision", 0)
    if not n:
        return ""
    return (" Hay una participación nueva en revisión, que se mostrará cuando se compruebe." if n == 1
            else f" Hay {n} participaciones nuevas en revisión, que se mostrarán cuando se comprueben.")


def tabla_empresa(e: dict) -> str:
    filas = sorted(e["accionistas"], key=lambda f: (-(f["acciones"] or 0), -(f["total"] or 0), f["accionista"]))
    cuerpo = "\n".join(
        f"<tr><td>{html.escape(f['accionista'])}</td><td>{_pct(f['acciones'])}</td><td>{_pct(f['instrumentos'])}</td>"
        f"<td>{_pct(f['total'])}</td><td>{_f(f['fecha'])}</td></tr>" for f in filas)
    return ('<figure class="wp-block-table"><table><thead><tr><th>Accionista</th><th>Por acciones</th>'
            '<th>Por instrumentos financieros</th><th>Total</th><th>Registrada en la CNMV</th></tr></thead>'
            f"<tbody>\n{cuerpo}\n</tbody></table></figure>")


def _ancla(nombre: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _sin_tildes(nombre).lower()).strip("-")


def resumen(datos: dict) -> str:
    con = [e for e in datos["empresas"] if not e.get("fuera")]
    mayoria = sorted(((e, principal(e)[0]) for e in con if principal(e) and principal(e)[0]["acciones"] > 50),
                     key=lambda x: -x[1]["acciones"])
    presencia: dict[str, list[str]] = {}
    for e in con:
        for f in e["accionistas"]:
            presencia.setdefault(f["accionista"], []).append(e["empresa"])
    top = sorted(presencia.items(), key=lambda x: (-len(x[1]), x[0]))
    t = []
    if top:
        quien, donde = top[0]
        t.append(f"<p>{html.escape(quien)} es el accionista que aparece en más empresas del IBEX 35: tiene una participación "
                 f"significativa declarada en {len(donde)} de las {len(con)} que se registran en la CNMV.")
    if mayoria:
        t[-1] += (f" En {len(mayoria)} hay un accionista con más de la mitad de los derechos de voto por acciones: "
                  + "; ".join(f"{html.escape(e['empresa'])} ({html.escape(p['accionista'])}, {_pct(p['acciones'], 1)})"
                              for e, p in mayoria) + ".")
    if t:
        t[-1] += "</p>"
    return "\n".join(t)


def tabla_presencia(datos: dict) -> str:
    con = [e for e in datos["empresas"] if not e.get("fuera")]
    presencia: dict[str, list[tuple[str, float]]] = {}
    for e in con:
        for f in e["accionistas"]:
            presencia.setdefault(f["accionista"], []).append((e["empresa"], f["total"] or 0))
    top = [x for x in sorted(presencia.items(), key=lambda x: (-len(x[1]), x[0])) if len(x[1]) >= 3]
    cuerpo = "\n".join(
        f"<tr><td>{html.escape(q)}</td><td>{len(d)}</td><td>"
        + ", ".join(f"{html.escape(n)} ({_pct(p, 2)})" for n, p in sorted(d, key=lambda z: -z[1])) + "</td></tr>"
        for q, d in top)
    return ('<figure class="wp-block-table"><table><thead><tr><th>Accionista</th><th>Empresas</th>'
            '<th>Dónde (total de derechos de voto declarado)</th></tr></thead>'
            f"<tbody>\n{cuerpo}\n</tbody></table></figure>")


def recientes(datos: dict, hoy: str) -> list[tuple[dict, dict]]:
    """Participaciones cuya última notificación se registró en los DIAS_RECIENTES días anteriores a hoy."""
    desde = (date.fromisoformat(hoy) - timedelta(days=DIAS_RECIENTES)).isoformat()
    filas = [(e, f) for e in datos["empresas"] if not e.get("fuera") for f in e["accionistas"] if f["fecha"] and f["fecha"] > desde]
    return sorted(filas, key=lambda x: (x[1]["fecha"], _sin_tildes(x[0]["empresa"]), x[1]["accionista"]), reverse=True)


def huella(datos: dict, hoy: str) -> str:
    """Resumen de los datos (sin fechas de consulta), para saber si algo ha cambiado. Incluye qué filas entran en
    la tabla de las notificaciones recientes, que cambia aunque no lleguen datos nuevos."""
    base = [[e["isin"], e.get("fuera"), e.get("fisicas_excluidas", 0), [[f["accionista"], f["acciones"], f["instrumentos"], f["total"], f["fecha"]]
                                                                      for f in e.get("accionistas", [])]]
            + ([e["pendientes_revision"]] if e.get("pendientes_revision") else []) for e in datos["empresas"]]
    if MOSTRAR_RECIENTES:
        base.append([[e["isin"], f["accionista"], f["fecha"]] for e, f in recientes(datos, hoy)])
    return hashlib.sha256(json.dumps(base, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def tabla_recientes(datos: dict, hoy: str) -> str:
    filas = recientes(datos, hoy)
    if not filas:
        return f"<p>Ninguna en los últimos {DIAS_RECIENTES} días.</p>"
    cuerpo = "\n".join(
        f"<tr><td>{_f(f['fecha'])}</td><td>{html.escape(e['empresa'])}</td><td>{html.escape(f['accionista'])}</td>"
        f"<td>{_pct(f['acciones'])}</td><td>{_pct(f['instrumentos'])}</td><td>{_pct(f['total'])}</td></tr>" for e, f in filas)
    return ('<figure class="wp-block-table"><table><thead><tr><th>Registrada en la CNMV</th><th>Empresa</th><th>Accionista</th>'
            '<th>Por acciones</th><th>Por instrumentos financieros</th><th>Total</th></tr></thead>'
            f"<tbody>\n{cuerpo}\n</tbody></table></figure>")


def fragmento(datos: dict, fecha: str, hoy: str) -> str:
    con = [e for e in datos["empresas"] if not e.get("fuera")]
    fuera = [e for e in datos["empresas"] if e.get("fuera")]
    ultima = max((f["fecha"] for e in con for f in e["accionistas"] if f["fecha"]), default="")
    partes = [f"<!-- accionistas:inicio {huella(datos, hoy)} -->",
              f'<p class="has-small-font-size">Actualizado el {_f(fecha)} con el registro de participaciones significativas '
              f"de la CNMV. La notificación más reciente es del {_f(ultima)}. Solo personas jurídicas (empresas, fondos, bancos, "
              f"fundaciones, administraciones y acciones concertadas): las {sum(e.get('fisicas_excluidas', 0) for e in con)} "
              "participaciones de personas físicas del registro se cuentan en cada empresa y no se muestran.</p>",
              resumen(datos),
              "<h2>Los accionistas que están en más empresas del IBEX 35</h2>",
              "<p>Accionistas con participación significativa en tres empresas o más del índice. Entre paréntesis, el total de "
              "derechos de voto que declaran en cada una, por acciones y por instrumentos financieros.</p>",
              tabla_presencia(datos),
              "<h2>Empresa por empresa</h2>"]
    if MOSTRAR_RECIENTES:
        partes[-1:-1] = [f"<h2>Las notificaciones de los últimos {DIAS_RECIENTES} días</h2>",
                         f"<p>Las participaciones cuya última notificación registró la CNMV en los {DIAS_RECIENTES} días anteriores "
                         "a esta actualización. Quien deja de ser accionista significativo sale de la ficha de la empresa, así que "
                         "esas salidas no aparecen aquí.</p>",
                         tabla_recientes(datos, hoy)]
    for e in con:
        aviso = (f' <small>(la CNMV no respondió en la última consulta: datos del {_f(e.get("consulta", ""))})</small>'
                 if e.get("de_consulta_anterior") else "")
        partes += [f'<h3 id="{_ancla(e["empresa"])}">{html.escape(e["empresa"])}{aviso}</h3>', frase_empresa(e), tabla_empresa(e)]
    if fuera:
        partes.append("<h2>Las que tienen el domicilio fuera de España</h2>")
        partes.append("<p>" + " ".join(
            f"{html.escape(e['empresa'])} tiene su domicilio social en {html.escape(e['pais'])}, así que sus accionistas "
            f"significativos lo comunican a {html.escape(e['supervisor'])}, no a la CNMV." for e in fuera) +
            " Por eso no aparecen en las tablas.</p>")
    partes.append(f'<p class="has-small-font-size">Fuente: CNMV, registro de participaciones significativas de cada emisor, '
                  f'tal y como lo publica. Cada porcentaje es el de la última notificación del accionista y puede no coincidir con su '
                  f'participación de hoy. Los nombres de las personas jurídicas se reproducen como figuran en la CNMV; las personas '
                  f'físicas no se publican, por decisión editorial, aunque el registro de la CNMV es público. '
                  f'<a href="{METODOLOGIA}">Cómo se hace y cómo leer las tablas</a>.</p>')
    partes.append("<!-- accionistas:fin -->")
    return "\n".join(partes)


def ld_wp(fecha: str) -> str:
    return '<script type="application/ld+json">' + json.dumps({
        "@context": "https://schema.org", "@type": "Dataset",
        "name": "Accionistas significativos de las empresas del IBEX 35 (El Especulador, con datos de la CNMV)",
        "description": "Las personas jurídicas (empresas, fondos, bancos, fundaciones, administraciones) que han comunicado a la CNMV "
                       "una participación significativa en cada empresa del IBEX 35, con el porcentaje de derechos de voto por acciones "
                       "y por instrumentos financieros y la fecha de cada notificación, y las presentes en más empresas del índice. "
                       "Las personas físicas no se publican.",
        "url": PAGINA_WP, "inLanguage": "es", "spatialCoverage": "España",
        "creator": {"@type": "Organization", "name": "El Especulador", "url": "https://elespeculador.com/"},
        "creditText": "El Especulador, a partir del registro de participaciones significativas de la CNMV",
        "isBasedOn": "https://www.cnmv.es/", "dateModified": fecha,
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{PAGES}datos/accionistas.csv"}],
    }, ensure_ascii=False) + "</script>"


def escribir(datos: dict, fecha: str, salida: Path) -> bool:
    """Escribe los archivos. Devuelve True si los datos han cambiado respecto a los publicados."""
    dd = salida / "datos"
    dd.mkdir(parents=True, exist_ok=True)
    previo = dd / "ultima.json"
    antes = json.loads(previo.read_text(encoding="utf-8")) if previo.exists() else {}
    nueva = huella(datos, fecha)
    cambia = antes.get("huella") != nueva
    fecha_pub = fecha if cambia else antes.get("fecha", fecha)
    campos = ["empresa", "isin", "accionista", "acciones", "directo", "indirecto", "instrumentos", "total", "fecha", "info",
              "consulta"]
    with (dd / "accionistas.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        for e in datos["empresas"]:
            for f in e.get("accionistas", []):
                w.writerow({**f, "empresa": e["empresa"], "isin": e["isin"], "consulta": e.get("consulta", "")})
    previo.write_text(json.dumps({
        "fecha": fecha_pub, "comprobado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "huella": nueva,
        "fuente": "CNMV, registro de participaciones significativas (Real Decreto 1362/2007)",
        "condiciones": "Reproducción fiel de la información publicada por la CNMV, que la ofrece gratuitamente en www.cnmv.es. "
                       "Cita: El Especulador, a partir de datos de la CNMV",
        **datos}, ensure_ascii=False, indent=1), encoding="utf-8")
    frag = fragmento(datos, fecha_pub, fecha)
    marca = "\n<!-- accionistas:fin -->"
    ld = ld_wp(fecha_pub)
    assert "$" not in frag and "$" not in ld and frag.count(marca) == 1
    (salida / "fragmento-wp.html").write_text(frag.replace(marca, "\n" + ld + marca), encoding="utf-8")
    cuerpo = frag.split("\n", 1)[1].rsplit("\n", 1)[0]
    (salida / "index.html").write_text(f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Accionistas del IBEX 35 | El Especulador</title>
<meta name="description" content="Los accionistas significativos de cada empresa del IBEX 35 según el registro de la CNMV, con el porcentaje de derechos de voto y la fecha de cada notificación.">
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1d2733;max-width:1000px;margin:0 auto;padding:16px;line-height:1.45}}
h1{{font-size:1.5rem}} h2{{font-size:1.15rem;margin-top:1.6em}} h3{{font-size:1rem;margin-top:1.4em}} figure{{margin:0;overflow-x:auto}}
table{{border-collapse:collapse;font-size:.9rem;margin:.6em 0}} th,td{{text-align:left;padding:5px 8px;border-bottom:1px solid #d7dde5}} th{{background:#f6f8fb}}
a{{color:#1f4e8c}} .pie{{color:#5b6675;font-size:.85rem;margin-top:2em}}
</style></head><body>
<h1>Los accionistas del IBEX 35</h1>
{cuerpo}
<h2>Datos abiertos</h2>
<p>CSV: <a href="datos/accionistas.csv">todas las participaciones</a> · <a href="datos/ultima.json">JSON</a>. Reproducen la información que la CNMV publica gratuitamente en su web. Si los reutilizas, cumple las condiciones de la <a href="https://www.cnmv.es/portal/Utilidades/NotaLegal.aspx" target="_blank" rel="noopener">nota legal de la CNMV</a> (reproducción fiel y, si los incluyes en algo de pago, aviso de que son gratuitos en cnmv.es). Cita: «El Especulador, a partir de datos de la CNMV». Explicación completa: <a href="{PAGINA_WP}">la página de elespeculador.com</a>.</p>
<p class="pie">Comprobado el {_f(datetime.now(timezone.utc).date().isoformat())}. Contenido informativo; no constituye asesoramiento financiero.</p>
</body></html>
""", encoding="utf-8")
    return cambia


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", required=True)
    ap.add_argument("--local", help="JSON con una consulta ya hecha (para probar sin red)")
    ap.add_argument("--fecha")
    a = ap.parse_args()
    salida = Path(a.salida)
    previo = salida / "datos" / "ultima.json"
    anterior = json.loads(previo.read_text(encoding="utf-8")) if previo.exists() else {}
    revisados = cargar_revisados()  # antes de consultar: sin lista, no se gasta una consulta a la CNMV
    datos = json.loads(Path(a.local).read_text(encoding="utf-8")) if a.local else consultar(anterior)
    if not SOLO_JURIDICAS:
        raise PersonaFisicaEnSalida("SOLO_JURIDICAS está apagado: regla de Legal del 08/12/2026, no se publica nada")
    datos = solo_juridicas(datos)
    for e in datos["empresas"]:
        if not e.get("de_consulta_anterior"):
            e.pop("pendientes_revision", None)  # se recalcula en cada pasada con la lista vigente
        if not e.get("fuera"):
            revisar_filas(e["accionistas"], e["empresa"])
    pendientes = retener_no_revisados(datos, revisados)
    comprobar_publicable(datos, revisados)  # barrera: si falla, no se escribe nada
    fecha = a.fecha or datetime.now(timezone.utc).date().isoformat()
    cambia = escribir(datos, fecha, salida)
    for av in AVISOS:
        print(f"::warning::{av}")
    con = [e for e in datos["empresas"] if not e.get("fuera")]
    print(f"{len(con)} empresas con datos de la CNMV, {sum(len(e['accionistas']) for e in con)} participaciones de personas jurídicas "
          f"({sum(e.get('fisicas_excluidas', 0) for e in con)} de personas físicas excluidas, {pendientes} pendientes de revisión). "
          f"{'Datos nuevos.' if cambia else 'Sin cambios.'}")
    return CODIGO_PENDIENTES if pendientes else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DatosRaros as e:
        print(f"::error::{e}")
        sys.exit(1)
    except PersonaFisicaEnSalida as e:
        print(f"::error::BARRERA DE PERSONAS FÍSICAS: {e}")
        sys.exit(CODIGO_BARRERA)
