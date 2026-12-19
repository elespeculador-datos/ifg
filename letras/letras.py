"""Letras del Tesoro: los tipos de cada subasta, las próximas fechas y quién las tiene.

Fuente: Tesoro Público (Dirección General del Tesoro y Política Financiera), www.tesoro.es:
- resultado de las últimas subastas de Letras (página web);
- estadísticas mensuales: subastas del año en curso y del anterior (11-xlsx) y Letras por tenedores (04-xlsx);
- histórico de subastas 2001-2025 (historico_subastas-xlsx);
- calendario de subastas en PDF de cada año (con la fecha límite de peticiones de los particulares).

El aviso legal del Tesoro permite reproducir su información si se hace fielmente, sin alterarla y citando
como fuente a la D. G. del Tesoro y Política Financiera, y publicar cálculos hechos con ella.

Comprobaciones antes de publicar:
- los tipos deben estar entre -1 % y 15 % y los importes ser positivos;
- la última subasta tiene que ser de los últimos 45 días; si no, el flujo avisa;
- las cifras de la página web y las del Excel mensual deben coincidir cuando hablan de la misma subasta;
  si no coinciden, manda la página web (es la más reciente) y el flujo avisa.

TLS: desde noviembre de 2026 tesoro.es envía su cadena entera y basta con certifi. Si alguna vez vuelve a no enviar
el certificado intermedio, se usa el de la caché o se descarga el que anuncia el propio certificado (AIA, FNMT),
solo si verifica contra certifi, y se añade al almacén. La verificación TLS sigue siempre activa.

Memoria y protección del CSV (desde el 23/11/2026, como en bonos/): la tabla de resultados del Tesoro solo enseña la
última subasta de cada plazo y el Excel mensual tarda semanas en recoger las nuevas. Cada pasada lee su CSV anterior y
conserva lo que leyó en la web aunque la tabla ya no lo muestre; antes de escribir compara con el CSV anterior por fila
completa y conserva tal cual, con aviso, la subasta (fecha y plazo) que desaparecería.

Uso:
  python letras/letras.py --salida docs/letras
  python letras/letras.py --salida docs/letras --recuperar copia.csv   añade las subastas de copia.csv que falten
  python letras/letras.py --salida docs/letras --comparar copia.csv    solo compara el CSV publicado con copia.csv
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
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import certifi
import pandas as pd
import requests

TESORO = "https://www.tesoro.es"
URL_ULTIMAS = TESORO + "/deuda-publica/subastas/resultado-ultimas-subastas/letras-del-tesoro"
URL_CALENDARIO = TESORO + "/deuda-publica/subastas/calendario"
DOC = TESORO + "/documents/d/tesoro/"
CAB = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                     "Chrome/124 Safari/537.36 (El Especulador, datos abiertos)", "Accept-Language": "es-ES,es;q=0.9"}
PAGINA_WP = "https://elespeculador.com/letras-del-tesoro/"
METODOLOGIA = PAGINA_WP + "#como-se-hace"
# Dirección pública de esta salida. Por defecto, GitHub Pages; en el servidor
# smpro-datos-1, la variable de entorno ESPEC_DATOS_BASE vale
# "https://datos.elespeculador.com/". Siempre termina en barra.
PAGES = os.environ.get("ESPEC_DATOS_BASE", "https://elespeculador-datos.github.io/ifg/").rstrip("/") + "/letras/"
PLAZOS = (3, 6, 9, 12)
TEXTOS = "2"  # súbelo al cambiar los textos fijos del fragmento, para que el escenario de Make los copie
CSV_SUBASTAS = "subastas_letras.csv"
# Columnas del CSV público y su clave interna, en orden (las mismas de siempre).
COLUMNAS = (("fecha", "fecha"), ("plazo", "plazo"), ("tipo_medio", "medio"), ("tipo_marginal", "marginal"),
            ("precio_medio", "precio_medio"), ("precio_minimo", "precio_minimo"), ("solicitado_mill", "solicitado"),
            ("adjudicado_mill", "adjudicado"), ("segunda_vuelta_mill", "segunda_vuelta"), ("vencimiento", "vencimiento"),
            ("liquidacion", "liquidacion"), ("fuente", "fuente"))
CAMPOS_TEXTO = {"fecha", "vencimiento", "liquidacion", "fuente"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre"]


class DatosRaros(Exception):
    pass


AVISOS: list[str] = []


def _num(x: float, dec: int = 0) -> str:
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".").replace("-", "−")


def _pct(x: float | None, dec: int = 3) -> str:
    return "—" if x is None else _num(x, dec) + " %"


def _parte(a: float, total: float) -> str:
    x = a / total * 100
    return _num(x, 2 if x < 1 else 1) + " %"


def _f(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso else ""


def _flargo(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def _limpiar(x: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


NOTA = re.compile(r"\[\d+\]")  # llamada a nota a pie de tabla, como «[1]» en la 2.ª vuelta pendiente de anunciar


def _dec(x: str) -> float | None:
    """Número con formato español de la web del Tesoro: 1.886,84 -> 1886.84. Las llamadas a nota («[1]») se quitan: desde el
    19/11/2026 el Tesoro pone «[1]» solo, en vez de la cifra, cuando los resultados de la 2.ª vuelta aún no se han anunciado
    (la nota dice cuándo); una celda que solo tiene la nota vale None, como un guion."""
    x = NOTA.sub("", x or "").strip()
    if not x or x in ("-", "—"):
        return None
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", x):
        raise DatosRaros(f"número con formato inesperado: {x!r}")
    return float(x.replace(".", "").replace(",", "."))


# --------------------------------------------------------------------------- conexión
def sesion() -> requests.Session:
    s = requests.Session()
    s.headers.update(CAB)
    # Desde noviembre de 2026 (certificado nuevo de la FNMT, jerarquía G2R) tesoro.es envía la cadena entera y certifi
    # basta. El intermedio de la caché o del campo AIA solo se usa si la conexión falla por el certificado (_get).
    s.verify = certifi.where()
    return s


INTERMEDIO = Path(os.environ.get("ESPEC_CACHE_DIR", Path(__file__).resolve().parent.parent / "cache")) / "tesoro" / "intermedio.pem"


def _intermedio_valido(pem: str) -> bool:
    """El intermedio solo vale si lo firma una raíz de certifi y está vigente (openssl verify). Así, lo que se baje del
    campo AIA (por HTTP, sin cifrar) no puede meter en el almacén un certificado que no venga de una raíz de confianza."""
    if "BEGIN CERTIFICATE" not in pem:
        return False
    with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as t:
        t.write(pem)
    r = subprocess.run(["openssl", "verify", "-CAfile", certifi.where(), t.name], capture_output=True, text=True)
    os.unlink(t.name)
    return r.returncode == 0 and r.stdout.strip().endswith("OK")


def _bajar_intermedio(host: str) -> str:
    """Intermedios que anuncia el certificado de `host` (campo AIA), solo los que verifica certifi; tres intentos por URL."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # solo para leer el certificado del servidor y su campo AIA
    with socket.create_connection((host, 443), timeout=30) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ss:
            der = ss.getpeercert(binary_form=True)
    with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as t:
        t.write(ssl.DER_cert_to_PEM_cert(der))
    txt = subprocess.run(["openssl", "x509", "-in", t.name, "-noout", "-text"], capture_output=True, text=True).stdout
    os.unlink(t.name)
    extra = ""
    for u in re.findall(r"CA Issuers - URI:(\S+)", txt):
        for i in range(3):
            try:
                d = requests.get(u, timeout=30).content
                pem = d.decode() if b"BEGIN CERTIFICATE" in d else ssl.DER_cert_to_PEM_cert(d)
                if _intermedio_valido(pem):
                    extra += pem
                break
            except (requests.RequestException, ValueError):
                time.sleep(5 * (i + 1))
    return extra


