"""Tarjetas: un fichero común para los objetos visibles de elespeculador.com.

Por cada indicador listo deja la cifra, la lectura, una serie corta para dibujar, la fuente y la fecha, siempre con los
mismos campos (contrato 1.0). Así la web pinta doce tarjetas con una sola plantilla y no recalcula nada: lo que enseña la
tarjeta es lo que publica la página del indicador.

No descarga nada ni toca las salidas de los demás colectores: las lee en su carpeta de datos. Salida en --salida (en el
servidor, $ESPEC_DATOS_DIR/tarjetas/):
  datos/<id>.json     una tarjeta
  datos/ultima.json   todas, más los fallos de la pasada

Reglas:
  - Si a una tarjeta le falta un dato, si su serie no acaba en su cifra o si algo no tiene la forma esperada, esa tarjeta no
    se rehace: queda la anterior, la pasada termina con código 1 y se abre la incidencia tarjetas-fallido. Las demás salen.
  - `valida_hasta`: pasado ese día la web no la enseña. Una tarjeta caducada también termina con código 1: su colector se
    ha parado sin avisar.
  - Ninguna tarjeta nombra empresas ni tenedores, y ninguna lleva señal, pronóstico propio ni recomendación (`revisar`).
  - El color solo sale donde hay regla: percentil (verde hasta 50, ámbar hasta 90, rojo desde 90) o el signo del ahorro real.

Uso: python3 tarjetas/tarjetas.py --salida <carpeta> [--datos <carpeta de datos>] [--fecha AAAA-MM-DD]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

VERSION = "1.0.0"
CONTRATO = "1.0"
WEB = "https://elespeculador.com/"
AVISO = "Contenido informativo y educativo. No constituye asesoramiento financiero ni recomendación de inversión."
NB = "\u00a0"   # espacio que no se parte: entre la cifra y su unidad
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MESES_EJE = ["ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.", "sept.", "oct.", "nov.", "dic."]
TRIMESTRES = {"1": "primer", "2": "segundo", "3": "tercer", "4": "cuarto"}
# Tramos de percentil de `estres` y `morosidad` -> texto y color de la etiqueta.
TRAMOS = {"bajo": ("Nivel bajo", "verde"), "habitual": ("Nivel habitual", "verde"), "por encima de lo habitual": ("Sobre lo habitual", "ambar"),
          "alto": ("Nivel alto", "ambar"), "muy alto": ("Nivel muy alto", "rojo")}
DIAS_SEMANA_COMPLETA = 12     # recompras: la semana se enseña desde 12 días después de su lunes (medido el 27/12/2026, ver LEEME)
SEMANAS_RECOMPRAS = 26
MATERIAS = [("088691", "oro", "Oro"), ("084691", "plata", "Plata"), ("067651", "petróleo WTI", "Petróleo"), ("023651", "gas natural", "Gas")]
CESTA = ["BRL", "MXN", "TRY"]

# Lo fijo de cada tarjeta. `margen`: días que vale desde la fecha del dato; mayor que el hueco normal entre dos datos de su fuente.
FICHAS = {
    "cortos": {"nombre": "Posiciones cortas", "pregunta": "¿Dónde apuestan a la baja los fondos?", "enlace": "posiciones-cortas-hoy/",
               "fuente_texto": "Fuente: CNMV; recuento de El Especulador", "margen": 10},
    "estres": {"nombre": "Estrés financiero", "pregunta": "¿Hay tensión en el sistema financiero?", "enlace": "estres-financiero-espana/",
               "fuente_texto": "Fuente: BCE (CISS); percentil de El Especulador", "margen": 21},
    "ahorro": {"nombre": "Ahorro real", "pregunta": "¿Gana o pierde mi dinero en el banco?", "enlace": "rentabilidad-real-del-ahorro/",
               "fuente_texto": "Fuente: BCE e INE; cálculo de El Especulador", "margen": 100},
    "bonos": {"nombre": "Obligación a 10 años", "pregunta": "¿Cuánto paga el Estado por endeudarse a diez años?", "enlace": "bonos-y-obligaciones-del-estado/",
              "fuente_texto": "Fuente: D. G. del Tesoro y Política Financiera", "margen": 105},
    "directivos": {"nombre": "Operaciones de directivos", "pregunta": "¿Compran o venden acciones de su propia empresa?", "enlace": "compras-y-ventas-de-directivos/",
                   "fuente_texto": "Fuente: CNMV; cálculo de El Especulador", "margen": 10},
    "divisas": {"nombre": "Divisas del IBEX", "pregunta": "¿Suben o bajan las divisas donde el IBEX gana dinero?", "enlace": "divisas-del-ibex/",
                "fuente_texto": "Fuente: BCE; cesta de El Especulador", "margen": 10},
    "recompras": {"nombre": "Recompras del IBEX 35", "pregunta": "¿Cuánto gastan en comprar sus propias acciones?", "enlace": "recompras-ibex-35/",
                  "fuente_texto": "Fuente: CNMV; importe estimado por El Especulador", "margen": 35},
    "cot": {"nombre": "Posición especulativa", "pregunta": "¿Cómo están los especuladores en materias primas?", "enlace": "posicionamiento-especulativo-cot/",
            "fuente_texto": "Fuente: CFTC (informe COT); cálculo de El Especulador", "margen": 21},
    "expectativas": {"nombre": "Inflación esperada", "pregunta": "¿Qué inflación esperan los hogares?", "enlace": "expectativas-de-los-hogares/",
                     "fuente_texto": "Fuente: BCE (encuesta CES) e INE", "margen": 100},
    "ciclo": {"nombre": "Reloj del ciclo", "pregunta": "¿En qué fase está la economía española?", "enlace": "reloj-del-ciclo-economico/",
              "fuente_texto": "Fuente: OCDE; meses en fase contados por El Especulador", "margen": 75},
    "nowcast": {"nombre": "PIB en tiempo real", "pregunta": "", "enlace": "pib-espana-tiempo-real/",
                "fuente_texto": "Origen de los datos: AIReF", "margen": 35},
    "morosidad": {"nombre": "Morosidad bancaria", "pregunta": "¿Cuánto crédito dudoso tiene la banca española?", "enlace": "morosidad-bancaria-espana/",
                  "fuente_texto": "Fuente: Elaboración propia con datos extraídos del sitio web del Banco de España (www.bde.es)", "margen": 125},
}
CAMPOS = ["contrato", "id", "nombre", "pregunta", "cifra", "valor", "decimales", "unidad", "unidad_corta", "estado", "lectura", "destacado",
          "nota", "grafico", "fecha_dato", "fecha_texto", "fuente_texto", "enlace", "aviso", "valida_hasta", "huella",
          "origen", "construida"]
LARGOS = {"nombre": 26, "pregunta": 60, "cifra": 8, "unidad": 32, "unidad_corta": 26, "lectura": 160, "nota": 130, "fecha_texto": 60, "fuente_texto": 95}
LARGO_ETIQUETA, LARGO_PIE = 18, 55   # etiqueta de estado y pie de las barras
# Ni señal, ni pronóstico propio, ni recomendación. Los textos salen de plantillas: esto avisa si una futura se sale.
VETADO = re.compile(r"recomend|oportunidad|señal|precio objetivo|infravalorad|sobrevalorad|garantiza|conviene|aprovech|deber[ií]a|inviert[ae]|"
                    r"\bbarat|\bstop\b|\b(subir|bajar|caer|crecer)[áa]n?\b", re.I)


class SinTarjeta(Exception):
    """Falta un dato o no tiene la forma esperada: mejor la tarjeta anterior que una cifra dudosa."""


# --------------------------------------------------------------------------- lectura de los demás colectores (solo lectura)
class Fuentes:
    def __init__(self, raiz: Path):
        self.raiz = Path(raiz)

    def json(self, colector: str) -> dict:
        ruta = self.raiz / colector / "datos" / "ultima.json"
        try:
            return json.loads(ruta.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise SinTarjeta(f"no existe {colector}/datos/ultima.json") from None
        except ValueError as e:
            raise SinTarjeta(f"{colector}/datos/ultima.json no se puede leer ({e})") from None

    def csv(self, colector: str, fichero: str) -> list[dict]:
        try:
            with (self.raiz / colector / "datos" / fichero).open(encoding="utf-8", newline="") as fh:
                return list(csv.DictReader(fh))
        except FileNotFoundError:
            raise SinTarjeta(f"no existe {colector}/datos/{fichero}") from None

    def pasada(self, colector: str) -> dict | None:
        """Fin y resultado de la última pasada del colector, si el servidor los ha dejado."""
        try:
            e = json.loads((self.raiz / "estado" / f"{colector}.json").read_text(encoding="utf-8"))
            return {"fin": e.get("fin"), "resultado": e.get("resultado")}
        except (FileNotFoundError, ValueError):
            return None


# --------------------------------------------------------------------------- números, fechas y frases
def _num(x, nombre: str, minimo: float, maximo: float) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise SinTarjeta(f"{nombre}: no es un número ({x!r})") from None
    if not math.isfinite(v) or not minimo <= v <= maximo:
        raise SinTarjeta(f"{nombre}: {v} fuera de lo esperado (de {minimo} a {maximo})")
    return v


def _fecha(x, nombre: str = "fecha") -> date:
    try:
        return date.fromisoformat(str(x)[:10])
    except ValueError:
        raise SinTarjeta(f"{nombre}: no es una fecha ({x!r})") from None


def _fin_de_mes(mes: str) -> date:
    d = _fecha(f"{mes}-01", "mes")
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def _meses_entre(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def _n(v: float, d: int = 1) -> str:
    """1234.5 -> «1.234,5»; el negativo lleva el signo menos y nunca hay un «−0,0»."""
    t = f"{abs(v):,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return ("−" if round(v, d) < 0 else "") + t


def _s(v: float, d: int = 1) -> str:
    return ("+" if round(v, d) > 0 else "") + _n(v, d)


def _dma(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _dia(d: date) -> str:
    return f"{d.day}{NB}de {MESES[d.month - 1]}"


def _mes(mes: str) -> str:
    return f"{MESES[int(mes[5:7]) - 1]} de {mes[:4]}"


def _eje(f: str) -> str:
    """Etiqueta del eje: «oct. 2026» para un mes, «18 dic. 2026» para un día."""
    t = f"{MESES_EJE[int(f[5:7]) - 1]}{NB}{f[:4]}"
    return t if len(f) == 7 else f"{int(f[8:10])}{NB}{t}"


def _rango(a: date, b: date) -> str:
    return f"del {a.day} al {_dia(b)}" if a.month == b.month else f"del {_dia(a)} al {_dia(b)}"


def _cuantos(n: int, uno: str, varios: str) -> str:
    return f"{n}{NB}{uno if n == 1 else varios}"


def _lista(xs: list[str]) -> str:
    if len(xs) < 2:
        return "".join(xs)
    y = "e" if re.match(r"h?[ií]", xs[-1], re.I) else "y"
    return f"{', '.join(xs[:-1])} {y} {xs[-1]}"


def _mayuscula(t: str) -> str:
    return t[:1].upper() + t[1:]


# --------------------------------------------------------------------------- gráficos
def linea(nombre: str, unidad: str, puntos: list[tuple[str, float]], decimales: int, cifra: float, tolerancia: float,
          referencia: tuple[float, str] | None = None) -> dict | None:
    """Serie corta de una tarjeta. El último punto tiene que ser la cifra: si no, el JSON y el CSV son de pasadas distintas."""
    fechas = [f for f, _ in puntos]
    if fechas != sorted(set(fechas)):
        raise SinTarjeta(f"{nombre}: fechas repetidas o desordenadas en la serie")
    if not puntos or abs(puntos[-1][1] - cifra) > tolerancia:
        raise SinTarjeta(f"{nombre}: la serie acaba en {puntos[-1][1] if puntos else 'nada'} y la cifra es {cifra}")
    if len(puntos) < 2:
        return None
    (f0, v0), (f1, v1) = puntos[0], puntos[-1]
    arriba, abajo = max(puntos, key=lambda p: p[1]), min(puntos, key=lambda p: p[1])
    return {"tipo": "linea", "nombre": nombre, "unidad": unidad, "decimales": decimales,
            "puntos": [[f, round(v, 4)] for f, v in puntos],
            "referencia": {"valor": referencia[0], "texto": referencia[1]} if referencia else None,
            "desde": _eje(f0), "hasta": _eje(f1),
            "descripcion": f"{nombre}. Empieza en {_n(v0, decimales)} ({_eje(f0)}) y acaba en {_n(v1, decimales)} ({_eje(f1)}). "
                           f"Máximo: {_n(arriba[1], decimales)} ({_eje(arriba[0])}). Mínimo: {_n(abajo[1], decimales)} ({_eje(abajo[0])})."}


def barras(nombre: str, unidad: str, filas: list[tuple[str, str, float]], decimales: int, hasta: str, maximo: float | None = None) -> dict | None:
    """Filas (texto, texto corto para móvil, valor). El nombre se ve debajo: es lo que dice qué miden las barras."""
    if not filas:
        return None
    return {"tipo": "barras", "nombre": nombre, "unidad": unidad, "decimales": decimales,
            "filas": [{"texto": t, "corto": k, "valor": round(v, 4)} for t, k, v in filas], "maximo": maximo, "hasta": _eje(hasta),
            "descripcion": f"{nombre}. " + "; ".join(f"{t}: {_n(v, decimales)}" for t, _, v in filas) + "."}


# --------------------------------------------------------------------------- una función por tarjeta
def cortos(f: Fuentes, hoy: date) -> dict:
    j = f.json("cortos")
    n, empresas = int(_num(j.get("posiciones"), "posiciones", 1, 5000)), int(_num(j.get("emisores"), "emisores", 1, 500))
    s = j.get("semana") or {}
    baja, sube = int(_num(s.get("bajadas"), "bajadas", 0, 5000)), int(_num(s.get("subidas"), "subidas", 0, 5000))
    entran, salen = len(s["entradas"]), len(s["salidas"])
    # Son movimientos, no posiciones: una misma posición puede cambiar varias veces en la semana.
    movimientos = f"{_cuantos(baja, 'recorte', 'recortes') if baja else 'ningún recorte'} y {_cuantos(sube, 'aumento', 'aumentos') if sube else 'ningún aumento'}"
    entradas = "no entra ninguna posición nueva" if not entran else f"{'entra' if entran == 1 else 'entran'} {_cuantos(entran, 'posición nueva', 'posiciones nuevas')}"
    salidas = "no sale ninguna" if not salen else f"{'sale' if salen == 1 else 'salen'}{NB}{salen}"
    fecha = _fecha(j.get("fecha_publicacion"))
    sectores = sorted((x for x in j.get("sectores") or [] if x["sector"] != "sin-sector"), key=lambda x: (-x["emisores"], -x["suma_pct"]))
    if sum(x["emisores"] for x in j.get("sectores") or []) > empresas:
        raise SinTarjeta("los sectores suman más empresas que el total: el colector cuenta una empresa dos veces")
    return {"cifra": _n(n, 0), "valor": n, "decimales": 0, "unidad": f"posiciones en {_cuantos(empresas, 'empresa', 'empresas')}",
            "unidad_corta": f"posiciones en {_cuantos(empresas, 'empresa', 'empresas')}", "estado": None,
            "lectura": f"En la última semana, {movimientos}; {entradas} y {salidas}.", "destacado": movimientos,
            "nota": "Posiciones cortas netas de al menos el 0,5" + NB + "% del capital, que son las que publica la CNMV.",
            "grafico": barras("Empresas con posiciones cortas, por sector", "empresas", [(x["nombre"].replace("telecomunicaciones", "telecos"), re.split(r" y |, ", x["nombre"])[0], x["emisores"]) for x in sectores[:3]], 0, fecha.isoformat()),
            "fecha_dato": fecha.isoformat(), "fecha_texto": f"Publicación del {_dma(fecha)}", "vale_desde": fecha}


def estres(f: Fuentes, hoy: date) -> dict:
    e = f.json("estres")["series"]["es"]
    p, v, fecha = _num(e["percentil"], "percentil", 0, 100), _num(e["valor"], "CISS", 0, 1), _fecha(e["fecha"])
    hace_un_ano = (fecha - timedelta(days=365)).isoformat()
    puntos = sorted((r["fecha"], float(r["valor"])) for r in f.csv("estres", "serie.csv") if r["serie"] == "es" and r["fecha"] >= hace_un_ano)
    return {"cifra": _n(p, 0), "valor": p, "decimales": 0, "unidad": "sobre 100", "unidad_corta": "sobre 100", "estado": _tramo(e["tramo"], p),
            **_percentil_en_frase(p, "tranquilo", "tensión", "días", e["desde"][:4], "En una escala de 0 a 100, "),
            "nota": "Percentil del indicador de estrés del BCE para España: 0 es el día más tranquilo de la serie y 100, el más tenso.",
            "grafico": linea("Indicador de estrés de España, último año", "índice de 0 a 1", puntos, 3, v, 0.0006),
            "fecha_dato": fecha.isoformat(), "fecha_texto": f"Dato del {_dma(fecha)}", "vale_desde": fecha}


def _tramo(tramo: str, percentil: float) -> dict:
    if tramo not in TRAMOS:
        raise SinTarjeta(f"tramo desconocido: {tramo!r}")
    texto, tono = TRAMOS[tramo]
    if tono != ("rojo" if percentil >= 90 else "ambar" if percentil >= 50 else "verde"):
        raise SinTarjeta(f"el tramo «{tramo}» no casa con el percentil {percentil}")
    return {"texto": texto, "tono": tono}


def _percentil_en_frase(p: float, calma: str, tension: str, que: str, desde: str, antes: str = "") -> dict:
    """«más tranquilo que el 88 % de los días desde 1991». Entre 1 y 99: ni el 0 % ni el 100 % dicen la verdad."""
    q = min(99, max(1, round(100 - p if p < 50 else p)))
    clave = f"más {calma if p < 50 else tension} que el {q}{NB}% de los {que}"
    return {"lectura": _mayuscula(f"{antes}{clave} desde {desde}."), "destacado": clave if antes else _mayuscula(clave)}


def ahorro(f: Fuentes, hoy: date) -> dict:
    j = f.json("ahorro")
    t = j["tipos"]["es_plazo_1a"]
    mes = t["mes_real"]
    series: dict[str, dict[str, float]] = {}
    for r in f.csv("ahorro", "serie.csv"):
        if r["serie"] in ("es_plazo_1a", "ipc", "real_es_plazo_1a"):
            series.setdefault(r["serie"], {})[r["mes"]] = float(r["valor"])
    try:
        tipo, ipc = _num(series["es_plazo_1a"][mes], "tipo del depósito", -5, 30), _num(series["ipc"][mes], "IPC", -10, 40)
    except KeyError:
        raise SinTarjeta(f"la serie no trae el depósito o el IPC de {mes}") from None
    real = _num(t["real"], "rentabilidad real", -40, 40)
    if abs(((1 + tipo / 100) / (1 + ipc / 100) - 1) * 100 - real) > 0.02:
        raise SinTarjeta(f"la rentabilidad real ({real}) no sale del depósito ({tipo}) y el IPC ({ipc}) de {mes}")
    signo = round(real, 1)
    estado = ("Pierde", "rojo") if signo < 0 else ("Gana", "verde") if signo > 0 else ("Empata", "neutro")
    lectura, destacado = f"Un depósito de hasta un año paga un {_n(tipo, 2)}{NB}% de media; la inflación, un {_n(ipc)}{NB}%.", None
    racha, sentido = int(t.get("racha_meses") or 0), {"negativa": "negativo", "positiva": "positivo"}.get(t.get("racha"))
    if racha and sentido:
        destacado = "Es el primer mes" if racha == 1 else f"Van {racha}{NB}meses"
        lectura += f" {destacado} en {sentido}."
    puntos = sorted(series["real_es_plazo_1a"].items())[-60:]
    return {"cifra": _s(real), "valor": real, "decimales": 1, "unidad": "% al año", "unidad_corta": "% al año", "estado": {"texto": estado[0], "tono": estado[1]},
            "lectura": lectura, "destacado": destacado, "nota": "Rentabilidad real: (1 + tipo) ÷ (1 + inflación) − 1, antes de impuestos.",
            "grafico": linea("Rentabilidad real de un depósito de hasta un año, últimos cinco años", "% al año", puntos, 1, real, 0.006, (0, f"0{NB}%")),
            "fecha_dato": mes, "fecha_texto": f"Datos de {_mes(mes)}", "vale_desde": _fin_de_mes(mes)}


def bonos(f: Fuentes, hoy: date) -> dict:
    j = f.json("bonos")
    u = next((x for x in j["ultimas"] if x["grupo"] == "obligaciones" and x["columna"] == 10), None)
    if u is None:
        raise SinTarjeta("sin subasta de Obligaciones a 10 años entre las últimas")
    medio, fecha = _num(u["medio"], "tipo medio", -2, 25), _fecha(u["fecha"])
    filas = {}
    for r in f.csv("bonos", "subastas_bonos_obligaciones.csv"):   # si un día se subastan dos a 10 años, queda la última fila
        if r["clase"] == "O" and r["plazo_anios"] == "10" and r["rendimiento_medio"] and not any(r[c] == "1" for c in ("indexado", "verde", "tipo_variable", "sindicacion")):
            filas[r["fecha"]] = (float(r["rendimiento_medio"]), r.get("cupon") or "")
    serie = sorted(filas.items())[-36:]
    puntos = [(x, v) for x, (v, _) in serie]
    grafico = linea("Tipo medio de las subastas de Obligaciones a 10 años", "%", puntos, 3, medio, 0.0006)
    if puntos[-1][0] != fecha.isoformat() or len(puntos) < 2:
        raise SinTarjeta("la última subasta del histórico no es la del resumen, o no hay anterior")
    dif, anterior = round((medio - puntos[-2][1]) * 100), _fecha(puntos[-2][0])
    clave = "Lo mismo" if dif == 0 else f"{_cuantos(abs(dif), 'punto básico', 'puntos básicos')} {'más' if dif > 0 else 'menos'}"
    # La columna de 10 años del Tesoro alterna emisiones: comparar dos distintas mezcla el plazo con el tipo, y se avisa.
    cupones = [c for _, (_, c) in serie[-2:]]
    otra = ", de otra emisión" if all(cupones) and float(cupones[0]) != float(cupones[1]) else ""
    proxima = min((x["subasta"] for x in j.get("proximas") or [] if x["subasta"] >= hoy.isoformat()), default=None)
    m = re.search(r"VR (\d+)a(?: (\d+)m)?", str(u.get("vida_residual") or ""))
    vida = "" if not m else _cuantos(int(m[1]), "año", "años") + (f" y {_cuantos(int(m[2]), 'mes', 'meses')}" if m[2] and int(m[2]) else "")
    return {"cifra": _n(medio, 3), "valor": medio, "decimales": 3, "unidad": "% de media en la subasta", "unidad_corta": "% en la subasta", "estado": None,
            "lectura": f"{clave} que en la subasta del {_dia(anterior)}{otra}." + (f" La próxima de Bonos y Obligaciones, el {_dia(_fecha(proxima))}." if proxima else ""),
            "destacado": clave, "nota": f"Al título subastado le quedaban {vida} de vida." if vida else None, "grafico": grafico,
            "fecha_dato": fecha.isoformat(), "fecha_texto": f"Subasta del {_dma(fecha)}", "vale_desde": fecha}


def directivos(f: Fuentes, hoy: date) -> dict:
    j = f.json("directivos")
    a = j["actual"]
    compras, ventas = int(_num(a["compras_n"], "compras", 0, 1e6)), int(_num(a["ventas_n"], "ventas", 0, 1e6))
    prop, fecha = _num(a["proporcion_compras"], "proporción de compras", 0, 100), _fecha(j["fecha"])
    serie = [(_fecha(r["semana"]), int(r["compras_n"]), int(r["ventas_n"])) for r in f.csv("directivos", "serie_semanal.csv")]
    serie.sort()
    semanas, puntos = int(j["semanas"]), []
    for s, _, _ in serie:
        ventana = [(c, v) for d, c, v in serie if s - timedelta(weeks=semanas) < d <= s]
        c, v = sum(x for x, _ in ventana), sum(x for _, x in ventana)
        if len(ventana) == semanas and c + v:
            puntos.append((s.isoformat(), 100 * c / (c + v)))
    clave = f"{_cuantos(compras, 'compra', 'compras')} y {_cuantos(ventas, 'venta', 'ventas')}"
    p, desde = j.get("percentil_proporcion"), serie[0][0].year if serie else ""
    habitual = "" if p is None else f", {'menos compras de lo habitual' if p <= 25 else 'más compras de lo habitual' if p >= 75 else 'dentro de lo habitual'} desde {desde}"
    return {"cifra": _n(prop, 0), "valor": prop, "decimales": 0, "unidad": "% son compras", "unidad_corta": "% son compras", "estado": None,
            "lectura": f"{clave} en {'trece' if semanas == 13 else semanas} semanas{habitual}.", "destacado": clave,
            "nota": "Consejeros, directivos y personas vinculadas. Solo operaciones de mercado: ni planes de la empresa ni derivados.",
            "grafico": linea("Proporción de compras en trece semanas", "%", puntos[-104:], 0, prop, 0.06),
            "fecha_dato": fecha.isoformat(), "fecha_texto": f"Trece semanas hasta el {_dma(fecha)}", "vale_desde": fecha}


def divisas(f: Fuentes, hoy: date) -> dict:
    j = f.json("divisas")
    if j["cesta"]["divisas"] != CESTA:
        raise SinTarjeta(f"la cesta ha cambiado: {j['cesta']['divisas']}")
    fecha, var = _fecha(j["fecha"]), _num(j["cesta"]["variaciones"]["12 meses"], "variación de la cesta", -90, 200)
    tipos: dict[str, dict[str, float]] = {d: {} for d in CESTA}
    for r in f.csv("divisas", "serie.csv"):
        if r["divisa"] in tipos:
            tipos[r["divisa"]][r["fecha"]] = float(r["unidades_por_euro"])
    inicio = (fecha - timedelta(days=365)).isoformat()
    base = {d: max((x for x in tipos[d] if x <= inicio), default=None) for d in CESTA}
    if None in base.values():
        raise SinTarjeta("la serie de divisas no llega a doce meses")
    comunes = sorted(set.intersection(*(set(tipos[d]) for d in CESTA)))
    # Unidades por euro: si suben, la divisa baja; por eso la base va arriba. Media geométrica a partes iguales, como el colector.
    puntos = [(x, 100 * math.prod(tipos[d][base[d]] / tipos[d][x] for d in CESTA) ** (1 / len(CESTA))) for x in comunes if x >= max(base.values())]
    cada = [f"{j['divisas'][d]['nombre'].lower()}, {_s(_num(j['divisas'][d]['variaciones']['12 meses'], d, -95, 300))}{NB}%" for d in CESTA]
    return {"cifra": _s(var), "valor": var, "decimales": 1, "unidad": "% en doce meses", "unidad_corta": "% en doce meses", "estado": None,
            "lectura": f"Frente al euro: {'; '.join(cada)}.", "destacado": None,
            "nota": "Media geométrica, a partes iguales, del real brasileño, el peso mexicano y la lira turca.",
            "grafico": linea("Cesta de divisas del IBEX frente al euro, hace un año = 100", "índice", puntos, 1, 100 + var, 0.02, (100, "Hace un año")),
            "fecha_dato": fecha.isoformat(), "fecha_texto": f"Tipos del {_dma(fecha)}", "vale_desde": fecha}


def recompras(f: Fuentes, hoy: date) -> dict:
    j = f.json("recompras")
    if tuple(int(x) for x in str(j.get("version") or "0").split(".")) < (1, 1, 0):
        raise SinTarjeta(f"recompras {j.get('version')}: hasta la 1.1.0 el importe semanal salía corto")
    semanas = sorted((_fecha(r["semana"]), float(r["importe_estimado_eur"]) / 1e6, int(r["empresas"])) for r in f.csv("recompras", "semanal.csv"))
    pasada = _fecha(j["fecha"])
    listas = [s for s in semanas if s[0] <= pasada - timedelta(days=DIAS_SEMANA_COMPLETA)][-SEMANAS_RECOMPRAS:]
    # Semanas con informes que el lector nuevo aún tiene que releer: su importe puede cambiar. Se relee de lo más reciente a lo más antiguo.
    dudosas = [_fecha(r["hasta"] or r["fecha_comunicado"]) for r in f.csv("recompras", "informes.csv") if _por_releer(r)]
    if dudosas:
        listas = [s for s in listas if s[0] > max(dudosas)]
    if len(listas) < 2:
        raise SinTarjeta("no hay dos semanas completas y releídas")
    (_, antes, _), (lunes, importe, empresas) = listas[-2:]
    if (lunes - listas[-2][0]).days != 7:
        raise SinTarjeta(f"falta la semana anterior a la del {lunes}")
    _num(importe, "importe semanal", 0, 20000)
    dif = round(importe, 1) - round(antes, 1)
    clave = "lo mismo" if abs(dif) < 0.05 else f"{_n(abs(dif))}{NB}millones {'más' if dif > 0 else 'menos'}"
    viernes = lunes + timedelta(days=4)
    return {"cifra": _n(importe), "valor": round(importe, 1), "decimales": 1, "unidad": "millones de euros", "unidad_corta": "M€ en una semana",
            "estado": {"texto": "Estimación", "tono": "neutro"},
            "lectura": f"Semana {_rango(lunes, viernes)}, con compras de {_cuantos(empresas, 'empresa', 'empresas')}: {clave} que la anterior.", "destacado": clave,
            "nota": "Acciones compradas por su precio medio, según los informes de las empresas a la CNMV.",
            "grafico": linea("Recompras semanales del IBEX 35", "millones de euros", [(s.isoformat(), v) for s, v, _ in listas], 1, importe, 1e-6)
            if len(listas) >= 8 else None,
            "fecha_dato": lunes.isoformat(), "fecha_texto": f"Semana {_rango(lunes, viernes)} de {viernes.year}", "vale_desde": viernes}


def _por_releer(r: dict) -> bool:
    """La misma regla que `recompras.releer`, sin importarla: leído con un lector anterior y sin filas, sin cuadrar o sin lector anotado."""
    lector = r.get("lector") or ""
    if lector and tuple(int(x) for x in lector.split(".")) >= (1, 1, 0):
        return False
    return r.get("estado") == "sin_filas" or r.get("coincide") == "0" or (r.get("estado") == "leido" and not lector)


def cot(f: Fuentes, hoy: date) -> dict:
    j = f.json("cot")
    fecha = _fecha(j["fecha"])
    filas, bajos, altos = [], [], []
    for codigo, nombre, corto in MATERIAS:
        m = j["mercados"].get(codigo)
        if m is None or m["fecha"] != j["fecha"]:
            raise SinTarjeta(f"sin informe del {j['fecha']} para {nombre}")
        # El percentil y no el índice COT: el gas estaba en un extremo por percentil (8) con un índice de 17, por encima del oro (21), que no lo está.
        filas.append((_mayuscula(nombre), corto, _num(m["percentil_3a"], f"percentil de {nombre}", 0, 100)))
        (bajos if m["tramo"] == "corto extremo" else altos if m["tramo"] == "largo extremo" else []).append(nombre)
    n, todas = len(bajos) + len(altos), [x for _, x, _ in MATERIAS]
    if not n:
        lectura, clave = f"La posición neta en {_lista(todas)} está lejos de sus extremos de tres años.", "lejos de sus extremos"
    elif bajos and altos:
        clave = "entre las más bajas de los últimos tres años"
        lectura = f"La posición neta está {clave} en {_lista(bajos)}, y entre las más altas en {_lista(altos)}."
    else:
        clave = f"entre las más {'bajas' if bajos else 'altas'} de los últimos tres años"
        lectura = f"La posición neta en {_lista(bajos or altos)} está {clave}. Un extremo puede durar meses."
    return {"cifra": f"{n} de {len(MATERIAS)}", "valor": n, "decimales": 0, "unidad": "en un extremo de tres años", "unidad_corta": "en un extremo", "estado": None,
            "lectura": lectura, "destacado": clave, "nota": "Posición neta: contratos comprados menos vendidos de los grandes especuladores en futuros de EE. UU.",
            "grafico": barras("De cada 100 semanas, las que estuvo igual o más baja", "percentil de tres años", filas, 0, j["fecha"], 100),
            "fecha_dato": fecha.isoformat(), "fecha_texto": f"Posiciones del {_dma(fecha)}", "vale_desde": fecha}


def expectativas(f: Fuentes, hoy: date) -> dict:
    j = f.json("expectativas")
    es, mes = j["fichas"]["ES"], j["mes"]
    if any(es[v]["mes"] != mes for v in ("C1020", "C1120", "C1220")):
        raise SinTarjeta("las variables de la encuesta no son del mismo mes")
    un_ano, percibida, tres = (_num(es[v]["valor"], v, -20, 60) for v in ("C1120", "C1020", "C1220"))
    puntos = sorted((r["mes"], float(r["valor"])) for r in f.csv("expectativas", "serie.csv") if r["area"] == "ES" and r["variable"] == "C1120")
    ipc = j.get("ipc") or {}
    clave = f"A tres años esperan un {_n(tres)}{NB}%"
    oficial = f"; la oficial fue del {_n(_num(ipc['valor'], 'IPC', -10, 40))}{NB}%" if ipc.get("mes") == mes else ""
    return {"cifra": _n(un_ano), "valor": un_ano, "decimales": 1, "unidad": "% a doce meses", "unidad_corta": "% a doce meses", "estado": None,
            "lectura": f"Creen que la inflación del último año ha sido del {_n(percibida)}{NB}%{oficial}. {clave}.", "destacado": clave,
            "nota": "Mediana de los hogares españoles que responden a la encuesta mensual del BCE.",
            "grafico": linea("Inflación que esperan a doce meses los hogares españoles", "%", puntos, 1, un_ano, 0.051),
            "fecha_dato": mes, "fecha_texto": f"Encuesta de {_mes(mes)}", "vale_desde": _fin_de_mes(mes)}


def ciclo(f: Fuentes, hoy: date) -> dict:
    z = f.json("ciclo")["zonas"]["ESP"]
    fase, meses, valor, mes = z["fase"], int(_num(z["meses_en_fase"], "meses en fase", 1, 600)), _num(z["valor"], "indicador adelantado", 50, 150), z["mes"]
    if fase != {(True, True): "expansión", (True, False): "desaceleración", (False, False): "enfriamiento", (False, True): "recuperación"}[(z["encima_de_100"], z["sube"])]:
        raise SinTarjeta(f"la fase «{fase}» no casa con el nivel y la dirección del indicador")
    puntos = sorted((r["mes"], float(r["valor_ocde"])) for r in f.csv("ciclo", "serie.csv") if r["zona"] == "ESP")[-60:]
    clave = f"{'por encima' if z['encima_de_100'] else 'por debajo'} de 100 y {'sube' if z['sube'] else 'baja'}"
    return {"cifra": _n(meses, 0), "valor": meses, "decimales": 0, "unidad": f"{'mes' if meses == 1 else 'meses'} en {fase}", "unidad_corta": f"{'mes' if meses == 1 else 'meses'} en {fase}",
            "estado": None, "lectura": f"El indicador adelantado de la OCDE está {clave}: {_n(valor)} en {MESES[int(mes[5:7]) - 1]}.", "destacado": clave,
            "nota": "100 es la tendencia de largo plazo. Las cuatro fases son las que define la OCDE.",
            "grafico": linea("Indicador adelantado de España, últimos cinco años", "índice, 100 = tendencia", puntos, 1, valor, 0.0006, (100, "100")),
            "fecha_dato": mes, "fecha_texto": f"Dato de {_mes(mes)}", "vale_desde": _fin_de_mes(mes)}


def nowcast(f: Fuentes, hoy: date) -> dict:
    j = f.json("nowcast")
    trim, fecha = j["trimestre"], _fecha(j["ultima_actualizacion"])
    if not re.fullmatch(r"\d{4}T[1-4]", trim):
        raise SinTarjeta(f"trimestre con otra forma: {trim!r}")
    nombre, tray = f"{TRIMESTRES[trim[-1]]} trimestre", j["trayectoria"]
    comun = {"pregunta": f"¿Cuánto crece España en el {nombre}?", "decimales": 2, "unidad": "% trimestral", "unidad_corta": "% trimestral",
             "fecha_dato": fecha.isoformat(), "fecha_texto": f"Actualizado el {_dma(fecha)}", "vale_desde": fecha}
    puntos = [(p["fecha"], _num(p["valor"], "estimación", -30, 30)) for p in tray]
    grafico = linea(f"Estimación del PIB del {nombre} de {trim[:4]}", "% trimestral", puntos, 2, j["actual"]["valor"], 1e-6)
    if j["estado"] == "avance":   # día del dato: manda el INE; la AIReF aún no estima el siguiente
        v = _num(j["avance"]["valor"], "avance del INE", -30, 30)
        ultima = j.get("ultima_mipred")
        clave = f"Avance del INE: {_s(v)}{NB}%"   # el INE publica con un decimal
        return {**comun, "cifra": _s(v), "valor": v, "decimales": 1, "estado": {"texto": "Avance del INE", "tono": "neutro"},
                "lectura": f"{clave}." + (f" La última estimación de la AIReF antes del dato era {_s(ultima['valor'], 2)}{NB}%." if ultima else ""), "destacado": clave,
                "nota": "Avance de la Contabilidad Nacional Trimestral. La línea recoge las estimaciones de la AIReF hasta ese día.", "grafico": grafico}
    if j["estado"] != "estimando":
        raise SinTarjeta(f"estado desconocido: {j['estado']!r}")
    v, n = puntos[-1][1], int(_num(j["n_estimaciones"], "estimaciones", 1, 200))
    primera = _dia(_fecha(tray[0]["fecha"]))
    clave = "Es la primera estimación" if n == 1 else f"Van {_cuantos(n, '', 'estimaciones')}"
    a = j.get("avance_anterior")
    previo = f" El {TRIMESTRES[a['trimestre'][-1]]} trimestre: {_s(_num(a['dato_actual'], 'dato del INE', -30, 30))}{NB}%, según el INE." if a and a.get("dato_actual") is not None else ""
    return {**comun, "cifra": _s(v, 2), "valor": v, "estado": {"texto": "Estimación", "tono": "neutro"},
            "lectura": f"{clave} de la AIReF{', del' if n == 1 else ' desde el'} {primera}{'' if n == 1 else ', una con cada dato nuevo'}.{previo}", "destacado": clave,
            "nota": "Modelo MIPred de la Autoridad Independiente de Responsabilidad Fiscal, que no participa en esta página.", "grafico": grafico}


def morosidad(f: Fuentes, hoy: date) -> dict:
    j = f.json("morosidad")
    ratio, mes, p = _num(j["ratio"], "morosidad", 0, 40), j["mes"], _num(j["percentil"], "percentil", 0, 100)
    var = round(_num(j["var_12m"], "variación anual", -20, 20), 2)
    frase = "Igual que hace un año." if var == 0 else f"{_n(abs(var), 2)}{NB}puntos {'más' if var > 0 else 'menos'} que hace un año."
    menor, mayor = j.get("ultima_vez_igual_o_menor"), j.get("ultima_vez_igual_o_mayor")
    if menor and _meses_entre(menor, mes) >= 24:
        clave = f"Es la más baja desde {_mes(menor)}"
    elif mayor and _meses_entre(mayor, mes) >= 24:
        clave = f"Es la más alta desde {_mes(mayor)}"
    else:
        clave = _percentil_en_frase(p, "baja", "alta", "meses", j["desde"][:4])["lectura"].rstrip(".")
    puntos = sorted((r["mes"], float(r["ratio_dudosidad_pct"])) for r in f.csv("morosidad", "serie.csv") if r["ratio_dudosidad_pct"])[-240:]
    publicado = (j.get("actualizado_bde") or {}).get("be0403")
    return {"cifra": _n(ratio, 2), "valor": ratio, "decimales": 2, "unidad": "% del crédito", "unidad_corta": "% del crédito", "estado": _tramo(j["tramo"], p),
            "lectura": f"{frase} {clave}.", "destacado": clave, "nota": "Créditos dudosos sobre el total del crédito a hogares y empresas.",
            "grafico": linea("Morosidad de la banca española, últimos veinte años", "%", puntos, 2, ratio, 0.006), "fuente_texto": j["cita"]["tratados"],
            "fecha_dato": mes, "fecha_texto": f"Dato de {_mes(mes)}" + (f", publicado el {_dma(_fecha(publicado))}" if publicado else ""), "vale_desde": _fin_de_mes(mes)}


FUNCIONES = {"cortos": cortos, "estres": estres, "ahorro": ahorro, "bonos": bonos, "directivos": directivos, "divisas": divisas, "recompras": recompras,
             "cot": cot, "expectativas": expectativas, "ciclo": ciclo, "nowcast": nowcast, "morosidad": morosidad}


# --------------------------------------------------------------------------- montaje y revisión
def huella(t: dict) -> str:
    """Cambia cuando cambia algo de lo que se ve; no con cada pasada."""
    visible = {k: v for k, v in t.items() if k not in ("huella", "origen", "construida")}
    return hashlib.sha256(json.dumps(visible, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def montar(ident: str, f: Fuentes, hoy: date, ahora: str) -> dict:
    fijo, j = FICHAS[ident], f.json(ident)
    try:
        propio = FUNCIONES[ident](f, hoy)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as e:   # el colector ha cambiado de forma
        raise SinTarjeta(f"la salida de {ident} no tiene la forma esperada ({type(e).__name__}: {e})") from None
    t = {"contrato": CONTRATO, "id": ident, "nombre": fijo["nombre"], "pregunta": fijo["pregunta"], "fuente_texto": fijo["fuente_texto"],
         "enlace": WEB + fijo["enlace"], "aviso": AVISO, **propio}
    t["valida_hasta"] = (t.pop("vale_desde") + timedelta(days=fijo["margen"])).isoformat()
    t["origen"] = {"colector": ident, "version": j.get("version"), "huella": j.get("huella"), "publicado": j.get("fecha_publicacion") or j.get("fecha"),
                   "pasada": f.pasada(ident)}
    t["construida"], t["huella"] = ahora, huella(t)
    return {k: t[k] for k in CAMPOS}


def _plano(x: str) -> str:
    """Mayúsculas, sin tildes ni puntuación: «ACCIONA, S.A.» -> « ACCIONA S A »."""
    x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().upper()
    return " " + re.sub(r"[^A-Z0-9]+", " ", x).strip() + " "


def nombres(f: Fuentes) -> set[str]:
    """Empresas y tenedores tal como salen en las fuentes, sin la forma jurídica, más los nombres cortos del IBEX."""
    crudos: set[str] = set()
    for colector, fichero, columnas in (("cortos", "vigentes.csv", ("emisor", "tenedor")), ("recompras", "informes.csv", ("empresa",)),
                                        ("directivos", "operaciones.csv", ("emisor",))):
        try:
            crudos |= {r[c] for r in f.csv(colector, fichero) for c in columnas if r.get(c)}
        except SinTarjeta:
            continue   # sin ese colector no hay nombres suyos que vigilar
    lista = Path(__file__).resolve().parent.parent / "cnmv" / "empresas.csv"
    if lista.exists():
        with lista.open(encoding="utf-8", newline="") as fh:
            crudos |= {r["nombre"] for r in csv.DictReader(fh)}
    planos = {re.sub(r"( S A( U)?| S L| SOCIMI| PLC| LLC| L P| LP| LLP| LTD| LIMITED| INC| N V| SE)+ $", " ", _plano(x)) for x in crudos}
    return {p for p in planos if len(p.strip()) >= 3}


def revisar(t: dict, prohibidos: set[str]) -> list[str]:
    """Lo que impide publicar una tarjeta: campos, textos, fechas, nombres de empresas y vocabulario."""
    mal = []
    if list(t) != CAMPOS:
        mal.append("los campos no son los del contrato")
    for k, largo in LARGOS.items():
        if t[k] is not None and len(t[k]) > largo:
            mal.append(f"{k}: {len(t[k])} caracteres, más de {largo}")
    for k in ("nombre", "pregunta", "cifra", "unidad", "unidad_corta", "lectura", "fecha_texto", "fuente_texto"):
        if not t[k]:
            mal.append(f"{k}: vacío")
    if t["destacado"] is not None and (not t["destacado"] or t["destacado"] not in t["lectura"]):
        mal.append("el destacado no está en la lectura")
    g = t["grafico"] or {}
    if t["estado"] is not None and (t["estado"]["tono"] not in ("verde", "ambar", "rojo", "neutro") or not 0 < len(t["estado"]["texto"]) <= LARGO_ETIQUETA):
        mal.append(f"etiqueta de estado que no vale: {t['estado']}")
    if g.get("tipo") == "barras" and len(g["nombre"]) > LARGO_PIE:
        mal.append(f"pie de las barras: {len(g['nombre'])} caracteres, más de {LARGO_PIE}")
    textos = [str(t[k]) for k in ("nombre", "pregunta", "cifra", "unidad", "unidad_corta", "lectura", "nota", "fecha_texto", "fuente_texto") if t[k]]
    textos += [str(g[k]) for k in ("nombre", "unidad", "descripcion", "desde", "hasta") if g.get(k)] + [x[k] for x in g.get("filas") or [] for k in ("texto", "corto")]
    textos += [t["estado"]["texto"]] if t["estado"] else []
    for x in textos:
        if re.search(r"None|\bnan\b|  | [.,;:]|[<>$]|\d\.\d{1,2}\b(?!\.)", x.replace("www.bde.es", "web")):
            mal.append(f"texto mal formado: «{x}»")
        if VETADO.search(x):
            mal.append(f"vocabulario vetado: «{x}»")
        plano = _plano(x)
        quien = next((p for p in prohibidos if p in plano), None)
        if quien:
            mal.append(f"nombra a «{quien.strip()}»: «{x}»")
    if not all(math.isfinite(v) for _, v in g.get("puntos") or []):
        mal.append("la serie tiene huecos")
    return mal


def _escribir(ruta: Path, que: dict) -> None:
    """De una vez: la web puede estar leyendo el fichero."""
    tmp = ruta.with_name("." + ruta.name + ".tmp")
    tmp.write_text(json.dumps(que, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(ruta)


def anterior(datos: Path, ident: str) -> dict | None:
    try:
        t = json.loads((datos / f"{ident}.json").read_text(encoding="utf-8"))
        return t if t.get("contrato") == CONTRATO else None
    except (FileNotFoundError, ValueError):
        return None


def main() -> int:
    p = argparse.ArgumentParser(description="Tarjetas de los indicadores para elespeculador.com")
    p.add_argument("--salida", required=True)
    p.add_argument("--datos", default=None, help="carpeta con las salidas de los colectores (por defecto, la carpeta madre de --salida)")
    p.add_argument("--fecha", default=None)
    a = p.parse_args()
    datos = Path(a.salida) / "datos"
    f = Fuentes(Path(a.datos) if a.datos else Path(a.salida).resolve().parent)
    hoy = date.fromisoformat(a.fecha) if a.fecha else datetime.now(timezone.utc).astimezone().date()
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    datos.mkdir(parents=True, exist_ok=True)
    prohibidos, tarjetas, fallos, nuevas = nombres(f), [], [], 0
    for ident in FICHAS:
        previa = anterior(datos, ident)
        try:
            t = montar(ident, f, hoy, ahora)
            mal = revisar(t, prohibidos)
            if mal:
                raise SinTarjeta("; ".join(mal))
        except SinTarjeta as e:
            fallos.append({"id": ident, "motivo": str(e), "queda_la_del": previa["construida"] if previa else None})
            t = previa
        else:
            if previa and previa["huella"] == t["huella"]:
                t["construida"] = previa["construida"]
            else:
                nuevas += 1
            _escribir(datos / f"{ident}.json", t)
        if t is not None:
            tarjetas.append(t)
            if t["valida_hasta"] < hoy.isoformat() and not any(x["id"] == ident for x in fallos):
                fallos.append({"id": ident, "motivo": f"caducada: valía hasta el {t['valida_hasta']}", "queda_la_del": t["construida"]})
    _escribir(datos / "ultima.json", {"contrato": CONTRATO, "version": VERSION, "fecha": hoy.isoformat(), "comprobado": ahora,
                                      "tarjetas": tarjetas, "fallos": fallos})
    print(f"tarjetas: {len(tarjetas)} de {len(FICHAS)}, {nuevas} con cambios; fallos: {len(fallos)}")
    for x in fallos:
        print(f"::error::tarjetas: {x['id']}: {x['motivo']}" + (f" (queda la del {x['queda_la_del']})" if x["queda_la_del"] else " (sin tarjeta anterior)"))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
