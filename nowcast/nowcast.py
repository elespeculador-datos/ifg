"""PIB de España en tiempo real: la estimación del modelo MIPred de AIReF para el trimestre en curso, cómo ha cambiado
con cada dato nuevo y cuánto se ha desviado del avance del INE en los trimestres anteriores.

Indicador 20e del catálogo de Datos de El Especulador («Nowcast del PIB»). Lee de la página de AIReF «Previsiones del
PIB en tiempo real» el último Excel «Evolución MIPred» (Datos_MIPred-AAAAMMDD.xlsx). El Excel trae, por cada
actualización del modelo (fecha e indicador que se incorpora), la tasa de variación intertrimestral del PIB en volumen
de cada trimestre desde 2017: datos observados del INE y estimaciones de MIPred, con los colores de su leyenda
(estimación inicial MIPred, última estimación de MIPred, primera estimación del INE, datos observados). Publica en
<salida>/ (en el servidor, $ESPEC_DATOS_DIR/nowcast/):

  fragmento-wp.html       la estimación del trimestre, su evolución, el historial frente al avance del INE y el método,
                          entre <!-- nowcast:inicio HUELLA --> y <!-- nowcast:fin -->
  index.html              página propia de la salida
  datos/estimaciones.csv  cada estimación de MIPred que trae el Excel y el avance del INE de cada trimestre
  datos/trimestres.csv    por trimestre: primera y última estimación, avance y dato actual del INE, diferencias
  datos/ultima.json       resumen versionado

Fuente y condiciones: aviso legal de airef.es, leído en la página directa el 29/11/2026: AIReF aplica las condiciones
generales de reutilización de la información del sector público (las de datos.gob.es/avisolegal). Permiten la
reutilización comercial y no comercial, incluidas la copia, la difusión, la modificación y la combinación, con estas
condiciones: no desnaturalizar la información; citar «Origen de los datos: Autoridad Independiente de Responsabilidad
Fiscal»; mencionar la fecha de la última actualización; no sugerir que AIReF participa, patrocina o apoya la
reutilización, y conservar los metadatos de fecha y condiciones. Los logotipos, marcas e imágenes del portal de AIReF
no se reutilizan. Los datos observados del PIB que trae el Excel son del INE (CC BY 4.0, citando la fuente).

Sin predicción ni recomendación: la estimación es de AIReF. El Especulador la muestra con su fecha, su evolución y su
historial de desviaciones, que describe el pasado y no dice cuánto se desviará esta vez.

Certificado: airef.es no envía el certificado intermedio de la FNMT que firma el suyo («AC Componentes Informáticos»).
Se añade ese intermedio público (nowcast/fnmt_ac_componentes_informaticos.pem, comprobado por su huella SHA-256) a los
certificados raíz de certifi; la verificación TLS sigue activa y la cadena termina en la raíz «AC RAIZ FNMT-RCM».

Uso:
  python nowcast/nowcast.py --salida $ESPEC_DATOS_DIR/nowcast
  python nowcast/nowcast.py --salida /tmp/n --local nowcast/pruebas_nowcast/Datos_MIPred-20261120.xlsx --fecha 2026-11-29
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html
import io
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests

VERSION = "1.0.0"
MADRID = ZoneInfo("Europe/Madrid")
BASE = "https://www.airef.es"
PAGINA_AIREF = BASE + "/es/datalab/previsiones-del-pib-en-tiempo-real/"
PAGINA_AIREF_EN = BASE + "/en/quarterly-gdp-forecast-spain/"
AVISO_LEGAL = BASE + "/es/aviso-legal/"
RE_EXCEL = re.compile(r"""href=["']([^"'<>]*?Datos_MIPred-(\d{8})\.xlsx)["']""", re.I)
CABECERAS = {"User-Agent": "Mozilla/5.0 (compatible; ElEspeculadorDatos/1.0; +https://elespeculador.com/)"}
PEM = Path(__file__).resolve().with_name("fnmt_ac_componentes_informaticos.pem")
HUELLA_PEM = "F038421F07F20D63A20D3691E5A178AB8459EBE570C1647B7690554EF23876AB"  # SHA-256 del DER
CADUCA_PEM = date(2028, 6, 24)
PAGINA_WP = "https://elespeculador.com/pib-espana-tiempo-real/"
PAGES = os.environ.get("ESPEC_DATOS_BASE", "https://elespeculador-datos.github.io/ifg/").rstrip("/") + "/nowcast/"
ORIGEN = "Origen de los datos: Autoridad Independiente de Responsabilidad Fiscal"

# Leyenda del Excel de AIReF (filas 1 a 4, color en la columna A y texto en la B) -> código interno.
LEYENDA = {"estimacion inicial mipred": "I", "ultima estimacion de mipred": "U",
           "primera estimacion del ine": "E", "datos observados": "O"}
# Siglas de los indicadores del modelo: «Indicadores del modelo», PDF «Evolución de la Predicción del PIB en tiempo
# real» de AIReF del 20/11/2026 (todos corregidos de efectos estacionales y de calendario). Artículo y nombre corto
# para el texto, descripción de AIReF y organismo que lo publica.
INDICADORES = {
    "AFI": ("la", "afiliación a la Seguridad Social", "trabajadores en alta laboral en la Seguridad Social, media mensual",
            "Ministerio de Inclusión, Seguridad Social y Migraciones"),
    "PMIS": ("el", "PMI de servicios", "índice PMI de servicios", "S&P Global"),
    "IPI": ("la", "producción industrial", "índice de producción industrial, índice general", "INE"),
    "VGE": ("las", "ventas de las grandes empresas", "grandes empresas, ventas totales deflactadas", "Agencia Tributaria"),
    "RBT": ("las", "retribuciones de las grandes empresas", "grandes empresas, retribución bruta deflactada", "Agencia Tributaria"),
    "IASS": ("la", "cifra de negocios de los servicios", "índice de cifra de negocios del sector servicios, deflactado", "INE"),
    "IMPB": ("las", "importaciones de bienes", "importaciones de bienes totales a precios constantes",
             "Ministerio de Economía, Comercio y Empresa"),
    "EPA": ("la", "ocupación de la EPA", "ocupación de la Encuesta de Población Activa", "INE"),
    "CNTR": ("la", "Contabilidad Nacional Trimestral", "producto interior bruto, Contabilidad Nacional Trimestral", "INE"),
    "PIB(av)": ("el", "avance del PIB", "producto interior bruto, avance", "INE"),
}
DE = {"el": "del", "la": "de la", "los": "de los", "las": "de las", "": "de"}
AVANCE = "PIB(av)"
MIN_ACTUALIZACIONES = 10
DESFASE_AVISO, DESFASE_ERROR = 21, 35       # días desde la última actualización (el mayor hueco hasta hoy: 16 días)
LIMITE_TASA = 30.0                          # % intertrimestral; 2020 llegó a −17,8 y +16,2
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
ORDINAL_TRIM = ["primer", "segundo", "tercer", "cuarto"]
ORDINAL_F = ["primera", "segunda", "tercera", "cuarta", "quinta", "sexta", "séptima", "octava", "novena", "décima",
             "undécima", "duodécima", "decimotercera", "decimocuarta", "decimoquinta", "decimosexta", "decimoséptima",
             "decimoctava", "decimonovena", "vigésima"]
TIPOS = {"I": "estimación inicial de MIPred", "M": "estimación de MIPred", "U": "última estimación de MIPred",
         "E": "primera estimación del INE (avance)"}
AVISOS: list[str] = []


class DatosRaros(Exception):
    """AIReF no responde o el Excel no tiene la forma esperada: mejor parar que publicar basura."""


# --------------------------------------------------------------------------- utilidades
def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def _q_sig(q: int) -> int:
    return q + 1 if q % 100 < 4 else (q // 100 + 1) * 100 + 1


def _q_ant(q: int) -> int:
    return q - 1 if q % 100 > 1 else (q // 100 - 1) * 100 + 4


def trim_largo(q: int) -> str:
    return f"{ORDINAL_TRIM[q % 100 - 1]} trimestre de {q // 100}"


def trim_corto(q: int) -> str:
    return f"T{q % 100} {q // 100}"


def trim_codigo(q: int) -> str:
    return f"{q // 100}T{q % 100}"


def _f(d: date | str | None) -> str:
    if d is None:
        return "—"
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return d.strftime("%d/%m/%Y")


def _dia(d: date) -> str:
    return f"{d.day} {MESES[d.month - 1][:3]}"


def _p(x: float | None, dec: int = 2) -> str:
    return "—" if x is None else f"{x:.{dec}f}".replace(".", ",").replace("-", "−")


def _dif(x: float | None, dec: int = 2) -> str:
    if x is None:
        return "—"
    if round(abs(x), dec) == 0:
        return _p(0, dec)
    return ("+" if x > 0 else "−") + _p(abs(x), dec)


def _ordinal(n: int) -> str:
    return ORDINAL_F[n - 1] if 1 <= n <= len(ORDINAL_F) else f"{n}.ª"


def _enlace(url: str, texto: str) -> str:
    return f'<a href="{url}" target="_blank" rel="noopener">{texto}</a>'


def siglas(etiqueta: str) -> list[str]:
    """«VGE/RBT», «AFI / PMIS» o «PMIS /\\nIPI» -> lista de siglas."""
    return [s.strip() for s in str(etiqueta).split("/") if s.strip()]


def _nombres(lista: list[str]) -> list[tuple[str, str]]:
    """Siglas -> [(artículo, nombre con sigla)]; ventas y retribuciones de las grandes empresas van juntas."""
    salida, resto = [], list(lista)
    if "VGE" in resto and "RBT" in resto:
        resto.remove("VGE"); resto.remove("RBT")
        salida.append(("las", "ventas y retribuciones de las grandes empresas (VGE y RBT)"))
    for s in resto:
        if s in INDICADORES:
            art, nombre = INDICADORES[s][:2]
            salida.append((art, nombre + ("" if s == AVANCE else f" ({s})")))
        else:
            salida.append(("", html.escape(s, quote=False)))
    return salida


def _y(partes: list[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def nombre_indicadores(lista: list[str]) -> str:
    """Para tablas: «Cifra de negocios de los servicios (IASS)»."""
    texto = _y([n for _, n in _nombres(lista)])
    return texto[:1].upper() + texto[1:]


def con_datos(lista: list[str]) -> str:
    """Para frases: «con el dato de la cifra de negocios…» o «con los datos de la afiliación… y del PMI…»."""
    n = _nombres(lista)
    return ("con el dato " if len(n) == 1 else "con los datos ") + _y([f"{DE[a]} {x}" for a, x in n])


# --------------------------------------------------------------------------- certificado y descarga
def paquete_ca() -> str:
    """certifi + el intermedio de la FNMT, en un fichero temporal. Para si el intermedio no es el comprobado."""
    try:
        pem = PEM.read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError) as e:
        raise DatosRaros(f"no se puede leer el certificado intermedio de la FNMT ({PEM.name}): {e}") from None
    cuerpo = "".join(l.strip() for l in pem.splitlines() if l.strip() and not l.startswith("-----"))
    try:
        der = base64.b64decode(cuerpo, validate=True)
    except ValueError:
        raise DatosRaros(f"{PEM.name} no es un PEM válido") from None
    if pem.count("BEGIN CERTIFICATE") != 1 or hashlib.sha256(der).hexdigest().upper() != HUELLA_PEM:
        raise DatosRaros(f"{PEM.name} no es el intermedio comprobado de la FNMT (huella SHA-256 distinta)")
    import certifi
    raiz = Path(certifi.where()).read_text(encoding="utf-8", errors="replace")
    contenido = raiz.rstrip("\n") + "\n" + pem.strip() + "\n"
    destino = Path(tempfile.gettempdir()) / f"smpro-nowcast-ca-{hashlib.sha256(contenido.encode()).hexdigest()[:12]}.pem"
    if not destino.exists():
        _atomico(destino, contenido)
    return str(destino)


def _get(url: str, ca: str, esperas: list[int], dormir, binario: bool = False):
    ultimo = None
    for intento in range(len(esperas) + 1):
        try:
            r = requests.get(url, headers=CABECERAS, timeout=(20, 90), verify=ca)
            if r.status_code == 200:
                return r
            ultimo = f"HTTP {r.status_code}"
        except requests.exceptions.SSLError as e:
            raise DatosRaros(f"TLS de {url}: {str(e)[:220]} (¿ha cambiado el certificado de airef.es?)") from None
        except requests.RequestException as e:
            ultimo = f"{type(e).__name__}: {str(e)[:160]}"
        print(f"AVISO  {url}, intento {intento + 1} de {len(esperas) + 1}: {ultimo}", file=sys.stderr)
        if intento < len(esperas):
            dormir(esperas[intento])
    return ultimo


def enlace_excel(html: str, base: str = PAGINA_AIREF) -> tuple[str, date] | None:
    """El Excel «Evolución MIPred» más reciente que enlaza la página (por la fecha de su nombre)."""
    vistos = []
    for m in RE_EXCEL.finditer(html):
        try:
            vistos.append((date(int(m.group(2)[:4]), int(m.group(2)[4:6]), int(m.group(2)[6:])), urljoin(base, m.group(1))))
        except ValueError:
            continue
    if not vistos:
        return None
    fecha, url = max(vistos)
    return url, fecha


def descargar(esperas: list[int] | None = None, dormir=time.sleep) -> tuple[bytes, dict]:
    esperas = [15, 30, 60] if esperas is None else esperas
    ca = paquete_ca()
    motivo = []
    for pagina in (PAGINA_AIREF, PAGINA_AIREF_EN):
        r = _get(pagina, ca, esperas, dormir)
        if isinstance(r, str) or r is None:
            motivo.append(f"{pagina}: {r}")
            continue
        hallado = enlace_excel(r.text, pagina)
        if hallado is None:
            motivo.append(f"{pagina}: sin enlace a Datos_MIPred-AAAAMMDD.xlsx")
            continue
        url, fecha = hallado
        x = _get(url, ca, esperas, dormir, binario=True)
        if isinstance(x, str) or x is None:
            raise DatosRaros(f"no se pudo descargar {url}: {x}")
        if not x.content.startswith(b"PK") or len(x.content) < 5000:
            raise DatosRaros(f"{url} no parece un Excel ({len(x.content)} bytes, empieza por {x.content[:8]!r})")
        if pagina != PAGINA_AIREF:
            AVISOS.append(f"el enlace al Excel salió de la página en inglés: {'; '.join(motivo)}")
        return x.content, {"url": url, "nombre": url.rsplit("/", 1)[-1], "fecha": fecha.isoformat(), "pagina": pagina,
                           "ultima_modificacion": x.headers.get("last-modified")}
    raise DatosRaros("no se encontró el Excel de MIPred: " + "; ".join(motivo))


# --------------------------------------------------------------------------- lectura del Excel
def _clave_color(celda) -> str | None:
    f = celda.fill
    if f is None or not f.fill_type or f.fill_type == "none":
        return None
    c = f.fgColor
    if c is None:
        return None
    if c.type == "rgb" and isinstance(c.rgb, str):
        return f"rgb:{c.rgb}"
    if c.type == "theme":
        return f"tema:{c.theme}:{round(c.tint or 0, 3)}"
    if c.type == "indexed":
        return f"indice:{c.indexed}"
    return None


def leer(contenido: bytes) -> dict:
    """Excel de AIReF -> {hoja, fechas, indicadores, trimestres, valores, colores}. Para si la forma no es la esperada."""
    if not contenido.startswith(b"PK"):
        raise DatosRaros("el fichero de AIReF no es un Excel (xlsx)")
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True)
    except Exception as e:  # noqa: BLE001 (openpyxl lanza de todo con un fichero roto)
        raise DatosRaros(f"openpyxl no puede abrir el Excel de AIReF: {type(e).__name__}: {e}") from None
    hojas = [ws for ws in wb.worksheets if _norm(ws.title).startswith("mipred")]
    if not hojas:
        raise DatosRaros(f"el Excel no trae ninguna hoja MIPRED (hojas: {wb.sheetnames})")
    ws = max(hojas, key=lambda w: [int(x) for x in re.findall(r"\d{4}", w.title)] or [0])
    if len(hojas) > 1:
        AVISOS.append(f"el Excel trae {len(hojas)} hojas MIPRED ({', '.join(w.title for w in hojas)}): se usa «{ws.title}»")
    fila_fechas = fila_ind = None
    leyenda: dict[str, str | None] = {}
    filas_trim: list[tuple[int, int]] = []
    for r in range(1, ws.max_row + 1):
        for c in (1, 2, 3):
            v = ws.cell(r, c).value
            if isinstance(v, str):
                n = _norm(v)
                if n.startswith("fecha de elab") and fila_fechas is None:   # AIReF escribe «elaborabión»
                    fila_fechas = r
                elif n.startswith("indicador que se incorpora") and fila_ind is None:
                    fila_ind = r
                elif n in LEYENDA and LEYENDA[n] not in leyenda:
                    leyenda[LEYENDA[n]] = _clave_color(ws.cell(r, c - 1)) if c > 1 else None
        v = ws.cell(r, 2).value
        if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer():
            q = int(v)
            if 199001 <= q <= 210004 and 1 <= q % 100 <= 4:
                filas_trim.append((q, r))
    if fila_fechas is None or fila_ind is None:
        raise DatosRaros("el Excel no trae las filas «Fecha de elaboración» e «Indicador que se incorpora»")
    if len(filas_trim) < 8:
        raise DatosRaros(f"el Excel trae {len(filas_trim)} trimestres; se esperaban más de 8")
    trimestres = [q for q, _ in filas_trim]
    for a, b in zip(trimestres, trimestres[1:]):
        if b != _q_sig(a):
            raise DatosRaros(f"trimestres no consecutivos en el Excel: {a} y {b}")
    columnas = []
    for c in range(3, ws.max_column + 1):
        v = ws.cell(fila_fechas, c).value
        if v is None:
            if any(ws.cell(fila_fechas, k).value is not None for k in range(c + 1, ws.max_column + 1)):
                raise DatosRaros(f"columna {c} sin fecha entre columnas con fecha")
            break
        if isinstance(v, datetime):
            v = v.date()
        if not isinstance(v, date):
            raise DatosRaros(f"fecha no válida en la columna {c}: {v!r}")
        columnas.append((c, v))
    if len(columnas) < MIN_ACTUALIZACIONES:
        raise DatosRaros(f"el Excel trae {len(columnas)} actualizaciones; se esperaban al menos {MIN_ACTUALIZACIONES}")
    fechas = [d for _, d in columnas]
    for a, b in zip(fechas, fechas[1:]):
        if b <= a:
            raise DatosRaros(f"fechas de actualización desordenadas o repetidas: {a} y {b}")
    indicadores = []
    for c, d in columnas:
        v = ws.cell(fila_ind, c).value
        lista = siglas(v) if v is not None else []
        if not lista:
            raise DatosRaros(f"la actualización del {d} no dice qué indicador incorpora")
        for s in lista:
            if s not in INDICADORES:
                AVISOS.append(f"sigla nueva de AIReF «{s}» (actualización del {d}): falta en el glosario")
        indicadores.append(lista)
    valores: dict[int, list[float | None]] = {}
    colores_crudos: dict[int, list[str | None]] = {}
    for q, r in filas_trim:
        fila, col = [], []
        for c, d in columnas:
            celda = ws.cell(r, c)
            v = celda.value
            if v is not None and not (isinstance(v, (int, float)) and not isinstance(v, bool)):
                raise DatosRaros(f"valor no numérico en {trim_codigo(q)}, actualización del {d}: {v!r}")
            if v is not None and (not math.isfinite(float(v)) or abs(float(v)) > LIMITE_TASA):
                raise DatosRaros(f"valor fuera de rango en {trim_codigo(q)}, actualización del {d}: {v}")
            fila.append(None if v is None else float(v))
            col.append(_clave_color(celda))
        valores[q] = fila
        colores_crudos[q] = col
    for j, d in enumerate(fechas):
        if all(valores[q][j] is None for q in trimestres):
            raise DatosRaros(f"la actualización del {d} no trae ningún valor")
    claves = [leyenda.get(k) for k in "IUEO"]
    colores = None
    if None in claves or len(set(claves)) != 4:
        AVISOS.append("el Excel no trae la leyenda de colores completa: las marcas se deducen de las fechas de los avances del INE")
    else:
        inversa = {leyenda[k]: k for k in "IUEO"}
        colores = {q: [inversa.get(k) for k in colores_crudos[q]] for q in trimestres}
    return {"hoja": ws.title, "fechas": fechas, "indicadores": indicadores, "trimestres": trimestres,
            "valores": valores, "colores": colores}


# --------------------------------------------------------------------------- marcas: primera, última y avance
def marcas_logica(m: dict) -> dict[int, dict[str, int]]:
    """Por trimestre, la columna de su primera estimación (I), de la última de MIPred (U) y del avance del INE (E),
    deducidas de las fechas: cada columna «PIB(av)» es el avance del trimestre que MIPred estimaba justo antes."""
    n, trims, val = len(m["fechas"]), m["trimestres"], m["valores"]
    frontera = [max(q for q in trims if val[q][j] is not None) for j in range(n)]
    avances = [j for j in range(n) if AVANCE in m["indicadores"][j]]
    avanzado: dict[int, int] = {}      # columna -> trimestre del avance
    for j in avances:
        if j > 0:
            avanzado[j] = frontera[j - 1]
    if avances and avances[0] == 0 and len(avances) > 1:
        avanzado[0] = _q_ant(avanzado[avances[1]])
    if len(set(avanzado.values())) != len(avanzado):
        raise DatosRaros("dos columnas «PIB(av)» parecen avanzar el mismo trimestre")
    primera = {q: next((j for j in range(n) if val[q][j] is not None), None) for q in trims}
    estimado_en_0 = frontera[0] if avanzado.get(0) != frontera[0] else None
    marcas: dict[int, dict[str, int]] = {}
    for q in trims:
        j0 = primera[q]
        if j0 is None:
            continue
        mq: dict[str, int] = {}
        if j0 > 0 or q == estimado_en_0:
            mq["I"] = j0
        je = next((j for j, t in avanzado.items() if t == q), None)
        if je is not None:
            mq["E"] = je
            if je - 1 >= 0 and val[q][je - 1] is not None and "I" in mq and je - 1 >= mq["I"]:
                mq["U"] = je - 1
        if mq:
            marcas[q] = mq
    return marcas


def marcas_color(m: dict) -> dict[int, dict[str, int]]:
    marcas: dict[int, dict[str, int]] = {}
    for q in m["trimestres"]:
        for j, cat in enumerate(m["colores"][q]):
            if cat in ("I", "U", "E"):
                if m["valores"][q][j] is None:
                    raise DatosRaros(f"celda marcada «{cat}» sin valor en {trim_codigo(q)}")
                if cat in marcas.setdefault(q, {}):
                    raise DatosRaros(f"{trim_codigo(q)} tiene dos celdas marcadas «{cat}»")
                marcas[q][cat] = j
    return {q: mq for q, mq in marcas.items() if mq}


def marcas(m: dict) -> dict[int, dict[str, int]]:
    """Las de la lógica, contrastadas con los colores de AIReF cuando el Excel trae la leyenda."""
    logica = marcas_logica(m)
    if m["colores"] is None:
        return logica
    color = marcas_color(m)
    for q in sorted(set(logica) | set(color)):
        a, b = logica.get(q, {}), color.get(q, {})
        if a == b:
            continue
        if a.get("I") is not None and a.get("I") == a.get("U") and {k: v for k, v in a.items() if k != "U"} == b:
            continue          # una sola estimación antes del avance: AIReF solo puede colorearla de una forma
        f = m["fechas"]
        texto = lambda x: ", ".join(f"{k} {f[v]}" for k, v in sorted(x.items())) or "nada"
        raise DatosRaros(f"{trim_codigo(q)}: los colores de AIReF marcan {texto(b)} y las fechas de los avances, {texto(a)}")
    for q, mq in logica.items():
        if "E" in mq and AVANCE not in m["indicadores"][mq["E"]]:
            raise DatosRaros(f"el avance del INE de {trim_codigo(q)} no está en una columna «PIB(av)»")
    return logica


# --------------------------------------------------------------------------- cálculos
def _punto(m: dict, q: int, j: int) -> dict:
    return {"fecha": m["fechas"][j].isoformat(), "indicadores": m["indicadores"][j], "valor": m["valores"][q][j]}


def calcular(m: dict, mk: dict[int, dict[str, int]], hoy: date) -> dict:
    fechas, val, n = m["fechas"], m["valores"], len(m["fechas"])
    u = n - 1
    desfase = (hoy - fechas[u]).days
    if desfase < -1:
        raise DatosRaros(f"la última actualización de AIReF ({fechas[u]}) es posterior a hoy ({hoy})")
    if desfase > DESFASE_ERROR:
        raise DatosRaros(f"la última actualización de MIPred es del {_f(fechas[u])}: {desfase} días sin datos nuevos; comprobar AIReF")
    if desfase > DESFASE_AVISO:
        AVISOS.append(f"la última actualización de MIPred es del {_f(fechas[u])} ({desfase} días)")
    q = max(t for t in m["trimestres"] if val[t][u] is not None)
    mq = mk.get(q, {})
    res: dict = {"ultima_actualizacion": fechas[u].isoformat(), "desfase_dias": desfase, "hoja": m["hoja"],
                 "actualizaciones_12m": sum(1 for d in fechas if (fechas[u] - d).days < 365)}
    if "E" in mq:
        # día de avance del INE: AIReF aún no ha empezado a estimar el trimestre siguiente
        res["estado"] = "avance"
        res["trimestre"] = trim_codigo(q)
        res["avance"] = _punto(m, q, mq["E"])
        res["ultima_mipred"] = _punto(m, q, mq["U"]) if "U" in mq else None
        res["siguiente"] = trim_codigo(_q_sig(q))
        tray_q = q
    elif "I" in mq:
        res["estado"] = "estimando"
        res["trimestre"] = trim_codigo(q)
        tray_q = q
    else:
        raise DatosRaros(f"el último trimestre del Excel ({trim_codigo(q)}) no tiene ni estimación inicial ni avance")
    i0 = mk[tray_q]["I"]
    fin = mk[tray_q]["U"] if res["estado"] == "avance" and "U" in mk[tray_q] else u
    tray = [_punto(m, tray_q, j) for j in range(i0, fin + 1) if val[tray_q][j] is not None]
    for a, b in zip(tray, tray[1:]):
        b["cambio"] = b["valor"] - a["valor"]
    res["trayectoria"] = tray
    res["actual"] = tray[-1]
    res["inicial"] = tray[0]
    res["anterior"] = tray[-2] if len(tray) > 1 else None
    res["n_estimaciones"] = len(tray)
    qa = _q_ant(tray_q)
    if res["estado"] == "estimando" and "E" in mk.get(qa, {}):
        res["avance_anterior"] = {"trimestre": trim_codigo(qa), **_punto(m, qa, mk[qa]["E"]), "dato_actual": val[qa][u]}
    hist = []
    for t in m["trimestres"]:
        mt = mk.get(t, {})
        if not all(k in mt for k in "IUE"):
            continue
        e = val[t][mt["E"]]
        fila = {"trimestre": trim_codigo(t), "inicial": _punto(m, t, mt["I"]), "ultima": _punto(m, t, mt["U"]),
                "avance": _punto(m, t, mt["E"]), "dato_actual": val[t][u],
                "n_estimaciones": sum(1 for j in range(mt["I"], mt["U"] + 1) if val[t][j] is not None)}
        fila["dif_inicial"] = fila["inicial"]["valor"] - e
        fila["dif_ultima"] = fila["ultima"]["valor"] - e
        fila["revision_ine"] = None if fila["dato_actual"] is None else fila["dato_actual"] - e
        hist.append(fila)
    res["historial"] = hist
    res["errores"] = errores(hist)
    return res


def errores(hist: list[dict]) -> dict:
    n = len(hist)
    if n == 0:
        return {"n": 0}
    du = [h["dif_ultima"] for h in hist]
    di = [h["dif_inicial"] for h in hist]
    rv = [h["revision_ine"] for h in hist if h["revision_ine"] is not None]
    peor = max(hist, key=lambda h: abs(h["dif_ultima"]))
    return {"n": n, "desde": hist[0]["trimestre"], "hasta": hist[-1]["trimestre"],
            "mae_ultima": sum(abs(x) for x in du) / n, "mae_inicial": sum(abs(x) for x in di) / n,
            "rmse_ultima": math.sqrt(sum(x * x for x in du) / n), "sesgo_ultima": sum(du) / n,
            "rmse_inicial": math.sqrt(sum(x * x for x in di) / n), "sesgo_inicial": sum(di) / n,
            "max_ultima": {"trimestre": peor["trimestre"], "valor": peor["dif_ultima"]},
            "mae_revision_ine": sum(abs(x) for x in rv) / len(rv) if rv else None}


def huella(m: dict) -> str:
    base = {"version": VERSION, "hoja": m["hoja"], "fechas": [d.isoformat() for d in m["fechas"]],
            "indicadores": m["indicadores"], "valores": {str(q): m["valores"][q] for q in m["trimestres"]},
            "colores": None if m["colores"] is None else {str(q): m["colores"][q] for q in m["trimestres"]}}
    return hashlib.sha256(json.dumps(base, sort_keys=True).encode()).hexdigest()[:12]


# --------------------------------------------------------------------------- gráficos (SVG en línea)
# Paleta validada con el validador de la skill de visualización (tres primeros huecos de la paleta de referencia,
# modo claro sobre blanco: todo PASA; naranja y aguamarina por debajo de 3:1, con tablas y etiquetas visibles).
AZUL, NARANJA, AGUA = "#257de0", "#f47230", "#00b894"
TINTA, TINTA2, REJILLA = "#191919", "#666666", "#e6e6e6"


def _ejes_y(lo: float, hi: float, objetivo: int = 5) -> tuple[float, float, list[float], int]:
    """Límites redondos, marcas y decimales (los mismos en todo el eje)."""
    rango = max(hi - lo, 1e-9)
    paso = next((s for s in (0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10) if rango / s <= objetivo), 10.0)
    a, b = math.floor(lo / paso + 1e-9) * paso, math.ceil(hi / paso - 1e-9) * paso
    if b - a < paso:
        a, b = a - paso, b + paso
    marcas_y = [round(a + k * paso, 6) for k in range(int(round((b - a) / paso)) + 1)]
    dec = 0 if float(paso).is_integer() else (1 if abs(paso * 10 - round(paso * 10)) < 1e-9 else 2)
    return a, b, marcas_y, dec


def _svg(W: int, H: int, etiqueta: str) -> list[str]:
    # Las clases de un <style> dentro de un SVG en línea valen para toda la página de WordPress: prefijo propio «nc-».
    return [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:600px" role="img" xmlns="http://www.w3.org/2000/svg" '
            f'aria-label="{etiqueta}">',
            f'<style>.nc-ej{{font:12px sans-serif;fill:{TINTA2}}}.nc-ley{{font:12px sans-serif;fill:{TINTA}}}'
            f'.nc-fin{{font:bold 13px sans-serif;fill:{TINTA}}}</style>',
            f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
            f'<text class="nc-ej" x="2" y="14">Crecimiento del PIB frente al trimestre anterior, en %</text>']


def grafico_trayectoria(tray: list[dict], trimestre: str) -> str:
    """Escalones: la estimación se mantiene hasta el dato siguiente. Un punto por actualización."""
    if len(tray) < 2:
        return ""
    W, H, ml, mr, mt, mb = 480, 230, 40, 58, 30, 28
    dias = [date.fromisoformat(p["fecha"]) for p in tray]
    vals = [p["valor"] for p in tray]
    lo, hi, ticks, dec = _ejes_y(min(vals), max(vals))
    x0, x1 = dias[0].toordinal(), max(dias[-1].toordinal(), dias[0].toordinal() + 1)
    X = lambda d: ml + (d.toordinal() - x0) / (x1 - x0) * (W - ml - mr)
    Y = lambda v: mt + (hi - v) / (hi - lo) * (H - mt - mb)
    p = _svg(W, H, f"Estimación de MIPred para el crecimiento del PIB del {trimestre}, actualización a actualización: de "
                   f"{_p(vals[0])} % el {_f(dias[0])} a {_p(vals[-1])} % el {_f(dias[-1])}; los datos están en la tabla siguiente")
    for t in ticks:
        p.append(f'<line x1="{ml}" y1="{Y(t):.1f}" x2="{W - mr}" y2="{Y(t):.1f}" stroke="{"#bdbdbd" if t == 0 else REJILLA}" stroke-width="1"/>'
                 f'<text class="nc-ej" x="{ml - 6}" y="{Y(t) + 4:.1f}" text-anchor="end">{_p(t, dec)}</text>')
    # fechas del eje: la primera, el día 1 de cada mes y la última, sin pisarse
    candidatas = [(dias[0], True)]
    d = date(dias[0].year, dias[0].month, 1)
    while True:
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        if d >= dias[-1]:
            break
        candidatas.append((d, False))
    puestas: list[tuple[float, str]] = []
    for d, _ in candidatas:
        if all(abs(X(d) - x) >= 52 for x, _ in puestas) and X(dias[-1]) - X(d) >= 52:
            puestas.append((X(d), _dia(d)))
    puestas.append((X(dias[-1]), _dia(dias[-1])))
    for x, texto in puestas:
        p.append(f'<text class="nc-ej" x="{x:.1f}" y="{H - 8}" text-anchor="middle">{texto}</text>')
    camino = f"M{X(dias[0]):.1f},{Y(vals[0]):.1f}"
    for dd, v in zip(dias[1:], vals[1:]):
        camino += f" H{X(dd):.1f} V{Y(v):.1f}"
    p.append(f'<path d="{camino}" fill="none" stroke="{AZUL}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    for pt, dd, v in zip(tray, dias, vals):
        titulo = f"{_f(dd)} · {nombre_indicadores(pt['indicadores'])}: {_p(v)} %"
        p.append(f'<g><title>{titulo}</title><circle cx="{X(dd):.1f}" cy="{Y(v):.1f}" r="11" fill="transparent"/>'
                 f'<circle cx="{X(dd):.1f}" cy="{Y(v):.1f}" r="4.5" fill="{AZUL}" stroke="#ffffff" stroke-width="2"/></g>')
    p.append(f'<text class="nc-fin" x="{X(dias[-1]) + 10:.1f}" y="{Y(vals[-1]) + 4:.1f}">{_p(vals[-1])} %</text></svg>')
    return "".join(p)


def _forma(tipo: str, x: float, y: float, r: float = 4.5) -> str:
    if tipo == "E":
        return (f'<rect x="{x - r:.1f}" y="{y - r:.1f}" width="{2 * r:.1f}" height="{2 * r:.1f}" rx="1.5" fill="{NARANJA}" '
                f'stroke="#ffffff" stroke-width="2"/>')
    if tipo == "I":
        s = r * 1.25
        return (f'<path d="M{x:.1f},{y - s:.1f} L{x + s:.1f},{y:.1f} L{x:.1f},{y + s:.1f} L{x - s:.1f},{y:.1f} Z" '
                f'fill="{AGUA}" stroke="#ffffff" stroke-width="2"/>')
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{AZUL}" stroke="#ffffff" stroke-width="2"/>'


def grafico_historial(hist: list[dict]) -> str:
    """Por trimestre: primera y última estimación de MIPred y avance del INE, con la distancia entre las dos últimas."""
    if len(hist) < 2:
        return ""
    W, H, ml, mr, mt, mb = 480, 300, 40, 74, 62, 38
    vals = [h[k]["valor"] for h in hist for k in ("inicial", "ultima", "avance")]
    lo, hi, ticks, dec = _ejes_y(min(vals), max(vals))
    banda = (W - ml - mr) / len(hist)
    X = lambda i: ml + banda * (i + 0.5)
    Y = lambda v: mt + (hi - v) / (hi - lo) * (H - mt - mb)
    p = _svg(W, H, f"Primera y última estimación de MIPred frente al avance del INE, del {hist[0]['trimestre']} al "
                   f"{hist[-1]['trimestre']}; los datos están en la tabla siguiente")
    for tipo, texto, x, y in (("E", "Avance del INE", 8, 32), ("U", "Última estimación de MIPred", 128, 32),
                              ("I", "Primera estimación de MIPred", 8, 50)):
        p.append(_forma(tipo, x, y - 4) + f'<text class="nc-ley" x="{x + 10}" y="{y}">{texto}</text>')
    for t in ticks:
        p.append(f'<line x1="{ml}" y1="{Y(t):.1f}" x2="{W - mr}" y2="{Y(t):.1f}" stroke="{"#bdbdbd" if t == 0 else REJILLA}" stroke-width="1"/>'
                 f'<text class="nc-ej" x="{ml - 6}" y="{Y(t) + 4:.1f}" text-anchor="end">{_p(t, dec)}</text>')
    anio_previo = None
    for i, h in enumerate(hist):
        x, cod = X(i), h["trimestre"]
        p.append(f'<text class="nc-ej" x="{x:.1f}" y="{H - 21}" text-anchor="middle">T{cod[-1]}</text>')
        if cod[:4] != anio_previo:
            p.append(f'<text class="nc-ej" x="{x:.1f}" y="{H - 6}" text-anchor="middle">{cod[:4]}</text>')
            anio_previo = cod[:4]
        yi, yu, ye = Y(h["inicial"]["valor"]), Y(h["ultima"]["valor"]), Y(h["avance"]["valor"])
        p.append(f'<line x1="{x:.1f}" y1="{yu:.1f}" x2="{x:.1f}" y2="{ye:.1f}" stroke="#9e9e9e" stroke-width="1"/>')
        dx = -min(10.0, banda * 0.32)
        for tipo, clave, y, desp in (("I", "inicial", yi, dx), ("U", "ultima", yu, 0), ("E", "avance", ye, 0)):
            pt = h[clave]
            titulo = f"{trim_corto(_q(cod))} · {TIPOS[tipo]} ({_f(pt['fecha'])}): {_p(pt['valor'])} %"
            p.append(f'<g><title>{titulo}</title><circle cx="{x + desp:.1f}" cy="{y:.1f}" r="10" fill="transparent"/>'
                     f'{_forma(tipo, x + desp, y)}</g>')
    # etiquetas directas del último trimestre, con su forma delante y separadas si se pisan
    ult = hist[-1]
    filas = sorted([(Y(ult["avance"]["valor"]), "E", "INE"), (Y(ult["ultima"]["valor"]), "U", "última"),
                    (Y(ult["inicial"]["valor"]), "I", "primera")])
    ys: list[float] = []
    for y, _, _ in filas:
        ys.append(max(y, ys[-1] + 15) if ys else y)
    exceso = ys[-1] - (H - mb)
    if exceso > 0:
        ys = [y - exceso for y in ys]
    xe = W - mr + 10
    for (_, tipo, texto), y in zip(filas, ys):
        p.append(_forma(tipo, xe + 4, y, 3.5) + f'<text class="nc-ley" x="{xe + 12}" y="{y + 4:.1f}">{texto}</text>')
    p.append("</svg>")
    return "".join(p)


# --------------------------------------------------------------------------- textos
def _tabla(cab: list[str], filas: list[list[str]]) -> str:
    return ('<figure class="wp-block-table"><table><thead><tr>' + "".join(f"<th>{c}</th>" for c in cab) + "</tr></thead><tbody>\n"
            + "\n".join("<tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>" for f in filas) + "\n</tbody></table></figure>")


def _q(cod: str) -> int:
    return int(cod[:4]) * 100 + int(cod[-1])


def frase(res: dict) -> str:
    q = _q(res["trimestre"])
    a, ini, ant = res["actual"], res["inicial"], res["anterior"]
    if res["estado"] == "avance":
        av, um = res["avance"], res["ultima_mipred"]
        t = [f"<p>El INE publicó el {_f(av['fecha'])} el avance del PIB del {trim_largo(q)}: <strong>{_p(av['valor'])} %</strong> "
             f"frente al trimestre anterior."]
        if um:
            t.append(f"La última estimación de MIPred, el modelo de previsión en tiempo real de AIReF, del {_f(um['fecha'])}, era del "
                     f"{_p(um['valor'])} % ({_dif(um['valor'] - av['valor'])} puntos respecto al avance); la primera, del "
                     f"{_f(ini['fecha'])}, del {_p(ini['valor'])} %.")
        t.append(f"AIReF aún no ha publicado su primera estimación del {trim_largo(_q(res['siguiente']))}.</p>")
        return " ".join(t)
    t = [f"<p>AIReF estima que el PIB de España crece un <strong>{_p(a['valor'])} %</strong> en el {trim_largo(q)} respecto "
         f"al anterior ({_p(a['valor'], 1)} % con un decimal), según su modelo de previsión en tiempo real, MIPred, actualizado "
         f"el {_f(a['fecha'])} {con_datos(a['indicadores'])}."]
    if ant:
        t.append(f"Es la {_ordinal(res['n_estimaciones'])} estimación del trimestre: la primera, del {_f(ini['fecha'])}, era del "
                 f"{_p(ini['valor'])} %, y la anterior, del {_f(ant['fecha'])}, del {_p(ant['valor'])} % "
                 f"({_dif(a['valor'] - ant['valor'])} puntos con el dato nuevo).")
    else:
        t.append("Es la primera estimación del trimestre.")
    aa = res.get("avance_anterior")
    if aa:
        t.append(f"Para comparar, el avance del INE del {trim_largo(_q(aa['trimestre']))} fue del {_p(aa['valor'])} %.")
    return "<p>" + " ".join(t)[3:] + "</p>"


def frase_historial(res: dict) -> str:
    e = res["errores"]
    if e["n"] == 0:
        return ""
    t = (f"<p>Históricamente, en los {e['n']} trimestres que recoge el Excel de AIReF con estimaciones y avance (del "
         f"{trim_largo(_q(e['desde']))} al {trim_largo(_q(e['hasta']))}), la última estimación de MIPred antes del avance "
         f"del INE se ha quedado, de media, a <strong>{_p(e['mae_ultima'])} puntos</strong> de él, por encima o por debajo; "
         f"la primera estimación de cada trimestre, a {_p(e['mae_inicial'])} puntos. La mayor diferencia de la última fue de "
         f"{_dif(e['max_ultima']['valor'])} puntos ({'por encima' if e['max_ultima']['valor'] > 0 else 'por debajo'} del avance), "
         f"en el {trim_largo(_q(e['max_ultima']['trimestre']))}.")
    if e.get("mae_revision_ine") is not None:
        t += (f" El propio INE revisa después su avance: el dato actual se separa del avance una media de "
              f"{_p(e['mae_revision_ine'])} puntos (los trimestres más recientes aún pueden revisarse).")
    t += (" Con tan pocos trimestres, estas medias pueden cambiar bastante con cada dato nuevo, y no dicen cuánto se "
          "desviará la estimación esta vez.</p>")
    return t


def fragmento(res: dict, marca: str, fecha_pub: str, consultado: str, fichero: dict) -> str:
    q = _q(res["trimestre"])
    partes = [f"<!-- nowcast:inicio {marca} -->",
              (f'<p class="has-small-font-size">Actualizado el {_f(fecha_pub)} con el Excel de AIReF del {_f(fichero["fecha"])}. '
               f"AIReF revisa la estimación cada vez que se publica uno de los indicadores del modelo ({res['actualizaciones_12m']} "
               "veces en los últimos doce meses); esta página lo comprueba dos veces cada día hábil.</p>"),
              frase(res), frase_historial(res)]
    tray = res["trayectoria"]
    titulo_tray = (f"Cómo ha cambiado la estimación del {trim_largo(q)}" if res["estado"] == "estimando"
                   else f"Cómo cambió la estimación del {trim_largo(q)} hasta el avance del INE")
    partes.append(f"<h2>{titulo_tray}</h2>")
    graf = grafico_trayectoria(tray, trim_largo(q))
    if graf:
        partes.append(f'<figure class="wp-block-image">{graf}</figure>')
    filas = []
    for pt in reversed(tray):
        filas.append([_f(pt["fecha"]), nombre_indicadores(pt["indicadores"]), f"{_p(pt['valor'])} %", _dif(pt.get("cambio"))])
    partes.append(_tabla(["Fecha", "Dato nuevo que incorpora", "Estimación", "Cambio (puntos)"], filas))
    hist = res["historial"]
    if hist:
        e = res["errores"]
        partes.append("<h2>La estimación de AIReF frente al avance del INE</h2>")
        partes.append("<p>Para cada trimestre: la primera estimación de MIPred, la última antes del avance del INE, el avance y "
                      "el dato del INE de hoy, que puede estar revisado. Diferencia = estimación menos avance, en puntos.</p>")
        g = grafico_historial(hist)
        if g:
            partes.append(f'<figure class="wp-block-image">{g}</figure>')
        filas = []
        for h in reversed(hist):
            filas.append([trim_corto(_q(h["trimestre"])), f"{_p(h['inicial']['valor'])} % ({h['inicial']['fecha'][8:10]}/{h['inicial']['fecha'][5:7]})",
                          f"{_p(h['ultima']['valor'])} % ({h['ultima']['fecha'][8:10]}/{h['ultima']['fecha'][5:7]})",
                          f"<strong>{_p(h['avance']['valor'])} %</strong> ({h['avance']['fecha'][8:10]}/{h['avance']['fecha'][5:7]})",
                          _dif(h["dif_inicial"]), _dif(h["dif_ultima"]), f"{_p(h['dato_actual'])} %"])
        partes.append(_tabla(["Trimestre", "Primera estimación", "Última estimación", "Avance del INE", "Diferencia de la primera",
                              "Diferencia de la última", "Dato actual del INE"], filas))
        partes.append(_tabla(["En los {} trimestres".format(e["n"]), "Primera estimación", "Última estimación"], [
            ["Distancia media al avance (error medio absoluto)", f"{_p(e['mae_inicial'])} puntos", f"{_p(e['mae_ultima'])} puntos"],
            ["Raíz del error cuadrático medio", f"{_p(e['rmse_inicial'])} puntos", f"{_p(e['rmse_ultima'])} puntos"],
            ["Desviación media con signo (sesgo)", f"{_dif(e['sesgo_inicial'])} puntos", f"{_dif(e['sesgo_ultima'])} puntos"]]))
    esc = lambda x: html.escape(x, quote=False)
    glosario = "".join(f"<li><strong>{esc(s)}</strong>: {esc(d)} ({esc(o)}).</li>" for s, (_, _, d, o) in INDICADORES.items())
    partes.append(
        '<h2 id="metodo">De dónde sale y cómo se lee</h2>'
        "<p>MIPred es el modelo de AIReF para estimar en tiempo real el crecimiento del PIB del trimestre en curso frente al "
        "anterior. Combina indicadores de bases de datos públicas y contrastadas, y la estimación cambia cada vez que se "
        "publica uno de ellos. AIReF advierte de que los cambios rápidos e intensos de la situación económica por "
        "acontecimientos excepcionales no se reflejan en el modelo hasta que se publican los indicadores del momento en que "
        "ocurren, y de que sus resultados se incorporan a su proceso de previsión, aunque no coinciden necesariamente con su "
        "diagnóstico de muy corto plazo. Las cifras son tasas intertrimestrales del PIB en volumen, corregidas de efectos "
        "estacionales y de calendario, como las de la Contabilidad Nacional Trimestral del INE.</p>"
        f"<p>Indicadores del modelo, con las siglas que usa AIReF:</p><ul>{glosario}</ul>"
        "<p>El Especulador toma las cifras del Excel «Evolución MIPred» de AIReF sin modificarlas. La primera y la última "
        "estimación de cada trimestre y el avance del INE son las que AIReF marca en su Excel, y El Especulador comprueba que "
        "coinciden con las fechas de los avances del INE. Las diferencias son estimación menos avance, en puntos "
        "porcentuales; el error medio absoluto es la media de esas diferencias sin signo; la raíz del error cuadrático "
        "medio, la raíz de la media de sus cuadrados, y el sesgo, su media con signo.</p>"
        "<p>Lectura histórica, sin predicción: la estimación es de AIReF, no de El Especulador, y el dato oficial es el del "
        "INE. Que MIPred se haya desviado de media una cantidad en el pasado no dice cuánto se desviará esta vez.</p>"
        f'<p class="has-small-font-size">{ORIGEN} (AIReF), {_enlace(PAGINA_AIREF, "«Evolución MIPred»")}, Excel del '
        f"{_f(fichero['fecha'])} (hoja {html.escape(res['hoja'], quote=False)}), consultado el {_f(consultado)}; siglas de los indicadores, del PDF de AIReF "
        "«Evolución de la Predicción del PIB en tiempo real» del 20/11/2026. Reutilizado según las condiciones generales de "
        f"reutilización del {_enlace(AVISO_LEGAL, 'aviso legal de AIReF')}; AIReF no participa en esta página, ni la patrocina "
        "ni la respalda. Los datos observados del PIB que trae el Excel son del INE (Contabilidad Nacional Trimestral). Las "
        "diferencias, las medias, las tablas y los gráficos son de El Especulador y se publican con licencia "
        '<a href="https://creativecommons.org/licenses/by/4.0/deed.es">CC BY 4.0</a>. Contenido informativo y educativo; no es '
        "asesoramiento financiero ni recomendación de inversión.</p>")
    partes.append("<!-- nowcast:fin -->")
    return "\n".join(x for x in partes if x)


def ld_wp(fecha: str) -> str:
    return '<script type="application/ld+json">' + json.dumps({
        "@context": "https://schema.org", "@type": "Dataset",
        "name": "PIB de España en tiempo real: estimación MIPred de AIReF y su historial frente al avance del INE (El Especulador)",
        "description": "Estimación en tiempo real del crecimiento trimestral del PIB de España según el modelo MIPred de la "
                       "Autoridad Independiente de Responsabilidad Fiscal, su evolución con cada indicador nuevo y la diferencia "
                       "entre la primera y la última estimación de cada trimestre y el avance del INE.",
        "url": PAGINA_WP, "inLanguage": "es", "spatialCoverage": "España",
        "creator": {"@type": "Organization", "name": "El Especulador", "url": "https://elespeculador.com/"},
        "creditText": "El Especulador, a partir de datos de la Autoridad Independiente de Responsabilidad Fiscal (AIReF) y del INE",
        "license": "https://creativecommons.org/licenses/by/4.0/", "isBasedOn": PAGINA_AIREF, "dateModified": fecha,
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{PAGES}datos/trimestres.csv"},
                         {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{PAGES}datos/estimaciones.csv"},
                         {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{PAGES}datos/ultima.json"}],
    }, ensure_ascii=False) + "</script>"


# --------------------------------------------------------------------------- escritura
def _atomico(ruta: Path, texto: str) -> None:
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, ruta)


def _csv(filas: list[list]) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(filas)
    return buf.getvalue()


def csv_estimaciones(m: dict, mk: dict, fichero: dict) -> str:
    filas = [["fecha_actualizacion", "indicadores_que_incorpora", "trimestre", "tasa_intertrimestral_pct", "tipo",
              "fichero_airef", "fecha_fichero_airef", "origen"]]
    u = len(m["fechas"]) - 1
    for q in m["trimestres"]:
        mq = mk.get(q, {})
        if "I" not in mq:
            continue
        fin = mq.get("U", u if "E" not in mq else mq["E"] - 1)
        cols = [(j, "M") for j in range(mq["I"], fin + 1) if m["valores"][q][j] is not None]
        if "E" in mq:
            cols.append((mq["E"], "E"))
        for j, tipo in cols:
            tipo = "I" if j == mq["I"] and tipo == "M" else ("U" if mq.get("U") == j and tipo == "M" else tipo)
            filas.append([m["fechas"][j].isoformat(), "/".join(m["indicadores"][j]), trim_codigo(q), repr(m["valores"][q][j]),
                          TIPOS[tipo], fichero["nombre"], fichero["fecha"], ORIGEN])
    return _csv(filas)


def csv_trimestres(res: dict) -> str:
    filas = [["trimestre", "primera_estimacion_pct", "fecha_primera", "ultima_estimacion_pct", "fecha_ultima", "avance_ine_pct",
              "fecha_avance", "dato_actual_ine_pct", "diferencia_primera_pp", "diferencia_ultima_pp", "revision_ine_pp",
              "estimaciones_de_mipred"]]
    for h in res["historial"]:
        filas.append([h["trimestre"], repr(h["inicial"]["valor"]), h["inicial"]["fecha"], repr(h["ultima"]["valor"]),
                      h["ultima"]["fecha"], repr(h["avance"]["valor"]), h["avance"]["fecha"],
                      "" if h["dato_actual"] is None else repr(h["dato_actual"]), f"{h['dif_inicial']:.6f}", f"{h['dif_ultima']:.6f}",
                      "" if h["revision_ine"] is None else f"{h['revision_ine']:.6f}", h["n_estimaciones"]])
    return _csv(filas)


def _redondeo(x):
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, dict):
        return {k: _redondeo(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_redondeo(v) for v in x]
    return x


def escribir(m: dict, mk: dict, res: dict, fichero: dict, hoy: date, salida: Path, forzar: bool = False) -> bool:
    dd = salida / "datos"
    dd.mkdir(parents=True, exist_ok=True)
    previo = dd / "ultima.json"
    try:
        antes = json.loads(previo.read_text(encoding="utf-8")) if previo.exists() else {}
    except ValueError:
        antes = {}
    nueva = huella(m)
    cambia = antes.get("huella") != nueva
    completos = all((salida / p).exists() for p in ("fragmento-wp.html", "index.html", "datos/estimaciones.csv", "datos/trimestres.csv"))
    if not cambia and not forzar and completos:
        return False
    fecha_pub = hoy.isoformat() if cambia else antes.get("fecha_publicacion", hoy.isoformat())
    consultado = hoy.isoformat() if cambia else antes.get("consultado", hoy.isoformat())
    _atomico(dd / "estimaciones.csv", csv_estimaciones(m, mk, fichero))
    _atomico(dd / "trimestres.csv", csv_trimestres(res))
    _atomico(previo, json.dumps(_redondeo({
        **res, "version": VERSION, "fecha_publicacion": fecha_pub, "consultado": consultado, "huella": nueva,
        "comprobado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "fichero": fichero,
        "fuente": f"{ORIGEN} (AIReF), Excel «Evolución MIPred» ({PAGINA_AIREF}); datos observados del PIB: INE, Contabilidad Nacional Trimestral",
        "condiciones": "Reutilización según las condiciones generales del aviso legal de AIReF (datos.gob.es/avisolegal): citar el "
                       "origen y la fecha de actualización del fichero, sin desnaturalizar la información; AIReF no participa ni "
                       "respalda esta reutilización. Diferencias, medias, tablas y gráficos de El Especulador (CC BY 4.0). "
                       "Contenido informativo; no es asesoramiento financiero.",
    }), ensure_ascii=False, indent=1, allow_nan=False))
    frag = fragmento(res, nueva, fecha_pub, consultado, fichero)
    marca = "\n<!-- nowcast:fin -->"
    ld = ld_wp(fecha_pub)
    assert "$" not in frag and "$" not in ld and frag.count(marca) == 1 and frag.count("<!-- nowcast:inicio") == 1
    _atomico(salida / "fragmento-wp.html", frag.replace(marca, "\n" + ld + marca))
    cuerpo = frag.split("\n", 1)[1].rsplit("\n", 1)[0]
    _atomico(salida / "index.html", f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PIB de España en tiempo real | El Especulador</title>
<meta name="description" content="Cuánto crece la economía española este trimestre según la estimación en tiempo real de AIReF (modelo MIPred), cómo ha cambiado con cada dato nuevo y cuánto se ha desviado del avance del INE.">
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1d2733;max-width:1000px;margin:0 auto;padding:16px;line-height:1.45}}
h1{{font-size:1.5rem}} h2{{font-size:1.15rem;margin-top:1.6em}} figure{{margin:0;overflow-x:auto}}
table{{border-collapse:collapse;font-size:.9rem;margin:.6em 0}} th,td{{text-align:left;padding:5px 8px;border-bottom:1px solid #d7dde5}} th{{background:#f6f8fb}}
a{{color:#1f4e8c}} .has-small-font-size{{color:#5b6675;font-size:.85rem}} .pie{{color:#5b6675;font-size:.85rem;margin-top:2em}}
</style></head><body>
<h1>PIB de España en tiempo real</h1>
{cuerpo}
<h2>Datos abiertos</h2>
<p>CSV: <a href="datos/trimestres.csv">trimestre a trimestre, primera y última estimación y avance del INE</a> · <a href="datos/estimaciones.csv">todas las estimaciones de MIPred</a> · <a href="datos/ultima.json">JSON</a>. {ORIGEN} (AIReF), Excel del {_f(fichero['fecha'])}; cálculos de El Especulador (CC BY 4.0). Explicación completa: <a href="{PAGINA_WP}">la página de elespeculador.com</a>.</p>
<p class="pie">Comprobado el {_f(hoy)}. Contenido informativo; no constituye asesoramiento financiero ni recomendación de inversión.</p>
</body></html>
""")
    return cambia