def _almacen_con_intermedio(host: str, refrescar: bool = False) -> str:
    """certifi + el intermedio de tesoro.es, que su servidor no envía. Se guarda en la caché
    ($ESPEC_CACHE_DIR/tesoro/intermedio.pem) y se reutiliza mientras verifique: no se baja en cada pasada
    (incidencia #159: el 10/12/2026 la descarga de www.cert.fnmt.es tardó más de 30 s y paró `letras`)."""
    extra = ""
    if not refrescar and INTERMEDIO.exists():
        guardado = INTERMEDIO.read_text()
        if _intermedio_valido(guardado):
            extra = guardado
    if not extra:
        extra = _bajar_intermedio(host)
        if not extra:
            raise DatosRaros(f"no se encuentra un certificado intermedio de {host} que verifique contra certifi")
        INTERMEDIO.parent.mkdir(parents=True, exist_ok=True)
        tmp = INTERMEDIO.with_suffix(".tmp")
        tmp.write_text(extra)
        os.replace(tmp, INTERMEDIO)
    with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as b:
        b.write(Path(certifi.where()).read_text() + "\n" + extra)
    return b.name


def _get(s: requests.Session, url: str) -> requests.Response:
    refrescado = False
    for i in range(3):
        try:
            r = s.get(url, timeout=90)
            if r.status_code == 200:
                return r
        except requests.exceptions.SSLError:
            # 1.º, certifi solo; si falla, certifi + el intermedio de la caché (o del AIA); si vuelve a fallar, se baja
            # el intermedio otra vez (tesoro.es renovó su certificado).
            if s.verify == certifi.where():
                s.verify = _almacen_con_intermedio("www.tesoro.es")
            elif not refrescado:
                s.verify = _almacen_con_intermedio("www.tesoro.es", refrescar=True)
                refrescado = True
        except requests.RequestException:
            pass
        time.sleep(10 * (i + 1))
    raise DatosRaros(f"tesoro.es no devuelve {url}")


# --------------------------------------------------------------------------- lectura
def ultimas(s: requests.Session) -> list[dict]:
    """La tabla de la última subasta de cada plazo."""
    return leer_ultimas(_get(s, URL_ULTIMAS).text)


