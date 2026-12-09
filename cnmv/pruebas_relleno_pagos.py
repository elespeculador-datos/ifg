"""Comprobaciones sin red del relleno de pagos (cnmv/relleno_pagos.py, 09/12/2026), con páginas reales de la CNMV
(pruebas_cnmv/) a las que se cambia el número y la fecha.

  python cnmv/pruebas_relleno_pagos.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

AQUI = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="pruebas_pagos_"))
os.environ["ESPEC_DATOS_DIR"] = str(TMP / "datos")
os.environ["ESPEC_CACHE_DIR"] = str(TMP / "cache")
sys.path.insert(0, str(AQUI))
import pandas as pd  # noqa: E402
import relleno_pagos as rp  # noqa: E402

FALLOS: list[str] = []
N = 0
MADRID = ZoneInfo("Europe/Madrid")
AHORA = datetime(2026, 12, 9, 2, 0, tzinfo=MADRID)      # objetivo: 2024-11-04


def ok(cond: bool, texto: str) -> None:
    global N
    N += 1
    if not cond:
        FALLOS.append(texto)
        print(f"FALLO  {texto}")


def pagina(nombre: str, numero: str, n: int, fecha: str, original: str) -> str:
    t = (AQUI / "pruebas_cnmv" / f"{nombre}.html").read_text(encoding="utf-8")
    return t.replace(numero, str(n)).replace(original, fecha)


def flexible(n: int, fecha: str) -> str:     # Iberdrola, dividendo flexible (OIR 43244 del 21/10/2026)
    return pagina("oir-43244", "43244", n, fecha, "21/10/2026")


def recompra(n: int, fecha: str) -> str:     # Endesa, programa de recompra (OIR 43552 del 09/11/2026)
    return pagina("oir-43552", "43552", n, fecha, "09/11/2026")


def ip(n: int, fecha: str) -> str:           # ACS, operación corporativa (IP 3413 del 07/11/2026)
    return pagina("ip-3413", "3413", n, fecha, "07/11/2026")


SIN_REGISTRO = (AQUI / "pruebas_cnmv" / "oir-99999.html").read_text(encoding="utf-8")
PUBLICO = pd.DataFrame([{"canal": "IP", "nreg": "10", "fecha": "2025-10-20T09:00:00"},
                        {"canal": "IP", "nreg": "11", "fecha": "2025-10-21T09:00:00"},
                        {"canal": "OIR", "nreg": "100", "fecha": "2025-10-17T09:00:00"}])


def servidor(paginas: dict, pedidos: list):
    def bajar(canal, n):
        pedidos.append((canal, n))
        p = paginas.get((canal, n))
        if isinstance(p, Exception):
            raise p
        if p is None:
            raise AssertionError(f"número no previsto {canal} {n}")
        return p
    return bajar


# 1. hacia atrás desde el primer número público; IP llega al objetivo; OIR para ante un 429 sin avanzar
pedidos: list = []
paginas = {("IP", 9): ip(9, "01/11/2024"),
           ("OIR", 99): flexible(99, "01/06/2025"), ("OIR", 98): SIN_REGISTRO,
           ("OIR", 97): rp.Limite("HTTP 429 en OIR 97")}
filas, est, parada, problema = rp.rellenar(PUBLICO, {}, AHORA, servidor(paginas, pedidos), pausa=0)
ok(pedidos == [("IP", 9), ("OIR", 99), ("OIR", 98), ("OIR", 97)], f"empieza en el número anterior al primero público de cada canal ({pedidos})")
ok(est["IP"]["completo"] and est["IP"]["desde"] == "2024-11-01" and est["IP"]["siguiente"] == 8,
   f"IP: un comunicado anterior al objetivo (04/11/2024) lo completa ({est['IP']})")
ok(not est["OIR"]["completo"] and est["OIR"]["siguiente"] == 97 and est["OIR"]["desde"] == "2025-06-01",
   f"OIR: el 429 para el relleno y la noche siguiente sigue por el mismo número ({est['OIR']})")
ok(parada and "429" in parada and problema is None, f"la parada por límite no es un error ({parada}, {problema})")
ok([(f["canal"], f["nreg"]) for f in filas] == [("IP", 9), ("OIR", 99)], "se guardan las dos fichas leídas")
ok(est["objetivo"] == "2024-11-04", f"objetivo: hoy − 765 días ({est['objetivo']})")

# 2. la noche siguiente: sigue por el 97 y termina; IP, ya completo, no se pide
pedidos = []
paginas = {("OIR", 97): recompra(97, "20/10/2024")}
filas2, est2, parada2, _ = rp.rellenar(PUBLICO, est, AHORA, servidor(paginas, pedidos), pausa=0)
ok(pedidos == [("OIR", 97)] and est2["OIR"]["completo"] and parada2 is None, f"segunda noche: sigue por el 97 y completa OIR ({pedidos})")

# 3. otro error en una ficha: para ese canal; a la tercera ejecución, la salta
estado = {"IP": {"siguiente": 0, "desde": "2024-01-01", "completo": True}}
for intento in (1, 2):
    pedidos = []
    _, estado, parada, _ = rp.rellenar(PUBLICO, estado, AHORA, servidor({("OIR", 99): ValueError("HTTP 500")}, pedidos), pausa=0)
    ok(estado["OIR"]["siguiente"] == 99 and estado["OIR"]["fallos"] == {"99": intento} and parada is None,
       f"error {intento}: el 99 se repite la ejecución siguiente ({estado['OIR']})")
pedidos = []
_, estado, _, _ = rp.rellenar(PUBLICO, estado, AHORA, servidor({("OIR", 99): ValueError("HTTP 500"), ("OIR", 98): recompra(98, "01/01/2024")}, pedidos), pausa=0)
ok(pedidos == [("OIR", 99), ("OIR", 98)] and estado["OIR"]["completo"] and "99" in estado["OIR"]["fallos"],
   f"a la tercera, el 99 se salta y el relleno sigue ({estado['OIR']})")

# 4. tope de fichas por ejecución y página con forma desconocida
pedidos = []
_, est4, _, _ = rp.rellenar(PUBLICO, {}, AHORA, servidor({("IP", 9): ip(9, "01/09/2025"), ("IP", 8): ip(8, "01/08/2025")}, pedidos), limite=1, pausa=0)
ok(pedidos == [("IP", 9)] and est4["IP"]["siguiente"] == 8, f"tope por ejecución ({pedidos})")
_, _, _, problema = rp.rellenar(PUBLICO, {}, AHORA, servidor({("IP", 9): "<html>mantenimiento</html>"}, []), pausa=0)
ok(problema and "no reconoce" in problema, "una página que no es ficha ni «sin datos» para con error (incidencia)")

# 5. solo se guardan comunicados de dividendo y de resultados del IBEX 35, en la carpeta de la caché
carpeta = TMP / "cache" / "cnmv" / "pagos"
carpeta.mkdir(parents=True, exist_ok=True)
import comunicados as cn  # noqa: E402
e = cn.empresas_ibex(pd.Timestamp("2026-12-09"))
leidas = [cn.leer_ficha(flexible(99, "01/06/2025"), "OIR", 99), cn.leer_ficha(recompra(97, "20/10/2024"), "OIR", 97),
          cn.leer_ficha(ip(9, "01/11/2024"), "IP", 9)]
n = rp.acumular(carpeta, leidas, e)
guardado = pd.read_csv(carpeta / "ibex35.csv", dtype=str)
ok(n == 1 and list(guardado["nreg"]) == ["99"] and guardado.loc[0, "caja"] == "dividendos" and guardado.loc[0, "empresa"] == "Iberdrola",
   f"de tres fichas, solo el dividendo de Iberdrola ({list(guardado['nreg'])})")
ok(rp.acumular(carpeta, leidas, e) == 0, "repetir no duplica")
ok(not (TMP / "datos").exists() or not any((TMP / "datos").rglob("*")), "nada fuera de la caché: los datos servidos no se tocan")

# 5b. bajar(): 429 y 503, tiempo de espera y corte de conexión son límites (paran la noche); otro código es un error
class Resp:
    def __init__(self, codigo):
        self.status_code, self.text, self.encoding = codigo, "<html>ficha</html>", None


class Sesion:
    def __init__(self, respuesta):
        self.respuesta = respuesta

    def get(self, *a, **k):
        if isinstance(self.respuesta, Exception):
            raise self.respuesta
        return Resp(self.respuesta)


def tipo_de(respuesta):
    try:
        return rp.bajar(Sesion(respuesta), "OIR", 1)
    except rp.Limite:
        return "límite"
    except rp.requests.RequestException:
        return "error"


r = {k: tipo_de(v) for k, v in {"429": 429, "503": 503, "500": 500, "404": 404, "espera": rp.requests.Timeout("t"),
                                  "corte": rp.requests.ConnectionError("c"), "200": 200}.items()}
ok(r == {"429": "límite", "503": "límite", "500": "error", "404": "error", "espera": "límite", "corte": "límite", "200": "<html>ficha</html>"},
   f"clasificación de las respuestas de la CNMV ({r})")

# 6. fuera de la ventana de madrugada no se pide nada
cn.ahora_madrid = lambda: datetime(2026, 12, 9, 7, 7, tzinfo=MADRID)
rp.requests.Session = lambda: (_ for _ in ()).throw(AssertionError("no debería pedir nada"))
sys.argv = ["relleno_pagos.py"]
ok(rp.main() == 0, "a las 07:07 sale sin pedir nada (la pasada de cnmv no se toca)")
ok(list(rp.VENTANA_HORAS) == [0, 1, 2, 3, 4, 5] and rp.FIN_RELLENO == (5, 30) and rp.PAUSA == 1.0 and rp.DIAS_PAGOS == 765,
   "ventana de 00:00 a 05:30, pausa de 1 s y objetivo de 765 días")
ok(cn.DIAS_HISTORICO == 400, "el histórico público sigue en 400 días")

print(f"{N - len(FALLOS)}/{N} comprobaciones superadas")
sys.exit(1 if FALLOS else 0)
