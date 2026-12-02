"""Filas de los anexos de la CNMV con oferta pública (OPV/OPS/combinada/salida a bolsa) y fecha en la misma línea."""
import re, sys, json
S = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/cnmv-ia/pdfs/"
ANIO = {2000:"ianual2000",2001:"ianual2001",2002:"IANUAL2002",2003:"ianual2003",2004:"IANUAL2004",2005:"lanual2005",
        2006:"ianual2006",2007:"ianual2007",2008:"ianual2008",2009:"IA2009",2010:"IA2010_web",2011:"IA2011_Web",
        2012:"IA2012_Weben",2013:"IA2013",2014:"IA2014_es",2015:"IA_2015_es",2016:"IA2016_Web",2017:"Informe_Anual_2017_",
        2018:"Informe_Anual_2018",2019:"Informe_Anual_2019",2020:"Informe_Anual_2020",2021:"IAnual_2021_web3",
        2022:"IAnual_ES_2022_vf",2023:"Informe_Anual_2023_ES",2024:"Informe_Anual_ES_2024",2025:"Informe_Anual_2025_ES"}
OFERTA = re.compile(r"Oferta p[uú]blica de (suscripci[oó]n|venta)|Salida a bolsa|Conjuntamente|\bOPS\b|\bOPV\b|[Cc]ombinada|Oferta publica", re.I)
FECHA = re.compile(r"\b\d{1,2}[/-](\d{1,2}|ene|feb|mar|abr|may|jun|jul|ago|sep|sept|oct|nov|dic)\.?[/-]\d{2,4}\b", re.I)
anios = [int(a) for a in sys.argv[1:]] or sorted(ANIO)
for a in anios:
    pags = open(S + ANIO[a] + ".txt", encoding="utf-8", errors="replace").read().split("\f")
    for i, p in enumerate(pags, 1):
        lineas = p.split("\n")
        for j, l in enumerate(lineas):
            if OFERTA.search(l) and FECHA.search(l):
                print(f"{a} p{i}: " + re.sub(r"\s{2,}", " | ", l.strip())[:180])