def leer_ultimas(t: str) -> list[dict]:
    """La tabla de la última subasta de cada plazo, a partir del HTML de la página (sin red; para las pruebas)."""
    tabla = next((x for x in re.findall(r"<table.*?</table>", t, re.S) if "Tipo de inter" in x and "MESES" in x.upper()), None)
    if not tabla:
        raise DatosRaros("la página de últimas subastas no trae la tabla de Letras")
    filas = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabla, re.S):
        celdas = [_limpiar(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)]
        if len(celdas) >= 5:
            filas[celdas[0]] = celdas[1:5]
    plazos = [int(re.match(r"(\d+)", p).group(1)) for p in filas.get("Plazo", [])]
    if plazos != list(PLAZOS):
        raise DatosRaros(f"plazos inesperados en la última subasta: {filas.get('Plazo')}")

    def fecha(k: str, i: int) -> str:
        v = filas[k][i]
        if not re.fullmatch(r"\d\d/\d\d/\d{4}", v):
            raise DatosRaros(f"fecha inesperada en {k}: {v!r}")
        return f"{v[6:10]}-{v[3:5]}-{v[0:2]}"

    def valor(k: str, i: int) -> float | None:
        return _dec(filas[k][i]) if k in filas else None

    out = []
    for i, p in enumerate(plazos):
        out.append({"fecha": fecha("Fecha subasta", i), "plazo": p, "vencimiento": fecha("Fecha vencimiento", i),
                    "liquidacion": fecha("Fecha de liquidación", i), "solicitado": valor("Nominal solicitado", i),
                    "adjudicado": valor("Nominal adjudicado", i), "segunda_vuelta": valor("Nominal adjudicado (2ª vuelta)", i),
                    "precio_minimo": valor("Precio mínimo aceptado", i), "marginal": valor("Tipo de interés marginal", i),
                    "precio_medio": valor("Precio medio", i), "medio": valor("Tipo de interés medio", i), "fuente": "web"})
    return out


def subastas_excel(contenido: bytes, fuente: str) -> list[dict]:
    """Subastas de Letras de un Excel del Tesoro con una hoja por año (columnas: fecha, activo y plazo, solicitado,
    2.ª vuelta, adjudicado, tipo marginal, tipo medio). La fecha se toma del día y el mes de la celda y del año de la
    hoja, porque en las hojas antiguas el año de la celda no es fiable."""
    xl = pd.ExcelFile(io.BytesIO(contenido))
    out = []
    for hoja in xl.sheet_names:
        if not re.fullmatch(r"\d{4}", str(hoja).strip()):
            continue
        anio = int(hoja)
        df = xl.parse(hoja, header=None)
        actual = None
        for fila in df.itertuples(index=False):
            c = list(fila) + [None] * 8
            if isinstance(c[0], (datetime, pd.Timestamp)):
                actual = date(anio, c[0].month, c[0].day)
            m = re.match(r"^\s*L\s*-\s*(\d+)\s*m", str(c[1] or ""))
            if not m or actual is None:
                continue

            def n(v):
                return None if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "" else float(v)
            out.append({"fecha": actual.isoformat(), "plazo": int(m.group(1)), "solicitado": n(c[2]),
                        "segunda_vuelta": n(c[3]), "adjudicado": n(c[4]), "marginal": n(c[5]), "medio": n(c[6]),
                        "fuente": fuente})
    return out


def tenedores(contenido: bytes) -> dict:
    """Letras en manos de personas físicas: cierre de cada año y último mes publicado."""
    xl = pd.ExcelFile(io.BytesIO(contenido))
    df = xl.parse(xl.sheet_names[0], header=None).fillna("")
    cab = [str(x).replace("\n", " ").strip() for x in df.iloc[5].tolist()]
    try:
        i_pf = cab.index("PERSONAS FÍSICAS")
        i_tot = next(i for i, x in enumerate(cab) if x.replace(" ", "") == "TOTAL")
    except (ValueError, StopIteration):
        raise DatosRaros("el Excel de tenedores de Letras ha cambiado de columnas")
    anios, meses, anio = {}, [], None
    for fila in df.itertuples(index=False):
        c = [str(x).strip() for x in fila]
        if re.fullmatch(r"\d{4}", c[0]):
            anio = int(c[0])
            if c[i_pf]:
                anios[anio] = {"personas_fisicas": float(c[i_pf]), "total": float(c[i_tot])}
        elif c[0].lower() in MESES and anio and c[i_pf]:
            meses.append({"anio": anio, "mes": MESES.index(c[0].lower()) + 1, "personas_fisicas": float(c[i_pf]),
                          "total": float(c[i_tot])})
    if not meses:
        raise DatosRaros("el Excel de tenedores de Letras no trae meses")
    for m in meses:  # años sin fila de cierre (los más recientes): el dato de diciembre
        if m["mes"] == 12 and m["anio"] not in anios:
            anios[m["anio"]] = {"personas_fisicas": m["personas_fisicas"], "total": m["total"]}
    return {"anios": anios, "ultimo": meses[-1], "meses": meses}


