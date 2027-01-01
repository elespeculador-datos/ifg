"""Pruebas de salidas_bolsa (índice 12). Sin red: FIRDS se simula.

  1. El registro real se lee y cuadra con los informes anuales de la CNMV: 68 salidas de 2000 a 2025, recuento por año
     igual al de salidas_bolsa/trabajo/cnmv_resumen_anual.csv (control con pandas).
  2. Datos simulados con valores conocidos: resumen, huella estable, fragmento con sus marcas, motivos.
  3. Mutaciones del registro que tienen que parar la pasada (DatosRaros).
  4. Revisión con FIRDS simulado: admitida que FIRDS ya no tiene, acción nueva sin revisar, descartes.
  5. Línea de órdenes: --sin-red escribe todo, no reescribe sin cambios, --forzar sí; con FIRDS simulado, código 1
     si hay algo que curar.
  6. Datos abiertos (1.3.0): ficheros legibles (644) aunque la umask sea 077; enlaces de descarga en el fragmento a
     datos.elespeculador.com y nunca a GitHub Pages; ESPEC_DATOS_BASE cambia la dirección y la huella; descartes.csv
     publicado, ordenado y validado, y al día cuando se cura un descarte aunque el registro no cambie.
Uso: python3 salidas_bolsa/pruebas_salidas_bolsa.py
"""
from __future__ import annotations

import csv
import importlib
import io
import json
import os
import re
import stat
import sys
import tempfile
from datetime import date
from pathlib import Path

import requests

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import salidas_bolsa as sb  # noqa: E402

AQUI = Path(__file__).resolve().parent
HOY = date(2026, 12, 2)
FALLOS: list[str] = []
N = 0


def ok(cond: bool, txt: str) -> None:
    global N
    N += 1
    if not cond:
        FALLOS.append(txt)
        print(f"FALLO  {txt}")


def lanza(fn, txt: str) -> None:
    try:
        fn()
    except sb.DatosRaros:
        ok(True, txt)
        return
    ok(False, f"{txt} (no ha lanzado DatosRaros)")


def a_csv(filas: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=sb.CAMPOS, lineterminator="\n")
    w.writeheader()
    w.writerows(filas)
    return buf.getvalue()


def fila(**kw) -> dict:
    base = {c: "" for c in sb.CAMPOS}
    base.update({"empresa": "Alfa", "isin": "ES0000000010", "anio": "2010", "tipo": "OPV", "importe_meur": "100.0",
                 "fuente_oferta": "CNMV, Informe anual 2010, anexo I.2, p. 1 del PDF", "estado": "admitida"})
    base.update(kw)
    return base


SIM = [
    fila(empresa="Alfa & Cía", isin="ES0000000010", anio="2006", primera_sesion="2006-05-10", fuente_primera_sesion="ESMA, FIRDS"),
    fila(empresa="Beta", isin="", anio="2006", tipo="OPS", importe_meur="", estado="excluida", fecha_exclusion="2012-03-01",
         motivo_exclusion="Al haberse liquidado la opa formulada por la propia sociedad", fuente_exclusion="CNMV, Informe anual 2012"),
    fila(empresa="Gamma", isin="", anio="2007", tipo="OPV y OPS", estado="excluida", fecha_exclusion="2015-06-01",
         motivo_exclusion="Fusión por absorción por Delta", fuente_exclusion="CNMV, Informe anual 2015", nombre_hoy="Delta"),
    fila(empresa="Épsilon", isin="ES0000000002", anio="2025", importe_meur="12.5"),
]


# ------------------------------------------------------------------ 1. registro real y control con pandas
texto = (AQUI / "registro.csv").read_text(encoding="utf-8")
real = sb.leer_registro(texto, HOY)
ok(len(real) == 70, f"el registro tiene {len(real)} filas y no 70")
hasta25 = [f for f in real if int(f["anio"]) <= 2025]
ok(len(hasta25) == 68, f"{len(hasta25)} salidas de 2000 a 2025 y no 68")
res_real = sb.resumen(real, HOY)
cnmv = pd.read_csv(AQUI / "trabajo" / "cnmv_resumen_anual.csv")
control = pd.DataFrame(hasta25)["anio"].astype(int).value_counts().reindex(cnmv["anio"], fill_value=0)
ok((control.values == cnmv["salidas_con_oferta_cnmv"].values).all(), "recuento por año distinto del de la CNMV (pandas)")
ok(all(res_real["por_anio"][str(a)] == int(n) for a, n in zip(cnmv["anio"], cnmv["salidas_con_oferta_cnmv"])),
   "resumen()['por_anio'] distinto del de la CNMV")