# --------------------------------------------------------------------------- principal
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", required=True)
    ap.add_argument("--local", help="Excel de AIReF ya descargado (pruebas): Datos_MIPred-AAAAMMDD.xlsx")
    ap.add_argument("--fecha", help="día de referencia AAAA-MM-DD (por defecto, hoy en Madrid)")
    ap.add_argument("--forzar", action="store_true", help="reescribir los ficheros aunque la huella no cambie (tras cambiar el código)")
    a = ap.parse_args()
    hoy = date.fromisoformat(a.fecha) if a.fecha else datetime.now(MADRID).date()
    if hoy + timedelta(days=90) > CADUCA_PEM:
        AVISOS.append(f"el intermedio de la FNMT caduca el {_f(CADUCA_PEM)}: renovarlo en nowcast/ (ver LEEME)")
    if a.local:
        ruta = Path(a.local)
        if not ruta.exists():
            raise DatosRaros(f"falta {a.local}")
        mt = re.search(r"Datos_MIPred-(\d{8})\.xlsx$", ruta.name)
        if not mt:
            raise DatosRaros("--local debe llamarse Datos_MIPred-AAAAMMDD.xlsx, como el de AIReF")
        contenido = ruta.read_bytes()
        s = mt.group(1)
        fichero = {"url": urljoin(BASE, f"/wp-content/uploads/{s[:4]}/{s[4:6]}/MIPRED/{ruta.name}"), "nombre": ruta.name,
                   "fecha": f"{s[:4]}-{s[4:6]}-{s[6:]}", "pagina": PAGINA_AIREF, "ultima_modificacion": None}
    else:
        contenido, fichero = descargar()
    m = leer(contenido)
    mk = marcas(m)
    res = calcular(m, mk, hoy)
    if fichero["fecha"] != res["ultima_actualizacion"]:
        AVISOS.append(f"el nombre del Excel ({fichero['nombre']}) no coincide con su última actualización ({res['ultima_actualizacion']})")
    cambia = escribir(m, mk, res, fichero, hoy, Path(a.salida), forzar=a.forzar)
    for av in AVISOS:
        print(f"::warning::nowcast: {av}")
    e = res["errores"]
    print(f"Nowcast {res['trimestre']} ({res['estado']}): {res['actual']['valor']:.4f} % el {res['actual']['fecha']} "
          f"({'/'.join(res['actual']['indicadores'])}), {res['n_estimaciones']} estimaciones; historial de {e['n']} trimestres"
          + (f", error medio absoluto de la última {e['mae_ultima']:.3f} pp" if e["n"] else "")
          + f". {'Datos nuevos.' if cambia else 'Sin cambios.'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DatosRaros as e:
        print(f"::error::nowcast: {e}")
        sys.exit(1)