def calendario(s: requests.Session, hoy: date) -> list[dict]:
    """Subastas de Letras del calendario en PDF del año en curso y del siguiente, si ya está publicado."""
    t = _get(s, URL_CALENDARIO).text
    enlaces = {}
    for m in re.finditer(r'href="([^"]*calendario-tesoro-publico-(\d{4})-espa[^"]*)"', t, re.I):
        enlaces.setdefault(int(m.group(2)), m.group(1))
    out = []
    for anio in sorted(a for a in enlaces if a >= hoy.year):
        url = enlaces[anio] if enlaces[anio].startswith("http") else TESORO + enlaces[anio]
        pdf = _get(s, url).content
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(pdf)
        txt = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True).stdout
        filas = {}
        for linea in txt.splitlines():
            m = re.match(r"\s*(Peticiones\*\*|Subastas|Pago particulares\*\*\*|Emisión)\s+((?:\d\d/\d\d/\d{4}\*?\s*){4})\s*$", linea)
            if not m:
                continue
            clave = m.group(1).rstrip("*").split()[0].lower()
            fechas = re.findall(r"(\d\d)/(\d\d)/(\d{4})", m.group(2))
            filas.setdefault(clave, []).append([f"{a}-{mm}-{d}" for d, mm, a in fechas])
        if not filas.get("subastas"):
            AVISOS.append(f"No se ha podido leer el calendario de subastas de {anio}")
            continue
        for k in range(len(filas["subastas"])):
            for col, plazos in ((0, (6, 12)), (1, (3, 9))):
                try:
                    out.append({"subasta": filas["subastas"][k][col], "plazos": plazos,
                                "peticiones": filas["peticiones"][k][col], "pago": filas["pago"][k][col],
                                "emision": filas["emisión"][k][col], "anio_calendario": anio})
                except (KeyError, IndexError):
                    AVISOS.append(f"Calendario {anio}: fila {k} incompleta")
    return sorted(out, key=lambda x: x["subasta"])


# --------------------------------------------------------------------------- unión y comprobaciones
# --------------------------------------------------------------------------- CSV de todas las subastas
def _fila_csv(f: dict) -> list[str]:
    """La fila tal como se escribe en el CSV; también es la base de la comparación por fila completa."""
    return ["" if f.get(k) is None or f.get(k) == "" else str(f[k]) for _, k in COLUMNAS]


def leer_csv(ruta: Path | str) -> list[dict]:
    """Filas de un CSV de subastas de Letras de este colector."""
    ruta = Path(ruta)
    try:
        with ruta.open(newline="", encoding="utf-8") as fh:
            lector = csv.DictReader(fh)
            falta = [c for c, _ in COLUMNAS if c not in (lector.fieldnames or [])]
            if falta:
                raise DatosRaros(f"{ruta.name}: no es un CSV de subastas de Letras de este colector (faltan {', '.join(falta)})")
            out = []
            for i, d in enumerate(lector, 2):
                f: dict = {}
                try:
                    for col, k in COLUMNAS:
                        v = (d.get(col) or "").strip()
                        f[k] = (v or None) if k in CAMPOS_TEXTO else int(v) if k == "plazo" else float(v) if v else None
                except ValueError as e:
                    raise DatosRaros(f"{ruta.name}, línea {i}: valor inesperado ({e})")
                if not f["fecha"] or not f["fuente"]:
                    raise DatosRaros(f"{ruta.name}, línea {i}: fila incompleta")
                out.append(f)
            return out
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise DatosRaros(f"no se puede leer {ruta}: {e}")


# --------------------------------------------------------------------------- unión y comprobaciones
def unir(web: list[dict], mensual: list[dict], historico: list[dict], memoria: list[dict] = ()) -> list[dict]:
    """memoria: filas del CSV anterior. Las que vinieron de la web y cuya subasta ya no está en la tabla del Tesoro (que solo
    enseña la última de cada plazo) se tratan como si siguieran en ella: así no se pierden las subastas que la tabla deja
    de mostrar antes de que el Excel mensual las recoja, ni lo que solo da la web (precios, vencimiento, liquidación)."""
    vistas = {(w["fecha"], w["plazo"]) for w in web}
    recordadas = [m for m in memoria if m.get("fuente") == "web" and (m["fecha"], m["plazo"]) not in vistas]
    por = {}
    for fuente in (historico, mensual, recordadas, web):  # lo más reciente manda
        for f in fuente:
            k = (f["fecha"], f["plazo"])
            if k in por and f["fuente"] == "web" and por[k]["fuente"] == "mensual":
                a, b = por[k], f
                for c in ("marginal", "medio"):
                    if a.get(c) is not None and b.get(c) is not None and abs(a[c] - b[c]) > 0.0015:
                        AVISOS.append(f"La web y el Excel mensual no coinciden en {c} de la subasta {k}: {b[c]} frente a {a[c]}")
            por[k] = {**por.get(k, {}), **{c: v for c, v in f.items() if v is not None}}
    filas = sorted(por.values(), key=lambda f: (f["fecha"], f["plazo"]))
    for f in filas:
        for c in ("marginal", "medio"):
            if f.get(c) is not None and not -1 <= f[c] <= 15:
                raise DatosRaros(f"tipo fuera de rango en {f['fecha']} ({f['plazo']} meses): {f[c]}")
        for c in ("solicitado", "adjudicado"):
            if f.get(c) is not None and f[c] < 0:
                raise DatosRaros(f"importe negativo en {f['fecha']} ({f['plazo']} meses)")
    return filas