ok(res_real["admitidas"] + res_real["excluidas"] == 70, "admitidas + excluidas != 70")
ok(res_real["anios_sin_salidas"] == [2003, 2008, 2009, 2012, 2013, 2019, 2023], f"años sin salidas: {res_real['anios_sin_salidas']}")
ok(res_real["anios_max"] == [2006, 2007] and res_real["maximo"] == 10, "años con más salidas")
ok(all(f["fuente_oferta"].startswith("CNMV") for f in real), "alguna oferta sin fuente de la CNMV")
ok(all(not f["primera_sesion"] or f["fuente_primera_sesion"] for f in real), "primera sesión sin fuente")
ok(sum(1 for f in real if f["primera_sesion"]) >= 67, "menos de 67 primeras sesiones con fuente")
# control de la primera sesión: registro de folletos de admisión de la CNMV frente a FIRDS (pandas)
adm = pd.read_csv(AQUI / "trabajo" / "cnmv_admisiones.csv", dtype=str).fillna("")
ctl = adm[adm["uso"] == "control"]
ctl18 = ctl[ctl["fecha_admision_cnmv"] <= "2018-12-31"]
ok(len(ctl18) == 13 and (ctl18["fecha_admision_cnmv"] == ctl18["primera_sesion_firds"]).all(),
   "de 2002 a 2018, registro de admisión y FIRDS no coinciden en las 13 salidas con las dos fechas")
ctl26 = ctl[ctl["fecha_admision_cnmv"] > "2018-12-31"]
ok(len(ctl26) == 2 and ((pd.to_datetime(ctl26["primera_sesion_firds"]) - pd.to_datetime(ctl26["fecha_admision_cnmv"])).dt.days == 1).all(),
   "en 2026 la CNMV registra la admisión la víspera de la primera sesión (TSK y Digi)")
alta = adm[adm["alta_informe_anual"] != ""]
ok(len(alta) == 7 and (alta["alta_informe_anual"] == alta["fecha_admision_cnmv"]).sum() == 5,
   "«Alta» de los informes anuales 2000-2002: coincide en 5 de 7 (no en Prisa ni Iberia)")
por_emp = {f["empresa"]: f for f in real}
usadas = adm[adm["uso"] == "primera sesión"]
ok(len(usadas) == 19 and all(por_emp[e]["primera_sesion"] == d and "registro de folletos de admisión" in por_emp[e]["fuente_primera_sesion"]
                             for e, d in zip(usadas["empresa"], usadas["fecha_admision_cnmv"])),
   "primera sesión distinta de la del registro de admisión o sin citarlo")
ok({f["empresa"] for f in real if not f["primera_sesion"]} == set(adm[adm["uso"] == "por confirmar"]["empresa"]),
   "las primeras sesiones por confirmar no son Prisa, Iberia y Enel Green Power")
ok(all(f["fecha_exclusion"] for f in real if f["estado"] == "excluida") and res_real["excluidas_sin_motivo"] == 0,
   "alguna excluida sin fecha o sin motivo")
frag_real = sb.fragmento(real, res_real, sb.huella(real), "2026-12-03", "2026-12-03", False)
ok("fecha por confirmar" not in frag_real, "el fragmento real tiene exclusiones sin fecha")
calc = {f["empresa"]: f["importe_meur"] for f in real if f["importe_nota"].startswith("Cálculo propio")}
ok(calc == {"Gestevisión Telecinco": "865.9", "Amadeus IT Holding": "1444.4", "Enel Green Power": "71.4",
            "Puig Brands": "2744.5", "Cox ABG Group (Cox)": "176.9"}, f"importes de cálculo propio ({calc})")
ok(all(x in frag_real for x in ("865,9*", "1.444,4*", "71,4*", "2.744,5*", "176,9*")) and frag_real.count("*</td>") == 5,
   "el fragmento marca con asterisco solo los cinco importes calculados")
# control: los calculados cuadran con los totales anuales de la CNMV (OPV de 2010 y OPS de 2024)
ok(round(534.372168 + 44601757 * 1.6 / 1e6, 1) == 605.7, "OPV de 2010: Amadeus más Enel Green Power")
ok(round(51020408 * 24.5 / 1e6 + 134.53 + 17106549 * 10.23 / 1e6, 1) == 1559.5, "OPS de 2024: Puig más Cox")
ok(round((82727280 + 36957382 + 11621906) * 11 / 1e6, 1) == 1444.4 and round((74185584 + 11127837) * 10.15 / 1e6, 1) == 865.9
   and round((51020408 + 55510204) * 24.5 / 1e6 + 134.53, 1) == 2744.5 and round(17106549 * 10.23 / 1e6 + 1.89, 1) == 176.9,
   "los importes del registro salen de acciones por precio")
