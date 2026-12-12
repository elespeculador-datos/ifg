"""Registro oficial de la SEC para las fichas de EE. UU. (colector `sec`, 09/12/2026).

Qué responde: ¿qué ha comunicado oficialmente esta empresa estadounidense en los últimos doce meses? Es el mismo
bloque «Registro oficial» que las fichas del IBEX 35 sacan de la CNMV (`cnmv` y `empresas`), para las 31 fichas de
EE. UU. del encargo de las fichas v2 (Tecnología → Marketing, 07/12/2026). Las del DAX no tienen equivalente aquí:
la SEC solo cubre emisores registrados en EE. UU.

Fuente: SEC, EDGAR, interfaz de datos `https://data.sec.gov/submissions/CIK##########.json` (información pública del
Gobierno de EE. UU.; licencia verificada el 21/11/2026). Normas de acceso justo de la SEC: como mucho 10 peticiones por
segundo y un User-Agent que identifique a quien pide, con un correo de contacto. El correo va en el entorno del
servidor (`ESPEC_CONTACTO`, el mismo que usa `agenda`), nunca en el código. Una pasada hace 31 peticiones (32 con la
CIK anterior de Exxon), con un quinto de segundo entre una y otra.

Qué entra (lista cerrada, `FORMULARIOS`): los informes de la propia empresa.
  10-K y 10-Q (y sus enmiendas): informe anual y trimestral.
  8-K, 8-K/A y 8-K12B: hechos relevantes, con los apartados («items») que declara la empresa, traducidos.
  DEF 14A: convocatoria de la junta.
  SC TO-I (oferta de la sociedad sobre sus propios valores) y SC TO-T (documentación de una OPA, como oferente o
  como sociedad objetivo), con sus enmiendas.
  NT 10-K y NT 10-Q: aviso de que un informe periódico llega tarde.
Qué no entra, por diseño: los formularios 3, 4, 5 y 144 (operaciones de consejeros y directivos, con sus nombres) y
los 13D y 13G (participaciones, que pueden ser de personas físicas). Regla de Datos y de Legal: sin nombres de
personas físicas. El título de cada entrada lo escribe este colector a partir del tipo de formulario y de sus
apartados; no copia texto libre de la SEC.

Clave de cada empresa: su CIK de la SEC (sin ISIN: el de EE. UU. lleva el CUSIP, con licencia propia). Lista en
`sec/empresas.csv`. `cik_anteriores` = «CIK:AAAA-MM-DD»: hasta esa fecha (sin incluirla) el registro sale de esa
CIK. Exxon Mobil pasó a tener una sociedad holding con CIK nueva el 01/07/2026 (formulario 8-K12B); la sociedad
antigua siguió presentando algunos informes (el 10-Q del 03/08/2026 lo presentaron las dos), así que de la antigua
solo se toma lo anterior a esa fecha.

Salida en --salida (en el servidor, $ESPEC_DATOS_DIR/sec/):
  empresas/<CIK>.json   registro de doce meses de cada empresa (contrato 1.0, ver LEEME.md)
  empresas/<CIK>.html   el mismo registro en HTML, entre <!-- sec-ficha:inicio HUELLA --> y <!-- sec-ficha:fin -->
  indice.json           lista de empresas con su huella, recuento y última entrada
  datos/ultima.json     estado de la pasada (huella global, fallos, fuente y licencia)
  index.html            página propia con el resumen

Si una empresa falla (red, SEC), conserva su último dato bueno con `estado` «anterior» y la pasada termina con
código 1 (incidencia `sec-fallido`, que se cierra sola con la siguiente pasada buena). Si la respuesta de la SEC no
tiene la forma conocida, o fallan todas, código 2 y no se escribe nada nuevo.

Uso: python3 sec/sec.py --salida <carpeta> [--fecha AAAA-MM-DD] [--local <carpeta con CIK##########.json>]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

VERSION = "1.0.0"
CONTRATO = "1.0"
DIAS = 365
PAUSA = 0.2                      # segundos entre peticiones: 5 por segundo, la mitad del máximo de la SEC
INTENTOS = 3
MADRID = ZoneInfo("Europe/Madrid")
AQUI = Path(__file__).resolve().parent

FUENTE = ("SEC (Comisión de Bolsa y Valores de EE. UU.), EDGAR: formularios presentados por la empresa. "
          "Selección y traducción de los tipos de formulario: El Especulador.")
LICENCIA = ("Información pública de la SEC. Sin respaldo de la SEC. Acceso según sus normas de acceso justo "
            "(como mucho 10 peticiones por segundo, con identificación).")

# Formularios que entran: tipo -> (etiqueta, grupo). Lista cerrada: lo que no está, no sale.
FORMULARIOS = {
    "10-K": ("Informe anual", "resultados"),
    "10-K/A": ("Informe anual (corrección)", "resultados"),
    "10-Q": ("Informe trimestral", "resultados"),
    "10-Q/A": ("Informe trimestral (corrección)", "resultados"),
    "8-K": ("Hecho relevante", None),
    "8-K/A": ("Hecho relevante (corrección)", None),
    "8-K12B": ("Hecho relevante (sucesión de emisor)", None),
    "DEF 14A": ("Convocatoria de la junta de accionistas", "junta"),
    "SC TO-I": ("Oferta de la sociedad sobre sus propios valores", "capital"),
    "SC TO-I/A": ("Oferta de la sociedad sobre sus propios valores (modificación)", "capital"),
    "SC TO-T": ("Documentación de una oferta pública de adquisición", "operaciones"),
    "SC TO-T/A": ("Documentación de una oferta pública de adquisición (modificación)", "operaciones"),
    "NT 10-K": ("Aviso de retraso del informe anual", "resultados"),
    "NT 10-Q": ("Aviso de retraso del informe trimestral", "resultados"),
}
# Fuera a propósito: 25-NSE (lo presenta la bolsa; los cinco de 2026 comprobados el 09/12 daban de baja bonos que
# vencían, no las acciones; una exclusión real de las acciones llega también como 8-K, apartado 3.01), 424B y FWP (folletos de emisiones; JPMorgan presenta más de 20.000 al año),
# S-8, 11-K, SD, ARS y DEFA14A.
# Nunca, aunque alguien los añada arriba por error: llevan nombres de personas físicas.
PROHIBIDOS = {"3", "3/A", "4", "4/A", "5", "5/A", "144", "144/A", "SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A",
              "SCHEDULE 13D", "SCHEDULE 13D/A", "SCHEDULE 13G", "SCHEDULE 13G/A"}

# Apartados de un 8-K (Form 8-K, General Instructions B y C) -> (etiqueta, grupo). 9.01 solo adjunta anexos.
ITEMS = {
    "1.01": ("acuerdo relevante", "operaciones"),
    "1.02": ("fin de un acuerdo relevante", "operaciones"),
    "1.03": ("concurso de acreedores", "operaciones"),
    "1.04": ("seguridad en minas", "otros"),
    "1.05": ("incidente de ciberseguridad", "otros"),
    "2.01": ("compra o venta de activos", "operaciones"),
    "2.02": ("resultados", "resultados"),
    "2.03": ("nueva deuda u obligación", "deuda"),
    "2.04": ("vencimiento anticipado de deuda", "deuda"),
    "2.05": ("costes de reestructuración o salida de un negocio", "operaciones"),
    "2.06": ("deterioro de activos", "resultados"),
    "3.01": ("aviso de exclusión o cambio de mercado", "capital"),
    "3.02": ("venta de acciones no registrada", "capital"),
    "3.03": ("cambio en los derechos de los accionistas", "capital"),
    "4.01": ("cambio de auditor", "otros"),
    "4.02": ("cuentas anteriores que dejan de ser fiables", "resultados"),
    "5.01": ("cambio de control", "operaciones"),
    "5.02": ("cambios en el consejo o la dirección", "direccion"),
    "5.03": ("cambio de estatutos o de ejercicio fiscal", "capital"),
    "5.04": ("suspensión de los planes de pensiones de empleados", "otros"),
    "5.05": ("cambio del código ético", "otros"),
    "5.06": ("cambio de estatus de sociedad instrumental", "otros"),
    "5.07": ("votaciones de la junta", "junta"),
    "5.08": ("propuesta de consejeros por accionistas", "junta"),
    "6.01": ("información sobre titulizaciones", "otros"),
    "6.02": ("cambio de administrador o fiduciario", "otros"),
    "6.03": ("cambio en mejoras crediticias", "otros"),
    "6.04": ("incumplimiento de distribución", "otros"),
    "6.05": ("cumplimiento de valores", "otros"),
    "7.01": ("información difundida al mercado", "otros"),
    "8.01": ("otros hechos", "otros"),
    "9.01": ("estados financieros y anexos", "otros"),
}
# Si un 8-K declara varios apartados, su grupo es el del primero de esta lista que aparezca.
PRIORIDAD = ["resultados", "operaciones", "capital", "deuda", "direccion", "junta", "otros"]
GRUPOS = {"resultados": "Resultados", "operaciones": "Operaciones corporativas",
          "capital": "Capital y estatutos", "deuda": "Deuda", "direccion": "Consejo y dirección",
          "junta": "Junta de accionistas", "otros": "Otros"}
CAMPOS = ("accessionNumber", "filingDate", "reportDate", "form", "items", "primaryDocument")


class DatosRaros(Exception):
    """La SEC ha devuelto algo con una forma que no conocemos."""


def ua() -> dict:
    contacto = os.environ.get("ESPEC_CONTACTO", "").strip()
    return {"User-Agent": "ElEspeculadorDatos/" + VERSION + " (+https://elespeculador.com"
            + (f"; {contacto}" if contacto else "") + ")", "Accept": "application/json"}


def leer_empresas(ruta: Path = AQUI / "empresas.csv") -> list[dict]:
    filas = []
    for r in csv.DictReader(ruta.open(encoding="utf-8")):
        anteriores = []
        for trozo in filter(None, (r.get("cik_anteriores") or "").split(";")):
            cik, hasta = trozo.split(":")
            anteriores.append((int(cik), date.fromisoformat(hasta)))
        filas.append({"ticker": r["ticker"], "cik": int(r["cik"]), "nombre": r["nombre"], "anteriores": anteriores})
    ciks = [f["cik"] for f in filas]
    if len(ciks) != len(set(ciks)):
        raise ValueError("CIK repetida en sec/empresas.csv")
    return filas


# ------------------------------------------------------------------ lectura

def _pedir_url(url: str, dormir=time.sleep) -> dict:
    import requests
    ultimo = None
    for i in range(INTENTOS):
        dormir(PAUSA if i == 0 else 2 * i)
        try:
            r = requests.get(url, headers=ua(), timeout=60)
            if r.status_code == 200:
                return r.json()
            ultimo = f"HTTP {r.status_code}"
            if r.status_code in (403, 404):
                break
        except Exception as e:  # red o JSON roto: se reintenta
            ultimo = type(e).__name__
    raise ConnectionError(f"{url}: {ultimo}")


def pedidor(local: Path | None):
    """Devuelve una función nombre_de_fichero -> dict (de la SEC o de una carpeta local, para las pruebas)."""
    if local:
        def leer(nombre: str) -> dict:
            ruta = local / nombre
            if not ruta.exists():
                raise ConnectionError(f"{nombre}: no está en {local}")
            return json.loads(ruta.read_text(encoding="utf-8"))
        return leer
    return lambda nombre: _pedir_url("https://data.sec.gov/submissions/" + nombre)


def _bloque(b: dict) -> list[dict]:
    """Convierte un bloque de columnas de la SEC (listas paralelas) en filas."""
    if not isinstance(b, dict) or not all(isinstance(b.get(k), list) for k in ("accessionNumber", "filingDate", "form")):
        raise DatosRaros("bloque de formularios sin las columnas conocidas")
    n = len(b["accessionNumber"])
    if any(len(b.get(k) or [""] * n) != n for k in CAMPOS):
        raise DatosRaros("columnas de distinto largo")
    return [{k: (b.get(k) or [""] * n)[i] or "" for k in CAMPOS} for i in range(n)]


def formularios_cik(cik: int, desde: date, pedir) -> list[dict]:
    """Formularios de una CIK presentados desde `desde`, de la lista reciente y, si no llega, de las páginas antiguas."""
    d = pedir(f"CIK{cik:010d}.json")
    if not isinstance(d, dict) or "filings" not in d or "recent" not in d["filings"]:
        raise DatosRaros(f"CIK {cik}: respuesta sin 'filings.recent'")
    filas = _bloque(d["filings"]["recent"])
    mas_antiguo = min((f["filingDate"] for f in filas), default="9999-99-99")
    if mas_antiguo > desde.isoformat():
        for pagina in d["filings"].get("files") or []:
            if (pagina.get("filingTo") or "") >= desde.isoformat():
                filas += _bloque(pedir(pagina["name"]))
    return [f for f in filas if f["filingDate"] >= desde.isoformat()]


# ------------------------------------------------------------------ cálculo

def enlace(cik: int, acc: str, doc: str) -> str:
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/"
    return base + doc if doc else base + acc + "-index.htm"


def _fecha_es(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if len(iso) == 10 else ""


def entrada(f: dict, cik: int) -> dict | None:
    """Una fila de la SEC -> entrada del registro, o None si su formulario no entra."""
    forma = f["form"].strip()
    if forma in PROHIBIDOS or forma not in FORMULARIOS:
        return None
    etiqueta, grupo = FORMULARIOS[forma]
    items = [i.strip() for i in (f.get("items") or "").split(",") if i.strip()]
    if forma.startswith("8-K"):
        conocidos = [i for i in items if i in ITEMS]
        visibles = [i for i in conocidos if i != "9.01"] or conocidos
        grupos = {ITEMS[i][1] for i in visibles} or {"otros"}
        grupo = next(g for g in PRIORIDAD if g in grupos)
        titulo = etiqueta + (": " + "; ".join(ITEMS[i][0] for i in visibles) if visibles else "")
    else:
        titulo = etiqueta
        periodo = f.get("reportDate") or ""
        if forma.startswith(("10-K", "10-Q")) and len(periodo) == 10:
            titulo += (", ejercicio cerrado el " if forma.startswith("10-K") else ", trimestre cerrado el ") + _fecha_es(periodo)
    return {"fecha": f["filingDate"], "formulario": forma, "titulo": titulo, "grupo": grupo, "items": items,
            "accesion": f["accessionNumber"], "cik": cik, "enlace": enlace(cik, f["accessionNumber"], f.get("primaryDocument", ""))}


def registro(emp: dict, hoy: date, pedir) -> list[dict]:
    desde = hoy - timedelta(days=DIAS)
    filas = [(emp["cik"], f) for f in formularios_cik(emp["cik"], desde, pedir)]
    for cik, hasta in emp["anteriores"]:
        filas += [(cik, f) for f in formularios_cik(cik, desde, pedir) if f["filingDate"] < hasta.isoformat()]
    vistas, salida = set(), []
    for cik, f in filas:
        if f["accessionNumber"] in vistas or f["filingDate"] > hoy.isoformat():
            continue
        e = entrada(f, cik)
        if e:
            vistas.add(f["accessionNumber"])
            salida.append(e)
    return sorted(salida, key=lambda e: (e["fecha"], e["accesion"]), reverse=True)


def huella(entradas: list[dict]) -> str:
    base = json.dumps([[e["fecha"], e["formulario"], e["accesion"], e["titulo"], e["grupo"]] for e in entradas],
                      ensure_ascii=False)
    return hashlib.sha256((VERSION + base).encode()).hexdigest()[:12]


# ------------------------------------------------------------------ salida

def html_ficha(emp: dict, ficha: dict) -> str:
    e = html.escape
    filas = "".join(
        f"<li><span class='fecha'>{_fecha_es(x['fecha'])}</span> · <span class='grupo'>{e(GRUPOS[x['grupo']])}</span> · "
        f"<a href='{e(x['enlace'])}' rel='nofollow noopener' target='_blank'>{e(x['titulo'])}</a> "
        f"<span class='form'>({e(x['formulario'])})</span></li>" for x in ficha["registro_oficial"])
    cuerpo = (f"<ul class='espec-sec'>{filas}</ul>" if filas
              else "<p>Sin formularios de los tipos seleccionados en los últimos doce meses.</p>")
    return (f"<!-- sec-ficha:inicio {ficha['huella']} -->\n<div class='espec-sec-ficha' data-cik='{emp['cik']}'>"
            f"{cuerpo}<p class='espec-sec-fuente'>Fuente: {e(FUENTE)} Últimos doce meses; datos a "
            f"{_fecha_es(ficha['actualizado'][:10])}.</p></div>\n<!-- sec-ficha:fin -->\n")


def _atomico(ruta: Path, texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name("." + ruta.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, ruta)


def pasada(salida: Path, hoy: date, pedir, empresas: list[dict] | None = None, ahora: datetime | None = None) -> int:
    empresas = empresas if empresas is not None else leer_empresas()
    ahora = ahora or datetime.now(MADRID)
    marca = ahora.strftime("%Y-%m-%dT%H:%M")
    fichas, fallos = {}, []
    for emp in empresas:
        try:
            fichas[emp["cik"]] = registro(emp, hoy, pedir)
        except DatosRaros:
            raise
        except Exception as ex:  # red, SEC: se conserva el último dato bueno
            fallos.append({"ticker": emp["ticker"], "cik": emp["cik"], "error": str(ex)[:200]})
    if empresas and len(fallos) == len(empresas):
        raise ConnectionError("la SEC no ha respondido para ninguna empresa")

    indice = []
    for emp in empresas:
        ruta = salida / "empresas" / f"{emp['cik']}.json"
        if emp["cik"] in fichas:
            ents = fichas[emp["cik"]]
            ficha = {"contrato": CONTRATO, "version": VERSION, "cik": emp["cik"], "ticker": emp["ticker"],
                     "nombre": emp["nombre"], "actualizado": marca, "estado": "al_dia",
                     "ventana_desde": (hoy - timedelta(days=DIAS)).isoformat(), "huella": huella(ents),
                     "registro_oficial": ents, "fuente": FUENTE, "licencia": LICENCIA}
            antes = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
            if antes.get("huella") == ficha["huella"] and antes.get("estado") == "al_dia":
                ficha["actualizado"] = antes.get("actualizado", marca)   # sin datos nuevos, la ficha no cambia
            if antes != ficha:
                _atomico(ruta, json.dumps(ficha, ensure_ascii=False, indent=1) + "\n")
                _atomico(ruta.with_suffix(".html"), html_ficha(emp, ficha))
        elif ruta.exists():
            ficha = json.loads(ruta.read_text(encoding="utf-8"))
            if ficha.get("estado") != "anterior":
                ficha["estado"] = "anterior"
                _atomico(ruta, json.dumps(ficha, ensure_ascii=False, indent=1) + "\n")
        else:
            continue
        ents = ficha["registro_oficial"]
        indice.append({"cik": emp["cik"], "ticker": emp["ticker"], "nombre": emp["nombre"], "estado": ficha["estado"],
                       "huella": ficha["huella"], "n": len(ents), "ultima": ents[0]["fecha"] if ents else None,
                       "json": f"empresas/{emp['cik']}.json", "html": f"empresas/{emp['cik']}.html"})

    global_ = hashlib.sha256("".join(x["huella"] for x in indice).encode()).hexdigest()[:12]
    _atomico(salida / "indice.json", json.dumps({"contrato": CONTRATO, "version": VERSION, "actualizado": marca,
                                                  "huella": global_, "empresas": indice}, ensure_ascii=False, indent=1) + "\n")
    _atomico(salida / "datos" / "ultima.json", json.dumps({
        "actualizado": marca, "version": VERSION, "huella": global_, "empresas": len(indice), "fallos": fallos,
        "ventana_dias": DIAS, "formularios": sorted(FORMULARIOS), "fuente": FUENTE, "licencia": LICENCIA},
        ensure_ascii=False, indent=1) + "\n")
    e = html.escape
    tabla = "".join(f"<tr><td>{e(x['nombre'])}</td><td>{e(x['ticker'])}</td><td class='n'>{x['n']}</td>"
                    f"<td>{_fecha_es(x['ultima'] or '')}</td><td>{e(x['estado'])}</td>"
                    f"<td><a href='{e(x['json'])}'>JSON</a> · <a href='{e(x['html'])}'>HTML</a></td></tr>" for x in indice)
    _atomico(salida / "index.html", "<!doctype html><meta charset='utf-8'><title>Registro oficial SEC</title>"
             "<h1>Registro oficial de la SEC: fichas de EE. UU.</h1>"
             f"<p>Formularios de los últimos doce meses. Actualizado: {e(marca)}. {e(FUENTE)} {e(LICENCIA)}</p>"
             "<table><tr><th>Empresa</th><th>Ticker</th><th>Formularios</th><th>Último</th><th>Estado</th><th></th></tr>"
             f"{tabla}</table>\n")
    if fallos:
        print(f"::warning::{len(fallos)} empresas sin respuesta de la SEC; conservan su último dato bueno: "
              + ", ".join(f["ticker"] for f in fallos))
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--salida", required=True, type=Path)
    ap.add_argument("--fecha", type=date.fromisoformat)
    ap.add_argument("--local", type=Path, help="carpeta con CIK##########.json (pruebas)")
    a = ap.parse_args()
    hoy = a.fecha or datetime.now(MADRID).date()
    if not a.local and not os.environ.get("ESPEC_CONTACTO"):
        print("AVISO  sin ESPEC_CONTACTO: la SEC pide un correo de contacto en el User-Agent")
    try:
        codigo = pasada(a.salida, hoy, pedidor(a.local))
    except DatosRaros as ex:
        print(f"ERROR  la SEC ha cambiado la forma de sus datos: {ex}. No se escribe nada.")
        return 2
    except ConnectionError as ex:
        print(f"ERROR  {ex}. No se escribe nada.")
        return 2
    print(f"sec {VERSION}: correcto" if codigo == 0 else f"sec {VERSION}: con fallos (código {codigo})")
    return codigo


if __name__ == "__main__":
    sys.exit(main())