# --------------------------------------------------------------------------- protección contra filas perdidas
def proteger(previas: list[dict], filas: list[dict]) -> tuple[list[dict], dict]:
    """Compara las filas nuevas con las del CSV anterior por fila completa. Una subasta de Letras es una fecha y un plazo:
    cada fila anterior tiene que seguir igual o estar actualizada (la misma subasta con datos nuevos); si su subasta no
    sale en esta pasada, se conserva tal cual y el flujo avisa: el CSV no pierde subastas."""
    nuevas_por = {(f["fecha"], f["plazo"]): f for f in filas}
    iguales, actualizadas, conservadas, vistas = 0, [], [], set()
    for p in previas:
        k = (p["fecha"], p["plazo"])
        if k in vistas:
            continue  # fila repetida en el CSV anterior: la subasta ya está contada
        vistas.add(k)
        n = nuevas_por.get(k)
        if n is None:
            conservadas.append(p)
        elif _fila_csv(n) == _fila_csv(p):
            iguales += 1
        else:
            actualizadas.append((p, n))
    for p in conservadas:
        AVISOS.append(f"La subasta del {p['fecha']} ({p['plazo']} meses) estaba en el CSV anterior y no sale en esta pasada: "
                      f"se conserva tal cual")
    nuevas = [f for k, f in nuevas_por.items() if k not in vistas]
    return sorted(filas + conservadas, key=lambda f: (f["fecha"], f["plazo"])), {
        "previas": len(previas), "iguales": iguales, "actualizadas": actualizadas, "conservadas": conservadas, "nuevas": nuevas}


def _diferencias(p: dict, n: dict) -> list[str]:
    return [f"{col}: {a!r} -> {b!r}" for (col, _), a, b in zip(COLUMNAS, _fila_csv(p), _fila_csv(n)) if a != b]


def calcular(web: list[dict], mensual: list[dict], historico: list[dict], csv_anterior: Path,
             recuperar: list[Path] = ()) -> tuple[list[dict], dict]:
    """Las filas del CSV nuevo y el control de la comparación con el anterior."""
    anteriores = leer_csv(csv_anterior) if Path(csv_anterior).exists() else []
    claves = {(f["fecha"], f["plazo"]) for f in anteriores}
    recuperadas = []
    for ruta in recuperar:
        if not Path(ruta).exists():
            raise DatosRaros(f"no existe el CSV de recuperación {ruta}")
        for f in leer_csv(ruta):
            if (f["fecha"], f["plazo"]) not in claves:
                recuperadas.append(f)
                claves.add((f["fecha"], f["plazo"]))
    previas = anteriores + recuperadas
    filas, control = proteger(previas, unir(web, mensual, historico, memoria=previas))
    control.update(anteriores=len(anteriores), recuperadas=recuperadas)
    return filas, control


def informe(control: dict) -> list[str]:
    """Líneas del registro con la comparación por fila completa."""
    c = control
    out = [f"Comparación por fila completa con el CSV anterior ({c['anteriores']} filas) y {len(c['recuperadas'])} recuperadas: "
           f"{c['iguales']} iguales, {len(c['actualizadas'])} actualizadas, {len(c['conservadas'])} conservadas; "
           f"{len(c['nuevas'])} filas nuevas."]
    out += [f"  recuperada   {r['fecha']} {r['plazo']} meses" for r in c["recuperadas"]]
    out += [f"  actualizada  {p['fecha']} {p['plazo']} meses: " + "; ".join(_diferencias(p, n)) for p, n in c["actualizadas"]]
    out += [f"  CONSERVADA   {p['fecha']} {p['plazo']} meses" for p in c["conservadas"]]
    out += [f"  nueva        {n['fecha']} {n['plazo']} meses" for n in c["nuevas"]]
    return out


def control_json(control: dict) -> dict:
    c = control
    return {"anteriores": c["anteriores"], "recuperadas": len(c["recuperadas"]), "iguales": c["iguales"],
            "actualizadas": len(c["actualizadas"]), "conservadas": len(c["conservadas"]), "nuevas": len(c["nuevas"]),
            "detalle_conservadas": [{"fecha": p["fecha"], "plazo": p["plazo"]} for p in c["conservadas"]]}


def comparar_archivos(publicado: Path, otro: Path) -> list[str]:
    """Compara dos CSV de subastas de Letras por fila completa (sin red): lo que tiene cada uno y lo que cambia."""
    a, b = leer_csv(otro), leer_csv(publicado)
    _, c = proteger(a, b)
    out = [f"{otro} ({len(a)} filas) frente a {publicado} ({len(b)} filas), por fila completa: {c['iguales']} iguales, "
           f"{len(c['actualizadas'])} con cambios, {len(c['conservadas'])} que faltan en {publicado.name}, "
           f"{len(c['nuevas'])} que solo están en {publicado.name}."]
    out += [f"  cambia  {p['fecha']} {p['plazo']} meses: " + "; ".join(_diferencias(p, n)) for p, n in c["actualizadas"]]
    out += [f"  FALTA   {p['fecha']} {p['plazo']} meses" for p in c["conservadas"]]
    out += [f"  solo en {publicado.name}  {n['fecha']} {n['plazo']} meses" for n in c["nuevas"]]
    return out


def ultima_por_plazo(filas: list[dict]) -> dict[int, dict]:
    out = {}
    for f in filas:
        if f["plazo"] in PLAZOS and f.get("marginal") is not None:
            out[f["plazo"]] = f
    return out


def proximas_desde(datos: dict, fecha: str) -> list[dict]:
    """Las subastas del calendario a partir del día dado (todas si no se da fecha), en orden."""
    return [c for c in datos["proximas"] if not fecha or c["subasta"] >= fecha]


