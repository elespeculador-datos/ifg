"""Salidas a bolsa en España desde 2000 (índice 12): qué empresas salieron con una oferta pública y qué ha sido de ellas.

Sustituye a la versión de la #48, cuya lista salía del registro de ofertas públicas de BME (riesgo A de licencia).
Fuentes, con licencia verificada:
  - CNMV, informes anuales 2000-2025: qué empresas salieron a bolsa con oferta cada año, tipo e importe de la oferta,
    fecha de registro, y fecha y motivo de las exclusiones (aviso legal de la CNMV, verificado el 02/11/2026).
  - CNMV, registro de folletos de admisión y hechos relevantes: la primera sesión que FIRDS no tiene (fecha de registro
    de la admisión de las acciones) y las exclusiones que no están en los informes anuales. Misma licencia.
  - ESMA, FIRDS (registers.esma.europa.eu): si la acción sigue admitida en la Bolsa de Madrid (XMAD), su fecha de inicio
    de negociación y las acciones nuevas que aparecen en XMAD (aviso legal de los registros de ESMA, verificado el
    02/12/2026: reproducción autorizada citando la fuente; si se transforma, decirlo; sin logotipo ni respaldo de ESMA).
Sin precios ni cotizaciones.

La lista es `salidas_bolsa/registro.csv`, curada a mano con fuente en cada dato. La pasada diaria no añade filas sola:
  - comprueba en FIRDS que las admitidas siguen admitidas en XMAD;
  - busca acciones nuevas en XMAD (desde el 1 de enero o en los últimos DIAS_NUEVAS días, lo que abarque más) que no
    estén en el registro ni en `descartes.csv`;
  - si encuentra algo que curar, escribe las salidas igualmente y termina con código 1, que abre la incidencia
    `salidas_bolsa-fallido` en el servidor. Se cierra sola en la primera pasada limpia.

Salidas en --salida: fragmento-wp.html (marcas salidas_bolsa:inicio/fin), index.html, datos/salidas.csv,
datos/descartes.csv y datos/ultima.json. Solo se reescriben si cambia la huella (los datos publicados), salvo --forzar.
Dos excepciones: ultima.json se escribe en cada pasada y datos/descartes.csv, en cuanto cambian los descartes, que no
entran en la huella.

Uso: python3 salidas_bolsa/salidas_bolsa.py --salida <carpeta> [--sin-red] [--hoy AAAA-MM-DD] [--forzar]
Códigos: 0 correcto · 1 hay algo que curar · 2 registro inválido o FIRDS inaccesible.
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
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

VERSION = "1.4.0"
AQUI = Path(__file__).resolve().parent
REGISTRO = AQUI / "registro.csv"
DESCARTES = AQUI / "descartes.csv"
FIRDS = "https://registers.esma.europa.eu/solr/esma_registers_firds/select"
FIRDS_WEB = "https://registers.esma.europa.eu/publication/searchRegister?core=esma_registers_firds"
MIC = "XMAD"
CFI_ACCIONES = ("ESVUFR", "ESVUFB", "ESVUFN", "ESVUFM", "ESNUFR", "ESNUFB")
DIAS_NUEVAS = 120  # y, como mínimo, desde el 1 de enero del año en curso
# La búsqueda de altas nuevas en FIRDS solo sirve para curar el registro a mano, y a la hora de la pasada (06:50 UTC)
# ESMA la deja sin contestar a menudo: 504 el 17, el 21, el 29 y el 31/12/2026, y contestaba en segundos dos horas
# después. Mientras la última búsqueda buena no tenga más de estos días naturales, el fallo es un aviso y no una
# incidencia. Tres días cubren un fin de semana detrás de un viernes fallido y paran al segundo día hábil seguido.
DIAS_SIN_ALTAS = 3
TIPOS = ("OPV", "OPS", "OPV y OPS", "")
ESTADOS = ("admitida", "excluida")
CAMPOS = ["empresa", "nombre_hoy", "isin", "anio", "tipo", "importe_meur", "importe_nota", "fecha_registro_cnmv",
          "fuente_oferta", "primera_sesion", "fuente_primera_sesion", "estado", "fecha_exclusion", "motivo_exclusion",
          "fuente_exclusion", "notas"]
PAGINA_WP = "https://elespeculador.com/salidas-a-bolsa-espana/"
# Dirección pública de los datos abiertos. La web no enlaza a GitHub Pages (P10, 15/11/2026): este colector solo corre
# en smpro-datos-1, que sirve los datos en datos.elespeculador.com; ESPEC_DATOS_BASE la cambia si hace falta.
PAGES = os.environ.get("ESPEC_DATOS_BASE", "https://datos.elespeculador.com/").rstrip("/") + "/salidas_bolsa/"
AGENTE = "Mozilla/5.0 (compatible; datos-elespeculador/1.0; +https://elespeculador.com)"


class DatosRaros(ValueError):
    """El registro no cumple el formato o le falta una fuente: no se publica nada."""


# --------------------------------------------------------------------------- registro curado
def _fecha(txt: str, campo: str, empresa: str) -> date | None:
    if not txt:
        return None
    try:
        return date.fromisoformat(txt)
    except ValueError:
        raise DatosRaros(f"{empresa}: {campo} «{txt}» no es una fecha AAAA-MM-DD") from None


def isin_valido(isin: str) -> bool:
    """Formato y dígito de control (Luhn sobre las letras convertidas a números, A=10 ... Z=35)."""
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", isin or ""):
        return False
    cifras = "".join(str(int(c, 36)) for c in isin[:-1])
    total = 0
    for i, c in enumerate(reversed(cifras)):
        n = int(c) * (2 if i % 2 == 0 else 1)
        total += n - 9 if n > 9 else n
    return (10 - total % 10) % 10 == int(isin[-1])


def leer_registro(texto: str, hoy: date) -> list[dict]:
    lector = csv.DictReader(io.StringIO(texto))
    if lector.fieldnames != CAMPOS:
        raise DatosRaros(f"columnas del registro distintas de las esperadas: {lector.fieldnames}")
    filas, vistas, isins = [], set(), set()
    for n, f in enumerate(lector, 2):
        e = f["empresa"].strip()
        if not e:
            raise DatosRaros(f"línea {n}: empresa vacía")
        if e in vistas:
            raise DatosRaros(f"{e}: empresa repetida")
        vistas.add(e)
        if not re.fullmatch(r"\d{4}", f["anio"]) or not 2000 <= int(f["anio"]) <= hoy.year:
            raise DatosRaros(f"{e}: año «{f['anio']}» fuera de 2000-{hoy.year}")
        anio = int(f["anio"])
        if f["tipo"] not in TIPOS:
            raise DatosRaros(f"{e}: tipo de oferta «{f['tipo']}» desconocido")
        if f["importe_meur"]:
            try:
                imp = float(f["importe_meur"])
            except ValueError:
                raise DatosRaros(f"{e}: importe «{f['importe_meur']}» no es un número") from None
            if not 0 < imp < 50000:
                raise DatosRaros(f"{e}: importe {imp} M€ fuera de rango")
        if f["importe_nota"].startswith("Cálculo propio") and (not f["importe_meur"] or "CNMV" not in f["importe_nota"]):
            raise DatosRaros(f"{e}: cálculo propio sin importe o sin documento de la CNMV")
        if not f["fuente_oferta"].startswith("CNMV"):
            raise DatosRaros(f"{e}: la oferta no cita a la CNMV como fuente")
        _fecha(f["fecha_registro_cnmv"], "fecha de registro", e)
        ps = _fecha(f["primera_sesion"], "primera sesión", e)
        if ps and not f["fuente_primera_sesion"]:
            raise DatosRaros(f"{e}: primera sesión sin fuente")
        if ps and not anio <= ps.year <= anio + 1:
            raise DatosRaros(f"{e}: primera sesión {ps} no casa con el año de la oferta {anio}")
        if f["estado"] not in ESTADOS:
            raise DatosRaros(f"{e}: estado «{f['estado']}» desconocido")
        fx = _fecha(f["fecha_exclusion"], "fecha de exclusión", e)
        if f["estado"] == "admitida":
            if not isin_valido(f["isin"]):
                raise DatosRaros(f"{e}: admitida sin ISIN válido («{f['isin']}»)")
            if fx or f["motivo_exclusion"]:
                raise DatosRaros(f"{e}: admitida con datos de exclusión")
        if fx and not (f["motivo_exclusion"] and f["fuente_exclusion"].startswith("CNMV")):
            raise DatosRaros(f"{e}: exclusión sin motivo o sin fuente de la CNMV")
        if not fx and (f["motivo_exclusion"] or f["fuente_exclusion"]):
            raise DatosRaros(f"{e}: motivo o fuente de exclusión sin fecha de exclusión")
        if fx and ps and fx < ps:
            raise DatosRaros(f"{e}: excluida ({fx}) antes de su primera sesión ({ps})")
        if f["isin"]:
            if not isin_valido(f["isin"]):
                raise DatosRaros(f"{e}: ISIN no válido «{f['isin']}»")
            if f["isin"] in isins:
                raise DatosRaros(f"{e}: ISIN repetido {f['isin']}")
            isins.add(f["isin"])
        filas.append({k: (v.strip() if isinstance(v, str) else v) for k, v in f.items()})
    if not filas:
        raise DatosRaros("registro vacío")
    return filas


def leer_descartes(texto: str) -> dict[str, str]:
    """ISIN nuevos en XMAD ya revisados que no son salidas con oferta (cambios de ISIN, listings sin oferta...)."""
    out = {}
    for f in csv.DictReader(io.StringIO(texto)):
        if not isin_valido(f.get("isin", "")) or not f.get("motivo"):
            raise DatosRaros(f"descartes.csv: fila sin ISIN válido o sin motivo: {f}")
        out[f["isin"]] = f["motivo"]
    return out


def motivo_corto(motivo: str) -> str:
    m = motivo.lower()
    if re.search(r"\bopa\b|oferta pública de adquisición|venta forzosa|orden de compra", m):
        return "opa"
    if "fusión" in m or "fusion" in m:
        return "fusión"
    if "cnmv" in m:
        return "acuerdo de la CNMV"
    if "a solicitud" in m:
        return "a petición de la sociedad"
    return "otros motivos"


# --------------------------------------------------------------------------- FIRDS (ESMA)
def _firds(sesion: requests.Session, q: str, filas: int = 500, fq: str | None = None) -> list[dict]:
    params = {"q": q, "wt": "json", "rows": str(filas),
              "fl": "isin,mic,gnr_full_name,gnr_cfi_code,lei,mrkt_trdng_start_date,mrkt_trdng_trmination_date"}
    if fq:
        params["fq"] = fq
    # FIRDS da 504 a ratos (21/12/2026 a las 06:50 UTC, la misma consulta que a las 08:15 respondía en 1 s): cuatro
    # intentos con esperas de 15, 30 y 60 s, unos tres minutos en el peor caso.
    ultimo = None
    for intento in range(4):
        try:
            r = sesion.get(FIRDS, params=params, timeout=90, headers={"User-Agent": AGENTE})
            r.raise_for_status()
            return r.json()["response"]["docs"]
        except (requests.RequestException, ValueError, KeyError) as e:
            ultimo = e
            if intento < 3:
                time.sleep(15 * 2 ** intento)
    raise ConnectionError(f"FIRDS no responde: {type(ultimo).__name__}: {ultimo}")


def _vivo(d: dict) -> bool:
    fin = d.get("mrkt_trdng_trmination_date") or ""
    return not fin or fin.startswith("9999")


def estado_firds(sesion: requests.Session, isins: list[str]) -> dict[str, dict]:
    out = {i: {"admitida": False, "inicio": None, "fin": None, "nombre": ""} for i in isins}
    for k in range(0, len(isins), 40):
        lote = isins[k:k + 40]
        for d in _firds(sesion, f"mic:{MIC} AND isin:({' OR '.join(lote)})"):
            if d.get("mic") != MIC or d.get("isin") not in out:
                continue
            o = out[d["isin"]]
            ini = (d.get("mrkt_trdng_start_date") or "")[:10] or None
            o["inicio"] = min(filter(None, [o["inicio"], ini]), default=None)
            o["nombre"] = o["nombre"] or d.get("gnr_full_name", "")
            if _vivo(d):
                o["admitida"] = True
            else:
                o["fin"] = max(filter(None, [o["fin"], d["mrkt_trdng_trmination_date"][:10]]), default=None)
    return out


def nuevas_firds(sesion: requests.Session, desde: date, hasta: date) -> list[dict]:
    # Desde el 17/12/2026, FIRDS devuelve 504 si el intervalo de fechas va en q junto a los códigos CFI; como filtro
    # (fq) responde en menos de un segundo con el mismo resultado. El intervalo se vuelve a comprobar aquí.
    q = f"mic:{MIC} AND gnr_cfi_code:({' OR '.join(CFI_ACCIONES)})"
    fq = f"mrkt_trdng_start_date:[{desde.isoformat()}T00:00:00Z TO {hasta.isoformat()}T23:59:59Z]"
    vistas = {}
    for d in _firds(sesion, q, fq=fq):
        if d.get("mic") != MIC or not d.get("isin"):
            continue
        ini = (d.get("mrkt_trdng_start_date") or "")[:10]
        if not desde.isoformat() <= ini <= hasta.isoformat():
            continue
        v = vistas.setdefault(d["isin"], {"isin": d["isin"], "nombre": d.get("gnr_full_name", ""), "inicio": ini,
                                          "lei": d.get("lei", "")})
        v["inicio"] = min(v["inicio"], ini) if v["inicio"] else ini
    return sorted(vistas.values(), key=lambda v: (v["inicio"], v["isin"]))


def revisar(filas: list[dict], estados: dict[str, dict] | None, nuevas: list[dict] | None,
            descartes: dict[str, str]) -> list[str]:
    problemas = []
    if estados is not None:
        for f in filas:
            if f["estado"] == "admitida":
                s = estados.get(f["isin"])
                if not s or not s["admitida"]:
                    fin = f" (fin de negociación en XMAD: {s['fin']})" if s and s.get("fin") else ""
                    problemas.append(f"{f['empresa']} ({f['isin']}): el registro la da por admitida y FIRDS no la tiene "
                                     f"admitida en XMAD{fin}. Buscar la exclusión en la CNMV y curar la fila.")
    if nuevas is not None:
        conocidas = {f["isin"] for f in filas if f["isin"]}
        for v in nuevas:
            if v["isin"] in conocidas or v["isin"] in descartes:
                continue
            problemas.append(f"Acción nueva en XMAD sin revisar: {v['nombre']} ({v['isin']}), negociación desde "
                             f"{v['inicio']}. Si es una salida a bolsa con oferta, añadirla a registro.csv con su documento "
                             f"de la CNMV; si no (cambio de ISIN, listing sin oferta), anotarla en descartes.csv.")
    return problemas


# --------------------------------------------------------------------------- cálculo
def resumen(filas: list[dict], hoy: date) -> dict:
    por_anio = {a: 0 for a in range(2000, hoy.year + 1)}
    for f in filas:
        por_anio[int(f["anio"])] += 1
    excl = [f for f in filas if f["estado"] == "excluida"]
    motivos = {}
    for f in excl:
        if f["motivo_exclusion"]:
            k = motivo_corto(f["motivo_exclusion"])
            motivos[k] = motivos.get(k, 0) + 1
    maximo = max(por_anio.values())
    ultimo_completo = hoy.year - 1
    return {
        "salidas": len(filas),
        "admitidas": sum(1 for f in filas if f["estado"] == "admitida"),
        "excluidas": len(excl),
        "excluidas_sin_motivo": sum(1 for f in excl if not f["motivo_exclusion"]),
        "motivos": dict(sorted(motivos.items(), key=lambda kv: (-kv[1], kv[0]))),
        "por_anio": {str(a): n for a, n in por_anio.items()},
        "anios_max": [a for a, n in por_anio.items() if n == maximo],
        "maximo": maximo,
        "anios_sin_salidas": [a for a, n in por_anio.items() if n == 0 and a <= ultimo_completo],
        "con_primera_sesion": sum(1 for f in filas if f["primera_sesion"]),
        "con_importe": sum(1 for f in filas if f["importe_meur"]),
        "ultima": max(filas, key=lambda f: (f["primera_sesion"] or f["fecha_registro_cnmv"] or f"{f['anio']}-00-00"))["empresa"],
    }


def huella(filas: list[dict]) -> str:
    base = {"version": VERSION, "pages": PAGES, "filas": [[f[c] for c in CAMPOS] for f in filas]}
    return hashlib.sha256(json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


# --------------------------------------------------------------------------- HTML
def _num(x: float, dec: int = 1) -> str:
    s = f"{x:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _f(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}" if d else ""


def _lista(xs: list) -> str:
    xs = [str(x) for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]


def fragmento(filas: list[dict], res: dict, marca: str, fecha_pub: str, consultado: str, firds: bool) -> str:
    e = html.escape
    filas_html = []
    for f in sorted(filas, key=lambda f: (f["anio"], f["primera_sesion"] or f["fecha_registro_cnmv"] or "9999", f["empresa"]),
                    reverse=True):
        nombre = e(f["empresa"]) + (f'<br><span class="sb-hoy">hoy {e(f["nombre_hoy"])}</span>' if f["nombre_hoy"] else "")
        if f["estado"] == "admitida":
            hoy = '<span class="sb-si">Cotiza</span>'
        elif f["fecha_exclusion"]:
            hoy = f'Excluida el {_f(f["fecha_exclusion"])} ({e(motivo_corto(f["motivo_exclusion"]))})'
        else:
            hoy = "Excluida (fecha por confirmar)"
        imp = (_num(float(f["importe_meur"])) + ("*" if f["importe_nota"].startswith("Cálculo propio") else "")) if f["importe_meur"] else "—"
        filas_html.append(f'<tr><td>{f["anio"]}</td><td>{nombre}</td><td>{_f(f["primera_sesion"]) or "—"}</td>'
                          f'<td>{e(f["tipo"]) or "—"}</td><td class="sb-n">{imp}</td><td>{hoy}</td></tr>')
    mot = res["motivos"]
    frase = {"opa": "tras una opa", "fusión": "por fusión", "acuerdo de la CNMV": "por acuerdo de la CNMV",
             "a petición de la sociedad": "a petición de la propia sociedad", "otros motivos": "por otros motivos"}
    partes = [f"{n} {frase[k]}" for k, n in mot.items()]
    if res["excluidas_sin_motivo"]:
        partes.append(f"{res['excluidas_sin_motivo']} con el motivo por confirmar")
    sin = res["anios_sin_salidas"]
    firds_txt = (f'ESMA, <a href="{FIRDS_WEB}">FIRDS</a> (admisión a negociación en la Bolsa de Madrid, consultado el {_f(consultado)})'
                 if firds else "ESMA, FIRDS (sin consultar en esta pasada)")
    return f"""<!-- salidas_bolsa:inicio {marca} -->
