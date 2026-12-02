"""Genera salidas_bolsa/registro.csv (lista curada, sin datos de BME) a partir de los ficheros de trabajo
de la CNMV y de las consultas a FIRDS. Se ejecutó una vez el 02/12/2026; desde entonces registro.csv se cura a mano."""
import csv, json, os, re, sys
T = "/home/claude/ifg/salidas_bolsa/trabajo/"
F = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/indice12/"
trab = list(csv.DictReader(open(T + "cnmv_salidas_trabajo.csv", encoding="utf-8")))
excl = {r["empresa_48"]: r for r in csv.DictReader(open(T + "cnmv_exclusiones.csv", encoding="utf-8"))}
firds = {r["empresa_48"]: r for r in csv.DictReader(open(T + "firds_estado.csv", encoding="utf-8"))}
# Primera sesión confirmada en FIRDS (fecha de inicio de negociación en XMAD) para acciones excluidas o con ISIN cambiado,
# buscadas por nombre o por el ISIN anterior el 02/12/2026: empresa de la #48 -> (ISIN consultado, nombre en FIRDS, inicio, fin)
POR_NOMBRE = {
 "Applus Services": ("ES0105022000","APPLUS SERVICES, S.A.","2014-05-09","2024-11-26"),
 "Saeta Yield": ("ES0105058004","SAETA YIELD, S.A.","2015-02-16","2018-07-03"),
 "Euskaltel": ("ES0105075008","EUSKALTEL, S.A.","2015-07-01","2021-08-31"),
 "Bolsas y Mercados Españoles (BME)": ("ES0115056139","BOLSAS Y MERCADOS ESPAÑOLES, SOCIEDAD HOLDING…","2006-07-14","2020-09-29"),
 "Telepizza Group": ("ES0105128005","TELEPIZZA GROUP, S.A.","2016-04-27","2019-07-25"),
 "Parques Reunidos Servicios Centrales": ("ES0105131009","PARQUES REUNIDOS SERVICIOS CENTRALES","2016-04-29","2019-12-04"),
 "Solarpack Corporación Tecnológica": ("ES0105385001","SOLARPACK CORPORACION TECNOLOGICA","2018-12-05","2021-12-27"),
 "Opdenergy Holding": ("ES0105544003","OPDENERGY HOLDING, S.A.","2022-07-22","2024-04-17"),
 "Árima Real Estate SOCIMI": ("ES0105376000","ARIMA REAL ESTATE SOCIMI, S.A.","2018-10-23","2026-02-17"),
 "Aena": ("ES0105046009","AENA, S.M.E., S.A.","2015-02-11","2025-06-18"),
 "Gestevisión Telecinco": ("ES0152503035","MEDIASET ESPAÑA COMUNICACION","2004-06-24","2023-05-02"),
 "Lar España Real Estate SOCIMI": ("ES0105015012","LAR ESPAÑA REAL ESTATE SOCIMI","2014-03-05","2025-02-13"),
 "Cintra (Concesiones de Infraestructuras de Transporte)": ("ES0118900010","FERROVIAL, S.A.","2004-10-27","2023-06-15"),
}
TIPO = {"OPV":"OPV","OPS":"OPS","combinada":"OPV y OPS","OPS y OPV":"OPV y OPS","no consta":""}
reg48 = list(csv.DictReader(open(F + "registro48.csv", encoding="utf-8")))  # copia local de la #48 solo para emparejar nombres e ISIN
por_emp = {r["empresa"]: r for r in reg48}
filas = []
for t in trab:
    e = t["empresa_48"]; r48 = por_emp[e]
    fi = firds.get(e, {})
    ps = fps = ""
    if fi.get("isin"):
        docs = json.load(open(F + f"firds/{fi['isin']}.json"))["response"]["docs"]
        ini = sorted({d["mrkt_trdng_start_date"][:10] for d in docs if d.get("mic") == "XMAD" and d.get("mrkt_trdng_start_date")})
        if r48["fecha_primera_sesion"] in ini:
            ps, fps = r48["fecha_primera_sesion"], f"ESMA, FIRDS: inicio de negociación en XMAD de {fi['isin']}"
    if not ps and e in POR_NOMBRE:
        isin, nom, ini, fin = POR_NOMBRE[e]
        if ini == r48["fecha_primera_sesion"]:
            ps, fps = ini, f"ESMA, FIRDS: inicio de negociación en XMAD de {isin} ({nom})"
    x = excl.get(e)
    admitida = fi.get("firds", "").startswith("admitida")
    estado = "admitida" if admitida else "excluida"
    if e.startswith("Lar España"):
        estado = "excluida"
    nombre_hoy = ""
    if x and x["nombre_cnmv"] and x["nombre_cnmv"].lower()[:12] not in e.lower():
        nombre_hoy = x["nombre_cnmv"]
    filas.append({
        "empresa": e, "nombre_hoy": nombre_hoy, "isin": fi.get("isin", "") if admitida else "",
        "anio": t["anio"], "tipo": TIPO[t["tipo_cnmv"]], "importe_meur": t["importe_cnmv_meur"], "importe_nota": t["detalle_importe"],
        "fecha_registro_cnmv": t["fecha_cnmv"], "fuente_oferta": t["fuente_cnmv"],
        "primera_sesion": ps, "fuente_primera_sesion": fps,
        "estado": estado,
        "fecha_exclusion": x["fecha_exclusion_cnmv"] if x else "", "motivo_exclusion": x["motivo_cnmv"] if x else "",
        "fuente_exclusion": (x["fuente_cnmv"] if x and x["fecha_exclusion_cnmv"] else "") if x else "",
        "notas": "",
    })
# 2026: TSK y Digi, todavía sin informe anual de la CNMV; quedan fuera hasta confirmarlas con un documento de la CNMV
campos = list(filas[0].keys())
with open("/home/claude/ifg/salidas_bolsa/registro.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=campos); w.writeheader(); w.writerows(filas)
print(len(filas), "filas;", sum(1 for f in filas if f["primera_sesion"]), "con primera sesión de FIRDS;",
      sum(1 for f in filas if f["estado"] == "admitida"), "admitidas;", sum(1 for f in filas if f["fecha_exclusion"]), "exclusiones con fuente")
