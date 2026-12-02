"""CSV de trabajo del índice 12: salidas a bolsa con oferta 2000-2025 según los informes anuales de la CNMV,
cruzadas con las 70 filas de la #48 (salidas-borrador:salidas_bolsa/registro.csv)."""
import csv, io, re, subprocess, sys
S = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/"
P = S + "cnmv-ia/pdfs/"
IA = {2000:"ianual2000",2001:"ianual2001",2002:"IANUAL2002",2003:"ianual2003",2004:"IANUAL2004",2005:"lanual2005",
      2006:"ianual2006",2007:"ianual2007",2008:"ianual2008",2009:"IA2009",2010:"IA2010_web",2011:"IA2011_Web",
      2012:"IA2012_Weben",2013:"IA2013",2014:"IA2014_es",2015:"IA_2015_es",2016:"IA2016_Web",2017:"Informe_Anual_2017_",
      2018:"Informe_Anual_2018",2019:"Informe_Anual_2019",2020:"Informe_Anual_2020",2021:"IAnual_2021_web3",
      2022:"IAnual_ES_2022_vf",2023:"Informe_Anual_2023_ES",2024:"Informe_Anual_ES_2024",2025:"Informe_Anual_2025_ES"}
_cache = {}
def pagina(anio, texto):
    """Página del PDF (contando saltos de página) donde aparece el texto exacto; falla si no aparece."""
    if anio not in _cache:
        _cache[anio] = open(P + IA[anio] + ".txt", encoding="utf-8", errors="replace").read().split("\f")
    norm = lambda s: re.sub(r"\s+", " ", s)
    for i, p in enumerate(_cache[anio], 1):
        if norm(texto) in norm(p):
            return i
    raise SystemExit(f"No encuentro «{texto}» en el informe {anio}")

