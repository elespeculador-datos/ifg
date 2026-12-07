"""Construye salidas_bolsa/trabajo/cnmv_admisiones.csv con el registro de folletos de admisión de la CNMV
(páginas ya descargadas por admision_ipo.py) y cruza cada fecha con FIRDS y con otros documentos de la CNMV.
Uso: construir_admisiones.py RUTA_REPO"""
import csv, datetime as dt, io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from admision_ipo import buscar

REPO = sys.argv[1]
D = dt.date.fromisoformat

# empresa (como en registro.csv), NIF, fecha de referencia (registro de la oferta o aproximada)
LISTA = [
    ("Telefónica Móviles", "A82573759", "2000-10-25"),
    ("Prisa (Promotora de Informaciones)", "A28297059", "2000-06-01"),
    ("Recoletos Grupo de Comunicación", "A28924710", "2000-10-01"),
    ("Gamesa", "A01011253", "2000-10-01"),
    ("Iberia, Líneas Aéreas de España", "A28017648", "2001-03-15"),
    ("Inditex (Industria de Diseño Textil)", "A15075062", "2001-05-01"),
    ("Enagás", "A28294726", "2002-06-01"),
    ("Fadesa Inmobiliaria", "A15036510", "2004-04-13"),
    ("Corporación Dermoestética", "A46126017", "2005-06-28"),
    ("Renta Corporación Real Estate", "A62385729", "2006-03-16"),
    ("Parquesol Inmobiliaria y Proyectos", "A47490511", "2006-04-19"),
    ("Grifols", "A58389123", "2006-04-26"),
    ("Astroc Mediterráneo", "A96911482", "2006-05-12"),
    ("General de Alquiler de Maquinaria (GAM)", "A83443556", "2006-05-25"),
    ("Técnicas Reunidas", "A28092583", "2006-06-02"),
    ("Bolsas y Mercados Españoles (BME)", "A83246314", "2006-06-29"),
    ("Riofisa", "A48070635", "2006-07-05"),
    ("Vocento", "A48001655", "2006-10-20"),
    ("Vueling Airlines", "A63422141", "2006-11-16"),
    ("Almirall", "A58869389", "2007-05-31"),
    ("Criteria CaixaCorp", "A08663619", "2007-09-20"),
    ("Codere", "A82110453", "2007-10-04"),
    ("Fluidra", "A17728593", "2007-10-11"),
    ("Renta 4 Servicios de Inversión", "A82473018", "2007-10-25"),
    ("Iberdrola Renovables", "A83028035", "2007-11-22"),
    ("Amadeus IT Holding", "A84236934", "2010-04-01"),
    ("Enel Green Power", "N9022122G", "2010-10-15"),
    ("Bankia", "A14010342", "2011-06-29"),
    ("Banca Cívica", "A85973857", "2011-06-29"),
    ("Hispania Activos Inmobiliarios", "A86919271", "2014-03-14"),
    ("Applus Services", "A64622970", "2014-04-20"),
    ("Axia Real Estate SOCIMI", "A86971249", "2014-07-09"),
    ("Cellnex Telecom", "A64907306", "2015-04-23"),
    ("Neinor Homes", "A95786562", "2017-03-16"),
    ("Metrovacesa", "A87471264", "2018-01-19"),
    ("TSK Electrónica y Electricidad", "A48035901", "2026-05-05"),
    ("Digi Spain Telecom", "A84919760", "2026-07-01"),
]
# «Alta» en el anexo A.2.18 (capitalización y contratación) de los informes anuales de 2000 a 2002
ALTA = {
    "Telefónica Móviles": ("2000-11-22", "CNMV, Informe anual 2000, anexo A.2.18, p. 147 del PDF («Alta el 22-11-00»)"),
    "Prisa (Promotora de Informaciones)": ("2000-06-27", "CNMV, Informe anual 2000, anexo A.2.18, p. 147 del PDF («Alta el 27-06-00»)"),
    "Recoletos Grupo de Comunicación": ("2000-10-25", "CNMV, Informe anual 2000, anexo A.2.18, p. 147 del PDF («Alta el 25-10-00»)"),
    "Gamesa": ("2000-10-31", "CNMV, Informe anual 2000, anexo A.2.18, p. 147 del PDF («Alta el 31-10-00», como Grupo Auxiliar Metalúrgico)"),
    "Iberia, Líneas Aéreas de España": ("2001-04-02", "CNMV, Informe anual 2001, anexo A.2.18, p. 142 del PDF («Alta el 2/04/01»)"),
    "Inditex (Industria de Diseño Textil)": ("2001-05-23", "CNMV, Informe anual 2001, anexo A.2.18, p. 140 del PDF («Alta el 23/05/01»)"),
    "Enagás": ("2002-06-26", "CNMV, Informe anual 2002, anexo A.2.18, p. 140 del PDF («Alta el 26/06/02»)"),
}
# otros documentos de la CNMV sobre la primera sesión
OTRA = {
    "Criteria CaixaCorp": "CNMV, Informe anual 2008, anexo II.7, nota 4: «Comienza a negociar el 10/10/2007 tras una OPS»",
    "Iberdrola Renovables": "CNMV, Informe anual 2008, anexo II.7, nota 5: «Comienza a negociar el 13/12/2007 tras una OPS»",
    "Hispania Activos Inmobiliarios": "Hecho relevante n.º 203713 (16/04/2014): «debutó en las Bolsas españolas el 14 de marzo de 2014»",
    "General de Alquiler de Maquinaria (GAM)": "Hecho relevante n.º 67725 de Dinamia (14/06/2006): «Con fecha de ayer se produjo la admisión a cotización»",
    "Riofisa": "Hecho relevante n.º 68806 (19/07/2006): admisión «prevista para el día de hoy, 19 de julio de 2006»",
    "Codere": "Hecho relevante n.º 84876 (16/10/2007): admisión prevista el 19/10/2007",
    "Enel Green Power": "Hecho relevante n.º 132464 (30/10/2010): admisión «prevista para el 4 de noviembre próximo»",
}
POR_CONFIRMAR = {
    "Prisa (Promotora de Informaciones)": "el informe anual 2000 la da de alta el día anterior al registro de la admisión",
    "Iberia, Líneas Aéreas de España": "el informe anual 2001 la da de alta el día anterior al registro de la admisión",
    "Enel Green Power": "el hecho relevante de fijación del precio preveía la admisión para el día siguiente al registro",
}