ok(len(re.findall(r"<tr><td>\d{4}</td><td>(?:(?!</td>).)*</td><td>—</td>", frag_real)) == 3, "filas sin primera sesión en el fragmento")
ok(not any("bolsamadrid" in json.dumps(f).lower() or "bmerv" in json.dumps(f).lower() for f in real),
   "el registro cita a BME como fuente")
desc = sb.leer_descartes((AQUI / "descartes.csv").read_text(encoding="utf-8"))
ok(not set(desc) & {f["isin"] for f in real if f["isin"]}, "un ISIN está a la vez en el registro y en descartes")

# ------------------------------------------------------------------ 2. datos simulados
sim = sb.leer_registro(a_csv(SIM), HOY)
r = sb.resumen(sim, HOY)
ok((r["salidas"], r["admitidas"], r["excluidas"]) == (4, 2, 2), f"resumen simulado {r['salidas'], r['admitidas'], r['excluidas']}")
ok(r["motivos"] == {"fusión": 1, "opa": 1}, f"motivos simulados {r['motivos']}")
ok(r["por_anio"]["2006"] == 2 and r["por_anio"]["2007"] == 1 and r["por_anio"]["2025"] == 1, "por año simulado")
ok(r["anios_max"] == [2006] and 2000 in r["anios_sin_salidas"] and 2026 not in r["anios_sin_salidas"], "máximo y huecos simulados")
h1 = sb.huella(sim)
ok(h1 == sb.huella(sb.leer_registro(a_csv(SIM), HOY)) and len(h1) == 12, "huella no estable")
ok(h1 != sb.huella(sb.leer_registro(a_csv(SIM[:3] + [fila(empresa="Épsilon", isin="ES0000000002", anio="2025", importe_meur="12.6")]), HOY)),
   "la huella no cambia al cambiar un importe")
frag = sb.fragmento(sim, r, h1, "2026-12-02", "2026-12-02", True)
ok(frag.startswith(f"<!-- salidas_bolsa:inicio {h1} -->") and frag.endswith("<!-- salidas_bolsa:fin -->"), "marcas del fragmento")
ok("Alfa &amp; Cía" in frag and "Alfa & Cía" not in frag, "el nombre no se escapa en HTML")
ok("hoy Delta" in frag and "Excluida el 01/03/2012 (opa)" in frag and "Excluida el 01/06/2015 (fusión)" in frag, "columna Hoy")
ok("<strong>4 empresas</strong>" in frag and "1 por fusión y 1 tras una opa" in frag, "frase de entrada")
ok("El año con más salidas fue 2006, con 2." in frag, "frase de máximos en singular")
ok("12,5" in frag and "100,0" in frag and "—" in frag, "formato de importes")
ok("$" not in frag and "ESMA no respalda esta publicación" in frag and "no es una recomendación" in frag, "pie del fragmento")
filas_tabla = frag.count("<tr><td>")
ok(filas_tabla == 4, f"la tabla tiene {filas_tabla} filas")
ok(frag.index("Épsilon") < frag.index("Alfa"), "la tabla no va de lo más reciente a lo más antiguo")
ok(sb.motivo_corto("Exclusión por fusión tras la finalización de la liquidación de la opa formulada por X") == "opa", "opa antes que fusión")
ok(sb.motivo_corto("Por acuerdo del Comité Ejecutivo de la CNMV.") == "acuerdo de la CNMV", "motivo CNMV")
ok(sb.motivo_corto("Otros.") == "otros motivos", "motivo otros")

# ------------------------------------------------------------------ 3. mutaciones
def con(i, **kw):
    filas = [dict(f) for f in SIM]
    filas[i].update(kw)
    return lambda: sb.leer_registro(a_csv(filas), HOY)