# (año, empresa CNMV, tipo, importe M€ o None, detalle, fecha CNMV, anexo, texto de búsqueda para la página, empresa en la #48 o None, notas)
F = [
 (2000,"European Aeronautic Defence and Space Company EADS, N.V.","OPS",2416.3,"importe efectivo ofertado (miles en el anexo: 2.416.334)",None,"anexo A.1.5","EUROPEAN AER. DEFENCE AND SPACE COMPANY EADS","EADS","La CNMV la registra como OPS (anexo A.1.5); la #48 la tiene como mixta."),
 (2000,"Telefónica Móviles, S.A.","OPS",3300.0,"importe efectivo ofertado (3.300.000 miles)",None,"anexo A.1.5","TELEFÓNICA MÓVILES, S.A. ..","Telefónica Móviles",""),
 (2000,"Promotora de Informaciones, S.A.","OPV",910.3,"importe efectivo ofertado (910.260 miles)",None,"anexo A.1.6","PROMOTORA DE INFORMACIONES, S.A. PROMOTORA","Prisa","La #48 da 791,5 sin green shoe y 910,3 con él: la CNMV recoge el ofertado con green shoe."),
 (2000,"Recoletos Compañía Editorial, S.A.","OPV",305.7,"importe efectivo ofertado (305.700 miles)",None,"anexo A.1.6","RECOLETOS COMPAÑÍA EDITORIAL, S.A. RECOLETOS","Recoletos","La #48 la tiene como mixta y sin importe. En A.1.5 hay una OPS de «Recol Networks, S.A.» (29,1 M€): relación por verificar."),
 (2000,"Grupo Auxiliar Metalúrgico, S.A. (Gamesa)","OPV",306.6,"importe efectivo ofertado (306.558 miles); oferente, Corporación IBV",None,"anexo A.1.6","GRUPO AUXILIAR METALÚRGICO","Gamesa","La #48 da 275,9."),
 (2001,"Iberia, Líneas Aéreas de España, S.A.","OPV",527.1,"importe efectivo ofertado (527.066 miles); oferente, SEPI",None,"anexo A.1.6","IBERIA LINEAS AEREAS DE ESPAÑA","Iberia",""),
 (2001,"Industria de Diseño Textil, S.A. (Inditex)","OPV",2390.9,"importe efectivo ofertado (2.390.890 miles)",None,"anexo A.1.6","INDUSTRIA DE DISEÑO TEXTIL, S.A.","Inditex",""),
 (2002,"Enagás, S.A.","OPV",917.1,"importe efectivo ofertado (917.098 miles); oferente, Gas Natural",None,"anexo A.1.5","GAS NATURAL SDG, S.A. ENAGAS, S.A.","Enagás",""),
 (2004,"Fadesa Inmobiliaria, S.A.","OPV",None,"el informe no da el importe por empresa",None,"texto y cuadros 2.10 y 2.11","Durante 2004 se produjeron tres salidas a bolsa","Fadesa",""),
 (2004,"Gestevisión Telecinco, S.A.","OPV",None,"el informe no da el importe por empresa",None,"texto y cuadros 2.10 y 2.11","Durante 2004 se produjeron tres salidas a bolsa","Telecinco",""),
 (2004,"Cintra Concesiones de Infraestructuras de Transporte, S.A.","OPS y OPV",None,"OPS de 349,6 M€ en el anexo A.I.6; la parte de OPV no se da por empresa",None,"texto, cuadros 2.10 y 2.11 y anexo A.I.6","Durante 2004 se produjeron tres salidas a bolsa","Cintra","Contraste: total de las tres en el cuadro 2.11, 2.745,0 M€; la #48 suma 2.745,3 (Fadesa 455,7 + Telecinco 753 + Cintra 1.536,6). El informe de 2005 revisa 2004 a 2.015,1."),
 (2005,"Corporación Dermoestética, S.A.","OPV",157.1,"total de salidas a bolsa del cuadro 2.7 (una sola empresa; OPS del año, cero); el anexo I.7 registra 54,7 M€ «Conjuntamente, OPS y OPV»","2005-06-28","cuadro 2.7 y anexo I.7","Corporación Dermoestética 54,7","Dermoest",""),
 (2006,"Renta Corporación Real Estate","combinada",240.1,"","2006-03-16","anexo II.1","Renta Corporación Real Estate 240,1","Renta Corporaci",""),
 (2006,"Parquesol Inmobiliaria y Proyectos","combinada",284.8,"","2006-04-19","anexo II.1","Parquesol Inmobiliaria y Proyectos 284,8","Parquesol","La #48 no tiene tipo de oferta: la CNMV dice combinada."),
 (2006,"Grifols","OPS",343.2,"","2006-04-26","anexo II.1","Grifols 343,2","Grifols",""),
 (2006,"Astroc Mediterráneo","OPV",193.9,"","2006-05-12","anexo II.1","Astroc Mediterráneo 193,9","Astroc",""),
 (2006,"General de Alquiler de Maquinaria","combinada",113.4,"","2006-05-25","anexo II.1","General de Alquiler de Maquinaria 113,4","General de Alquiler",""),
 (2006,"Técnicas Reunidas","OPV",361.8,"","2006-06-02","anexo II.1","Técnicas Reunidas 361,8","Técnicas Reunidas","La #48 da 331,6."),
 (2006,"Bolsas y Mercados Españoles","OPV",779.2,"","2006-06-29","anexo II.1","Bolsas y Mercados Españoles 779,2","Bolsas y Mercados",""),
 (2006,"Riofisa","OPV",243.7,"","2006-07-05","anexo II.1","Riofisa 243,7","Riofisa",""),
 (2006,"Vocento","OPV",333.3,"","2006-10-20","anexo II.1","Vocento 333,3","Vocento",""),
 (2006,"Vueling Airlines","combinada",210.3,"","2006-11-16","anexo II.1","Vueling Airlines 210,3","Vueling",""),
 (2007,"Clínica Baviera","OPV",124.0,"","2007-03-15","anexo II.1","Clínica Baviera 124,0","Baviera","La #48 da 107,8."),
 (2007,"Realia Business","OPV",783.2,"","2007-05-18","anexo II.1","Realia Business 783,2","Realia",""),
 (2007,"Laboratorios Almirall","combinada",697.6,"OPV 585,6 y OPS 112,0","2007-05-31","anexo II.1","Laboratorios Almirall 697,6","Almirall","La #48 da 634,2."),
 (2007,"Solaria Energía y Medioambiente","OPS",255.5,"","2007-05-31","anexo II.1","Solaria Energía y Medioambiente 255,5","Solaria","La #48 da 222,2."),
 (2007,"Criteria Caixacorp","OPS",3848.3,"","2007-09-20","anexo II.1","Criteria Caixacorp 3.848,3","Criteria",""),
 (2007,"Codere","combinada",236.0,"OPV 95,4 y OPS 140,6","2007-10-04","anexo II.1","Codere 236,0","Codere","La #48 no tiene importe."),
 (2007,"Fluidra","OPV",298.3,"","2007-10-11","anexo II.1","Fluidra 298,3","Fluidra","La #48 da 286,5."),
 (2007,"Renta 4","combinada",90.9,"OPV 15,1 y OPS 75,8","2007-10-25","anexo II.1","Renta 4 90,9","Renta 4",""),
 (2007,"Laboratorios Farmacéuticos Rovi","OPV",166.9,"","2007-11-15","anexo II.1","Laboratorios Farmacéuticos Rovi 166,9","Rovi",""),
 (2007,"Iberdrola Renovables","OPS",4070.5,"","2007-11-22","anexo II.1","Iberdrola Renovables 4.070,5","Iberdrola Renovables","La #48 da 4.477,5."),
 (2010,"Amadeus IT Holding","no consta",None,"el informe no da el tipo ni el importe por empresa (OPS del año: 958,7 M€)",None,"texto y cuadros 3.4 y 3.5","destacaron las colocaciones de Amadeus y Enel Green Power","Amadeus",""),
 (2010,"Enel Green Power","OPV",None,"el informe no da el importe por empresa (OPV del año: 605,7 M€); la admisión de todo su capital figura aparte, 8.000,0 M€",None,"texto y cuadros 3.4 y 3.5","destacaron las colocaciones de Amadeus y Enel Green Power","Enel Green","La #48 da 2.264 (oferta total, Italia incluida)."),
 (2011,"Bankia, S.A.","OPS",3092.2,"ampliación de capital sin negociación de derechos de suscripción","2011-06-29","anexo I.2","Bankia, S.A 3.092,2","Bankia",""),
 (2011,"Banca Cívica, S.A.","OPS",599.2,"ampliación de capital sin negociación de derechos de suscripción","2011-06-29","anexo I.2","Banca Cívica, S.A. 599,2","Banca Cívica",""),
 (2014,"Lar España Real Estate SOCIMI, S.A.","OPS",400.0,"","2014-03-05","anexo I.2","Lar España Real Estate SOCIMI, S.A. 400,0","Lar España",""),
 (2014,"Hispania Activos Inmobiliarios, S.A.","OPS",550.0,"","2014-03-14","anexo I.2","Hispania Activos Inmobiliarios, S.A. 550,0","Hispania",""),
 (2014,"eDreams Odigeo, S.A.","OPS y OPV",376.2,"OPS 50,0 y OPV 326,2","2014-04-08","anexo I.2","eDreams Odigeo, S.A. 326,2","eDreams","La #48 da 432,7."),
 (2014,"Applus Services, S.A.","OPS y OPV",1210.0,"OPS 300,0 y OPV 910,0","2014-05-09","anexo I.2","Applus Services, S.A. 910,0","Applus",""),
 (2014,"MERLIN Properties SOCIMI, S.A.","OPS",1291.5,"","2014-06-30","anexo I.2","MERLIN Properties SOCIMI, S.A. 1.291,5","Merlin",""),
 (2014,"Axia Real Estate SOCIMI, S.A.","OPS",360.0,"","2014-07-09","anexo I.2","Axia Real Estate SOCIMI, S.A. 360,0","Axia",""),
 (2014,"Compañía de Distribución Integral Logista Holdings, S.A.U.","OPV",517.7,"","2014-07-14","anexo I.2","Compañía de Distribución Integral Logista 517,7","Logista",""),
 (2015,"Aena, S.A.","OPV",4262.3,"OPV 3.874,8 y green shoe 387,5 (11-mar-15)","2015-02-11","anexo I.2","Aena, S.A. 3.874,8","Aena",""),
 (2015,"Saeta Yield, S.A.","OPV",434.8,"más green shoe 6,6 (11-mar-15)","2015-02-16","anexo I.2","Saeta Yield, S.A. 434,8","Saeta",""),
 (2015,"Naturhouse Health, S.A.","OPV",72.0,"más green shoe 5,3 (22-may-15)","2015-04-24","anexo I.2","Naturhouse Health, S.A. 72,0","Naturhouse",""),
 (2015,"Cellnex Telecom, S.A.","OPV",1946.2,"1.784,0 (23-abr-15) y 162,2 (07-may-15); green shoe 194,6 aparte (18-may-15)","2015-04-23","anexo I.2","Cellnex Telecom, S.A. 1.784,0","Cellnex",""),
 (2015,"Talgo, S.A.","OPV",569.6,"","2015-05-07","anexo I.2","Talgo, S.A. 569,6","Talgo",""),
 (2015,"Euskaltel, S.A.","OPV",763.9,"más green shoe 76,4 (07-jul-15)","2015-07-01","anexo I.2","Euskaltel, S.A. 763,9","Euskaltel",""),
 (2016,"Global Dominion Access, S.A.","OPS",150.0,"más green shoe 14,1 (31-may-16)","2016-04-14","anexo I.2","Global Dominion Access, S.A. 150,0","Dominion",""),
 (2016,"Telepizza Group, S.A.","OPS y OPV",550.0,"OPS 118,5 y OPV 431,5","2016-04-15","anexo I.2","Telepizza Group, S.A. 431,5","Telepizza",""),
 (2016,"Parques Reunidos Servicios Centrales, S.A.U.","OPS y OPV",600.2,"OPS 525,0 y OPV 75,2","2016-04-20","anexo I.2","Parques Reunidos Servicios Centrales, S.A.U. 75,2","Parques Reunidos",""),
 (2017,"Prosegur Cash, S.A.","OPV",750.0,"más green shoe 75,0 (07-abr-17)","2017-03-02","anexo I.2","Cash, S.A. (Prosegur Cash) 750,0","Prosegur Cash",""),
 (2017,"Neinor Homes, S.A.","OPS y OPV",709.3,"OPV 609,3 y OPS 100,0; green shoe 66,1 aparte (24-abr-17)","2017-03-16","anexo I.2","Neinor Homes, S.A. 609,3","Neinor",""),
 (2017,"Gestamp Automoción, S.A.","OPV",870.2,"más green shoe 6,7 (08-may-17)","2017-03-23","anexo I.2","Gestamp Automoción, S.A. 870,2","Gestamp",""),
 (2017,"Unicaja Banco, S.A.","OPS",687.5,"más green shoe 68,8 (27-jul-17)","2017-06-15","anexo I.2","Unicaja Banco, S.A. 687,5","Unicaja",""),
 (2017,"Aedas Homes, S.A.","OPS y OPV",667.3,"OPS 100,0 y OPV 567,3","2017-10-05","anexo I.2","Aedas Homes, S.A. 567,3","Aedas",""),
 (2018,"Metrovacesa, S.A.","OPV",733.7,"","2018-01-19","anexo I.2","Metrovacesa, S.A. 733,7","Metrovacesa","La #48 da 645,7."),
 (2018,"Arima Real Estate SOCIMI, S.A.","OPS",100.1,"","2018-10-09","anexo I.2","Arima Real Estate, SOCIMI, S.A. 100,1","Árima",""),
 (2018,"Solarpack Corporación Tecnológica, S.A.","OPS",100.0,"más sobreadjudicación 10,0 (09-ene-19, informe de 2019)","2018-11-20","anexo I.2","Solarpack Corporación Tecnológica, S.A. 100,0","Solarpack",""),
 (2020,"Soltec Power Holdings, S.A.","OPS",150.1,"","2020-10-28","anexo I.2","Soltec Power Holdings, S. A. 150,1","Soltec",""),
 (2021,"Grupo Ecoener, S.A.","OPS",100.0,"","2021-05-04","anexo I.2","Grupo Ecoener, S. A. 100,0","Ecoener",""),
 (2021,"Corporación Acciona Energías Renovables, S.A.","OPV",2200.2,"","2021-07-01","anexo I.2","Corporación Acciona Energías Renovables, S. A. 2.200,2","Acciona Energ","La #48 da 1.320,1. Diferencia grande: comprobar con el comunicado del precio y la colocación final."),
 (2022,"Opdenergy Holding, S.A.","OPS",200.0,"","2022-07-22","anexo I.2","Opdenergy Holding, S. A. 200,00","Opdenergy",""),
 (2024,"Puig Brands, S.A.","OPS y OPV",None,"el anexo solo trae 134,53 M€ de OPS (31-may-24); el cuadro I.2.1.3 da para el año OPS 1.559,5 y OPV 1.388,1, Cox incluida",None,"texto y cuadro I.2.1.3","Puig Brands y Cox Group, lo hicieron","Puig",""),
 (2024,"Cox ABG Group, S.A.","OPS",None,"el informe no da el importe; el de 2025 trae una ampliación de la OPS de 1,89 M€ (03-ene-25)",None,"texto y cuadro I.2.1.3","Puig Brands y Cox Group, lo hicieron","Cox",""),
 (2025,"HBX Group International PLC","OPS y OPV",748.0,"OPS 725,00 y OPV 23,00; ampliación de la OPS 112,20 aparte (14-mar-25)","2025-02-13","anexo I.2","HBX Group International PLC 725,00","HBX",""),
 (2025,"Cirsa Enterprises, S.A.","OPS y OPV",453.3,"OPS 400,00 y OPV 53,28","2025-07-09","anexo I.2","Cirsa Enterprises, S. A. 400,00","Cirsa",""),
]
NO_REALIZADAS = [
 (2004,"Probitas Pharma, S.A.","OPS y OPV","registradas el 14/07/2004; el emisor desistió por la situación de los mercados","nota 10 del texto","El emisor desistió de la OPS y OPV"),
 (2006,"Lanetro Zed","combinada","registro 29/06/06, sin importe efectivo","anexo II.1","Lanetro Zed Combinada"),
 (2007,"Grupo Inmobiliario Tremon","OPV","registro 22/11/07 por 308,6 M€; no cuenta en las 10 salidas del año (la suma de las otras diez da los 10.571,2 M€ del cuadro)","anexo II.1","Grupo Inmobiliario Tremon 308,6"),
]
# Recuento por año: (año, salidas con oferta en el mercado principal, cómo lo dice la CNMV, total M€ o None, texto para la página)
RESUMEN = [
 (2000,5,"«cinco empresas salieron a cotizar en bolsa por primera vez», 7,2 millardos",7238.9,"cinco empresas salieron a cotizar"),
 (2001,2,"Inditex e Iberia, «las únicas salidas a bolsa mediante colocación de acciones»",None,"constituyeron las únicas salidas a bolsa"),
 (2002,1,"Enagás, «la única salida a bolsa en 2002»",None,"ENAGAS, operación que supuso la única salida a bolsa"),
 (2003,0,"ninguna con oferta; Antena 3 salió por dividendo en especie de Telefónica (cuadro 2.10 del informe de 2004)",0.0,"La salida a bolsa que se produjo en 2003 fue la de Antena 3"),
 (2004,3,"cuadros 2.10 y 2.11: 3 salidas mediante OPV u OPS, 2.745,0 M€",2745.0,"Durante 2004 se produjeron tres salidas a bolsa"),
 (2005,1,"cuadro 2.7: 157,1 M€; Corporación Dermoestética",157.1,"ambas por Corporación Dermoestética"),
 (2006,10,"cuadro 2.6 del informe de 2007: 10 emisores, 3.103,7 M€ (la suma del anexo II.1 da exactamente esa cifra)",3103.7,"Renta Corporación Real Estate 240,1"),
 (2007,10,"cuadros 2.6 y 2.7: 10 emisores, 10.571,2 M€ (la suma del anexo II.1 sin Tremon da exactamente esa cifra)",10571.2,"Mediante OPV u OPS3 3.103,7"),
 (2008,0,"una sola salida: cuotas participativas de la CAM (no son acciones)",None,"sólo ha habido una salida, las cuotas"),
 (2009,0,"tres operaciones, dos en el MAB; ninguna en el mercado principal con oferta (nuevas admisiones: Grupo Empresarial San José, por fusión)",None,"tan sólo, tres operaciones"),
 (2010,2,"Amadeus y Enel Green Power; cuadro 3.4, 2 nuevas admisiones en el mercado continuo; cuadro 3.5, 1.564,5 M€",1564.5,"destacaron las colocaciones de Amadeus y Enel Green Power"),
 (2011,2,"Bankia y Banca Cívica (OPS); CaixaBank entró sin oferta",3681.9,"Bankia, Banca Cívica y CaixaBank"),
 (2012,0,"sin salidas con oferta en el mercado principal (pro memoria 0,0)",0.0,"Pro memoria: salidas a bolsa"),
 (2013,0,"Liberbank salió por conversión de preferentes y subordinadas, sin oferta",None,"car la salida a bolsa de Liberbank"),
 (2014,7,"«Siete de las ofertas públicas de venta tuvieron lugar en el mercado continuo»; cuadro 2.2, 7 nuevas admisiones",None,"Siete de las ofertas públicas de venta tuvieron lugar"),
 (2015,6,"cuadro 2.2: 7 nuevas admisiones; seis con oferta en el anexo I.2 (la séptima, sin oferta pública, por identificar)",None,"Aena, S.A. 3.874,8"),
 (2016,3,"cuatro incorporaciones; tres con oferta en el anexo I.2 (la cuarta, extranjera, sin oferta)",None,"Se incorporaron cuatro empresas"),
 (2017,5,"cuadro 2.1.2: 5 nuevas admisiones; las cinco con oferta en el anexo I.2",None,"Neinor Homes, S.A. 609,3"),
 (2018,3,"cinco incorporaciones: Metrovacesa, Arima, Solarpack, Berkeley Energía y Amrest (estas dos, sin oferta)",None,"Se incorporaron cinco compañías al mercado"),
 (2019,0,"«ninguna compañía nueva se incorporó al mercado» (informe de 2020)",None,"cuando ninguna compañía nueva se incorporó al mercado"),
 (2020,1,"Soltec, OPS",150.1,"Soltec Power Holdings, S. A. 150,1"),
 (2021,2,"Acciona Energía (OPV) y Ecoener (OPS); Línea Directa entró por listing",None,"Línea Directa se incorporó al mercado mediante un proceso de listing"),
 (2022,1,"Opdenergy",200.0,"Opdenergy Holding se incorporó al mercado"),
 (2023,0,"«no tuvo lugar ninguna salida a bolsa» (informe de 2024)",0.0,"cuando no tuvo lugar ninguna salida a"),
 (2024,2,"Puig y Cox con oferta; Inmocemento por listing",2947.6,"como la de Inmocemento mediante admisión"),
 (2025,2,"Hotelbeds (HBX) y Cirsa con OPV; Izertis se trasladó desde BME Growth",None,"Se incorporaron al mercado continuo tres compañías"),
]
ANIO_TEXTO = {2003:2004, 2019:2020, 2023:2024}  # años cuyo recuento sale del informe siguiente
reg = list(csv.DictReader(io.StringIO(subprocess.run(["git","-C","/home/claude/ifg","show","todas/salidas-borrador:salidas_bolsa/registro.csv"],capture_output=True,text=True,check=True).stdout)))
usadas = set()
salida = []
for (a, emp, tipo, imp, det, fecha, anexo, busca, clave48, notas) in F:
    pag = pagina(a, busca)
    cand = [r for r in reg if r["fecha_primera_sesion"][:4] == str(a) and clave48.lower() in r["empresa"].lower()]
    if len(cand) != 1:
        raise SystemExit(f"{a} {emp}: {len(cand)} filas de la #48 para «{clave48}»")
    r = cand[0]; usadas.add(r["empresa"])
    imp48 = float(r["importe_oferta_meur"]) if r["importe_oferta_meur"] else None
    dif = round(imp - imp48, 1) if (imp is not None and imp48 is not None) else None
    salida.append({"anio":a, "empresa_cnmv":emp, "tipo_cnmv":tipo, "importe_cnmv_meur":imp, "detalle_importe":det,
        "fecha_cnmv":fecha or "", "fuente_cnmv":f"CNMV, Informe anual {a}, {anexo}, p. {pag} del PDF",
        "empresa_48":r["empresa"], "fecha_primera_sesion_48":r["fecha_primera_sesion"], "tipo_48":r["tipo_oferta"],
        "importe_48_meur":imp48, "dif_cnmv_menos_48":dif, "estado_hoy_48":r["estado_hoy"], "notas":notas})