reg = {f["empresa"]: f for f in csv.DictReader(open(os.path.join(REPO, "salidas_bolsa", "registro.csv"), encoding="utf-8", newline=""))}
CAMPOS = ["empresa", "nif", "registro_admision", "fecha_admision_cnmv", "isin_admision", "alta_informe_anual", "fuente_alta",
          "primera_sesion_firds", "otra_prueba", "uso", "nota"]
salida = []
for empresa, nif, ref in LISTA:
    assert empresa in reg, empresa
    variante, n, filas = buscar(nif, D(ref))
    assert filas, (empresa, nif)
    d, c = filas[0]
    celdas = [x for x in c if x]
    isin = next((x for x in celdas if len(x) == 12 and x[:2].isalpha() and x[2:].isalnum() and any(ch.isdigit() for ch in x)), "")
    r = reg[empresa]
    firds = r["primera_sesion"] if r["fuente_primera_sesion"].startswith("ESMA, FIRDS") else ""
    alta, fuente_alta = ALTA.get(empresa, ("", ""))
    if firds:
        dias = (D(firds) - d).days
        uso, nota = "control", ("coincide" if dias == 0 else f"la CNMV registra la admisión {dias} día(s) antes de la primera sesión de FIRDS")
    elif empresa in POR_CONFIRMAR:
        uso, nota = "por confirmar", POR_CONFIRMAR[empresa]
    else:
        uso, nota = "primera sesión", ""
    salida.append({"empresa": empresa, "nif": variante, "registro_admision": c[1], "fecha_admision_cnmv": d.isoformat(),
                   "isin_admision": isin, "alta_informe_anual": alta, "fuente_alta": fuente_alta, "primera_sesion_firds": firds,
                   "otra_prueba": OTRA.get(empresa, ""), "uso": uso, "nota": nota})
buf = io.StringIO()
w = csv.DictWriter(buf, fieldnames=CAMPOS, lineterminator="\r\n")
w.writeheader()
w.writerows(salida)
open(os.path.join(REPO, "salidas_bolsa", "trabajo", "cnmv_admisiones.csv"), "w", encoding="utf-8", newline="").write(buf.getvalue())
for s in salida:
    print(f'{s["uso"]:15} {s["fecha_admision_cnmv"]} n.º {s["registro_admision"]:>6} {s["isin_admision"]:12} alta={s["alta_informe_anual"]:10} firds={s["primera_sesion_firds"]:10} {s["empresa"][:40]} {s["nota"]}')