lanza(con(0, primera_sesion="2006-13-01"), "fecha imposible")
lanza(con(0, primera_sesion="2006-05-10", fuente_primera_sesion=""), "primera sesión sin fuente")
lanza(con(0, primera_sesion="2009-01-01"), "primera sesión que no casa con el año")
lanza(con(0, isin=""), "admitida sin ISIN")
lanza(con(0, isin="ES00000000X1"), "ISIN con formato malo")
lanza(con(3, isin="ES0000000010"), "ISIN repetido")
lanza(con(1, empresa="Alfa & Cía"), "empresa repetida")
lanza(con(0, tipo="OPA"), "tipo desconocido")
lanza(con(0, importe_meur="cien"), "importe no numérico")
lanza(con(0, importe_meur="-5"), "importe negativo")
lanza(con(0, importe_nota="Cálculo propio sin documento"), "cálculo propio sin documento de la CNMV")
lanza(con(0, importe_meur="", importe_nota="Cálculo propio con la CNMV"), "cálculo propio sin importe")
lanza(con(0, anio="1999"), "año anterior a 2000")
lanza(con(0, anio="2027"), "año futuro")
lanza(con(0, fuente_oferta="BME"), "oferta sin la CNMV como fuente")
lanza(con(0, estado="suspendida"), "estado desconocido")
lanza(con(0, fecha_exclusion="2010-01-01", motivo_exclusion="x", fuente_exclusion="CNMV"), "admitida con exclusión")
lanza(con(1, fuente_exclusion=""), "exclusión sin fuente")
lanza(con(1, fecha_exclusion=""), "motivo de exclusión sin fecha")
lanza(lambda: sb.leer_registro(a_csv(SIM).replace("empresa,", "compañía,", 1), HOY), "columnas cambiadas")
lanza(lambda: sb.leer_registro(a_csv([]), HOY), "registro vacío")
lanza(lambda: sb.leer_descartes("isin,nombre,motivo\nES123,x,y\n"), "descarte con ISIN malo")
lanza(lambda: sb.leer_descartes("isin,nombre,motivo\nES0000000028,x,\n"), "descarte sin motivo")
g = [dict(f) for f in SIM]
g[2].update(primera_sesion="2007-06-01", fuente_primera_sesion="ESMA, FIRDS", fecha_exclusion="2007-01-01")
lanza(lambda: sb.leer_registro(a_csv(g), HOY), "excluida antes de su primera sesión")

# ------------------------------------------------------------------ 4. revisión con FIRDS simulado
class Resp:
    def __init__(self, docs):
        self.docs = docs
    def raise_for_status(self):
        pass
    def json(self):
        return {"response": {"docs": self.docs}}


class Sesion:
    """Responde como FIRDS: estado de ISIN conocidos y acciones nuevas en XMAD."""
    def __init__(self, vivos, nuevas):
        self.vivos, self.nuevas, self.consultas = vivos, nuevas, []
    def get(self, url, params=None, timeout=None, headers=None):
        q = params["q"]
        self.consultas.append((q, params.get("fq")))
        if "mrkt_trdng_start_date:[" in q and "gnr_cfi_code" in q:
            raise requests.HTTPError("504 Server Error: Gateway Time-out")  # como FIRDS desde el 17/12/2026
        if "mrkt_trdng_start_date:[" in (params.get("fq") or ""):
            return Resp(self.nuevas)
        docs = []
        for isin, vivo in self.vivos.items():
            if isin in q:
                docs.append({"isin": isin, "mic": "XMAD", "gnr_full_name": isin, "mrkt_trdng_start_date": "2006-05-10T00:00:00Z",
                             "mrkt_trdng_trmination_date": None if vivo else "2026-11-30T23:59:59Z"})
                docs.append({"isin": isin, "mic": "CHIX", "mrkt_trdng_start_date": "2017-01-03T00:00:00Z", "mrkt_trdng_trmination_date": None})
        return Resp(docs)
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


s = Sesion({"ES0000000010": True, "ES0000000002": False},
           [{"isin": "ES0000000002", "mic": "XMAD", "gnr_full_name": "EPSILON", "mrkt_trdng_start_date": "2026-03-01T00:00:00Z"},
            {"isin": "ES0000000036", "mic": "XMAD", "gnr_full_name": "NUEVA SA", "mrkt_trdng_start_date": "2026-11-20T00:00:00Z"},
            {"isin": "ES0000000044", "mic": "XMAD", "gnr_full_name": "CAMBIO DE ISIN", "mrkt_trdng_start_date": "2026-10-01T00:00:00Z"},
            {"isin": "ES0000000097", "mic": "CHIX", "gnr_full_name": "OTRO CENTRO", "mrkt_trdng_start_date": "2026-10-01T00:00:00Z"},
            {"isin": "ES0000000051", "mic": "XMAD", "gnr_full_name": "FUERA DEL INTERVALO", "mrkt_trdng_start_date": "2025-12-30T00:00:00Z"}])
est = sb.estado_firds(s, ["ES0000000010", "ES0000000002"])
ok(est["ES0000000010"]["admitida"] and not est["ES0000000002"]["admitida"] and est["ES0000000002"]["fin"] == "2026-11-30",
   f"estado_firds simulado {est}")
nv = sb.nuevas_firds(s, date(2026, 1, 1), HOY)
ok([v["isin"] for v in nv] == ["ES0000000002", "ES0000000044", "ES0000000036"], f"nuevas_firds simulado {nv}")
q_nuevas = [c for c in s.consultas if c[1]]
ok(len(q_nuevas) == 1 and "mrkt_trdng_start_date" not in q_nuevas[0][0] and "gnr_cfi_code" in q_nuevas[0][0]
   and q_nuevas[0][1] == f"mrkt_trdng_start_date:[2026-01-01T00:00:00Z TO {HOY.isoformat()}T23:59:59Z]",
   f"nuevas_firds: el intervalo va como filtro (fq), no en q (FIRDS da 504): {s.consultas}")
