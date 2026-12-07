"""Aplica a salidas_bolsa/registro.csv las primeras sesiones del registro de folletos de admisión de la CNMV
(trabajo/cnmv_admisiones.csv) y las tres exclusiones confirmadas con hechos relevantes. Uso: aplicar_pendientes.py RUTA_REPO"""
import csv, io, os, re, sys

REPO = sys.argv[1]
RUTA = os.path.join(REPO, "salidas_bolsa", "registro.csv")
texto = open(RUTA, encoding="utf-8", newline="").read()
lector = csv.DictReader(io.StringIO(texto))
CAMPOS = lector.fieldnames
filas = list(lector)
por_emp = {f["empresa"]: f for f in filas}
adm = list(csv.DictReader(open(os.path.join(REPO, "salidas_bolsa", "trabajo", "cnmv_admisiones.csv"), encoding="utf-8", newline="")))


def dmy(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


# referencia corta de otros documentos de la CNMV que confirman la fecha
OTRA_CORTA = {
    "General de Alquiler de Maquinaria (GAM)": "hecho relevante n.º 67725 de Dinamia (14/06/2006)",
    "Riofisa": "hecho relevante n.º 68806 (19/07/2006)",
    "Hispania Activos Inmobiliarios": "hecho relevante n.º 203713 (16/04/2014)",
    "Codere": "hecho relevante n.º 84876 (16/10/2007), que la preveía para ese día",
}
cambios = []
for a in adm:
    f = por_emp[a["empresa"]]
    reg = f"registro de folletos de admisión n.º {a['registro_admision']} ({dmy(a['fecha_admision_cnmv'])}"
    reg += f", {a['isin_admision']})" if a["isin_admision"] else ")"
    if a["uso"] == "primera sesión":
        if a["empresa"] == "Iberdrola Renovables":
            assert f["primera_sesion"] == a["fecha_admision_cnmv"]
            fuente = f["fuente_primera_sesion"] + "; " + reg
        else:
            assert not f["primera_sesion"], a["empresa"]
            fuente = "CNMV, " + reg
            if a["alta_informe_anual"]:
                assert a["alta_informe_anual"] == a["fecha_admision_cnmv"]
                m = re.match(r"CNMV, (Informe anual \d{4}, anexo A\.2\.18, p\. \d+ del PDF) \((«Alta el [^»]+»)[^)]*\)", a["fuente_alta"])
                fuente += f"; {m.group(1).replace('Informe', 'informe')}, {m.group(2)}"
            if a["empresa"] in OTRA_CORTA:
                fuente += "; " + OTRA_CORTA[a["empresa"]]
        f["primera_sesion"] = a["fecha_admision_cnmv"]
        f["fuente_primera_sesion"] = fuente
        cambios.append((a["empresa"], f["primera_sesion"], fuente))
    elif a["uso"] == "por confirmar":
        assert not f["primera_sesion"], a["empresa"]
        if a["alta_informe_anual"]:
            anio = a["fuente_alta"].split("Informe anual ")[1][:4]
            pag = re.search(r"p\. (\d+) del PDF", a["fuente_alta"]).group(1)
            motivo = (f"su informe anual {anio} la da de alta el {dmy(a['alta_informe_anual'])} "
                      f"(anexo A.2.18, p. {pag} del PDF)")
        else:
            motivo = "su hecho relevante n.º 132464 (30/10/2010) preveía la admisión para el 04/11/2010"
        nota = (f"Primera sesión por confirmar: la CNMV registró la admisión el {dmy(a['fecha_admision_cnmv'])} "
                f"(registro de folletos de admisión, n.º {a['registro_admision']}) y {motivo}.")
        f["notas"] = (f["notas"] + " " if f["notas"] else "") + nota
        cambios.append((a["empresa"], "—", nota))

# exclusiones confirmadas con documentos de la CNMV
EXCL = {
    "Iberia, Líneas Aéreas de España": dict(
        fecha_exclusion="2011-01-21",
        motivo_exclusion="Fusión por absorción por International Consolidated Airlines Group (IAG), inscrita en el Registro "
                         "Mercantil el 21/01/2011. Último día de negociación, el 20/01/2011.",
        fuente_exclusion="CNMV, hechos relevantes de Iberia n.º 136475 (17/01/2011) y n.º 136855 (21/01/2011); "
                         "suspensión acordada por la CNMV (n.º 136633, 20/01/2011)",
        notas="No figura en el anexo de sociedades excluidas de 2011, que omite las bajas por fusión de ese año. "
              "La CNMV suspendió la negociación al cierre del 20/01/2011 hasta su exclusión definitiva."),
    "Iberdrola Renovables": dict(
        fecha_exclusion="2011-07-08",
        motivo_exclusion="Fusión por absorción por Iberdrola, inscrita en el Registro Mercantil el 08/07/2011, "
                         "último día de negociación.",
        fuente_exclusion="CNMV, hecho relevante de Iberdrola n.º 147260 (08/07/2011)",
        notas="No figura en el anexo de sociedades excluidas de 2011; el texto del informe de 2011 (p. 72 del PDF) cita "
              "su exclusión."),
    "Riofisa": dict(
        fecha_exclusion="2007-12-05",
        motivo_exclusion="A solicitud de la propia entidad emisora. Procedimiento intermedio.",
        fuente_exclusion="CNMV, acuerdo del Comité Ejecutivo de 29/11/2007 (hecho relevante n.º 86659)",
        notas="Último día de negociación, el 05/12/2007; la CNMV dispensó la oferta de exclusión. No figura en los "
              "anexos de sociedades excluidas de 2007 a 2010."),
}
for emp, d in EXCL.items():
    f = por_emp[emp]
    assert f["estado"] == "excluida" and not f["fecha_exclusion"], emp
    f.update(d)
    cambios.append((emp, "excluida " + d["fecha_exclusion"], d["motivo_exclusion"]))

buf = io.StringIO()
w = csv.DictWriter(buf, fieldnames=CAMPOS, lineterminator="\r\n")
w.writeheader()
w.writerows(filas)
open(RUTA, "w", encoding="utf-8", newline="").write(buf.getvalue())
for c in cambios:
    print(" | ".join(c))
print(len(cambios), "cambios")
