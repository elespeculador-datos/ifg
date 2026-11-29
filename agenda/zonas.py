"""Calendario de mercado por zona: las citas oficiales de las próximas semanas de cada zona de Bolsa.

Extensión 15b del indicador 15 (agenda semanal). No descarga nada por su cuenta: toma las citas que la
agenda ya ha leído en la misma pasada (con su memoria por fuente) y escribe, en cada pasada buena,

  <salida>/zonas/<zona>.json      una zona por fichero (es, eu), contrato 1.0 con Tecnología
  <salida>/zonas/esquema-1.json   el esquema JSON (draft 2020-12) con el que se valida

Lo pinta en las páginas de zona de /bolsa/ el fragmento «ESPEC: calendario por zona» de Tecnología,
que intercepta el shortcode [espec_calendario_mercado] y usa el marcado .emc-* que ya existe.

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

VERSION_ESQUEMA = "1.0.0"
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
}

ZONAS = {
    "es": {"mercado": "España", "pais": "España", "fuentes": ["ine", "tesoro"],
           "nota": "Fechas oficiales de publicación: INE (elaboración propia con datos extraídos del sitio web del INE: "
                   "www.ine.es) y Tesoro Público. Horas de Madrid; las subastas del Tesoro no tienen hora publicada. "
                   "La selección de citas y su lectura son propias."},
    "eu": {"mercado": "Zona euro", "pais": "Zona euro", "fuentes": ["eurostat", "bce"],
           "nota": "Fechas oficiales de publicación: Eurostat (calendario de difusión) y BCE (calendario del Consejo de "
                   "Gobierno). Horas de Madrid; «habitual» es la hora a la que cada organismo publica de ordinario, que "
                   "no figura en su calendario. La selección de citas y su lectura son propias."},
}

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
    citas = [cita(e, zona) for e in propias]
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
        "zona": {"enum": ["es", "eu", "us", "jp"]},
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
