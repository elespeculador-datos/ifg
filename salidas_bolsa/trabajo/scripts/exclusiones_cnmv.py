"""Contrasta las exclusiones de la #48 con el anexo «Sociedades excluidas de cotización» del informe anual de la CNMV del año."""
import csv, io, re, subprocess
S = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/"
P = S + "cnmv-ia/pdfs/"
IA = {2000:"ianual2000",2001:"ianual2001",2002:"IANUAL2002",2003:"ianual2003",2004:"IANUAL2004",2005:"lanual2005",
      2006:"ianual2006",2007:"ianual2007",2008:"ianual2008",2009:"IA2009",2010:"IA2010_web",2011:"IA2011_Web",
      2012:"IA2012_Weben",2013:"IA2013",2014:"IA2014_es",2015:"IA_2015_es",2016:"IA2016_Web",2017:"Informe_Anual_2017_",
      2018:"Informe_Anual_2018",2019:"Informe_Anual_2019",2020:"Informe_Anual_2020",2021:"IAnual_2021_web3",
      2022:"IAnual_ES_2022_vf",2023:"Informe_Anual_2023_ES",2024:"Informe_Anual_ES_2024",2025:"Informe_Anual_2025_ES"}
CLAVE = {"Recoletos":"Recoletos","Gamesa":"Gamesa|Siemens Gamesa","Telefónica Móviles":"Telef[oó]nica M[oó]viles","Iberia":"Iberia",
 "Fadesa":"Fadesa","Telecinco":"Telecinco|Mediaset","Cintra":"Ferrovial, S\\. A\\. +\\| *SIBE|Ferrovial, S\\. A\\.  +SIBE|^Ferrovial, S\\. A\\.","Dermoest":"Dermoest","Parquesol":"Parquesol","Astroc":"Astroc|Quabit",
 "Bolsas y Mercados":"Bolsas y Mercados","Riofisa":"Riofisa","Vueling":"Vueling","Codere":"Codere","Iberdrola Renovables":"Iberdrola Renovables",
 "Enel Green":"Enel Green","Bankia":"Bankia","Banca Cívica":"Banca C[ií]vica","Lar España":"Lar Espa","Hispania":"Hispania","Applus":"Applus",
 "Axia":"Axia","Saeta":"Saeta","Euskaltel":"Euskaltel","Telepizza":"Telepizza","Parques Reunidos":"Parques Reunidos","Solarpack":"Solarpack","Opdenergy":"Opdenergy"}
reg = list(csv.DictReader(io.StringIO(subprocess.run(["git","-C","/home/claude/ifg","show","todas/salidas-borrador:salidas_bolsa/registro.csv"],capture_output=True,text=True,check=True).stdout)))
out = []
for r in reg:
    if r["estado_hoy"] != "excluida": continue
    clave = next(k for k in CLAVE if k.lower() in r["empresa"].lower())
    a = int(r["fecha_exclusion"][:4])
    hall = []
    for anio in (a, a+1):
        if anio not in IA: continue
        pags = open(P + IA[anio] + ".txt", encoding="utf-8", errors="replace").read().split("\f")
        for i, p in enumerate(pags, 1):
            if not re.search(r"(Sociedades|SOCIEDADES) excluidas", p): continue
            ls = p.split("\n")
            for j, l in enumerate(ls):
                if re.search(CLAVE[clave], l):
                    frag = " ".join(x.strip() for x in ls[max(0,j-1):j+5])
                    hall.append((anio, i, re.sub(r"\s{2,}", " | ", frag)[:200]))
        if hall: break
    out.append((r, hall))
    #print(f"{r['empresa'][:32]:32} #48: {r['fecha_exclusion']} {r['motivo_exclusion'][:22]:22} ->", hall[0] if hall else "NO ENCONTRADA en el anexo")

import json
FECHA = re.compile(r"\b(\d{1,2})[/ -](\d{1,2}|ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)\.?[/ -](\d{2,4})\b")
MES = {m:i for i,m in enumerate("ene feb mar abr may jun jul ago sep oct nov dic".split(),1)}
filas = []
for r, hall in out:
    d = {"empresa_48": r["empresa"], "fecha_exclusion_48": r["fecha_exclusion"], "motivo_48": r["motivo_exclusion"]}
    if hall:
        anio, pag, frag = hall[0]
        # primera fecha que aparece después del nombre
        m = None
        for mm in FECHA.finditer(frag):
            m = mm; break
        f = ""
        if m:
            dd, mo, yy = m.groups(); mo = MES.get(mo, None) or int(mo); yy = int(yy); yy = yy + 2000 if yy < 100 else yy
            f = f"{yy:04d}-{int(mo):02d}-{int(dd):02d}"
        d.update({"fuente_cnmv": f"CNMV, Informe anual {anio}, anexo de sociedades excluidas, p. {pag} del PDF", "fecha_cnmv_bruta": f, "fragmento_cnmv": frag})
    filas.append(d)
json.dump(filas, open(S + "indice12/exclusiones_bruto.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
for d in filas: print(d["empresa_48"][:30].ljust(30), d["fecha_exclusion_48"], "|", d.get("fecha_cnmv_bruta","-"), "|", d.get("fragmento_cnmv","NO ENCONTRADA")[:150])