pr = sb.revisar(sim, est, nv, {"ES0000000044": "cambio de ISIN"})
ok(len(pr) == 2 and "Épsilon" in pr[0] and "2026-11-30" in pr[0] and "NUEVA SA (ES0000000036)" in pr[1], f"revisar simulado {pr}")
ok(sb.revisar(sim, None, None, {}) == [], "sin FIRDS no hay problemas")

# ------------------------------------------------------------------ 5. línea de órdenes
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    reg = d / "registro.csv"
    reg.write_text(a_csv(SIM), encoding="utf-8")
    sal = d / "salida"
    args = ["--salida", str(sal), "--registro", str(reg), "--descartes", str(d / "no-existe.csv"), "--hoy", "2026-12-02"]
    ok(sb.main(args + ["--sin-red"]) == 0, "--sin-red no termina en 0")
    for p in ("fragmento-wp.html", "index.html", "datos/salidas.csv", "datos/descartes.csv", "datos/ultima.json"):
        ok((sal / p).exists(), f"falta {p}")
    frag1 = (sal / "fragmento-wp.html").read_text(encoding="utf-8")
    ok(frag1.count("<!-- salidas_bolsa:inicio ") == 1 and frag1.count("<!-- salidas_bolsa:fin -->") == 1, "marcas en el fichero")
    ultima = json.loads((sal / "datos/ultima.json").read_text(encoding="utf-8"))
    ok(ultima["huella"] == h1 and ultima["resumen"]["salidas"] == 4 and ultima["problemas"] == [], "ultima.json")
    csvs = list(csv.DictReader(open(sal / "datos/salidas.csv", encoding="utf-8")))
    ok(len(csvs) == 4 and csvs[1]["motivo_exclusion_corto"] == "opa", "salidas.csv")
    mt = (sal / "fragmento-wp.html").stat().st_mtime_ns
    ok(sb.main(args + ["--sin-red"]) == 0 and (sal / "fragmento-wp.html").stat().st_mtime_ns == mt, "reescribe sin cambios")
    ok(sb.main(args + ["--sin-red", "--forzar"]) == 0 and (sal / "fragmento-wp.html").stat().st_mtime_ns != mt, "--forzar no reescribe")
    viejo = sb.requests.Session
    sb.requests.Session = lambda: Sesion({"ES0000000010": True, "ES0000000002": True}, [])
    try:
        ok(sb.main(args) == 0, "con FIRDS simulado y todo en orden no termina en 0")
        sb.requests.Session = lambda: Sesion({"ES0000000010": True, "ES0000000002": False}, [])
        ok(sb.main(args) == 1, "con una admitida que FIRDS ya no tiene no termina en 1")
        ok(json.loads((sal / "datos/ultima.json").read_text(encoding="utf-8"))["problemas"], "ultima.json no guarda los problemas")

        # 21/12/2026: FIRDS dio 504 a la búsqueda de altas (06:50 UTC) y la pasada no escribió nada (código 2).
        class Sesion504(Sesion):
            def __init__(self, caer):
                super().__init__({"ES0000000010": True, "ES0000000002": True}, [])
                self.caer = caer

            def get(self, url, params=None, timeout=None, headers=None):
                es_altas = "mrkt_trdng_start_date:[" in (params.get("fq") or "")
                if (self.caer == "altas" and es_altas) or self.caer == "todo":
                    self.consultas.append((params["q"], params.get("fq")))
                    raise requests.HTTPError("504 Server Error: Gateway Time-out")
                return super().get(url, params, timeout, headers)

        esperas = []
        viejo_sleep = sb.time.sleep
        sb.time.sleep = esperas.append
        try:
            ses = Sesion504("altas")
            sb.requests.Session = lambda: ses
            (sal / "fragmento-wp.html").unlink()
            # 29 y 31/12/2026: otra vez 504 a las 06:50 UTC, con la búsqueda contestando en segundos dos horas después.
            # Si la última búsqueda buena es reciente, es un aviso y no una incidencia.
            ult = sal / "datos/ultima.json"
            antes = json.loads(ult.read_text(encoding="utf-8"))
            ok(antes["altas_consultadas"] == "2026-12-02" and sb.ultimas_altas(sal) == date(2026, 12, 2), "la pasada buena anota la fecha de la búsqueda de altas")
            import contextlib, io

            def pasada(dia: str) -> tuple[int, str]:
                salida_txt = io.StringIO()
                with contextlib.redirect_stdout(salida_txt):
                    codigo = sb.main(args[:-1] + [dia])
                return codigo, salida_txt.getvalue()

            codigo, texto = pasada("2026-12-02")
            ok(codigo == 0 and (sal / "fragmento-wp.html").exists() and "AVISO  FIRDS no ha contestado a la búsqueda de altas nuevas" in texto
               and "la última buena es del 2026-12-02, hace 0 días" in texto,
               f"si FIRDS no contesta a las altas el mismo día de una búsqueda buena: escribe la página, avisa y termina en 0 ({codigo})")
            ok(esperas == [15, 30, 60] and sum(1 for c in ses.consultas if c[1]) == 4,
               f"altas: cuatro intentos con esperas de 15, 30 y 60 s ({esperas})")
            u = json.loads(ult.read_text(encoding="utf-8"))
            ok(u["firds_consultado"] and u["consultado"] == HOY.isoformat(), "con el estado de FIRDS al día, consultado = hoy")
            ok(u["altas_consultadas"] == "2026-12-02" and u["nuevas_en_xmad"] is None, "sin búsqueda de altas, su fecha no avanza")
            codigo, texto = pasada("2026-12-05")
            ok(codigo == 0 and "hace 3 días" in texto and json.loads(ult.read_text(encoding="utf-8"))["altas_consultadas"] == "2026-12-02",
               f"tres días sin altas (viernes fallido y fin de semana): todavía aviso, código 0 ({codigo})")
            codigo, texto = pasada("2026-12-06")
            ok(codigo == 1 and "hace 4 días" in texto, f"cuatro días sin altas: código 1, se abre la incidencia ({codigo})")
            codigo, texto = pasada("2026-12-01")
            ok(codigo == 1, f"una fecha de altas posterior a la de la pasada no vale como reciente ({codigo})")
            guardado = ult.read_text(encoding="utf-8")
            sin_fecha = json.loads(guardado)
            del sin_fecha["altas_consultadas"]
            ult.write_text(json.dumps(sin_fecha), encoding="utf-8")
            codigo, texto = pasada("2026-12-02")
            ok(codigo == 1 and "no consta ninguna búsqueda buena" in texto and sb.ultimas_altas(sal) is None,
               f"salida anterior sin fecha de altas (versión 1.3.0): código 1 ({codigo})")
            ult.write_text("{no es json", encoding="utf-8")
            ok(sb.ultimas_altas(sal) is None and pasada("2026-12-02")[0] == 1, "ultima.json ilegible: sin fecha, código 1")
            ult.unlink()
            ok(sb.ultimas_altas(sal) is None and pasada("2026-12-02")[0] == 1, "sin salida anterior: código 1")
            # una búsqueda buena después de los fallos vuelve a poner la fecha, y un problema de verdad sigue parando
            esperas.clear()
            sb.requests.Session = lambda: Sesion({"ES0000000010": True, "ES0000000002": True}, [])
            codigo, texto = pasada("2026-12-07")
            ok(codigo == 0 and "AVISO" not in texto and sb.ultimas_altas(sal) == date(2026, 12, 7), f"la búsqueda buena siguiente pone la fecha al día ({codigo})")

            class Sesion504Mala(Sesion504):
                def __init__(self):
                    super().__init__("altas")
                    self.vivos = {"ES0000000010": True, "ES0000000002": False}

            mala = Sesion504Mala()
            sb.requests.Session = lambda: mala
            codigo, texto = pasada("2026-12-07")
            ok(codigo == 1 and "CURAR" in texto and "AVISO" in texto, f"con altas sin contestar pero una admitida que FIRDS ya no tiene: código 1 ({codigo})")
            esperas.clear()
            sb.requests.Session = lambda: Sesion({"ES0000000010": True, "ES0000000002": True}, [])
            # La fecha de «consultado el …» de la página avanza con cada consulta a FIRDS, aunque no cambie ninguna salida.
            frag = sal / "fragmento-wp.html"
            ok(pasada("2026-12-08")[0] == 0 and "consultado el 08/12/2026" in frag.read_text(encoding="utf-8"), "la página dice el día de la última consulta a FIRDS")
            u8 = json.loads(ult.read_text(encoding="utf-8"))
            mt8 = frag.stat().st_mtime_ns
            codigo, texto = pasada("2026-12-08")
            ok(codigo == 0 and frag.stat().st_mtime_ns == mt8 and "sin cambios" in texto, "otra pasada el mismo día no reescribe la página")
            codigo, texto = pasada("2026-12-09")
            u9 = json.loads(ult.read_text(encoding="utf-8"))
            ok(codigo == 0 and frag.stat().st_mtime_ns != mt8 and "consultado el 09/12/2026" in frag.read_text(encoding="utf-8")
               and "consultado el 08/12/2026" not in frag.read_text(encoding="utf-8"),
               "al día siguiente, sin cambios en las salidas, la página pasa a decir la consulta nueva")
            ok(u9["huella"] == u8["huella"] and u9["fecha_publicacion"] == u8["fecha_publicacion"] and u9["consultado"] == "2026-12-09"
               and f"Datos actualizados el {u8['fecha_publicacion'][8:]}/{u8['fecha_publicacion'][5:7]}/{u8['fecha_publicacion'][:4]}" in frag.read_text(encoding="utf-8"),
               "la fecha de «datos actualizados» sigue siendo la del último cambio de los datos")
            mt9 = frag.stat().st_mtime_ns
            salida_txt = io.StringIO()
            with contextlib.redirect_stdout(salida_txt):
                codigo = sb.main(args[:-1] + ["2026-12-10", "--sin-red"])
            ok(codigo == 0 and frag.stat().st_mtime_ns == mt9 and json.loads(ult.read_text(encoding="utf-8"))["consultado"] == "2026-12-09",
               "una pasada sin consultar FIRDS no mueve la fecha ni reescribe la página")
            sb.requests.Session = lambda: Sesion504("altas")
            codigo, texto = pasada("2026-12-10")
            ok(codigo == 0 and "consultado el 10/12/2026" in frag.read_text(encoding="utf-8") and "AVISO" in texto,
               "con el estado comprobado y las altas sin contestar, la fecha de consulta también avanza")
            esperas.clear()
            sb.requests.Session = lambda: Sesion({"ES0000000010": True, "ES0000000002": True}, [])
            ult.unlink()
            frag.unlink()
            ok(pasada("2026-12-02")[0] == 0, "vuelta al estado de partida")
            ses = Sesion504("altas")
            sb.requests.Session = lambda: ses
            esperas.clear()
            sb.requests.Session = lambda: Sesion504("todo")
            ok(sb.main(args) == 2, "si FIRDS no contesta al estado de las salidas, termina en 2 sin escribir")
        finally:
            sb.time.sleep = viejo_sleep
    finally:
        sb.requests.Session = viejo
    reg.write_text(a_csv(SIM).replace("2006-05-10", "2006-05-40"), encoding="utf-8")
    ok(sb.main(args + ["--sin-red"]) == 2, "registro inválido no termina en 2")