def huella(datos: dict, fecha: str = "") -> str:
    base = [[f["fecha"], f["plazo"], f.get("marginal"), f.get("medio")] for f in datos["subastas"][-60:]]
    base.append([[c["subasta"], c["peticiones"]] for c in proximas_desde(datos, fecha)[:4]])
    base.append(datos["tenedores"]["ultimo"])
    base.append(TEXTOS)
    return hashlib.sha256(json.dumps(base, sort_keys=True).encode()).hexdigest()[:12]


# --------------------------------------------------------------------------- textos
def _tabla(cab: list[str], filas: list[list[str]]) -> str:
    return ('<figure class="wp-block-table"><table><thead><tr>' + "".join(f"<th>{c}</th>" for c in cab) + "</tr></thead><tbody>\n"
            + "\n".join("<tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>" for f in filas) + "\n</tbody></table></figure>")


def fragmento(datos: dict, fecha: str) -> str:
    sub = datos["subastas"]
    ult = ultima_por_plazo(sub)
    doce = ult.get(12)
    partes = [f"<!-- letras:inicio {huella(datos, fecha)} -->",
              f'<p class="has-small-font-size">Actualizado el {_f(fecha)} con los datos del Tesoro Público.</p>']
    if doce:
        precio = doce.get("precio_medio")
        frase = (f"<p>En la última subasta de Letras a 12 meses, la del {_flargo(doce['fecha'])}, el tipo de interés medio fue del "
                 f"{_pct(doce['medio'])} y el marginal, el más alto aceptado, del {_pct(doce['marginal'])}.")
        if precio:
            frase += (f" Al precio medio ponderado redondeado de esa subasta ({_num(precio, 3)} %), el que pagan las peticiones "
                      f"no competitivas, una letra de 1.000 euros de nominal costó {_num(precio * 10, 2)} euros"
                      + (f" y se amortiza por 1.000 el {_flargo(doce['vencimiento'])}" if doce.get("vencimiento") else "")
                      + f". La diferencia, {_num(1000 - precio * 10, 2)} euros, es el rendimiento de quien la mantenga hasta el "
                      f"vencimiento, antes de impuestos y de las comisiones que cobre la entidad, si las hay. El precio de la próxima "
                      f"subasta no se sabe hasta que se resuelve.")
        partes.append(frase + "</p>")
    filas = []
    for p in PLAZOS:
        f = ult.get(p)
        if not f:
            continue
        filas.append([f"{p} meses", _f(f["fecha"]), _pct(f.get("medio")), _pct(f.get("marginal")),
                      _num(f["precio_medio"], 3) if f.get("precio_medio") else "—",
                      _num(f["solicitado"], 0) if f.get("solicitado") is not None else "—",
                      _num(f["adjudicado"], 0) if f.get("adjudicado") is not None else "—",
                      _f(f.get("vencimiento", ""))])
    partes += ["<h2>La última subasta de cada plazo</h2>",
               _tabla(["Plazo", "Subasta", "Tipo medio", "Tipo marginal", "Precio medio redondeado (% del nominal)",
                       "Nominal solicitado (mill. €)", "Nominal adjudicado (mill. €)", "Vencimiento"], filas)]
    prox = [c for c in datos["proximas"] if c["subasta"] >= fecha][:6]
    if prox:
        partes += ["<h2>Las próximas subastas</h2>",
                   "<p>La columna de peticiones es el plazo del calendario del Tesoro para los particulares que piden en persona "
                   "en el Banco de España, con Cuenta Directa: antes de las 14:00 (hora peninsular) de ese día. Por internet, en la "
                   "web del Tesoro, el mismo calendario pide presentar la petición como mínimo una semana antes de la subasta. "
                   "Quien compre a través de un banco o un bróker tiene el plazo que fije su entidad.</p>",
                   _tabla(["Subasta", "Plazos", "Peticiones en el Banco de España, hasta el", "Emisión"],
                          [[_f(c["subasta"]), " y ".join(f"{p}" for p in c["plazos"]) + " meses", _f(c["peticiones"]),
                            _f(c["emision"])] for c in prox])]
    # evolución: tipo medio de cada subasta de 12 meses en los últimos 24 meses
    desde = (date.fromisoformat(fecha) - timedelta(days=730)).isoformat()
    evol = [f for f in sub if f["plazo"] == 12 and f["fecha"] >= desde and f.get("medio") is not None]
    if evol:
        partes += ["<h2>El tipo de las Letras a 12 meses, subasta a subasta</h2>",
                   _tabla(["Subasta", "Tipo medio", "Tipo marginal", "Nominal adjudicado (mill. €)"],
                          [[_f(f["fecha"]), _pct(f["medio"]), _pct(f.get("marginal")),
                            _num(f["adjudicado"], 0) if f.get("adjudicado") is not None else "—"] for f in reversed(evol)])]
    # media anual por plazo
    anual = {}
    for f in sub:
        if f["plazo"] in PLAZOS and f.get("medio") is not None:
            anual.setdefault(int(f["fecha"][:4]), {}).setdefault(f["plazo"], []).append(f["medio"])
    anios = sorted(anual)[-15:]
    partes += ["<h2>La media de cada año</h2>",
               "<p>Cálculo de El Especulador con datos del Tesoro: media simple del tipo medio de todas las subastas de cada año y "
               "plazo (el año en curso, hasta la última subasta). «—»: ese año no hubo subastas de ese plazo.</p>",
               _tabla(["Año"] + [f"{p} meses" for p in PLAZOS],
                      [[str(a)] + [_pct(sum(anual[a][p]) / len(anual[a][p])) if p in anual[a] else "—" for p in PLAZOS]
                       for a in reversed(anios)])]
    ten = datos["tenedores"]
    u = ten["ultimo"]
    partes += ["<h2>Cuántas Letras tienen los particulares</h2>",
               f"<p>Según la estadística de tenedores del Tesoro Público, en {MESES[u['mes'] - 1]} de {u['anio']} las personas físicas "
               f"tenían {_num(u['personas_fisicas'], 0)} millones de euros en Letras del Tesoro, el "
               f"{_parte(u['personas_fisicas'], u['total'])} del total en circulación ({_num(u['total'], 0)} millones).</p>",
               _tabla(["Cierre de", "Personas físicas (mill. €)", "Total en circulación (mill. €)", "Parte de las personas físicas"],
                      [[str(a), _num(v["personas_fisicas"], 0), _num(v["total"], 0), _parte(v["personas_fisicas"], v["total"])]
                       for a, v in sorted(ten["anios"].items()) if a >= 2019][::-1]),
               "<p>Cartera a vencimiento, saldos nominales a final de cada año. Fuente: Tesoro Público, «Letras del Tesoro: "
               "distribución por tenedores» (estadísticas mensuales). Según la nota del Tesoro, los datos de 2002 a 2015 son del "
               "Banco de España (Iberclear) y los de 2016 a 2023, del Banco de España (Securities Holdings Statistics).</p>"]
    partes.append(f'<p class="has-small-font-size">Fuente: D. G. del Tesoro y Política Financiera (resultado de las subastas, '
                  f'estadísticas mensuales, histórico de subastas y calendario de subastas). Tipos en porcentaje anual; importes '
                  f'nominales en millones de euros. <a href="{METODOLOGIA}">Cómo se hace</a>.</p>')
    partes.append("<!-- letras:fin -->")
    return "\n".join(partes)


