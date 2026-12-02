import csv
S = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/indice12/"
# empresa en la #48 | nombre en la CNMV | fecha CNMV | motivo CNMV (literal) | informe y página
X = [
("Recoletos Grupo de Comunicación","Recoletos Grupo de Comunicación","2005-08-04","A solicitud de la propia entidad emisora. Procedimiento intermedio.",2005,276),
("Gamesa","Siemens Gamesa Renewable Energy","2023-02-14","Exclusión al finalizar y liquidar la orden de compra sostenida de la propia entidad.",2023,276),
("Telefónica Móviles","Telefónica Móviles","2006-07-31","Por fusión. Técnica",2006,291),
("Iberia, Líneas Aéreas de España","","","no figura en el anexo de 2011 (que omite las bajas por fusión de ese año); el informe de 2010 cita su integración en IAG sin opa de exclusión",None,None),
("Fadesa Inmobiliaria","Fadesa Inmobiliaria","2007-12-17","Fusión por absorción por Promociones y Urbanizaciones Martín. Técnica",2007,297),
("Gestevisión Telecinco","Mediaset España Comunicación","2023-05-10","Exclusión por fusión transfronteriza con canje de acciones con MFE-MediaForEurope, N.V.",2023,276),
("Cintra (Concesiones de Infraestructuras de Transporte)","Ferrovial, S. A.","2023-06-16","Exclusión por fusión inversa y transfronteriza con canje de acciones con Ferrovial, SE.",2023,276),
("Corporación Dermoestética","Corp. Dermoestética","2013-06-19","Al haberse liquidado la opa formulada por la propia sociedad según artículo 7.4 del RD 1197/1991",2013,270),
("Parquesol Inmobiliaria y Proyectos","Parquesol Infraestructuras, S.A.","2009-07-20","Fusión por absorción de Grupo empresarial San José",2009,249),
("Astroc Mediterráneo","Quabit Inmobiliaria, S. A.","2021-05-25","Exclusión por fusión con absorción por Neinor Homes con canje de acciones.",2021,283),
("Bolsas y Mercados Españoles (BME)","Bolsas y Mercados Españoles Sociedad Holding de Mercados y Sistemas Financieros, S. A.","2020-09-30","Al haberse liquidado la oferta pública de adquisición formulada por la propia sociedad de acuerdo con lo previsto en el artículo 7.4 del Real decreto 1197/1991.",2020,371),
("Riofisa","","","no figura en los anexos de exclusiones de 2007 a 2010",None,None),
("Vueling Airlines","Vueling Airlines","2013-08-09","Al haberse liquidado la opa formulada por la propia sociedad según artículo 7.4 del RD 1197/1991",2013,270),
("Codere","Codere, S. A.","2022-05-09","Por acuerdo del Comité Ejecutivo de la CNMV.",2022,301),
("Iberdrola Renovables","","","no figura en el anexo de 2011; el texto del informe de 2011 (p. 72) cita su exclusión",None,None),
("Enel Green Power","Enel Green Power, S.A.","2016-04-01","Otros.",2016,302),
("Bankia","Bankia, S. A.","2021-03-29","Fusión por absorción por Caixabank, S. A. con canje de acciones y baja de negociación del valor.",2021,283),
("Banca Cívica","Banca Cívica","2012-08-06","Por fusión con CaixaBank",2012,250),
("Lar España Real Estate SOCIMI","Lar España","2025-06-19","Al haberse liquidado la oferta pública de adquisición formulada por la propia sociedad. Continúa negociando en BME Scaleup.",2025,148),
("Hispania Activos Inmobiliarios","Hispania Activos Inmobiliarios, SOCIMI, S. A.","2019-04-17","Técnica. Por fusión.",2019,327),
("Applus Services","Applus Services, S. A.","2024-11-27","Exclusión por fusión tras la finalización de la liquidación de la opa formulada por Amber Equityco, S. L. U.",2024,225),
("Axia Real Estate SOCIMI","Axiare Patrimonio, SOCIMI, S.A.","2018-07-09","Técnica. Por fusión",2018,306),
("Saeta Yield","Saeta Yield, S.A.","2018-07-04","Otros",2018,306),
("Euskaltel","Euskaltel, S. A.","2021-09-01","Exclusión al finalizar la liquidación de la venta forzosa de la opa de Kaixo Telecom, S. A. U.",2021,283),
("Telepizza Group","Telepizza Group, S. A.","2019-07-26","Técnica. Por fusión.",2019,327),
("Parques Reunidos Servicios Centrales","Parques Reunidos Servicios Centrales, S. A.","2019-12-05","Técnica. Por fusión.",2019,327),
("Solarpack Corporación Tecnológica","Solarpack Corporación Tecnológica, S. A.","2021-12-28","Exclusión al liquidarse la venta forzosa por la opa de Veleta Bidco S.à. r.l.",2021,283),
("Opdenergy Holding","Opdenergy Holding, S. A.","2024-04-18","Exclusión tras finalizar la liquidación de la venta forzosa por la opa de GCE Bidco, S. L. U.",2024,225),
]
with open(S + "cnmv_exclusiones.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["empresa_48","nombre_cnmv","fecha_exclusion_cnmv","motivo_cnmv","fuente_cnmv"])
    for e, n, f, m, a, p in X:
        w.writerow([e, n, f, m, f"CNMV, Informe anual {a}, anexo de sociedades excluidas, p. {p} del PDF" if a else "por verificar"])
print(len(X), "exclusiones;", sum(1 for x in X if x[2]), "con fecha y motivo de la CNMV")