# ------------------------------------------------------------------ 6. datos abiertos (1.3.0)
DESC = ("isin,nombre,motivo\n"
        "ES0000000044,Zeta Nueva,cambio de ISIN\n"
        "ES0000000036,Alfa Growth,\"Ya cotizaba en BME Growth, sin oferta\"\n")
ok("datos.elespeculador.com/salidas_bolsa/" in sb.PAGES and "github" not in sb.PAGES, f"PAGES por defecto: {sb.PAGES}")
frag6 = sb.fragmento(sim, r, h1, "2026-12-02", "2026-12-02", True)
for ruta in ("datos/salidas.csv", "datos/descartes.csv"):
    ok(f'href="https://datos.elespeculador.com/salidas_bolsa/{ruta}"' in frag6, f"falta el enlace a {ruta} en el fragmento")
ok('href="https://datos.elespeculador.com/salidas_bolsa/"' in frag6, "falta el enlace a la página de datos")
ok("github" not in frag6.lower(), "el fragmento enlaza a GitHub")
ok(frag6.index("Descargar los datos") < frag6.index("<!-- salidas_bolsa:fin -->"), "las descargas quedan fuera de las marcas")
ok(sb.csv_descartes(DESC).splitlines() == ["isin,nombre,motivo", "ES0000000036,Alfa Growth,\"Ya cotizaba en BME Growth, sin oferta\"",
                                            "ES0000000044,Zeta Nueva,cambio de ISIN"], "descartes.csv ordenado por nombre")