def ld_wp(fecha: str) -> str:
    return '<script type="application/ld+json">' + json.dumps({
        "@context": "https://schema.org", "@type": "Dataset",
        "name": "Subastas de Letras del Tesoro: tipos de interés, calendario y tenedores (El Especulador)",
        "description": "Resultados de todas las subastas de Letras del Tesoro desde 2001 (tipo medio y marginal, importes) y "
                       "las próximas subastas con la fecha límite de peticiones de los particulares, con datos del Tesoro Público. "
                       "Incluye además las Letras en manos de personas físicas (estadística de tenedores del Tesoro, con datos del "
                       "Banco de España hasta 2023).",
        "url": PAGINA_WP, "inLanguage": "es", "spatialCoverage": "España",
        "creator": {"@type": "Organization", "name": "El Especulador", "url": "https://elespeculador.com/"},
        "creditText": "El Especulador, a partir de datos de la D. G. del Tesoro y Política Financiera",
        "isBasedOn": "https://www.tesoro.es/", "dateModified": fecha,
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{PAGES}datos/{n}.csv"}
                         for n in ("subastas_letras", "proximas_subastas")],
    }, ensure_ascii=False) + "</script>"


def _escribir_csv(ruta: Path, cabecera: list[str], filas: list[list]) -> None:
    """Escribe a un temporal y lo cambia de nombre: una pasada que se corta no deja un CSV a medias (la memoria del
    colector es el propio CSV)."""
    tmp = ruta.with_name("." + ruta.name + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cabecera)
        w.writerows(filas)
    os.replace(tmp, ruta)


