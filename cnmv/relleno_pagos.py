"""Relleno de madrugada, solo para pagos de dividendo (09/12/2026; aprobado por Tecnología el 09/12).

La ficha integrada (empresas/) cuenta los pagos de dividendo de doce meses (`pagos_12m`). Un pago puede comunicarse a
la CNMV hasta 400 días antes de pagarse (Telefónica: junta del 10/04/2025, pago del 18/12/2025), y el histórico público
de cnmv/comunicados.py solo llega a 400 días. Este relleno sigue hacia atrás desde el primer número de registro del
histórico público, número a número, hasta el primer comunicado anterior a hoy − 765 días (365 de la ventana más 400 de
antelación), y guarda solo lo que hace falta para contar pagos:

  $ESPEC_CACHE_DIR/cnmv/pagos/ibex35.csv                 comunicados de dividendo y de resultados de las empresas del
                                                          IBEX 35 (mismas columnas que cnmv/datos/ibex35.csv)
  $ESPEC_CACHE_DIR/cnmv/pagos/dividendos.csv             importe y fechas leídos de cada comunicado (dividendos_cnmv.py)
  $ESPEC_CACHE_DIR/cnmv/pagos/dividendos_resultados.csv  pagos anunciados en las notas de resultados de la lista cerrada
  $ESPEC_CACHE_DIR/cnmv/pagos/estado.json                por canal: siguiente número, desde qué fecha llega, completo

Todo va en la caché (por defecto cache/cnmv/pagos/ del repositorio), fuera de lo que sirve el servidor y fuera de git.
No toca nada de lo publicado: ni los CSV de cnmv/datos/, ni ultima.json, ni DIAS_HISTORICO (400). Solo lo lee
empresas/empresas.py, para `pagos_12m`.

Ritmo (condiciones de Tecnología del 09/12/2026):
  - solo corre de madrugada (VENTANA_HORAS, hora de Madrid) y deja de pedir fichas a las FIN_RELLENO, lejos de las pasadas de cnmv
    (minuto 7, de 06 a 23) y de empresas (07:40 y 21:10); fuera de la ventana sale sin pedir nada;
  - una ficha cada PAUSA segundos y como mucho MAX_FICHAS por ejecución;
  - ante HTTP 429 o 503, un tiempo de espera o un corte de conexión, para la ejecución entera y sigue la noche siguiente
    por el mismo número; otro error en una ficha la deja para la ejecución siguiente y, a la tercera, la salta;
  - si la CNMV cambia la forma de sus fichas, guarda lo que lleva y sale con error (incidencia cnmv_pagos-fallido).

Uso (en el servidor, con su línea de cron): servidor/ejecutar.sh cnmv_pagos
A mano: python cnmv/relleno_pagos.py [--max N] [--fuera-de-hora]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comunicados as cn  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
PAGOS = Path(os.environ.get("ESPEC_CACHE_DIR", RAIZ / "cache")) / "cnmv" / "pagos"
DIAS_PAGOS = 765            # 365 de la ventana de pagos_12m + 400 de antelación máxima de un pago
PAUSA = 1.0                 # segundos entre dos fichas
MAX_FICHAS = 300            # fichas como máximo por ejecución
MAX_PDF = 40                # comunicados de dividendo leídos (PDF) como máximo por ejecución
VENTANA_HORAS = range(0, 6)  # solo de 00:00 a 05:59, hora de Madrid
FIN_RELLENO = (5, 30)       # deja de pedir fichas a las 05:30 (los PDF que falten, unos minutos más)
MAX_FALLOS = 3              # una ficha que falla (sin ser un límite de la CNMV) tres veces se salta
LIMITE_CNMV = (429, 503)
CAJAS = ("dividendos", "resultados")
CANALES = tuple(cn.CANALES)


class Limite(Exception):
    """La CNMV pide que se espere (429, 503), no responde a tiempo o corta: se para y se sigue otra noche."""


def bajar(sesion: requests.Session, canal: str, n: int) -> str:
    try:
        r = sesion.get(cn.FICHA_CNMV[canal].format(n), headers={**cn.CABECERAS, "Accept": "text/html,application/xhtml+xml"},
                       timeout=(10, 60))
    except (requests.Timeout, requests.ConnectionError) as e:
        raise Limite(f"{type(e).__name__} en {canal} {n}") from e
    if r.status_code in LIMITE_CNMV:
        raise Limite(f"HTTP {r.status_code} en {canal} {n}")
    if r.status_code != 200:
        raise requests.RequestException(f"HTTP {r.status_code}")
    r.encoding = "utf-8"
    return r.text


def leer_estado(carpeta: Path = None) -> dict:
    ruta = (carpeta or PAGOS) / "estado.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def _escribir(ruta: Path, texto: str) -> None:
    tmp = ruta.with_name("." + ruta.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    tmp.replace(ruta)


def rellenar(publico: pd.DataFrame, estado: dict, ahora: datetime, bajar_ficha, limite: int = MAX_FICHAS,
             pausa: float = PAUSA, fin: datetime | None = None) -> tuple[list[dict], dict, str | None, str | None]:
    """Pide fichas hacia atrás desde el primer número del histórico público (o desde donde se quedó). Devuelve las filas
    leídas, el estado nuevo, el motivo de una parada por límite de la CNMV y, si la CNMV ha cambiado la forma de sus
    fichas, el problema."""
    objetivo = (ahora - timedelta(days=DIAS_PAGOS)).strftime("%Y-%m-%d")
    estado = json.loads(json.dumps(estado))  # copia
    filas, pedidos, parada, problema = [], 0, None, None
    for canal in CANALES:
        e = estado.setdefault(canal, {"siguiente": None, "desde": None, "completo": False, "fallos": {}})
        e.setdefault("fallos", {})
        if e.get("completo") and e.get("desde") and e["desde"] < objetivo:
            continue
        e["completo"] = False
        nregs = [int(x) for x in publico.loc[publico["canal"] == canal, "nreg"]]
        if not nregs:
            continue
        if e.get("siguiente") is None:
            e["siguiente"] = min(nregs) - 1
            e["desde"] = min(str(f)[:10] for f in publico.loc[publico["canal"] == canal, "fecha"])
        n = e["siguiente"]
        while n > 0 and parada is None and problema is None:
            if pedidos >= limite or (fin is not None and datetime.now(fin.tzinfo) >= fin):
                break
            if pedidos and pausa:
                time.sleep(pausa)
            pedidos += 1
            try:
                pagina = bajar_ficha(canal, n)
            except Limite as x:
                parada = str(x)
                break
            except Exception as x:  # noqa: BLE001  otro error: se repite la ejecución siguiente; a la tercera, se salta
                intentos = e["fallos"].get(str(n), 0) + 1
                e["fallos"][str(n)] = intentos
                if intentos < MAX_FALLOS:
                    print(f"::warning::Relleno de pagos parado en {canal} {n} ({type(x).__name__}: {x}); sigue la ejecución siguiente")
                    break
                print(f"::warning::Ficha {canal} {n} sin respuesta en {intentos} ejecuciones: el relleno de pagos la salta")
                n -= 1
                e["siguiente"] = n
                continue
            e["fallos"].pop(str(n), None)
            try:
                fila = cn.leer_ficha(pagina, canal, n)
            except cn.DatosRaros as x:
                problema = str(x)
                break
            if fila:
                filas.append(fila)
                e["desde"] = min(e["desde"] or fila["fecha"][:10], fila["fecha"][:10])
                if fila["fecha"][:10] < objetivo:
                    e["completo"] = True
                    n -= 1
                    e["siguiente"] = n
                    break
            elif not cn.pagina_sin_registro(pagina):
                problema = f"Ficha {canal} {n}: página de la CNMV con una forma que el relleno de pagos no reconoce"
                break
            n -= 1
            e["siguiente"] = n
        if n <= 0:
            e["completo"] = True
        if parada or problema:
            break
    estado["objetivo"] = objetivo
    estado["actualizado"] = ahora.strftime("%Y-%m-%dT%H:%M")
    return filas, estado, parada, problema


def acumular(carpeta: Path, filas: list[dict], empresas: pd.DataFrame) -> int:
    """Clasifica las filas nuevas y guarda en <carpeta>/ibex35.csv solo los comunicados de dividendo y de resultados de
    las empresas del IBEX 35. Devuelve cuántos se han añadido."""
    ruta = carpeta / "ibex35.csv"
    previo = pd.read_csv(ruta, dtype=str, keep_default_na=False) if ruta.exists() else None
    if not filas:
        return 0
    h = pd.DataFrame(filas, columns=cn.COLUMNAS).astype(str)
    c = cn.clasificados(h, empresas)
    c = c[c["caja"].isin(CAJAS)]
    todo = c if previo is None else pd.concat([previo, c.astype(str)], ignore_index=True)
    todo = todo.drop_duplicates(["canal", "nreg"], keep="first").sort_values(["fecha", "canal", "nreg"], ascending=False)
    tmp = ruta.with_name(".ibex35.csv.tmp")
    todo.to_csv(tmp, index=False)
    tmp.replace(ruta)
    return len(todo) - (0 if previo is None else len(previo))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=MAX_FICHAS, help="fichas como máximo en esta ejecución")
    ap.add_argument("--max-pdf", type=int, default=MAX_PDF, help="comunicados de dividendo leídos como máximo")
    ap.add_argument("--fuera-de-hora", action="store_true", help="correr aunque no sea de madrugada (solo a mano)")
    args = ap.parse_args()
    ahora = cn.ahora_madrid()
    if ahora.hour not in VENTANA_HORAS and not args.fuera_de_hora:
        print(f"Relleno de pagos: fuera de la ventana de madrugada ({ahora:%H:%M}); no se pide nada.")
        return 0
    fin = ahora.replace(hour=FIN_RELLENO[0], minute=FIN_RELLENO[1], second=0, microsecond=0)
    if fin <= ahora:
        fin = ahora + timedelta(minutes=30) if args.fuera_de_hora else ahora
    PAGOS.mkdir(parents=True, exist_ok=True)
    publico = cn.leer_historico()
    sesion = requests.Session()
    filas, estado, parada, problema = rellenar(publico, leer_estado(), ahora, lambda c, n: bajar(sesion, c, n),
                                               limite=args.max, fin=fin)
    nuevos = acumular(PAGOS, filas, cn.empresas_ibex(pd.Timestamp(ahora.date())))
    _escribir(PAGOS / "estado.json", json.dumps(estado, ensure_ascii=False, indent=1))
    resumen = ", ".join(f"{k} {'completo' if v.get('completo') else 'en curso'} desde {v.get('desde')} (siguiente {v.get('siguiente')})"
                        for k, v in estado.items() if k in CANALES)
    print(f"Relleno de pagos (hasta el {estado['objetivo']}): {len(filas)} comunicados leídos, {nuevos} de dividendo o "
          f"resultados del IBEX 35 guardados; {resumen}.")
    if parada:
        print(f"::warning::Relleno de pagos parado por la CNMV ({parada}): sigue la noche siguiente por el mismo número.")
    if problema:
        print(f"::error::{problema}")
        return 1
    if not parada and args.max_pdf:
        import dividendos_cnmv
        dividendos_cnmv.actualizar(PAGOS, limite=args.max_pdf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