lanza(lambda: sb.csv_descartes("isin,nombre,motivo\nES000000004X,Mala,cambio\n"), "descartes.csv con ISIN inválido")
reales = list(csv.DictReader(io.StringIO(sb.csv_descartes((AQUI / "descartes.csv").read_text(encoding="utf-8")))))
ok(len(reales) == len(sb.leer_descartes((AQUI / "descartes.csv").read_text(encoding="utf-8"))) and all(f["nombre"] for f in reales),
   "descartes.csv real: todas las filas, con nombre")
viejo_env = os.environ.get("ESPEC_DATOS_BASE")
os.environ["ESPEC_DATOS_BASE"] = "https://otro.ejemplo/"
try:
    sb2 = importlib.reload(sb)
    ok(sb2.PAGES == "https://otro.ejemplo/salidas_bolsa/", f"ESPEC_DATOS_BASE no cambia PAGES: {sb2.PAGES}")
    ok(sb2.huella(sim) != h1, "la huella no cambia con la dirección de los datos")
    ok('href="https://otro.ejemplo/salidas_bolsa/datos/salidas.csv"' in sb2.fragmento(sim, r, h1, "2026-12-02", "2026-12-02", True),
       "el fragmento no sigue a ESPEC_DATOS_BASE")
finally:
    if viejo_env is None:
        os.environ.pop("ESPEC_DATOS_BASE", None)
    else:
        os.environ["ESPEC_DATOS_BASE"] = viejo_env
    sb = importlib.reload(sb)