def escribir(datos: dict, fecha: str, salida: Path) -> bool:
    dd = salida / "datos"
    dd.mkdir(parents=True, exist_ok=True)
    previo = dd / "ultima.json"
    antes = json.loads(previo.read_text(encoding="utf-8")) if previo.exists() else {}
    nueva = huella(datos, fecha)
    cambia = antes.get("huella") != nueva
    fecha_pub = fecha if cambia else antes.get("fecha", fecha)
    _escribir_csv(dd / CSV_SUBASTAS, [c for c, _ in COLUMNAS], [_fila_csv(f) for f in datos["subastas"]])
    _escribir_csv(dd / "proximas_subastas.csv",
                  ["subasta", "plazos_meses", "peticiones_particulares_hasta", "pago_particulares", "emision"],
                  [[c["subasta"], " y ".join(map(str, c["plazos"])), c["peticiones"], c["pago"], c["emision"]]
                   for c in datos["proximas"]])
    tmp = previo.with_name(".ultima.json.tmp")
    tmp.write_text(json.dumps({
        "fecha": fecha_pub, "comprobado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "huella": nueva,
        "ultimas": {str(k): v for k, v in ultima_por_plazo(datos["subastas"]).items()},
        "proximas": proximas_desde(datos, fecha)[:8], "tenedores": datos["tenedores"]["ultimo"],
        "control_csv": datos.get("control"),
        "fuente_tenedores": "Tesoro Público, Letras del Tesoro: distribución por tenedores (estadísticas mensuales); según su nota, "
                            "2002-2015 Banco de España (Iberclear) y 2016-2023 Banco de España (Securities Holdings Statistics)",
        "fuente": "D. G. del Tesoro y Política Financiera (www.tesoro.es)",
        "condiciones": "Reproducción fiel de la información del Tesoro Público, que la ofrece gratuitamente en www.tesoro.es. "
                       "Cita: El Especulador, a partir de datos de la D. G. del Tesoro y Política Financiera",
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, previo)
    frag = fragmento(datos, fecha_pub)
    marca = "\n<!-- letras:fin -->"
    ld = ld_wp(fecha_pub)
    assert "$" not in frag and "$" not in ld and frag.count(marca) == 1
    (salida / "fragmento-wp.html").write_text(frag.replace(marca, "\n" + ld + marca), encoding="utf-8")
    cuerpo = frag.split("\n", 1)[1].rsplit("\n", 1)[0]
    (salida / "index.html").write_text(f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Letras del Tesoro: subastas y tipos | El Especulador</title>
<meta name="description" content="Tipo medio y marginal de cada subasta de Letras del Tesoro, próximas subastas con la fecha límite para particulares y cuántas Letras tienen las personas físicas. Datos del Tesoro Público.">
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1d2733;max-width:1000px;margin:0 auto;padding:16px;line-height:1.45}}
h1{{font-size:1.5rem}} h2{{font-size:1.15rem;margin-top:1.6em}} figure{{margin:0;overflow-x:auto}}
table{{border-collapse:collapse;font-size:.9rem;margin:.6em 0}} th,td{{text-align:left;padding:5px 8px;border-bottom:1px solid #d7dde5}} th{{background:#f6f8fb}}
a{{color:#1f4e8c}} .pie{{color:#5b6675;font-size:.85rem;margin-top:2em}}
</style></head><body>
<h1>Letras del Tesoro: subastas, tipos y calendario</h1>
{cuerpo}
<h2>Datos abiertos</h2>
<p>CSV: <a href="datos/subastas_letras.csv">todas las subastas de Letras desde 2001</a> · <a href="datos/proximas_subastas.csv">próximas subastas</a> · <a href="datos/ultima.json">JSON</a>. Reproducen la información que el Tesoro Público ofrece gratuitamente en www.tesoro.es. Si los reutilizas, cita como fuente a la D. G. del Tesoro y Política Financiera y, si los incluyes en algo de pago, avisa de que son gratuitos en su web. Explicación completa: <a href="{PAGINA_WP}">la página de elespeculador.com</a>.</p>
<p class="pie">Comprobado el {_f(datetime.now(timezone.utc).date().isoformat())}. Contenido informativo; no constituye asesoramiento financiero ni recomendación de inversión.</p>
</body></html>
""", encoding="utf-8")
    return cambia


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", required=True)
    ap.add_argument("--fecha")
    ap.add_argument("--recuperar", action="append", default=[], metavar="CSV",
                    help="CSV de subastas de Letras de este colector del que se añaden las subastas que falten en el anterior")
    ap.add_argument("--comparar", metavar="CSV",
                    help="no hace pasada: compara por fila completa el CSV de --salida con este y termina")
    a = ap.parse_args()
    salida = Path(a.salida)
    if a.comparar:
        for linea in comparar_archivos(salida / "datos" / CSV_SUBASTAS, Path(a.comparar)):
            print(linea)
        return 0
    hoy = date.fromisoformat(a.fecha) if a.fecha else datetime.now(timezone.utc).date()
    s = sesion()
    web = ultimas(s)
    mensual = subastas_excel(_get(s, DOC + "11-xlsx").content, "mensual")
    historico = subastas_excel(_get(s, DOC + "historico_subastas-xlsx").content, "historico")
    if len(historico) < 1000 or len(mensual) < 20:
        raise DatosRaros(f"pocas subastas leídas: histórico {len(historico)}, mensual {len(mensual)}")
    filas, control = calcular(web, mensual, historico, salida / "datos" / CSV_SUBASTAS, [Path(r) for r in a.recuperar])
    ult = max(f["fecha"] for f in filas)
    if (hoy - date.fromisoformat(ult)).days > 45:
        AVISOS.append(f"La última subasta de Letras leída es del {ult}")
    datos = {"subastas": filas, "proximas": calendario(s, hoy), "tenedores": tenedores(_get(s, DOC + "04-xlsx").content),
             "control": control_json(control)}
    if not [c for c in datos["proximas"] if c["subasta"] >= hoy.isoformat()]:
        AVISOS.append("No hay próximas subastas en el calendario leído")
    cambia = escribir(datos, hoy.isoformat(), salida)
    for linea in informe(control):
        print(linea)
    for av in AVISOS:
        print(f"::warning::{av}")
    u = ultima_por_plazo(filas)
    print(f"{len(filas)} subastas de Letras ({filas[0]['fecha']} a {ult}). 12 meses: {u[12]['fecha']} {u[12].get('medio')} %. "
          f"Próximas: {len(datos['proximas'])}. {'Datos nuevos.' if cambia else 'Sin cambios.'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DatosRaros as e:
        print(f"::error::{e}")
        sys.exit(1)