faltan = [r["empresa"] for r in reg if r["empresa"] not in usadas]
with open(S + "indice12/cnmv_salidas_trabajo.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(salida[0].keys())); w.writeheader(); w.writerows(salida)
with open(S + "indice12/cnmv_no_realizadas.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(["anio","empresa_cnmv","tipo_cnmv","detalle","fuente_cnmv"])
    for (a, emp, tipo, det, anexo, busca) in NO_REALIZADAS:
        w.writerow([a, emp, tipo, det, f"CNMV, Informe anual {a}, {anexo}, p. {pagina(a, busca)} del PDF"])
with open(S + "indice12/cnmv_resumen_anual.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(["anio","salidas_con_oferta_cnmv","filas_48","coincide","total_cnmv_meur","suma_48_meur","como_lo_dice_la_cnmv","fuente_cnmv"])
    for (a, n, como, tot, busca) in RESUMEN:
        ia = ANIO_TEXTO.get(a, a)
        if a == 2007: ia = 2007
        filas48 = [r for r in reg if r["fecha_primera_sesion"][:4] == str(a)]
        suma = round(sum(float(r["importe_oferta_meur"]) for r in filas48 if r["importe_oferta_meur"]), 1)
        w.writerow([a, n, len(filas48), "sí" if n == len(filas48) else "NO", tot if tot is not None else "", suma, como, f"CNMV, Informe anual {ia}, p. {pagina(ia, busca)} del PDF"])
print(len(salida), "filas CNMV;", "filas de la #48 sin pareja (2000-2025):", [f for f in faltan])