ok(sb.huella(sim) == h1, "la huella no vuelve a la de antes")
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    reg = d / "registro.csv"
    reg.write_text(a_csv(SIM), encoding="utf-8")
    desc = d / "descartes.csv"
    desc.write_text(DESC, encoding="utf-8")
    sal = d / "salida"
    args = ["--salida", str(sal), "--registro", str(reg), "--descartes", str(desc), "--hoy", "2026-12-02", "--sin-red"]
    umask = os.umask(0o077)
    try:
        ok(sb.main(args) == 0, "con descartes, --sin-red no termina en 0")
    finally:
        os.umask(umask)
    for p in ("fragmento-wp.html", "index.html", "datos/salidas.csv", "datos/descartes.csv", "datos/ultima.json"):
        modo = stat.S_IMODE((sal / p).stat().st_mode)
        ok(modo == 0o644, f"{p} con permisos {oct(modo)} (nginx no lo podría servir)")
    ok((sal / "datos/descartes.csv").read_text(encoding="utf-8") == sb.csv_descartes(DESC), "descartes.csv publicado")
    ok('href="datos/descartes.csv"' in (sal / "index.html").read_text(encoding="utf-8"), "index.html sin enlace a descartes.csv")
    ok(json.loads((sal / "datos/ultima.json").read_text(encoding="utf-8"))["datos_abiertos"] == sb.PAGES, "ultima.json sin datos_abiertos")
    (sal / "datos/descartes.csv").unlink()
    mt = (sal / "fragmento-wp.html").stat().st_mtime_ns
    ok(sb.main(args) == 0 and (sal / "datos/descartes.csv").exists(), "si falta descartes.csv no lo vuelve a escribir")
    # Curar un descarte no cambia la huella: su CSV público se actualiza solo, y lo demás no se toca.
    DESC2 = DESC + "ES0000000051,Beta Agrupada,cambio de ISIN por agrupación de acciones\n"
    intactos = ("fragmento-wp.html", "index.html", "datos/salidas.csv")
    mts = {p: (sal / p).stat().st_mtime_ns for p in intactos}
    huella_antes = json.loads((sal / "datos/ultima.json").read_text(encoding="utf-8"))["huella"]
    desc.write_text(DESC2, encoding="utf-8")
    ok(sb.main(args) == 0, "con un descarte nuevo, --sin-red no termina en 0")
    ok((sal / "datos/descartes.csv").read_text(encoding="utf-8") == sb.csv_descartes(DESC2),
       "un descarte nuevo no llega a datos/descartes.csv si el registro no cambia")
    ok(stat.S_IMODE((sal / "datos/descartes.csv").stat().st_mode) == 0o644, "descartes.csv actualizado sin permisos 644")
    ok(all((sal / p).stat().st_mtime_ns == mts[p] for p in intactos), "un descarte nuevo reescribe lo que no ha cambiado")
    ok(json.loads((sal / "datos/ultima.json").read_text(encoding="utf-8"))["huella"] == huella_antes,
       "un descarte nuevo cambia la huella")
    mt_desc = (sal / "datos/descartes.csv").stat().st_mtime_ns
    ok(sb.main(args) == 0 and (sal / "datos/descartes.csv").stat().st_mtime_ns == mt_desc,
       "descartes.csv se reescribe sin que cambien los descartes")
    ok(not sb._publicado(sal / "datos/no-existe.csv", "") and sb._publicado(sal / "datos/descartes.csv", sb.csv_descartes(DESC2)),
       "_publicado no distingue el fichero que falta del que coincide")
    desc.write_text("isin,nombre,motivo\nES0000000044,Zeta,\n", encoding="utf-8")
    ok(sb.main(args) == 2, "descartes.csv inválido no termina en 2")

print(f"{N - len(FALLOS)}/{N} comprobaciones correctas")
sys.exit(1 if FALLOS else 0)