<div class="sb-salidas">
<style>.sb-salidas{{font-size:1rem;line-height:1.5}}.sb-salidas .sb-tabla{{overflow-x:auto;margin:1em 0}}.sb-salidas table{{border-collapse:collapse;width:100%;font-size:.88rem}}.sb-salidas th,.sb-salidas td{{text-align:left;padding:6px 8px;border-bottom:1px solid #e1e5ea;vertical-align:top}}.sb-salidas th{{background:#f5f7fa;white-space:nowrap}}.sb-salidas .sb-n{{text-align:right;white-space:nowrap}}.sb-salidas .sb-hoy{{color:#5b6675;font-size:.82rem}}.sb-salidas .sb-si{{color:#1b6e3a;font-weight:600}}.sb-salidas .sb-nota{{color:#5b6675;font-size:.85rem}}</style>
<p><strong>{res['salidas']} empresas</strong> han salido a la bolsa española con una oferta pública de acciones desde 2000. <strong>{res['admitidas']}</strong> siguen cotizando y <strong>{res['excluidas']}</strong> ya no: {_lista(partes)}.</p>
<p>{"Los años con más salidas fueron " + _lista(res['anios_max']) + f", con {res['maximo']} cada uno" if len(res['anios_max']) > 1 else f"El año con más salidas fue {res['anios_max'][0]}, con {res['maximo']}"}.{" No hubo ninguna en " + _lista(sin) + "." if sin else ""}</p>
<div class="sb-tabla"><table>
<thead><tr><th>Año</th><th>Empresa</th><th>Primera sesión</th><th>Oferta</th><th class="sb-n">Importe (M€)</th><th>Hoy</th></tr></thead>
<tbody>
{chr(10).join(filas_html)}
</tbody></table></div>
<p class="sb-nota">Solo cuentan las salidas al mercado principal con oferta pública de venta (OPV), de suscripción (OPS) o las dos; no las incorporaciones sin oferta (listings), las de BME Growth ni las cuotas participativas. El importe es el efectivo de la oferta que da la CNMV en su informe anual: según el caso incluye o no el green shoe y, en las ofertas internacionales, puede ser solo el tramo registrado en España. Cuando la CNMV no lo desglosa por empresa, el importe con asterisco es un cálculo propio con los comunicados de la oferta registrados en la CNMV (acciones colocadas por su precio, con el green shoe ejercido); «—», que no hay datos suficientes. La primera sesión es la fecha de inicio de negociación en la Bolsa de Madrid que registra FIRDS o, si FIRDS no la tiene, la fecha en que la CNMV registró la admisión de las acciones, que de 2002 a 2018 coincide con la de FIRDS en las 13 salidas que tienen las dos; «—», que falta confirmarla. El motivo de exclusión es el que da la CNMV.</p>
<p>Descargar los datos: el registro completo, con la fuente de cada dato, en <a href="{PAGES}datos/salidas.csv">CSV</a>; las admisiones recientes en la Bolsa de Madrid que no cuentan como salida con oferta, con el motivo, en <a href="{PAGES}datos/descartes.csv">otro CSV</a>, y todo junto en la <a href="{PAGES}">página de datos</a>. Se pueden reutilizar citando la fuente: El Especulador, con datos de la CNMV y de ESMA.</p>
<p class="has-small-font-size">Fuentes: CNMV, informes anuales sobre los mercados de valores 2000-2025 (anexos de ofertas públicas y de sociedades excluidas de cotización), registro de folletos de admisión y hechos relevantes; {firds_txt}. Elaboración: El Especulador; la información de los registros de ESMA se ha transformado y ESMA no respalda esta publicación. Datos actualizados el {_f(fecha_pub)}. Contenido informativo; no es una recomendación de inversión.</p>
</div>
<!-- salidas_bolsa:fin -->"""


# --------------------------------------------------------------------------- escritura
def _atomico(ruta: Path, texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ruta.parent, prefix=f".{ruta.name}.")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write(texto)
    # mkstemp crea el fichero con permisos 600 y nginx no podría servirlo: legible para todos, como los demás colectores.
    os.chmod(tmp, 0o644)
    os.replace(tmp, ruta)


def _publicado(ruta: Path, texto: str) -> bool:
    """¿El fichero publicado dice ya exactamente esto? Si no existe o no se puede leer, no."""
    try:
        return ruta.read_text(encoding="utf-8") == texto
    except (OSError, ValueError):
        return False


def csv_descartes(texto: str) -> str:
    """descartes.csv para los datos abiertos: isin, nombre y motivo, ordenado por nombre (ya validado por leer_descartes)."""
    leer_descartes(texto)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["isin", "nombre", "motivo"])
    for f in sorted(csv.DictReader(io.StringIO(texto)), key=lambda f: (f.get("nombre") or "").lower()):
        w.writerow([f["isin"], f.get("nombre") or "", f["motivo"]])
    return buf.getvalue()


def csv_salidas(filas: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CAMPOS + ["motivo_exclusion_corto"], lineterminator="\n")
    w.writeheader()
    for f in filas:
        w.writerow({**f, "motivo_exclusion_corto": motivo_corto(f["motivo_exclusion"]) if f["motivo_exclusion"] else ""})
    return buf.getvalue()


def escribir(filas: list[dict], res: dict, problemas: list[str], nuevas: list[dict] | None, firds: bool, hoy: date,
             salida: Path, forzar: bool = False, descartes_txt: str = "isin,nombre,motivo\n") -> bool:
    dd = salida / "datos"
    previo = dd / "ultima.json"
    try:
        antes = json.loads(previo.read_text(encoding="utf-8")) if previo.exists() else {}
    except ValueError:
        antes = {}
    nueva = huella(filas)
    cambia = antes.get("huella") != nueva
    completos = all((salida / p).exists() for p in ("fragmento-wp.html", "index.html", "datos/salidas.csv", "datos/descartes.csv"))
    fecha_pub = hoy.isoformat() if cambia else antes.get("fecha_publicacion", hoy.isoformat())
    consultado = hoy.isoformat() if firds else antes.get("consultado", "")
    altas = hoy.isoformat() if nuevas is not None else antes.get("altas_consultadas")
    # La página dice «consultado el …» junto a la columna «Hoy»: si la fecha de la consulta a FIRDS avanza, el fragmento
    # se reescribe aunque no cambie ninguna salida. Hasta la 1.3.0 se quedaba con la fecha del último cambio (el
    # 30/12/2026 el borrador decía «consultado el 23/12/2026» con FIRDS consultado esa misma mañana).
    otra_consulta = bool(consultado) and consultado != antes.get("consultado")
    _atomico(previo, json.dumps({
        "version": VERSION, "huella": nueva, "fecha_publicacion": fecha_pub, "consultado": consultado,
        "comprobado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "firds_consultado": firds,
        "altas_consultadas": altas, "resumen": res, "problemas": problemas, "nuevas_en_xmad": nuevas,
        "fuente": "CNMV, informes anuales sobre los mercados de valores 2000-2025; ESMA, FIRDS (registers.esma.europa.eu)",
        "condiciones": "CNMV: reutilización citando la fuente (aviso legal). ESMA: reproducción autorizada citando la fuente; "
                       "información transformada, sin respaldo de ESMA (aviso legal de los registros). Elaboración de El "
                       "Especulador. Contenido informativo; no es asesoramiento financiero.",
        "pagina": PAGINA_WP,
        "datos_abiertos": PAGES,
    }, ensure_ascii=False, indent=1))
    desc_pub = csv_descartes(descartes_txt)
    if not cambia and not forzar and completos and not otra_consulta:
        # Los descartes no entran en la huella: al curar uno, su CSV público se actualiza aunque lo demás no cambie.
        if not _publicado(dd / "descartes.csv", desc_pub):
            _atomico(dd / "descartes.csv", desc_pub)
        return False
    _atomico(dd / "salidas.csv", csv_salidas(filas))
    _atomico(dd / "descartes.csv", desc_pub)
    frag = fragmento(filas, res, nueva, fecha_pub, consultado, bool(consultado))
    assert "$" not in frag and frag.count("<!-- salidas_bolsa:inicio") == 1 and frag.count("<!-- salidas_bolsa:fin -->") == 1
    _atomico(salida / "fragmento-wp.html", frag)
    cuerpo = frag.split("\n", 1)[1].rsplit("\n", 1)[0]
    _atomico(salida / "index.html", f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Salidas a bolsa en España desde 2000 | El Especulador</title>
<meta name="description" content="Qué empresas han salido a la bolsa española con una oferta pública desde 2000, cuánto colocaron y cuáles siguen cotizando hoy, según la CNMV y ESMA.">
<style>body{{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1d2733;max-width:1000px;margin:0 auto;padding:16px}}a{{color:#1f4e8c}}.has-small-font-size{{color:#5b6675;font-size:.85rem}}</style>
</head><body>
<h1>Salidas a bolsa en España desde 2000</h1>
{cuerpo}
<p class="has-small-font-size">Página de datos de <a href="{PAGINA_WP}">El Especulador</a> · <a href="datos/salidas.csv">salidas.csv</a> · <a href="datos/descartes.csv">descartes.csv</a> · <a href="datos/ultima.json">ultima.json</a></p>
</body></html>
""")
    return True


def ultimas_altas(salida: Path) -> date | None:
    """Fecha de la última búsqueda de altas nuevas que FIRDS contestó, según la salida anterior; None si no consta."""
    try:
        return date.fromisoformat(json.loads((salida / "datos" / "ultima.json").read_text(encoding="utf-8"))["altas_consultadas"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


# --------------------------------------------------------------------------- principal
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--salida", required=True, type=Path)
    ap.add_argument("--sin-red", action="store_true", help="no consulta FIRDS (pruebas y ensayos)")
    ap.add_argument("--hoy", type=date.fromisoformat, default=None)
    ap.add_argument("--forzar", action="store_true")
    ap.add_argument("--registro", type=Path, default=REGISTRO)
    ap.add_argument("--descartes", type=Path, default=DESCARTES)
    a = ap.parse_args(argv)
    hoy = a.hoy or datetime.now(timezone.utc).date()
    try:
        filas = leer_registro(a.registro.read_text(encoding="utf-8"), hoy)
        descartes_txt = a.descartes.read_text(encoding="utf-8") if a.descartes.exists() else "isin,nombre,motivo\n"
        descartes = leer_descartes(descartes_txt)
    except (OSError, DatosRaros) as ex:
        print(f"ERROR  registro: {ex}")
        return 2
    estados = nuevas = None
    sin_altas, altas_caducadas = None, False
    if not a.sin_red:
        with requests.Session() as s:
            try:
                estados = estado_firds(s, [f["isin"] for f in filas if f["estado"] == "admitida"])
            except ConnectionError as ex:
                print(f"ERROR  {ex}")
                return 2
            # La búsqueda de altas nuevas solo sirve para curar el registro: si FIRDS no la contesta, la página se
            # escribe igual (el estado de cada salida ya está comprobado). Termina con código 1, para avisar, solo si
            # la última búsqueda buena tiene más de DIAS_SIN_ALTAS días o no consta ninguna.
            try:
                nuevas = nuevas_firds(s, min(hoy - timedelta(days=DIAS_NUEVAS), date(hoy.year, 1, 1)), hoy)
            except ConnectionError as ex:
                ultima = ultimas_altas(a.salida)
                dias = (hoy - ultima).days if ultima else None
                sin_altas = (f"FIRDS no ha contestado a la búsqueda de altas nuevas ({ex}); "
                             + (f"la última buena es del {ultima.isoformat()}, hace {dias} días" if ultima else "no consta ninguna búsqueda buena")
                             + "; se comprueba en la pasada siguiente")
                altas_caducadas = dias is None or dias > DIAS_SIN_ALTAS or dias < 0
    problemas = revisar(filas, estados, nuevas, descartes)
    res = resumen(filas, hoy)
    cambio = escribir(filas, res, problemas, nuevas, not a.sin_red, hoy, a.salida, a.forzar, descartes_txt)
    print(f"salidas_bolsa {VERSION}: {res['salidas']} salidas, {res['admitidas']} admitidas, {res['excluidas']} excluidas; "
          f"{'salidas reescritas' if cambio else 'sin cambios'}; FIRDS {'consultado' if estados is not None else 'sin consultar'}.")
    for p in problemas:
        print(f"CURAR  {p}")
    if sin_altas:
        print(f"AVISO  {sin_altas}")
    return 1 if problemas or (sin_altas and altas_caducadas) else 0


if __name__ == "__main__":
    sys.exit(main())
