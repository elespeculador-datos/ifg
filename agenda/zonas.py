"""Calendario de mercado por zona: las citas oficiales de las próximas semanas de cada zona de Bolsa.

Extensión 15b del indicador 15 (agenda semanal). España y Europa usan las citas que la agenda ya ha leído
en la misma pasada; EE. UU. y Japón tienen lectores propios (leer_externas), con la misma memoria por
fuente. Escribe, en cada pasada buena,

  <salida>/zonas/<zona>.json      una zona por fichero (es, eu, us, jp, global), contrato 1.x con Tecnología
  <salida>/zonas/esquema-1.json   el esquema JSON (draft 2020-12) con el que se valida

Lo pinta en las páginas de zona de /bolsa/ el fragmento «ESPEC: calendario por zona» de Tecnología,
que intercepta el shortcode [espec_calendario_mercado] y usa el marcado .emc-* que ya existe.
`global` (1.1) junta España, zona euro y EE. UU. para las páginas generales (/bolsa/, /mercados/,
/geopolitica/): cada cita conserva el mercado y el país de su zona de origen; Japón no entra.

Reglas del contrato:
  - `generado` se reescribe en CADA pasada buena, aunque no cambien las citas (Tecnología oculta el
    bloque si pasa de 48 horas); `huella` solo cambia si cambian las citas o la parte fija de las fuentes.
  - Una cita sin dirección de fuente no se emite.
  - Ventana: 21 días desde el día de la pasada. Si salen menos de MIN_CITAS, se alarga de semana en
    semana hasta 42 días, para que el bloque tenga la altura del resto de la página; con más de
    MAX_CITAS se quitan primero las de impacto bajo y después las medias más lejanas.
  - Sin predicción ni recomendación: la nota describe qué se publica, nunca qué hará el mercado.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import agenda

VERSION_ESQUEMA = "1.1.0"   # 1.1: zona «global» (es + eu + us)
MADRID = ZoneInfo("Europe/Madrid")
DIAS_VENTANA = 21
DIAS_MAXIMO = 42
MIN_CITAS = 8
MAX_CITAS = 15
IMPACTOS = ("alto", "medio", "bajo")

URL_INE_CALENDARIO = "https://www.ine.es/dynt3/Calendario/es/calenHTML.htm"
URL_TESORO_CALENDARIO = "https://www.tesoro.es/deuda-publica/subastas/calendario"
URL_BCE = "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html"
URL_EUROSTAT_CALENDARIO = "https://ec.europa.eu/eurostat/web/main/news/release-calendar"

# Fuentes: identificador de la agenda -> datos fijos que salen en el JSON (y entran en la huella).
FUENTES = {
    "ine": {"nombre": "INE", "url": URL_INE_CALENDARIO, "licencia": "CC BY 4.0"},
    "tesoro": {"nombre": "Tesoro Público", "url": URL_TESORO_CALENDARIO, "licencia": "Condiciones del Tesoro (reproducción fiel citando la fuente)"},
    "bce": {"nombre": "BCE", "url": URL_BCE, "licencia": "Política de reutilización del BCE"},
    "eurostat": {"nombre": "Eurostat", "url": URL_EUROSTAT_CALENDARIO, "licencia": "Reutilización libre citando la fuente"},
    "fed": {"nombre": "Reserva Federal", "url": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", "licencia": "Dominio público (Board of Governors)"},
    "bls": {"nombre": "BLS", "url": "https://www.bls.gov/schedule/", "licencia": "Dominio público (BLS)"},
    "bea": {"nombre": "BEA", "url": "https://www.bea.gov/news/schedule", "licencia": "Dominio público (BEA)"},
    "census": {"nombre": "Oficina del Censo de EE. UU.", "url": "https://www.census.gov/economic-indicators/calendar-listview.html", "licencia": "Dominio público (obra federal, 17 U.S.C. § 105)"},
    "mof": {"nombre": "Ministerio de Hacienda de Japón", "url": "https://www.mof.go.jp/english/policy/jgbs/auction/calendar/index.htm", "licencia": "Public Data License 1.0"},
    "stat_jp": {"nombre": "Oficina de Estadística de Japón", "url": "https://www.stat.go.jp/english/data/cpi/1582.htm", "licencia": "Public Data License 1.0"},
    "bde": {"nombre": "Banco de España", "url": "https://www.bde.es/webbe/es/estadisticas/calendario/calendario-difusion-estadisticas.html",
            "licencia": "Términos de uso del Banco de España (uso libre citando la fuente, sin alterar los datos)"},
    "dol": {"nombre": "Departamento de Trabajo de EE. UU.", "url": "https://oui.doleta.gov/unemploy/claims_arch.asp",
            "licencia": "Dominio público (obra federal, 17 U.S.C. § 105)"},
}

ZONAS = {
    "es": {"mercado": "España", "pais": "España", "fuentes": ["ine", "tesoro", "bde"],
           "nota": "Fechas oficiales de publicación: INE (elaboración propia con datos extraídos del sitio web del INE: "
                   "www.ine.es), Tesoro Público y Banco de España (elaboración propia con datos extraídos del sitio web del "
                   "Banco de España: www.bde.es). Horas de Madrid; las subastas del Tesoro y las estadísticas del Banco de "
                   "España no tienen hora publicada. La selección de citas y su lectura son propias."},
    "eu": {"mercado": "Zona euro", "pais": "Zona euro", "fuentes": ["eurostat", "bce"],
           "nota": "Fechas oficiales de publicación: Eurostat (calendario de difusión) y BCE (calendario del Consejo de "
                   "Gobierno). Horas de Madrid; «habitual» es la hora a la que cada organismo publica de ordinario, que "
                   "no figura en su calendario. La selección de citas y su lectura son propias."},
    "us": {"mercado": "EE. UU.", "pais": "Estados Unidos", "fuentes": ["fed", "bls", "bea", "census", "dol"],
           "nota": "Fechas oficiales de publicación: Reserva Federal (calendario del FOMC), Oficina de Estadísticas Laborales "
                   "(BLS), Oficina de Análisis Económico (BEA), Oficina del Censo y Departamento de Trabajo de EE. UU. "
                   "(peticiones semanales de subsidio: cada jueves a las 8:30 de Washington, salvo los cambios que anuncia). "
                   "Horas de Madrid, convertidas desde la de Washington; la del FOMC es la habitual. La selección de citas y su "
                   "lectura son propias."},
    "jp": {"mercado": "Japón", "pais": "Japón", "fuentes": ["mof", "stat_jp"],
           "nota": "Elaboración propia a partir de los calendarios del Ministerio de Hacienda de Japón (subastas de deuda) y de "
                   "la Oficina de Estadística de Japón (IPC), con la Public Data License 1.0. Fechas de Tokio; esos calendarios "
                   "no dan la hora. La selección de citas y su lectura son propias."},
    # Compuesta: las citas de sus partes, con el mercado y el país de cada parte. Mismas reglas de ventana y tope:
    # con tres zonas suele haber más de MAX_CITAS, así que salen primero las de impacto bajo y luego las medias más lejanas.
    "global": {"partes": ["es", "eu", "us"],
               "fuentes": ["ine", "tesoro", "bde", "eurostat", "bce", "fed", "bls", "bea", "census", "dol"],
               "nota": "Fechas oficiales de publicación: INE (elaboración propia con datos extraídos del sitio web del INE: "
                       "www.ine.es), Tesoro Público, Banco de España (elaboración propia con datos extraídos de www.bde.es), "
                       "Eurostat, BCE, Reserva Federal, Oficina de Estadísticas Laborales (BLS), Oficina de Análisis Económico "
                       "(BEA), Oficina del Censo y Departamento de Trabajo de EE. UU. Horas de Madrid; «habitual» es la hora a la "
                       "que el organismo publica de ordinario; las subastas del Tesoro y las estadísticas del Banco de España no "
                       "tienen hora publicada. La selección de citas y su lectura son propias."},
}


def zona_de_origen(clave: str, fuente: str) -> dict:
    """Zona simple cuyas fuentes incluyen `fuente` (para una compuesta) o la propia zona."""
    zona = ZONAS[clave]
    for parte in zona.get("partes", []):
        if fuente in ZONAS[parte]["fuentes"]:
            return ZONAS[parte]
    return zona

# Clasificación propia de cada cita: (fuente, patrón en minúsculas sobre el título de la agenda) ->
# (categoría, impacto, nota). Se comprueban en orden; lo más concreto va antes. Una cita que no
# encaja con ninguna regla sale con «Otros», impacto bajo y sin nota, y se avisa.
REGLAS = [
    ("ine", "ipc", ("Inflación", "alto", "Índice de precios al consumo de España.")),
    ("ine", "avance del pib", ("Actividad", "alto", "Primera estimación del crecimiento trimestral de la economía española.")),
    ("ine", "pib trimestral", ("Actividad", "alto", "Contabilidad Nacional Trimestral: PIB y sus componentes.")),
    ("ine", "epa", ("Empleo", "alto", "Encuesta de Población Activa: ocupación y paro del trimestre.")),
    ("ine", "producción industrial", ("Actividad", "medio", "Índice de producción de la industria.")),
    ("ine", "comercio al por menor", ("Consumo", "medio", "Ventas del comercio minorista.")),
    ("ine", "precios industriales", ("Inflación", "medio", "Precios a la salida de fábrica.")),
    ("ine", "precios de la vivienda", ("Vivienda", "medio", "Índice de precios de vivienda libre.")),
    ("ine", "sector servicios", ("Actividad", "bajo", "Cifra de negocios del sector servicios.")),
    ("ine", "hipotecas", ("Vivienda", "bajo", "Número e importe de las hipotecas constituidas.")),
    ("ine", "cuentas no financieras", ("Macro", "bajo", "Renta, ahorro y capacidad de financiación de hogares y empresas.")),
    ("tesoro", "letras", ("Deuda pública", "medio", "Subasta de Letras del Tesoro.")),
    ("tesoro", "bonos", ("Deuda pública", "medio", "Subasta de Bonos y Obligaciones del Estado.")),
    ("bce", "decisión", ("Política monetaria", "alto", "Decisión de tipos del Consejo de Gobierno.")),
    ("eurostat", "inflación de la zona euro (estimación preliminar)", ("Inflación", "alto", "Primera lectura del IPCA del mes.")),
    ("eurostat", "inflación de la zona euro", ("Inflación", "medio", "IPCA definitivo del mes.")),
    ("eurostat", "pib y empleo de la zona euro (estimación preliminar)", ("Actividad", "alto", "Primera estimación del PIB y del empleo del trimestre.")),
    ("eurostat", "pib y empleo", ("Actividad", "medio", "Estimación revisada del PIB y del empleo del trimestre.")),
    ("eurostat", "paro", ("Empleo", "medio", "Tasa de paro de la zona euro.")),
    ("eurostat", "producción industrial", ("Actividad", "medio", "Producción de la industria de la zona euro.")),
    ("eurostat", "comercio al por menor", ("Consumo", "medio", "Ventas del comercio minorista de la zona euro.")),
    ("fed", "decisión", ("Política monetaria", "alto", "Decisión de tipos del Comité Federal de Mercado Abierto.")),
    ("bls", "informe de empleo", ("Empleo", "alto", "Nóminas no agrícolas, tasa de paro y salarios, en la misma publicación.")),
    ("bls", "ipc", ("Inflación", "alto", "Índice de precios al consumo.")),
    ("bls", "precios de producción", ("Inflación", "medio", "Precios en origen de bienes y servicios.")),
    ("bls", "vacantes", ("Empleo", "medio", "Puestos sin cubrir, contrataciones y bajas.")),
    ("bls", "costes laborales", ("Empleo", "medio", "Coste trimestral de salarios y prestaciones.")),
    ("bls", "importación", ("Inflación", "bajo", "Precios de los bienes importados y exportados.")),
    ("bls", "productividad", ("Actividad", "bajo", "Productividad y coste laboral por unidad producida.")),
    ("bea", "pib", ("Actividad", "alto", "Crecimiento trimestral de la economía de EE. UU.")),
    ("bea", "renta y gasto", ("Consumo", "alto", "Renta y gasto de los hogares; incluye el deflactor del consumo (PCE).")),
    ("bea", "balanza comercial", ("Macro", "medio", "Comercio exterior de bienes y servicios, con la Oficina del Censo.")),
    ("census", "ventas minoristas", ("Consumo", "alto", "Avance mensual de las ventas del comercio y la restauración.")),
    ("census", "construcción residencial", ("Vivienda", "medio", "Viviendas iniciadas y permisos de obra.")),
    ("census", "vivienda nueva", ("Vivienda", "medio", "Ventas de vivienda unifamiliar de obra nueva.")),
    ("census", "bienes duraderos", ("Actividad", "medio", "Pedidos de bienes de equipo y de consumo duradero.")),
    ("census", "gasto en construcción", ("Actividad", "bajo", "Inversión en construcción, pública y privada.")),
    ("mof", "a 10 años", ("Deuda pública", "medio", "Subasta de deuda del Estado japonés a 10 años.")),
    ("mof", "a 30 años", ("Deuda pública", "medio", "Subasta de deuda del Estado japonés a 30 años.")),
    ("mof", "años", ("Deuda pública", "bajo", "Subasta de deuda del Estado japonés.")),
    ("stat_jp", "ipc de tokio", ("Inflación", "medio", "Primer dato de precios del mes en Japón: el IPC de Tokio.")),
    ("stat_jp", "ipc de japón", ("Inflación", "alto", "Índice de precios al consumo nacional.")),
    ("bde", "avance mensual", ("Finanzas públicas", "bajo", "Avance mensual de la deuda de las Administraciones Públicas.")),
    ("bde", "deuda pública", ("Finanzas públicas", "medio", "Deuda de las Administraciones Públicas según el Protocolo de Déficit Excesivo.")),
    ("bde", "euríbor", ("Tipos de interés", "medio", "Euríbor medio del mes y demás índices oficiales de referencia de las hipotecas.")),
    ("bde", "posición de inversión", ("Sector exterior", "bajo", "Balanza de pagos del trimestre y posición de inversión internacional de España.")),
    ("bde", "balanza de pagos", ("Sector exterior", "bajo", "Saldo de las operaciones de España con el resto del mundo.")),
    ("dol", "peticiones semanales", ("Empleo", "medio", "Peticiones iniciales de subsidio por desempleo: el dato semanal del mercado laboral.")),
]
AVISOS: list[str] = []


def clasificar(e: dict) -> tuple[str, str, str]:
    bajo = e["titulo"].lower()
    for fuente, patron, valor in REGLAS:
        if e["fuente"] == fuente and patron in bajo:
            return valor
    AVISOS.append(f"zonas: cita sin regla de clasificación ({e['fuente']}: {e['titulo']}); sale como «Otros»")
    return ("Otros", "bajo", "")


def _evento(e: dict) -> str:
    """«INE: IPC de noviembre de 2026 (avance)» -> «IPC de noviembre de 2026 (avance)»; con el detalle de la fuente."""
    texto = re.sub(r"^[^:]{2,40}:\s*", "", e["titulo"]).strip()
    texto = texto[:1].upper() + texto[1:]
    if e.get("detalle"):
        texto += f" ({e['detalle']})"
    return texto


def _id(e: dict) -> str:
    llano = unicodedata.normalize("NFKD", _evento(e).lower()).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", llano).strip("-")[:60]
    return f"{e['fuente']}-{e['fecha']}-{base}"


def cita(e: dict, zona: dict) -> dict:
    categoria, impacto, nota = clasificar(e)
    if e.get("hora"):
        hora_tipo = "habitual" if e.get("hora_habitual") else "oficial"
    else:
        hora_tipo = "sin_hora"
    f = FUENTES[e["fuente"]]
    return {"id": _id(e), "fecha": e["fecha"], "hora": e.get("hora") or None, "hora_tipo": hora_tipo,
            "mercado": zona["mercado"], "pais": zona["pais"], "evento": _evento(e), "categoria": categoria,
            "impacto": impacto, "nota": nota, "original": e.get("original", ""),
            "fuente": {"id": e["fuente"], "nombre": f["nombre"], "url": f["url"]}}


def recortar(citas: list[dict], hoy: date) -> tuple[list[dict], date]:
    """Ventana de 21 días, alargada por semanas hasta 42 si hay menos de MIN_CITAS; tope de MAX_CITAS."""
    dias = DIAS_VENTANA
    while True:
        hasta = hoy + timedelta(days=dias - 1)
        dentro = [c for c in citas if hoy.isoformat() <= c["fecha"] <= hasta.isoformat()]
        if len(dentro) >= MIN_CITAS or dias >= DIAS_MAXIMO:
            break
        dias += 7
    while len(dentro) > MAX_CITAS:
        for nivel in ("bajo", "medio"):
            candidatas = [c for c in dentro if c["impacto"] == nivel]
            if candidatas:
                dentro.remove(max(candidatas, key=lambda c: (c["fecha"], c["hora"] or "99:99")))
                break
        else:
            dentro = dentro[:MAX_CITAS]
    if dentro:
        hasta = max(hasta, date.fromisoformat(dentro[-1]["fecha"]))
    return dentro, hasta


def huella(citas: list[dict], fuentes: list[dict]) -> str:
    fijas = [{k: f[k] for k in ("id", "nombre", "url", "licencia")} for f in fuentes]
    base = json.dumps({"citas": citas, "fuentes": fijas}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:12]


def construir(clave: str, eventos: list[dict], estados: dict, hoy: date, ahora: datetime) -> dict:
    zona = ZONAS[clave]
    propias = [e for e in eventos if e["fuente"] in zona["fuentes"]]
    citas = [cita(e, zona_de_origen(clave, e["fuente"])) for e in propias]
    citas = [c for c in citas if c["fuente"]["url"].startswith("https://")]     # ninguna cita sin fuente
    vistos, unicas = set(), []
    for c in citas:
        if c["id"] not in vistos:
            vistos.add(c["id"])
            unicas.append(c)
    unicas.sort(key=lambda c: (c["fecha"], c["hora"] is None, c["hora"] or "", IMPACTOS.index(c["impacto"]), c["evento"]))
    dentro, hasta = recortar(unicas, hoy)
    fuentes = []
    for fid in zona["fuentes"]:
        est = estados.get(fid, {})
        texto = str(est.get("estado", ""))
        fuentes.append({"id": fid, **FUENTES[fid], "leida": est.get("consultado"),
                        "estado": "leida" if texto.startswith("leída") else ("memoria" if texto.startswith("última") else "sin_datos")})
    return {"version": VERSION_ESQUEMA, "zona": clave,
            "generado": ahora.astimezone(MADRID).isoformat(timespec="seconds"),
            "huella": huella(dentro, fuentes), "desde": hoy.isoformat(), "hasta": hasta.isoformat(),
            "huso": "Europe/Madrid", "fuentes": fuentes, "nota_fuentes": zona["nota"], "citas": dentro}


def validar(doc: dict, clave: str) -> None:
    """Las mismas comprobaciones que hará Tecnología: si algo falla, no se escribe el fichero."""
    assert doc["version"].split(".")[0] == "1" and doc["zona"] == clave, "versión o zona"
    datetime.fromisoformat(doc["generado"])
    assert re.fullmatch(r"[0-9a-f]{12}", doc["huella"]), "huella"
    assert doc["desde"] <= doc["hasta"], "ventana"
    for c in doc["citas"]:
        date.fromisoformat(c["fecha"])
        assert doc["desde"] <= c["fecha"] <= doc["hasta"], f"cita fuera de la ventana: {c['id']}"
        assert c["hora"] is None or re.fullmatch(r"\d{2}:\d{2}", c["hora"]), f"hora: {c['id']}"
        assert (c["hora"] is None) == (c["hora_tipo"] == "sin_hora"), f"hora_tipo: {c['id']}"
        assert c["hora_tipo"] in ("oficial", "habitual", "sin_hora") and c["impacto"] in IMPACTOS, f"valores: {c['id']}"
        assert c["evento"] and c["fuente"]["url"].startswith("https://"), f"evento o fuente: {c['id']}"
    assert [c["fecha"] for c in doc["citas"]] == sorted(c["fecha"] for c in doc["citas"]), "orden"


def _atomico(ruta: Path, texto: str) -> None:
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, ruta)


def publicar(eventos: list[dict], estados: dict, hoy: date, salida: Path, ahora: datetime | None = None) -> dict:
    """Escribe una zona por fichero, siempre (generado avanza en cada pasada). Devuelve {zona: nº de citas}."""
    ahora = ahora or datetime.now(MADRID)
    carpeta = salida / "zonas"
    carpeta.mkdir(parents=True, exist_ok=True)
    _atomico(carpeta / "esquema-1.json", json.dumps(ESQUEMA, ensure_ascii=False, indent=1))
    resumen = {}
    for clave in ZONAS:
        doc = construir(clave, eventos, estados, hoy, ahora)
        validar(doc, clave)
        if all(f["estado"] == "sin_datos" for f in doc["fuentes"]):
            AVISOS.append(f"zonas: {clave} sin ninguna fuente con datos; se deja el fichero anterior (Tecnología lo oculta a las 48 horas)")
            continue
        if not doc["citas"]:
            AVISOS.append(f"zonas: {clave} sale sin citas en {DIAS_MAXIMO} días")
        _atomico(carpeta / f"{clave}.json", json.dumps(doc, ensure_ascii=False, indent=1))
        resumen[clave] = len(doc["citas"])
    return resumen


ESQUEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://datos.elespeculador.com/agenda/zonas/esquema-1.json",
    "title": "Calendario de mercado por zona (El Especulador), contrato 1.x",
    "type": "object",
    "required": ["version", "zona", "generado", "huella", "desde", "hasta", "huso", "fuentes", "nota_fuentes", "citas"],
    "properties": {
        "version": {"type": "string", "pattern": "^1\\.\\d+\\.\\d+$"},
        "zona": {"enum": ["es", "eu", "us", "jp", "global"]},
        "generado": {"type": "string", "format": "date-time", "description": "ISO 8601 con desfase, hora de Madrid; se reescribe en cada pasada buena"},
        "huella": {"type": "string", "pattern": "^[0-9a-f]{12}$", "description": "SHA-256 (12 caracteres) de citas y de la parte fija de fuentes"},
        "desde": {"type": "string", "format": "date"},
        "hasta": {"type": "string", "format": "date"},
        "huso": {"const": "Europe/Madrid"},
        "nota_fuentes": {"type": "string"},
        "fuentes": {"type": "array", "items": {"type": "object", "required": ["id", "nombre", "url", "licencia", "leida", "estado"],
                    "properties": {"id": {"type": "string"}, "nombre": {"type": "string"}, "url": {"type": "string", "pattern": "^https://"},
                                   "licencia": {"type": "string"}, "leida": {"type": ["string", "null"], "format": "date"},
                                   "estado": {"enum": ["leida", "memoria", "sin_datos"]}}}},
        "citas": {"type": "array", "items": {"type": "object",
                  "required": ["id", "fecha", "hora", "hora_tipo", "mercado", "pais", "evento", "categoria", "impacto", "nota", "original", "fuente"],
                  "properties": {
                      "id": {"type": "string"}, "fecha": {"type": "string", "format": "date"},
                      "hora": {"type": ["string", "null"], "pattern": "^\\d{2}:\\d{2}$"},
                      "hora_tipo": {"enum": ["oficial", "habitual", "sin_hora"]},
                      "mercado": {"type": "string"}, "pais": {"type": "string"}, "evento": {"type": "string", "minLength": 1},
                      "categoria": {"type": "string"}, "impacto": {"enum": list(IMPACTOS)}, "nota": {"type": "string"},
                      "original": {"type": "string"},
                      "fuente": {"type": "object", "required": ["id", "nombre", "url"],
                                 "properties": {"id": {"type": "string"}, "nombre": {"type": "string"},
                                                "url": {"type": "string", "pattern": "^https://"}}}}}},
    },
}


# --------------------------------------------------------------------------- fuentes propias de EE. UU. y Japón
# Se leen en la misma pasada de la agenda, con su memoria (agenda.con_memoria: última lectura buena hasta
# 35 días). Cada lector devuelve citas con la forma de agenda.evento; el título lleva «Organismo: texto».
NUEVA_YORK = ZoneInfo("America/New_York")
URL_FED = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
URL_BLS = "https://www.bls.gov/schedule/news_release/bls.ics"
URL_BLS_CALENDARIO = "https://www.bls.gov/schedule/"
URL_BEA = "https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics"
URL_BEA_CALENDARIO = "https://www.bea.gov/news/schedule"
URL_CENSUS_ANIO = "https://www.census.gov/economic-indicators/calendar-listview-{anio}.html"
URL_CENSUS_ACTUAL = "https://www.census.gov/economic-indicators/calendar-listview.html"
URL_MOF_MES = "https://www.mof.go.jp/english/policy/jgbs/auction/calendar/{aamm}e.htm"
URL_MOF_CALENDARIO = "https://www.mof.go.jp/english/policy/jgbs/auction/calendar/index.htm"
URL_STAT_IPC = "https://www.stat.go.jp/english/data/cpi/1582.htm"
MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MESES_EN = {m[:3]: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                                  "september", "october", "november", "december"])}
ORDINALES = {"1st": "primer", "2nd": "segundo", "3rd": "tercer", "4th": "cuarto"}

# BLS: título del comunicado (empieza por) -> texto del evento.
BLS_SEGUIDAS = [
    ("employment situation", "informe de empleo"),
    ("consumer price index", "IPC de Estados Unidos"),
    ("producer price index", "precios de producción (IPP)"),
    ("job openings and labor turnover survey", "vacantes de empleo (JOLTS)"),
    ("employment cost index", "índice de costes laborales"),
    ("u.s. import and export price indexes", "precios de importación y exportación"),
    ("productivity and costs", "productividad y costes laborales unitarios"),
]
# Oficina del Censo: indicador (empieza por) -> texto del evento. La balanza comercial se toma del BEA.
CENSUS_SEGUIDAS = [
    ("advance monthly sales for retail and food services", "ventas minoristas"),
    ("new residential construction", "construcción residencial (viviendas iniciadas y permisos)"),
    ("new residential sales", "ventas de vivienda nueva"),
    ("advance report on durable goods", "pedidos de bienes duraderos"),
    ("construction spending", "gasto en construcción"),
]


def _periodo_en(texto: str) -> str:
    """«November 2026» -> «de noviembre de 2026»; «3rd Quarter 2026» -> «del tercer trimestre de 2026»."""
    m = re.search(r"\b(1st|2nd|3rd|4th)\s+Quarter\s+(\d{4})", texto, re.I)
    if m:
        return f"del {ORDINALES[m.group(1).lower()]} trimestre de {m.group(2)}"
    m = re.search(r"\b([A-Za-z]+)\s+(\d{4})\b", texto)
    if m and m.group(1).lower()[:3] in MESES_EN and len(m.group(1)) >= 3:
        return f"de {MESES_ES[MESES_EN[m.group(1).lower()[:3]] - 1]} de {m.group(2)}"
    return ""


def _hora_ics(ev: dict) -> tuple[date, str | None] | None:
    """DTSTART de un VEVENT -> (fecha de Madrid, HH:MM de Madrid). Admite UTC (Z), TZID de EE. UU. y fechas sin hora."""
    valor, params = ev.get("DTSTART", ""), ev.get("_params", "")
    m = re.match(r"(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})(Z)?)?$", valor.strip())
    if not m:
        return None
    a, mes, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if m.group(4) is None:
        return date(a, mes, d), None
    if m.group(7):
        zona = ZoneInfo("UTC")
    elif "TZID" in params.upper() and ("EASTERN" in params.upper() or "NEW_YORK" in params.upper()):
        zona = NUEVA_YORK
    else:
        raise agenda.DatosRaros(f"DTSTART con zona horaria desconocida: {params}:{valor}")
    t = datetime(a, mes, d, int(m.group(4)), int(m.group(5)), tzinfo=zona).astimezone(MADRID)
    return t.date(), t.strftime("%H:%M")


def leer_bls(texto: str, desde: date, hasta: date) -> list[dict]:
    if "BEGIN:VCALENDAR" not in texto:
        raise agenda.DatosRaros("BLS: la respuesta no es un iCalendar")
    out = []
    for ev in agenda._ics_eventos(texto):
        resumen = ev.get("SUMMARY", "").strip()
        nombre = next((n for p, n in BLS_SEGUIDAS if resumen.lower().startswith(p)), None)
        cuando = _hora_ics(ev) if nombre else None
        if not cuando or not desde <= cuando[0] <= hasta:
            continue
        out.append(agenda.evento(cuando[0].isoformat(), "bls", f"BLS: {nombre}", 2, URL_BLS_CALENDARIO, hora=cuando[1], original=resumen))
    return out


def leer_bea(texto: str, desde: date, hasta: date) -> list[dict]:
    if "BEGIN:VCALENDAR" not in texto:
        raise agenda.DatosRaros("BEA: la respuesta no es un iCalendar")
    out = []
    for ev in agenda._ics_eventos(texto):
        resumen = ev.get("SUMMARY", "").strip()
        bajo = resumen.lower()
        if bajo.startswith("gdp (") or bajo.startswith("gross domestic product"):
            est = re.search(r"\((advance|second|third)", bajo)
            nombre = "PIB de EE. UU." + {"advance": " (avance)", "second": " (segunda estimación)", "third": " (tercera estimación)"}.get(est.group(1) if est else "", "")
        elif bajo.startswith("personal income and outlays"):
            nombre = "renta y gasto personal (PCE)"
        elif bajo.startswith("u.s. international trade in goods and services"):
            nombre = "balanza comercial"
        else:
            continue
        cuando = _hora_ics(ev)
        if not cuando or not desde <= cuando[0] <= hasta:
            continue
        periodo = _periodo_en(resumen.split(",")[-1])
        out.append(agenda.evento(cuando[0].isoformat(), "bea", f"BEA: {nombre} {periodo}".rstrip(), 2, URL_BEA_CALENDARIO,
                                 hora=cuando[1], original=resumen))
    return out


def _texto(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html).replace("&amp;", "&").replace("&nbsp;", " ")).strip()


def leer_census(html: str, desde: date, hasta: date) -> list[dict]:
    """Calendario de indicadores económicos (vista de lista): indicador, clave AAAAMMDDHHMM (hora de Washington) y periodo."""
    filas = re.findall(r'<tr[^>]*>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*sorttable_customkey="(\d{12})"[^>]*>.*?</td>\s*<td[^>]*>.*?</td>\s*<td[^>]*>(.*?)</td>', html, re.S)
    if not filas:
        raise agenda.DatosRaros("Oficina del Censo: el calendario no tiene la tabla esperada (sorttable_customkey)")
    out = []
    for indicador, clave, periodo in filas:
        indicador = _texto(indicador)
        nombre = next((n for p, n in CENSUS_SEGUIDAS if indicador.lower().startswith(p)), None)
        if not nombre:
            continue
        t = datetime.strptime(clave, "%Y%m%d%H%M").replace(tzinfo=NUEVA_YORK).astimezone(MADRID)
        if not desde <= t.date() <= hasta:
            continue
        out.append(agenda.evento(t.date().isoformat(), "census", f"Oficina del Censo: {nombre} {_periodo_en(_texto(periodo))}".rstrip(), 2,
                                 URL_CENSUS_ACTUAL, hora=t.strftime("%H:%M"), original=f"{indicador} ({_texto(periodo)})"))
    return out


def leer_mof(html: str, desde: date, hasta: date) -> list[dict]:
    """Calendario mensual de subastas del Ministerio de Hacienda de Japón: solo bonos con cupón («N-year»)."""
    filas = re.findall(r"<tr[^>]*>\s*<td[^>]*>\s*([A-Z][a-z]{2,4})\.?\s+(\d{1,2}),\s*(\d{4})\s*</td>\s*<td[^>]*>(.*?)</td>", html, re.S)
    if not filas:
        raise agenda.DatosRaros("Hacienda de Japón: el calendario no tiene filas «Mon. D, AAAA»")
    out = []
    for mes, d, a, emision in filas:
        emision = _texto(emision)
        m = re.match(r"(\d{1,2})-year\b(.*)", emision)
        if not m or mes.lower()[:3] not in MESES_EN:
            continue
        fecha = date(int(a), MESES_EN[mes.lower()[:3]], int(d))
        if not desde <= fecha <= hasta:
            continue
        resto = m.group(2).lower()
        clase = " ligados a la inflación" if "inflation" in resto else (" de transición climática" if "climate" in resto else "")
        out.append(agenda.evento(fecha.isoformat(), "mof", f"Hacienda de Japón: subasta de bonos{clase} a {m.group(1)} años", 2,
                                 URL_MOF_CALENDARIO, original=f"{mes}. {d}, {a} {emision}"))
    return out


def leer_stat_ipc(html: str, desde: date, hasta: date) -> list[dict]:
    """Calendario del IPC de la Oficina de Estadística de Japón: Japón y Tokio (preliminar). Los años solo
    aparecen cuando cambian: se arrastran y, si el mes retrocede, es que ha cambiado de año."""
    tabla = re.search(r"<table.*?</table>", html, re.S)
    if not tabla:
        raise agenda.DatosRaros("Oficina de Estadística de Japón: no hay tabla en el calendario del IPC")
    filas = [[_texto(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)] for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabla.group(0), re.S)]
    pat = re.compile(r"([A-Za-z]+)(?:\s+(\d{1,2}))?,?\s*(\d{4})?$")
    estado = {}   # columna -> (año, mes) del último valor leído

    def fecha_col(col: int, texto: str):
        m = pat.match(texto.strip())
        if not m or m.group(1).lower()[:3] not in MESES_EN:
            return None
        mes = MESES_EN[m.group(1).lower()[:3]]
        anio, mes_previo = estado.get(col, (None, None))
        if m.group(3):
            anio = int(m.group(3))
        elif anio is None:
            return None
        elif mes_previo and mes < mes_previo:
            anio += 1
        estado[col] = (anio, mes)
        return anio, mes, int(m.group(2)) if m.group(2) else None

    out = []
    for f in filas:
        if len(f) < 4:
            continue
        for c_mes, c_pub, texto, nombre in ((0, 1, "IPC de Japón", "nacional"), (2, 3, "IPC de Tokio (preliminar)", "tokio")):
            periodo, pub = fecha_col(c_mes, f[c_mes]), fecha_col(c_pub, f[c_pub])
            if not periodo or not pub or pub[2] is None:
                continue
            fecha = date(pub[0], pub[1], pub[2])
            if not desde <= fecha <= hasta:
                continue
            out.append(agenda.evento(fecha.isoformat(), "stat_jp", f"Estadística de Japón: {texto} de {MESES_ES[periodo[1] - 1]} de {periodo[0]}", 2,
                                     URL_STAT_IPC, original=f"{f[c_mes]} -> {f[c_pub]} ({nombre})"))
    if not out and not any(len(f) >= 4 and fecha_col(1, f[1]) for f in filas):
        raise agenda.DatosRaros("Oficina de Estadística de Japón: el calendario del IPC no tiene fechas reconocibles")
    return out


# --------------------------------------------------------------------------- Banco de España (zona es)
URL_BDE = "https://www.bde.es/webbe/es/estadisticas/compartido/calendario/ics/calendario-bde.ics"
URL_BDE_CALENDARIO = "https://www.bde.es/webbe/es/estadisticas/calendario/calendario-difusion-estadisticas.html"
# Estadística (SUMMARY exacto, en minúsculas) -> texto del evento. Exacto para no coger las variantes
# («... por sectores de contrapartida, monedas y plazos»). El resto del calendario no entra.
BDE_SEGUIDAS = {
    "deuda de las administraciones públicas según el protocolo de déficit excesivo (pde)": "deuda pública (PDE)",
    "deuda de las administraciones públicas según el protocolo de déficit excesivo (pde) (avance mensual)":
        "deuda pública (PDE), avance mensual",
    "tipos de interés legales y otros tipos de referencia del mercado hipotecario": "Euríbor y tipos oficiales de referencia hipotecaria",
    "balanza de pagos (datos mensuales)": "balanza de pagos",
    "balanza de pagos y posición de inversión internacional (datos trimestrales)": "balanza de pagos y posición de inversión internacional",
}


def _periodo_bde(texto: str) -> str:
    """«10/2026» -> «de octubre de 2026»; «3TR2026» -> «del tercer trimestre de 2026»."""
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{4})\s*", texto or "")
    if m and 1 <= int(m.group(1)) <= 12:
        return f"de {MESES_ES[int(m.group(1)) - 1]} de {m.group(2)}"
    m = re.fullmatch(r"\s*([1-4])TR(\d{4})\s*", texto or "", re.I)
    if m:
        return f"del {['primer', 'segundo', 'tercer', 'cuarto'][int(m.group(1)) - 1]} trimestre de {m.group(2)}"
    return ""


def leer_bde(texto: str, desde: date, hasta: date) -> list[dict]:
    """Calendario completo de difusión de estadísticas del Banco de España (iCalendar). Solo la fecha: el calendario
    oficial en PDF no da hora y el iCalendar pone las 10:15 a todas las estadísticas, así que no se publica hora."""
    if "BEGIN:VCALENDAR" not in texto:
        raise agenda.DatosRaros("Banco de España: la respuesta no es un iCalendar")
    eventos = agenda._ics_eventos(texto)
    if not eventos:
        raise agenda.DatosRaros("Banco de España: el iCalendar no tiene eventos")
    out = []
    for ev in eventos:
        resumen = re.sub(r"\s+", " ", ev.get("SUMMARY", "")).strip()
        nombre = BDE_SEGUIDAS.get(resumen.lower())
        m = re.match(r"(\d{4})(\d{2})(\d{2})", ev.get("DTSTART", "").strip())
        if not nombre or not m:
            continue
        fecha = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if not desde <= fecha <= hasta:
            continue
        obs = re.search(r"publicada\s*</strong>\s*:\s*([^<]+)", ev.get("DESCRIPTION", ""))
        periodo = _periodo_bde(obs.group(1)) if obs else ""
        out.append(agenda.evento(fecha.isoformat(), "bde", f"Banco de España: {nombre} {periodo}".rstrip(), 2, URL_BDE_CALENDARIO,
                                 original=f"{resumen} ({obs.group(1).strip()})" if obs else resumen))
    return out


# --------------------------------------------------------------------------- Departamento de Trabajo (zona us)
URL_DOL = "https://oui.doleta.gov/unemploy/claims_arch.asp"
MESES_EN_LARGOS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                                     "september", "october", "november", "december"])}


def festivos_federales(anio: int) -> set[date]:
    """Festivos federales de EE. UU. que pueden caer en jueves, con su día observado (sábado -> viernes, domingo -> lunes)."""
    fijos = [date(anio, 1, 1), date(anio, 6, 19), date(anio, 7, 4), date(anio, 11, 11), date(anio, 12, 25)]
    out = set()
    for d in fijos:
        out.add(d - timedelta(days=1) if d.weekday() == 5 else d + timedelta(days=1) if d.weekday() == 6 else d)
    noviembre = date(anio, 11, 1)
    out.add(noviembre + timedelta(days=(3 - noviembre.weekday()) % 7 + 21))      # Acción de Gracias: cuarto jueves
    return out


def leer_dol(html: str, desde: date, hasta: date) -> list[dict]:
    """Peticiones semanales de subsidio por desempleo. El Departamento de Trabajo las publica cada jueves a las 8:30
    (Washington) y lista en esta página las semanas en que cambia el día. Un jueves festivo sin cambio anunciado no
    se publica: se avisa y no se inventa la fecha."""
    if not re.search(r"Release\s+Date", html, re.I):
        raise agenda.DatosRaros("Departamento de Trabajo: la página no tiene la tabla «Release Date»")
    cambios = {}
    for dia, mes, d, a, h, mi, ampm in re.findall(
            r"<td[^>]*>\s*(Monday|Tuesday|Wednesday|Thursday|Friday),\s*([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})\s*</td>\s*"
            r"<td[^>]*>\s*(\d{1,2}):(\d{2})\s*([AP]M)", html, re.I):
        if mes.lower() not in MESES_EN_LARGOS:
            raise agenda.DatosRaros(f"Departamento de Trabajo: mes desconocido «{mes}»")
        f = date(int(a), MESES_EN_LARGOS[mes.lower()], int(d))
        hora = int(h) % 12 + (12 if ampm.upper() == "PM" else 0)
        cambios[f.isocalendar()[:2]] = (f, hora, int(mi))
    out = []
    jueves = desde - timedelta(days=7) + timedelta(days=(3 - desde.weekday()) % 7)
    while jueves <= hasta + timedelta(days=7):
        semana = jueves.isocalendar()[:2]
        if semana in cambios:
            fecha, hora, minuto = cambios[semana]
        elif jueves in festivos_federales(jueves.year):
            AVISOS.append(f"zonas: el {jueves.isoformat()} es festivo federal y el Departamento de Trabajo no ha anunciado otra fecha; "
                          "esa semana no sale")
            jueves += timedelta(days=7)
            continue
        else:
            fecha, hora, minuto = jueves, 8, 30
        t = datetime(fecha.year, fecha.month, fecha.day, hora, minuto, tzinfo=NUEVA_YORK).astimezone(MADRID)
        if desde <= t.date() <= hasta:
            sabado = fecha - timedelta(days=(fecha.weekday() - 5) % 7 or 7)
            out.append(agenda.evento(t.date().isoformat(), "dol", "Departamento de Trabajo: peticiones semanales de subsidio por desempleo",
                                     2, URL_DOL, hora=t.strftime("%H:%M"), detalle=f"semana al {sabado.day} de {MESES_ES[sabado.month - 1]}",
                                     original=f"Unemployment Insurance Weekly Claims ({fecha.isoformat()})"))
        jueves += timedelta(days=7)
    return out


def leer_externas(salida: Path, hoy: date, local: Path | None = None) -> tuple[list[dict], dict]:
    """Lee las fuentes propias de las zonas (EE. UU., Japón y el Banco de España) con memoria. Devuelve (citas, estados)."""
    desde, hasta = hoy, hoy + timedelta(days=56)

    def _local(*nombres: str):
        def _leer():
            textos = [(local / n).read_text(encoding="utf-8") for n in nombres if (local / n).exists()]
            if not textos:
                raise agenda.DatosRaros(f"faltan {', '.join(nombres)} en {local}")
            return "\n".join(textos)
        return _leer

    def _varias(urls: list[str], todas: bool = False):
        """Descarga varias páginas y las junta; basta con que responda la primera (las siguientes pueden no existir aún)."""
        def _leer():
            textos = []
            for i, u in enumerate(urls):
                try:
                    textos.append(agenda._get(u, esperas=[10, 30] if i == 0 else [5]))
                except agenda.DatosRaros:
                    if i == 0 or todas:
                        raise
            return "\n".join(textos)
        return _leer

    meses, d = [], date(hoy.year, hoy.month, 1)
    while d <= hasta:
        meses.append(d.strftime("%y%m"))
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    definicion = [
        ("bls", leer_bls, _local("bls.ics") if local else _varias([URL_BLS])),
        ("bea", leer_bea, _local("bea.ics") if local else _varias([URL_BEA])),
        ("census", leer_census, _local("census.html") if local else _varias([URL_CENSUS_ANIO.format(anio=hoy.year), URL_CENSUS_ACTUAL])),
        ("mof", leer_mof, _local("mof.htm") if local else _varias([URL_MOF_MES.format(aamm=m) for m in meses])),
        ("stat_jp", leer_stat_ipc, _local("stat_ipc.htm") if local else _varias([URL_STAT_IPC])),
        ("bde", leer_bde, _local("bde.ics") if local else _varias([URL_BDE])),
        ("dol", leer_dol, _local("dol.html") if local else _varias([URL_DOL])),
    ]
    citas, estados = [], {}
    previos = len(agenda.AVISOS)
    for nombre, lector, descargar in definicion:
        ev, est = agenda.con_memoria(salida, nombre, hoy, lambda t, lector=lector: lector(t, desde, hasta), descargar)
        citas.extend(ev)
        estados[nombre] = est
    AVISOS.extend(a.replace("la agenda sale sin esta fuente", "el calendario por zona sale sin esta fuente") for a in agenda.AVISOS[previos:])
    return citas, estados
