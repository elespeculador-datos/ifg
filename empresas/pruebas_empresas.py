"""Comprobaciones sin red de la ficha integrada (empresas/empresas.py, contrato 1.0 con el chat de fichas) con salidas
simuladas de los colectores en el formato real de cada uno (cabeceras de CSV y claves de JSON copiadas de las salidas
publicadas)."""

import csv
import json
import os
import shutil
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empresas  # noqa: E402

FALLOS = []
TOTAL = 0


def ok(cond, texto):
    global TOTAL
    TOTAL += 1
    if not cond:
        FALLOS.append(texto)
        print("FALLA:", texto)


HOY = date(2026, 11, 19)
REP, SAN, IBE = "ES0173516115", "ES0113900J37", "ES0144580Y14"


def escribe(raiz: Path, rel: str, texto: str):
    r = raiz / rel
    r.parent.mkdir(parents=True, exist_ok=True)
    r.write_text(texto, encoding="utf-8")


def fuentes(raiz: Path, cortos=True, directivos=True, accionistas=True, cnmv=True, filtro_juridicas=True, bme=False, pct_a="0.62"):
    if cortos:
        escribe(raiz, "cortos/datos/vigentes.csv",
                "lei,isin,emisor,tenedor,fecha_posicion,posicion_pct,estado\n"
                f"L1,{REP},\"REPSOL, S.A.\",Gestora A LLP,2026-11-10,{pct_a},\"igual o superior al 0,5 %\"\n"
                f"L1,{REP},\"REPSOL, S.A.\",Gestora B LLC,2026-11-17,0.5,\"igual o superior al 0,5 %\"\n"
                f"L1,{REP},\"REPSOL, S.A.\",Gestora C SA,2026-11-03,0.42,\"bajó del 0,5 %\"\n"
                f"L2,{IBE},IBERDROLA S.A.,Caisse de dépôt et placement du Québec,2026-11-12,0.55,\"igual o superior al 0,5 %\"\n"
                f"L2,{IBE},IBERDROLA S.A.,\"PEREZ GARCIA, JUAN\",2026-11-12,0.51,\"igual o superior al 0,5 %\"\n")
        escribe(raiz, "cortos/datos/historial_cambios.csv",
                "fecha_publicacion,isin,emisor,tenedor,tipo,antes_pct,ahora_pct,fecha_posicion\n"
                f"2026-11-18,{REP},\"REPSOL, S.A.\",Gestora B LLC,nueva,,0.5,2026-11-17\n"
                f"2026-11-11,{REP},\"REPSOL, S.A.\",Gestora A LLP,sube,0.55,0.62,2026-11-10\n"
                f"2026-11-04,{REP},\"REPSOL, S.A.\",Gestora C SA,deja de publicarse,0.5,,\n"
                f"2026-10-01,{REP},\"REPSOL, S.A.\",Gestora X,baja,0.7,0.6,2026-09-30\n"
                f"2026-11-13,{IBE},IBERDROLA S.A.,\"PEREZ GARCIA, JUAN\",nueva,,0.51,2026-11-12\n")
        escribe(raiz, "cortos/datos/ultima.json", json.dumps({"fecha_publicacion": "2026-11-18", "posiciones": 4}))
    if directivos:
        cab = ("registro,linea,fecha_registro,fecha_operacion,emisor,nif,lei,isin,motivo,cargo_tipo,instrumento,operacion,sentido,tipo,lugar,"
               "volumen,precio,divisa,importe_eur,modificacion,sustituida,documento\n")
        filas = [
            f"r1,1,2026-11-12,2026-11-10,REPSOL,A1,L1,{REP},m,consejero,acciones,Compra,compra,discrecional,XMAD,1000,30.1,EUR,30100,0,0,https://cnmv/doc1",
            f"r2,1,2026-11-05,2026-11-03,REPSOL,A1,L1,{REP},m,directivo,acciones,Venta,venta,discrecional,XMAD,500,29,EUR,14500,0,0,https://cnmv/doc2",
            f"r3,1,2026-10-01,2026-09-29,REPSOL,A1,L1,{REP},m,consejero,acciones,Compra,compra,discrecional,XMAD,100,28,EUR,2800,0,0,https://cnmv/doc3",
            f"r4,1,2026-07-15,2026-07-14,REPSOL,A1,L1,{REP},m,consejero,acciones,Compra,compra,discrecional,XMAD,100,28,EUR,2800,0,0,https://cnmv/doc4",
            f"r5,1,2026-11-14,2026-11-13,REPSOL,A1,L1,{REP},m,directivo,acciones,Compra,compra,plan,XOFF,100,28,EUR,2800,0,0,https://cnmv/doc5",
            f"r6,1,2026-11-14,2026-11-13,REPSOL,A1,L1,{REP},m,directivo,acciones,Compra,compra,discrecional,XMAD,999,28,EUR,27972,0,1,https://cnmv/doc6",
            f"r7,1,2026-11-15,2026-11-13,IBERDROLA,A2,L2,{IBE},m,vinculada,acciones,Venta,venta,discrecional,XMAD,10,15,EUR,150,0,0,",
        ]
        escribe(raiz, "directivos/datos/operaciones.csv", cab + "\n".join(filas) + "\n")
        escribe(raiz, "directivos/datos/ultima.json", json.dumps({"fecha": "2026-11-18"}))
    if accionistas:
        emp_rep = {"empresa": "Repsol", "isin": REP, "consulta": "2026-11-18", "derechos_voto": 1200000000, "fecha_derechos_voto": "2026-10-01",
                   "accionistas": [{"accionista": "BLACKROCK INC", "acciones": 5.1, "directo": 0, "indirecto": 5.1, "instrumentos": 0.2, "total": 5.3, "fecha": "2026-09-01", "info": ""},
                                   {"accionista": "SACYR, S.A.", "acciones": 3.0, "directo": 3.0, "indirecto": 0, "instrumentos": 0, "total": 3.0, "fecha": "2026-05-02", "info": ""},
                                   {"accionista": "ANTIGUA SA", "acciones": 0, "directo": 0, "indirecto": 0, "instrumentos": 0, "total": 0, "fecha": "2025-01-01", "info": ""}]}
        if filtro_juridicas:
            emp_rep["fisicas_excluidas"] = 1
        emp_ibe = {"empresa": "Iberdrola", "isin": IBE, "consulta": "2026-11-18", "accionistas": [{"accionista": "QATAR INVESTMENT AUTHORITY", "acciones": 8.7, "total": 8.7, "fecha": "2026-02-02"}]}
        escribe(raiz, "accionistas/datos/ultima.json", json.dumps({"fecha": "2026-11-18", "empresas": [emp_rep, emp_ibe, {"empresa": "Fuera", "isin": "XX", "fuera": True}]}))
    if bme:  # salida antigua del calendario de BME: no debe leerse nunca
        escribe(raiz, "dividendos/datos/proximos.csv",
                "fecha_ex,fecha_pago,empresa,company,isin,bruto,moneda,concepto,extraordinario,flexible,ejercicio\n"
                f"2026-12-15,2026-12-17,Repsol,REPSOL,{REP},0.5,EUR,A cuenta,False,False,2026\n")
        escribe(raiz, "dividendos/datos/ultimos_12m.csv", "isin,empresa,pagos,bruto_total,ultima_fecha_ex\n" f"{REP},Repsol,2,0.95,2026-07-07\n")
        escribe(raiz, "dividendos/datos/rentabilidad.csv", "isin,rentabilidad_ordinaria_pct\n" f"{REP},2.99\n")
    if cnmv:
        cab = "canal,nreg,fecha,emisor,categoria,texto,enlace,isin,empresa,ficha,caja,etiqueta,periodo,grupo\n"
        filas = [
            f"OIR,43719,2026-11-18T15:59:48,\"REPSOL, S.A.\",Programas de recompra,Operaciones del programa de recompra,https://cnmv/oir/43719,{REP},Repsol,repsol,recompras,Programa de recompra,,g1",
            f"OIR,43500,2026-10-30T08:00:00,\"REPSOL, S.A.\",Sobre negocio,Resultados del tercer trimestre,https://cnmv/oir/43500,{REP},Repsol,repsol,resultados,Resultados,3T 2026,g2",
            f"OIR,40000,2026-09-01T08:00:00,\"REPSOL, S.A.\",Programas de recompra,Antiguo,https://cnmv/oir/40000,{REP},Repsol,repsol,recompras,Programa de recompra,,g3",
            f"OIR,43650,2026-11-12T18:56:00,\"REPSOL, S.A.\",Otra información relevante,Dividendo a cuenta 2026,https://cnmv/oir/43650,{REP},Repsol,repsol,dividendos,Dividendo,,g6",
            f"OIR,30000,2025-10-01T08:00:00,\"REPSOL, S.A.\",Otra información relevante,Dividendo de hace más de un año,https://cnmv/oir/30000,{REP},Repsol,repsol,dividendos,Dividendo,,g7",
            f"IP,3413,2026-11-07T12:37:00,\"REPSOL, S.A.\",Sobre operaciones corporativas,Repsol niega una OPA,https://cnmv/ip/3413,{REP},Repsol,repsol,opas,OPA,,g8",
            f"OIR,43600,2026-11-02T08:00:00,BANCO SANTANDER S.A.,Dividendos,Dividendo a cuenta,https://cnmv/oir/43600,{SAN},Santander,santander,dividendos,Dividendo,,g4",
            f"OIR,41000,2026-09-20T08:00:00,BANCO SANTANDER S.A.,Programas de recompra,Fin de programa,https://cnmv/oir/41000,{SAN},Santander,santander,recompras,Programa de recompra,,g5",
            f"OIR,43244,2026-10-21T08:29:27,IBERDROLA S.A.,Sobre instrumentos financieros,Iberdrola Retribución Flexible,https://cnmv/oir/43244,{IBE},Iberdrola,iberdrola,dividendos,Dividendo flexible,,g9",
            # el mismo dividendo dos veces (aprobado y ajustado por la autocartera) y otro distinto con la misma fecha
            f"OIR,43001,2026-10-01T08:00:00,IBERDROLA S.A.,Otra información relevante,Dividendo a cuenta,https://cnmv/oir/43001,{IBE},Iberdrola,iberdrola,dividendos,Dividendo,,g10",
            f"OIR,43002,2026-10-05T08:00:00,IBERDROLA S.A.,Otra información relevante,Importe ajustado del dividendo a cuenta,https://cnmv/oir/43002,{IBE},Iberdrola,iberdrola,dividendos,Dividendo,,g11",
            f"OIR,43003,2026-10-06T08:00:00,IBERDROLA S.A.,Otra información relevante,Dividendo extraordinario,https://cnmv/oir/43003,{IBE},Iberdrola,iberdrola,dividendos,Dividendo,,g12",
            f"OIR,43004,2026-10-07T08:00:00,IBERDROLA S.A.,Otra información relevante,Recordatorio del dividendo a cuenta,https://cnmv/oir/43004,{IBE},Iberdrola,iberdrola,dividendos,Dividendo,,g13",
            f"OIR,43005,2026-11-10T08:00:00,IBERDROLA S.A.,Programas de recompra,Finalización del Programa de Recompra y próxima reducción de capital,https://cnmv/oir/43005,{IBE},Iberdrola,iberdrola,recompras,Programa de recompra,,g14",
        ]
        escribe(raiz, "cnmv/datos/ibex35.csv", cab + "\n".join(filas) + "\n")
        # 1.4.0: comunicados de las de fuera del IBEX 35 con ficha (CIE Automotive)
        escribe(raiz, "cnmv/datos/fuera_ibex.csv", cab +
                "OIR,43800,2026-10-28T08:00:00,\"CIE AUTOMOTIVE, S.A.\",Sobre negocio,Resultados del tercer trimestre,"
                "https://cnmv/oir/43800,ES0105630315,CIE Automotive,cie-automotive,resultados,Resultados,3T 2026,g20\n")
        escribe(raiz, "cnmv/datos/ultima.json", json.dumps({"actualizado": "2026-11-18T19:07", "historico": {
            "IP": {"desde": "2025-10-10", "completo": True}, "OIR": {"desde": "2025-10-08", "completo": True}}}))
        escribe(raiz, "cnmv/datos/dividendos.csv",
                "canal,nreg,fecha_comunicado,isin,empresa,tipo,importe_bruto,moneda,fecha_ex,fecha_registro,fecha_pago,extraccion,intentos,enlace\n"
                f"OIR,43650,2026-11-12,{REP},Repsol,Dividendo,0.5,EUR,2026-12-15,2026-12-16,2026-12-17,completa,1,https://cnmv/oir/43650\n"
                f"OIR,43600,2026-11-02,{SAN},Santander,Dividendo,,,,,2026-11-04,parcial,1,https://cnmv/oir/43600\n"
                f"OIR,43244,2026-10-21,{IBE},Iberdrola,Dividendo flexible,,,,,,flexible: ver comunicado,1,https://cnmv/oir/43244\n"
                f"OIR,43001,2026-10-01,{IBE},Iberdrola,Dividendo,5.65,EUR,2026-11-25,2026-11-26,2026-11-27,completa,1,https://cnmv/oir/43001\n"
                f"OIR,43002,2026-10-05,{IBE},Iberdrola,Dividendo,5.74867096,EUR,2026-11-25,2026-11-26,2026-11-27,completa,1,https://cnmv/oir/43002\n"
                f"OIR,43003,2026-10-06,{IBE},Iberdrola,Dividendo,0.5,EUR,2026-11-25,2026-11-26,2026-11-27,completa,1,https://cnmv/oir/43003\n"
                f"OIR,43004,2026-10-07,{IBE},Iberdrola,Dividendo,,,2026-11-25,,2026-11-27,parcial,1,https://cnmv/oir/43004\n")


def todas_las_claves(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from todas_las_claves(v)
    elif isinstance(x, list):
        for v in x:
            yield from todas_las_claves(v)


with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz, bme=True)
    empresas.AVISOS.clear()
    fichas = empresas.generar(raiz, HOY)
    por = {f["isin"]: f for f in fichas}
    cie = por.get("ES0105630315", {})
    ok(cie.get("ibex35") is False and [x["nreg"] for x in cie.get("registro_oficial", [])] == ["43800"] and por[REP]["ibex35"] is True,
       "1.4.0: CIE Automotive, fuera del IBEX 35, con su registro oficial de cnmv/datos/fuera_ibex.csv")
    ok(len(fichas) == 37 and sum(x["ibex35"] for x in fichas) == 35 and REP in por and SAN in por,
       "Una ficha por empresa del IBEX 35 (35), aunque la fuente no tenga datos de alguna, más las 2 de fuera del índice con ficha")
    f = por[REP]

    # Contrato 1.0 (campos que lee la ficha de la web)
    campos = {"contrato", "empresa", "isin", "ficha", "actualizado", "registro_oficial", "dividendos", "cortos", "directivos", "accionistas",
              "recompra", "cuatro_fuerzas", "perfil", "eventos", "fuentes", "licencia", "aviso", "huella", "version",
              "pagos_12m", "proximo_dividendo",   # añadidos en la 1.3.0 sin tocar los demás
              "ibex35"}                           # añadido en la 1.4.0 (fichas «fuera del IBEX 35»)
    ok(set(f) == campos and f["contrato"] == "1.0", f"Contrato 1.0: exactamente los campos acordados ({sorted(set(f) ^ campos)})")
    ok(f["empresa"] == "Repsol" and f["ficha"] == "https://elespeculador.com/ibex35/repsol/", "Dirección real de la ficha: /ibex35/<ficha>/ (no /ibex-35/)")
    ok(all(x["ficha"].startswith("https://elespeculador.com/ibex35/") for x in fichas), "Las 35 fichas apuntan a /ibex35/")
    ok(set(f["fuentes"]) == {"registro_oficial", "dividendos", "recompra", "cortos", "directivos", "accionistas", "cuatro_fuerzas", "perfil"},
       "fuentes: estado y fecha de cada bloque")

    # Nada de BME, aunque la salida antigua del calendario esté en la carpeta
    texto = json.dumps(fichas, ensure_ascii=False)
    ok("BME" not in texto and "rentabilidad" not in texto.lower() and "dividendo" not in f and "2,99" not in texto,
       "Ni BME ni rentabilidad en ninguna ficha, aunque existan los ficheros antiguos de BME")
    ok("rentabilidad" not in set(todas_las_claves(fichas)), "Ninguna clave «rentabilidad»")

    # Cortos
    c = f["cortos"]
    ok(c["tenedores"] == 2 and abs(c["total_publicado"] - 1.12) < 1e-9 and c["fecha_dato"] == "2026-11-18",
       "Cortos: total publicado (posiciones ≥ 0,5 %), tenedores y fecha del dato de la CNMV")
    ok(c["posiciones"][0]["tenedor"] == "Gestora A LLP" and c["ultima_posicion"] == "2026-11-17" and c["fuente"].startswith("CNMV"),
       "Cortos: posiciones de mayor a menor, última posición y fuente")
    ok([x["tipo"] for x in c["cambios_30d"]] == ["nueva", "sube", "deja de publicarse"], "Cortos: cambios de 30 días, del más reciente al más antiguo")
    ok(por[SAN]["cortos"]["total_publicado"] == 0.0 and por[SAN]["cortos"]["posiciones"] == [], "Cortos: empresa sin cortos sale con ceros")
    ib = por[IBE]["cortos"]
    nombres = [p["tenedor"] for p in ib["posiciones"]] + [x["tenedor"] for x in ib["cambios_30d"]]
    ok("Caisse de dépôt et placement du Québec" in nombres and "PEREZ GARCIA, JUAN" not in json.dumps(por[IBE], ensure_ascii=False)
       and empresas.SIN_NOMBRE in nombres, "Cortos: una entidad sin forma societaria conserva el nombre; un nombre de persona física no se publica")
    ok(any("sin forma de persona jurídica" in a for a in empresas.AVISOS), "Cortos: aviso por el tenedor sin nombre")

    # Directivos
    di = f["directivos"]
    ok(di["compras_n"] == 2 and di["ventas_n"] == 1, "Directivos: 13 semanas; compra de julio fuera, plan fuera, sustituida fuera")
    ok(abs(di["compras_eur"] - 32900) < 1e-6 and abs(di["ventas_eur"] - 14500) < 1e-6 and abs(di["neto_eur"] - 18400) < 1e-6, "Directivos: importes y neto")
    ok(di["ultima_operacion"] == "2026-11-10" and di["operaciones_30d"] == 2 and di["semanas"] == 13, "Directivos: última operación y recuento de registros recientes")
    ok(por[IBE]["directivos"]["ventas_n"] == 1 and por[IBE]["directivos"]["compras_n"] == 0, "Directivos: venta de persona vinculada en otra empresa")

    # Accionistas
    a = f["accionistas"]
    ok(a["n"] == 2 and a["principales"][0]["accionista"] == "BLACKROCK INC" and a["principales"][0]["total_pct"] == 5.3, "Accionistas: ordenados por total, sin los de total cero")
    ok("1 participaciones de personas físicas" in a["nota"] and a["fuente"].startswith("CNMV"), "Accionistas: nota de personas físicas no publicadas y fuente")
    ok(por[IBE]["accionistas"] is None and por[IBE]["fuentes"]["accionistas"]["estado"] == "vacio", "Accionistas: empresa sin el filtro de personas jurídicas no se copia (bloque vacío)")
    ok(f["fuentes"]["accionistas"]["estado"] == "parcial", "Accionistas: estado parcial cuando alguna empresa va sin filtro")

    # Registro oficial (doce meses) y dividendos de la CNMV
    ro = f["registro_oficial"]
    ok([x["nreg"] for x in ro] == ["43719", "43650", "3413", "43500", "40000"], f"Registro oficial: doce meses, del más reciente al más antiguo ({[x['nreg'] for x in ro]})")
    ok(set(ro[0]) == {"fecha", "tipo", "titulo", "fuente", "enlace", "nreg", "grupo"} and ro[3]["tipo"] == "Resultados 3T 2026" and ro[2]["tipo"] == "OPA",
       "Registro oficial: campos del contrato y tipo con periodo")
    dv = f["dividendos"]
    ok(len(dv) == 1 and dv[0]["nreg"] == "43650" and dv[0]["fecha_comunicado"] == "2026-11-12" and dv[0]["fuente"] == "CNMV"
       and dv[0]["importe"] == 0.5 and dv[0]["moneda"] == "EUR" and dv[0]["fecha_ex"] == "2026-12-15" and dv[0]["fecha_pago"] == "2026-12-17"
       and dv[0]["lectura"] == "leído del comunicado" and dv[0]["enlace"] == "https://cnmv/oir/43650",
       "Dividendos: anuncio de la CNMV con importe, moneda y fechas leídos del propio comunicado")
    ds = por[SAN]["dividendos"][0]
    ok(ds["importe"] is None and ds["moneda"] is None and ds["fecha_pago"] == "2026-11-04" and ds["lectura"].startswith("parcial"),
       "Dividendos: lectura parcial, solo lo que se leyó con seguridad")
    di = por[IBE]["dividendos"][0]
    ok(di["importe"] is None and "flexible" in di["lectura"], "Dividendos: flexible sin importe y con su explicación")
    ok(por[IBE]["dividendos"][0]["tipo"] == "Dividendo flexible" and por[SAN]["dividendos"][0]["nreg"] == "43600", "Dividendos: flexible y de otra empresa")
    fr = f["fuentes"]["registro_oficial"]
    ok(fr["desde"] == "2025-11-19" and fr["alcance"].startswith("Comunicados a la CNMV") and fr["estado"] == "ok",
       "Registro oficial: con el histórico completo, desde hace doce meses, y con su alcance")
    ok(f["directivos"]["fecha_dato"] == "2026-11-18" and f["accionistas"]["fecha_dato"] == "2026-11-18" and f["recompra"]["fecha_dato"] == "2026-11-18"
       and f["cortos"]["fecha_dato"] == "2026-11-18", "Cada bloque con la fecha de su dato")
    ok(all(b is None or "fuente" in b for b in (f["cortos"], f["directivos"], f["accionistas"], f["recompra"]))
       and all("fuente" in x and "fecha" in x for x in f["registro_oficial"]) and all("fuente" in x and "fecha_comunicado" in x for x in f["dividendos"]),
       "Cada dato con su fuente y su fecha")
    ok(f["recompra"]["en_curso"] is True and f["recompra"]["ultimo_comunicado"]["nreg"] == "43719", "Recompra: el último comunicado de recompra, reciente -> en curso")
    ok(por[SAN]["recompra"]["en_curso"] is False and por[SAN]["recompra"]["ultimo_comunicado"]["nreg"] == "41000", "Recompra: comunicado de hace más de 45 días -> no en curso")
    ok(por[IBE]["recompra"]["en_curso"] is False and por[IBE]["recompra"]["ultimo_comunicado"]["nreg"] == "43005",
       "Recompra: comunicado reciente que anuncia el final del programa -> no en curso")
    ok(f["cuatro_fuerzas"] == [] and f["perfil"] is None and f["fuentes"]["cuatro_fuerzas"]["estado"] == "pendiente"
       and f["fuentes"]["perfil"]["estado"] == "pendiente", "Cuatro fuerzas y perfil: vacíos y «pendiente» mientras no haya filas")

    # Eventos
    tipos = [(e["fecha"], e["tipo"]) for e in f["eventos"]]
    ok(("2026-11-12", "insider_compra") in tipos and ("2026-11-05", "insider_venta") in tipos and ("2026-10-01", "insider_compra") not in tipos, "Eventos: operaciones de directivos por fecha de registro, 30 días")
    ok(("2026-11-18", "corto_nueva") in tipos and ("2026-11-04", "corto_sale") in tipos, "Eventos: cambios de cortos")
    ok(("2026-11-18", "comunicado_recompras") in tipos and ("2026-10-30", "comunicado_resultados") in tipos and ("2026-11-12", "comunicado_dividendos") in tipos
       and ("2026-11-07", "comunicado_opas") in tipos, "Eventos: comunicados con su tipo (también OPA)")
    ok(("2026-12-15", "dividendo_ex") in tipos and ("2026-12-17", "dividendo_pago") in tipos, "Eventos: fecha ex y pago del dividendo leído de la CNMV")
    evd = [e for e in f["eventos"] if e["tipo"] == "dividendo_ex"][0]
    ok(evd["detalle"] == "Dividendo de 0,5 € brutos por acción; pago el 17/12/2026." and evd["url"] == "https://cnmv/oir/43650" and evd["fuente"] == "CNMV",
       f"Eventos: detalle del dividendo con importe y la otra fecha ({evd['detalle']})")
    ok([e["tipo"] for e in por[SAN]["eventos"]].count("dividendo_pago") == 1 and not any(e["tipo"] == "dividendo_ex" for e in por[SAN]["eventos"]),
       "Eventos: dividendo parcial, solo la fecha que se leyó")
    exi = sorted(e["detalle"] + " " + e["url"] for e in por[IBE]["eventos"] if e["tipo"] == "dividendo_ex")
    ok(exi == ["Dividendo de 0,5 € brutos por acción; pago el 27/11/2026. https://cnmv/oir/43003",
               "Dividendo de 5,74867096 € brutos por acción; pago el 27/11/2026. https://cnmv/oir/43002"],
       f"Eventos: el mismo dividendo anunciado varias veces da un evento (el importe ajustado, más reciente; el recordatorio sin importe "
       f"no lo borra); otro dividendo con la misma fecha, otro evento ({exi})")
    ok(tipos == sorted(tipos, reverse=True), "Eventos: del más reciente al más antiguo")
    ev = [e for e in f["eventos"] if e["tipo"] == "insider_compra"][0]
    ok("un consejero" in ev["detalle"] and "30.100 €" in ev["detalle"] and ev["url"] == "https://cnmv/doc1" and ev["ficha"].endswith("/ibex35/repsol/"),
       "Eventos: detalle del directivo con cargo e importe, sin nombre, enlace al documento y a la ficha")
    ok([e for e in por[IBE]["eventos"] if e["tipo"] == "insider_venta"][0]["url"] == "", "Eventos: sin documento, sin enlace (no a una página en borrador)")
    ok([e for e in f["eventos"] if e["tipo"] == "corto_nueva"][0]["url"] == "https://elespeculador.com/posiciones-cortas-hoy/", "Eventos de cortos: enlace a la página publicada")
    ok(all(e["tipo"] in empresas.TIPOS_EVENTO for ff in fichas for e in ff["eventos"]), "Eventos: todos los tipos están en la lista TIPOS_EVENTO")

    # Huella
    ok(len(f["huella"]) == 12 and f["version"] == empresas.VERSION and f["actualizado"] == "2026-11-19", "Huella de 12 caracteres, versión y fecha")
    fichas2 = empresas.generar(raiz, HOY)
    ok({x["isin"]: x["huella"] for x in fichas2} == {x["isin"]: x["huella"] for x in fichas}, "La huella es estable entre dos pasadas con los mismos datos")
    fichas3 = empresas.generar(raiz, date(2026, 11, 20))
    ok({x["isin"]: x["huella"] for x in fichas3} == {x["isin"]: x["huella"] for x in fichas}, "La huella no depende de la fecha de la pasada si las ventanas no cambian de contenido")

    # Escritura, índice y registro de cambios
    salida = raiz / "empresas"
    res = empresas.escribir(fichas, HOY, salida)
    ok(len(res["cambiadas"]) == 37 and res["eventos_cambia"] and res["cambios"] == 0 and not (salida / "cambios.csv").exists(),
       "Primera escritura: 37 fichas; sin ficha anterior no hay cambios que anotar")
    ev_json = json.loads((salida / "eventos.json").read_text(encoding="utf-8"))
    ok(not any(ev.get("isin") == "ES0105630315" or ev.get("empresa") == "CIE Automotive" for ev in ev_json["eventos"])
       and any(e["empresa"] == "CIE Automotive" for e in por["ES0105630315"]["eventos"]) or not por["ES0105630315"]["eventos"],
       "eventos.json es la agenda del IBEX 35: sin los eventos de CIE Automotive, que siguen en su ficha")
    _ind = json.loads((salida / "indice.json").read_text(encoding="utf-8"))
    ok({x["isin"]: x["ibex35"] for x in _ind["empresas"]}.get("ES0105630315") is False, "indice.json marca ibex35 = false en CIE Automotive")
    ok(ev_json["n"] == len(ev_json["eventos"]) == sum(len(x["eventos"]) for x in fichas if x["ibex35"]) and ev_json["desde"] == "2026-10-20" and ev_json["hasta"] == "2026-12-19", "eventos.json: recuento y ventana")
    res2 = empresas.escribir(empresas.generar(raiz, date(2026, 11, 20), salida), date(2026, 11, 20), salida)
    indice = json.loads((salida / "indice.json").read_text(encoding="utf-8"))
    ok(res2["cambiadas"] == [] and len(res2["iguales"]) == 37 and indice["comprobado"] == "2026-11-20" and indice["contrato"] == "1.0",
       "Segunda pasada sin cambios: no se reescribe ninguna ficha, pero indice.json dice que se comprobó")
    ok(json.loads((salida / f"{REP}.json").read_text(encoding="utf-8"))["actualizado"] == "2026-11-19", "La ficha sin cambios conserva la fecha de su último cambio")
    fuentes(raiz, pct_a="0.70")
    res3 = empresas.escribir(empresas.generar(raiz, date(2026, 11, 21), salida), date(2026, 11, 21), salida)
    filas = list(csv.DictReader((salida / "cambios.csv").open(encoding="utf-8")))
    campos_cambiados = {(x["isin"], x["campo"], x["antes"], x["despues"]) for x in filas}
    ok(REP in res3["cambiadas"] and (REP, "cortos.posicion[Gestora A LLP]", "0.62", "0.7") in campos_cambiados
       and (REP, "cortos.total_publicado", "1.12", "1.2") in campos_cambiados, f"cambios.csv: cada cifra que cambia, con antes y después ({sorted(campos_cambiados)})")
    ok(all(x["fecha"] == "2026-11-21" and x["fuente"].startswith("CNMV") for x in filas), "cambios.csv: fecha de la pasada y fuente")
    pagina = (salida / "index.html").read_text(encoding="utf-8")
    ok("Repsol" in pagina and "ES0173516115.json" in pagina and "1,20 %" in pagina and "BME" not in pagina, "Página: fila de Repsol con cortos y enlace al JSON, sin BME")

    # Último dato bueno: si un colector falla, su bloque se conserva marcado «anterior»
    shutil.rmtree(raiz / "cortos")
    empresas.AVISOS.clear()
    f4 = {x["isin"]: x for x in empresas.generar(raiz, date(2026, 11, 22), salida)}[REP]
    previa = json.loads((salida / f"{REP}.json").read_text(encoding="utf-8"))
    ok(f4["cortos"] == previa["cortos"] and f4["fuentes"]["cortos"] == {"estado": "anterior", "fecha": "2026-11-18"},
       "Último dato bueno: sin salida de cortos, la ficha conserva el bloque anterior, marcado «anterior» y con su fecha")
    ok(any(e["tipo"] == "corto_nueva" for e in f4["eventos"]), "Último dato bueno: también los eventos de cortos dentro de la ventana")
    f5 = {x["isin"]: x for x in empresas.generar(raiz, date(2026, 11, 22))}[REP]
    ok(f5["cortos"] is None and f5["fuentes"]["cortos"]["estado"] == "vacio", "Sin ficha anterior, el bloque va vacío y la web lo oculta")

# Registro oficial con el histórico aún incompleto: desde la fecha más reciente de los dos canales
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    escribe(raiz, "cnmv/datos/ultima.json", json.dumps({"actualizado": "2026-11-18T19:07", "historico": {
        "IP": {"desde": "2026-03-02", "completo": False}, "OIR": {"desde": "2026-05-11", "completo": False}}}))
    f = {x["isin"]: x for x in empresas.generar(raiz, HOY)}[REP]
    ok(f["fuentes"]["registro_oficial"]["desde"] == "2026-05-11", "Registro oficial incompleto: «desde» es la fecha más reciente de los dos canales")

# Fuentes ausentes
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz, directivos=False, accionistas=False)
    empresas.AVISOS.clear()
    fichas = empresas.generar(raiz, HOY)
    f = {x["isin"]: x for x in fichas}[REP]
    ok(f["directivos"] is None and f["accionistas"] is None and f["cortos"] is not None, "Fuentes ausentes: secciones en null, las presentes se rellenan")
    ok(f["fuentes"]["directivos"]["estado"] == "vacio" and len([a for a in empresas.AVISOS if "ausente" in a]) == 2, "Fuentes ausentes: estado y un aviso por fuente")
    ok(all(e["tipo"].startswith(("corto_", "comunicado_", "dividendo_")) for e in f["eventos"]), "Fuentes ausentes: solo eventos de las fuentes presentes")

with tempfile.TemporaryDirectory() as d:
    try:
        empresas.generar(Path(d), HOY)
        ok(False, "Sin ninguna fuente debe parar")
    except empresas.DatosRaros:
        ok(True, "Sin ninguna fuente, DatosRaros")

# Cuatro fuerzas y perfil: tablas de Datos con documento y página
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    fz, pf = raiz / "cuatro_fuerzas.csv", raiz / "perfil.csv"
    fz.write_text(",".join(empresas.COLUMNAS_FUERZAS) + "\n"
                  f"{REP},divisa,Ingresos fuera de la zona euro,41,% de los ingresos,Ingresos fuera de la zona euro: 41 % del total,2025,"
                  "Informe financiero anual 2025,212,https://cnmv/ifa/rep,2026-02-19,dos extracciones coincidentes,2026-11-30\n", encoding="utf-8")
    pf.write_text(",".join(empresas.COLUMNAS_PERFIL) + "\n" f"{REP},Madrid,31/12,https://ejemplo/ri,CNMV y web de la empresa,2026-11-30\n", encoding="utf-8")
    viejo = (empresas.CUATRO_FUERZAS, empresas.PERFIL)
    empresas.CUATRO_FUERZAS, empresas.PERFIL = fz, pf
    try:
        por = {x["isin"]: x for x in empresas.generar(raiz, HOY)}
        r = por[REP]
        ok(r["cuatro_fuerzas"][0]["cifra"] == "41" and r["cuatro_fuerzas"][0]["pagina"] == "212" and r["fuentes"]["cuatro_fuerzas"]["estado"] == "ok",
           "Cuatro fuerzas: la fila de la empresa con cifra, documento y página")
        ok(r["perfil"]["sede"] == "Madrid" and por[SAN]["perfil"] is None and por[SAN]["cuatro_fuerzas"] == []
           and por[SAN]["fuentes"]["perfil"]["estado"] == "pendiente", "Perfil: solo para la empresa con fila; las demás, pendiente")
        pf.write_text("isin,sede\n" f"{REP},Madrid\n", encoding="utf-8")
        try:
            empresas.generar(raiz, HOY)
            ok(False, "Tabla de perfil sin sus columnas: debe parar")
        except empresas.DatosRaros:
            ok(True, "Tabla de perfil sin sus columnas: DatosRaros")
    finally:
        empresas.CUATRO_FUERZAS, empresas.PERFIL = viejo

# Estado de los dividendos por empresa, flexibles con efectivo y dividendos anunciados en los resultados (24/11/2026)
ITX = "ES0148396007"
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    ibex = (raiz / "cnmv/datos/ibex35.csv").read_text(encoding="utf-8")
    escribe(raiz, "cnmv/datos/ibex35.csv", ibex + f"OIR,39667,2026-03-11T07:29:00,INDITEX,Sobre negocio,La sociedad remite información sobre resultados "
            f"anuales correspondientes al ejercicio 2025,https://cnmv/oir/39667,{ITX},Inditex,inditex,resultados,Resultados,año 2025,g20\n")
    escribe(raiz, "cnmv/datos/dividendos_resultados.csv",
            "canal,nreg,pago,fecha_comunicado,isin,empresa,concepto,importe_bruto,moneda,fecha_ex,fecha_registro,fecha_pago,extraccion,dividendo_anunciado,enlace,lector\n"
            f"OIR,39667,1,2026-03-11,{ITX},Inditex,ordinario,0.875,EUR,2026-04-29,2026-04-30,2026-05-04,completa,1.75,https://cnmv/oir/39667,x\n"
            f"OIR,39667,2,2026-03-11,{ITX},Inditex,ordinario y extraordinario,0.875,EUR,2026-10-29,2026-10-30,2026-11-02,completa,1.75,https://cnmv/oir/39667,x\n"
            f"OIR,30001,1,2025-03-11,{ITX},Inditex,ordinario,0.77,EUR,2025-04-29,2025-04-30,2025-05-02,completa,1.54,https://cnmv/oir/30001,x\n")
    divs = (raiz / "cnmv/datos/dividendos.csv").read_text(encoding="utf-8")
    escribe(raiz, "cnmv/datos/dividendos.csv", divs.replace(
        f"OIR,43244,2026-10-21,{IBE},Iberdrola,Dividendo flexible,,,,,,flexible: ver comunicado,1,https://cnmv/oir/43244",
        f"OIR,43244,2026-10-21,{IBE},Iberdrola,Dividendo flexible,0.253,EUR,,,2026-12-01,flexible: completa,1,https://cnmv/oir/43244"))
    por = {x["isin"]: x for x in empresas.generar(raiz, HOY)}
    estados = {i: por[i]["fuentes"]["dividendos"]["estado"] for i in (REP, SAN, IBE, ITX)}
    ok(estados == {REP: "ok", SAN: "parcial", IBE: "parcial", ITX: "ok"},
       f"Estado de dividendos por empresa: ok (todo leído), parcial (algo remite al comunicado) ({estados})")
    sin = [x for x in por.values() if not x["dividendos"]]
    ok(sin and all(x["fuentes"]["dividendos"]["estado"] == "vacio" for x in sin) and por[REP]["fuentes"]["dividendos"]["fecha"] == "2026-11-18T19:07",
       "Empresa sin dividendos en doce meses: «vacio» (antes salía «ok»); la fecha sigue siendo la del colector")
    it = por[ITX]["dividendos"]
    ok([(x["fecha_pago"], x["importe"], x["fecha_ex"], x["nreg"], x["tipo"]) for x in it]
       == [("2026-11-02", 0.875, "2026-10-29", "39667", "Dividendo"), ("2026-05-04", 0.875, "2026-04-29", "39667", "Dividendo")]
       and it[0]["lectura"] == "dividendo ordinario y extraordinario anunciado en los resultados: leído del comunicado"
       and it[0]["titulo"].startswith("La sociedad remite información sobre resultados") and it[0]["enlace"] == "https://cnmv/oir/39667",
       f"Inditex: los dos pagos anunciados en los resultados, del más reciente al más antiguo, con su lectura y su enlace ({it})")
    ok(set(it[0]) == set(por[REP]["dividendos"][0]), "Inditex: mismos campos que cualquier otro dividendo (contrato 1.0)")
    ev = sorted((e["fecha"], e["tipo"], e["detalle"]) for e in por[ITX]["eventos"] if e["tipo"].startswith("dividendo_"))
    ok(ev == [("2026-10-29", "dividendo_ex", "Dividendo de 0,875 € brutos por acción; pago el 02/11/2026."),
              ("2026-11-02", "dividendo_pago", "Dividendo de 0,875 € brutos por acción; ex-dividendo el 29/10/2026.")],
       f"Inditex: eventos de la fecha ex y del pago ({ev})")
    fl = [x for x in por[IBE]["dividendos"] if x["tipo"] == "Dividendo flexible"][0]
    ok(fl["importe"] == 0.253 and fl["fecha_pago"] == "2026-12-01" and fl["lectura"].startswith("dividendo flexible: efectivo por acción"),
       "Flexible con el efectivo leído: importe, fecha de pago y su lectura")
    evf = [e["detalle"] for e in por[IBE]["eventos"] if e["tipo"] == "dividendo_pago" and e["fecha"] == "2026-12-01"]
    ok(evf == ["Dividendo flexible: 0,253 € brutos por acción en efectivo para quien lo elige."], f"Flexible: el evento dice que es el efectivo ({evf})")
    # El último dato bueno se conserva aunque el bloque de dividendos fuera «vacio» (empresa sin dividendos)
    salida = raiz / "empresas"
    empresas.escribir(list(por.values()), HOY, salida)
    shutil.rmtree(raiz / "cnmv")
    vacia = sin[0]["isin"]
    f6 = {x["isin"]: x for x in empresas.generar(raiz, date(2026, 11, 20), salida)}
    ok(f6[vacia]["fuentes"]["registro_oficial"]["estado"] == "anterior" and f6[vacia]["fuentes"]["dividendos"]["estado"] == "anterior"
       and f6[REP]["fuentes"]["dividendos"]["estado"] == "anterior" and f6[REP]["dividendos"] == por[REP]["dividendos"],
       "Sin salida de la CNMV: se conserva el último dato bueno también en las empresas sin dividendos")

# Un pago anterior a la ventana que repasa una nota de resultados de la ventana no entra (1.2.2; aviso de Tecnología del
# 03/12/2026: la ficha de Naturgy traía los 0,60 € pagados el 09/04/2025, IP 3095, con la ventana desde el 03/12/2025)
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    borde = (HOY - timedelta(days=empresas.DIAS_REGISTRO)).isoformat()
    cab = "canal,nreg,pago,fecha_comunicado,isin,empresa,concepto,importe_bruto,moneda,fecha_ex,fecha_registro,fecha_pago,extraccion,dividendo_anunciado,enlace,lector\n"
    filas = (f"IP,3095,1,2026-02-18,{ITX},Inditex,final,0.6,EUR,,,2025-04-09,parcial,0.6,https://cnmv/ip/3095,x\n"
             f"IP,3095,2,2026-02-18,{ITX},Inditex,a cuenta,0.5,EUR,2025-11-17,2025-11-18,{borde},completa,0.5,https://cnmv/ip/3095,x\n"
             f"IP,3096,1,2026-02-18,{ITX},Inditex,final,0.4,EUR,2025-06-01,,,parcial,0.4,https://cnmv/ip/3096,x\n")
    propuesto = f"IP,3097,1,2026-07-22,{ITX},Inditex,complementario,1.59,EUR,,,,anunciado: pago previsto en 2027,1.59,https://cnmv/ip/3097,x\n"
    escribe(raiz, "cnmv/datos/dividendos_resultados.csv", cab + filas + propuesto)
    por = {x["isin"]: x for x in empresas.generar(raiz, HOY)}
    it = [(x["nreg"], x["importe"], x["fecha_pago"]) for x in por[ITX]["dividendos"]]
    ok(it == [("3097", 1.59, None), ("3095", 0.5, borde)],
       "Nota de la ventana: fuera los pagos anteriores a la ventana (por la fecha de pago o, sin ella, por la ex); "
       f"dentro el pago del primer día de la ventana aunque su ex sea anterior, y el propuesto sin fechas ({it})")
    escribe(raiz, "cnmv/datos/dividendos_resultados.csv", cab + filas)
    por = {x["isin"]: x for x in empresas.generar(raiz, HOY)}
    ok(len(por[ITX]["dividendos"]) == 1 and por[ITX]["fuentes"]["dividendos"]["estado"] == "ok",
       f"Los pagos que quedan fuera no cuentan para el estado: el único leído entero da «ok» ({por[ITX]['fuentes']['dividendos']})")

# Control con pandas del estado de dividendos: mismo resultado que agrupar a mano
import pandas as pd  # noqa: E402
casos = pd.DataFrame([("A", "completa"), ("A", "flexible: completa"), ("B", "completa"), ("B", "parcial"), ("C", "sin pago: ver comunicado"),
                      ("D", "flexible: ver comunicado"), ("E", "sin documento"), ("F", "completa"), ("F", "sin pago: ver comunicado")],
                     columns=["empresa", "extraccion"])
casos["pago"] = casos["extraccion"] != "sin pago: ver comunicado"
casos["leido"] = casos["extraccion"].isin(["completa", "flexible: completa"])
g = casos.groupby("empresa").apply(lambda x: "ok" if x["pago"].any() and x.loc[x["pago"], "leido"].all() else "parcial", include_groups=False)
nuestro = {e: empresas.estado_dividendos([empresas.COMPLETO.get(v, False) for v in grupo]) for e, grupo in casos.groupby("empresa")["extraccion"]}
ok(nuestro == g.to_dict() and empresas.estado_dividendos([]) == "vacio", f"Control con pandas del estado de dividendos ({nuestro})")

# Pagos con fecha (1.3.0; aviso de Tecnología del 08/12/2026): la ficha de Logista contaba como pago el complementario de
# 1,59 € propuesto, pendiente de la junta y sin fechas. Un pago cuenta solo con fecha (la de pago o, si falta, la ex),
# igual o anterior a hoy y dentro de la ventana; lo propuesto o con fecha futura va a `proximo_dividendo`.
LOG = "ES0105027009"
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    hoy = date(2026, 12, 8)
    cab = "canal,nreg,pago,fecha_comunicado,isin,empresa,concepto,importe_bruto,moneda,fecha_ex,fecha_registro,fecha_pago,extraccion,dividendo_anunciado,enlace,lector\n"
    escribe(raiz, "cnmv/datos/dividendos_resultados.csv", cab +
            f"OIR,43515,1,2026-11-06,{LOG},Logista,a cuenta,0.58,EUR,,,2026-08-27,solo pago,0.58,https://cnmv/oir/43515,x\n"
            f"OIR,43515,2,2026-11-06,{LOG},Logista,complementario,1.59,EUR,,,,anunciado: pago previsto en el primer trimestre de 2027,1.59,https://cnmv/oir/43515,x\n"
            f"OIR,38742,1,2026-01-29,{LOG},Logista,complementario y extraordinario,1.53,EUR,,,2026-02-26,solo pago,1.53,https://cnmv/oir/38742,x\n")
    por = {x["isin"]: x for x in empresas.generar(raiz, hoy)}
    lg = por[LOG]
    ok(len(lg["dividendos"]) == 3 and [x["estado_pago"] for x in lg["dividendos"]] == ["pagado", "propuesto", "pagado"],
       f"Logista: los tres anuncios siguen en `dividendos`, cada uno con su estado de pago ({[(x['importe'], x['estado_pago']) for x in lg['dividendos']]})")
    ok(lg["pagos_12m"]["n"] == 2 and [(p["importe"], p["fecha"]) for p in lg["pagos_12m"]["pagos"]] == [(0.58, "2026-08-27"), (1.53, "2026-02-26")],
       f"Logista: 2 pagos en doce meses, 0,58 € (27/08/2026) y 1,53 € (26/02/2026) ({lg['pagos_12m']})")
    ok(lg["proximo_dividendo"]["importe"] == 1.59 and lg["proximo_dividendo"]["estado_pago"] == "propuesto" and lg["proximo_dividendo"]["fecha"] is None,
       f"Logista: el complementario propuesto va al próximo dividendo, sin fecha ({lg['proximo_dividendo']})")
    ok(lg["fuentes"]["dividendos"]["pagos_desde"] == "2025-12-08", "La ventana de los pagos va en las fuentes, fuera de la huella")
    # Caso 1 de Tecnología: las dos fechas nulas
    ok(empresas.estado_pago({"fecha_pago": None, "fecha_ex": None, "lectura": "sin leer: ver el comunicado"}, hoy) == "sin_fecha"
       and empresas.estado_pago({"fecha_pago": None, "fecha_ex": None, "lectura": "x: " + empresas.PROPUESTO + "; pago en 2027"}, hoy) == "propuesto"
       and empresas.pagos_12m([{"fecha_comunicado": "2026-11-06", "nreg": "1", "fecha_pago": None, "fecha_ex": None, "importe": 1.59}], hoy)["n"] == 0,
       "Caso de Tecnología 1: con las dos fechas nulas no hay pago (propuesto o sin fecha)")
    # Caso 2 de Tecnología: fecha de pago futura (aunque la ex ya haya pasado, como Merlin: ex 20/11, pago 10/12)
    fut = {"fecha_comunicado": "2026-11-12", "nreg": "43636", "fecha_ex": "2026-11-20", "fecha_pago": "2026-12-10", "importe": 0.2, "lectura": "leído del comunicado"}
    ok(empresas.estado_pago(fut, hoy) == "previsto" and empresas.pagos_12m([fut], hoy)["n"] == 0
       and empresas.proximo_dividendo([fut, lg["dividendos"][1]], hoy)["fecha"] == "2026-12-10",
       "Caso de Tecnología 2: fecha de pago futura → previsto, no cuenta y gana a un propuesto como próximo dividendo")
    # Bordes: pago hoy cuenta; pago anterior a la ventana no; un mismo pago comunicado dos veces cuenta una vez
    hoyp = {"fecha_comunicado": "2026-11-01", "nreg": "5", "fecha_ex": "2026-12-04", "fecha_pago": "2026-12-08", "importe": 0.3}
    viejo = {"fecha_comunicado": "2026-01-10", "nreg": "6", "fecha_ex": None, "fecha_pago": "2025-12-07", "importe": 0.3}
    dup_a = {"fecha_comunicado": "2026-03-01", "nreg": "7", "fecha_ex": "2026-04-07", "fecha_pago": "2026-04-09", "importe": 0.3321}
    dup_b = {"fecha_comunicado": "2026-03-20", "nreg": "8", "fecha_ex": "2026-04-07", "fecha_pago": "2026-04-09", "importe": 0.3330}
    sin = {"fecha_comunicado": "2026-02-01", "nreg": "9", "fecha_ex": None, "fecha_pago": None, "importe": 0.3321}
    r = empresas.pagos_12m([hoyp, viejo, dup_a, dup_b, sin], hoy)
    ok(r["n"] == 2 and [(p["fecha"], p["nreg"]) for p in r["pagos"]] == [("2026-12-08", "5"), ("2026-04-09", "8")],
       f"Bordes: el pago de hoy cuenta, el de antes de la ventana no, el comunicado dos veces cuenta una vez y el anuncio sin fecha no ({r})")
    # Sin fecha de pago cuenta la ex
    ok(empresas.pagos_12m([{"fecha_comunicado": "2026-05-01", "nreg": "10", "fecha_ex": "2026-06-01", "fecha_pago": None, "importe": 1.0}], hoy)["n"] == 1,
       "Sin fecha de pago, cuenta la ex")
    ok(empresas.proximo_dividendo([hoyp, viejo], hoy) is None, "Sin previstos ni propuestos no hay próximo dividendo")
    # El último dato bueno recalcula pagos y ventana con la fecha del día: el 27/02/2027 el pago del 26/02/2026 ya ha salido
    salida = raiz / "empresas"
    empresas.escribir(list(por.values()), hoy, salida)
    shutil.rmtree(raiz / "cnmv")
    f2 = {x["isin"]: x for x in empresas.generar(raiz, date(2027, 2, 27), salida)}[LOG]
    ok(f2["fuentes"]["dividendos"]["estado"] == "anterior" and f2["pagos_12m"]["n"] == 1 and f2["pagos_12m"]["pagos"][0]["importe"] == 0.58 and f2["proximo_dividendo"]["estado_pago"] == "propuesto",
       f"Último dato bueno: pagos y próximo dividendo se recalculan con la fecha del día ({f2['pagos_12m']['n']})")

# Pagos de doce meses comunicados antes de la ventana (Enagás: comunicado el 17/11/2025, pagado el 23/12/2025; con la
# ventana desde el 08/12/2025 el anuncio no está en `dividendos`, pero el pago sí cuenta)
ENG = "ES0130960018"
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    hoy = date(2026, 12, 8)
    ibex = (raiz / "cnmv/datos/ibex35.csv").read_text(encoding="utf-8")
    escribe(raiz, "cnmv/datos/ibex35.csv", ibex +
            f"OIR,37749,2025-11-17T08:00:00,ENAGAS,Otra información relevante,Dividendo a cuenta,https://cnmv/oir/37749,{ENG},Enagás,enagas,dividendos,Dividendo,,g30\n"
            f"OIR,37000,2025-06-10T08:00:00,ENAGAS,Otra información relevante,Dividendo complementario,https://cnmv/oir/37000,{ENG},Enagás,enagas,dividendos,Dividendo,,g31\n")
    divs = (raiz / "cnmv/datos/dividendos.csv").read_text(encoding="utf-8")
    escribe(raiz, "cnmv/datos/dividendos.csv", divs +
            f"OIR,37749,2025-11-17,{ENG},Enagás,Dividendo,0.4,EUR,2025-12-19,2025-12-22,2025-12-23,completa,1,https://cnmv/oir/37749\n"
            f"OIR,37000,2025-06-10,{ENG},Enagás,Dividendo,0.6,EUR,2025-07-01,2025-07-02,2025-07-03,completa,1,https://cnmv/oir/37000\n")
    cab = "canal,nreg,pago,fecha_comunicado,isin,empresa,concepto,importe_bruto,moneda,fecha_ex,fecha_registro,fecha_pago,extraccion,dividendo_anunciado,enlace,lector\n"
    escribe(raiz, "cnmv/datos/dividendos_resultados.csv", cab +
            f"OIR,37500,1,2025-11-05,{LOG},Logista,a cuenta,0.56,EUR,,,2025-12-20,solo pago,0.56,https://cnmv/oir/37500,x\n")
    por = {x["isin"]: x for x in empresas.generar(raiz, hoy)}
    en = por[ENG]
    ok(en["dividendos"] == [] and en["pagos_12m"]["n"] == 1 and en["pagos_12m"]["pagos"][0]["fecha"] == "2025-12-23"
       and en["pagos_12m"]["pagos"][0]["nreg"] == "37749",
       f"Comunicado anterior a la ventana con el pago dentro: no es un anuncio de doce meses, pero el pago cuenta ({en['pagos_12m']})")
    ok(por[LOG]["dividendos"] == [] and por[LOG]["pagos_12m"]["n"] == 1,
       "Nota de resultados anterior a la ventana con el pago dentro: el pago cuenta, la nota no entra en `dividendos`")
    reg = [x["nreg"] for x in en["registro_oficial"]]
    ok("37749" not in reg, "El registro oficial sigue siendo de doce meses")

# `pagos_12m.completo` (1.3.1; petición de Tecnología del 09/12/2026): false si un pago de la ventana pudo comunicarse
# antes del inicio del histórico (Telefónica: junta del 10/04/2025, pago del 18/12/2025) o si queda un anuncio sin leer
hoy = date(2026, 12, 9)
leido = {"fecha_comunicado": "2026-03-01", "nreg": "1", "fecha_pago": "2026-04-01", "fecha_ex": None, "importe": 0.1, "lectura": "leído del comunicado"}
sinleer = {"fecha_comunicado": "2026-02-06", "nreg": "3083", "fecha_pago": None, "fecha_ex": None, "importe": None, "lectura": "sin leer: ver el comunicado"}
ok(empresas.completo_pagos([leido], hoy, "2024-11-01") == (True, None), "Histórico desde 400 días antes de la ventana y todo leído: completo")
ok(empresas.completo_pagos([leido], hoy, "2024-11-05")[0] is False and empresas.completo_pagos([leido], hoy, "2024-11-04")[0] is True,
   "Borde: el histórico tiene que empezar como muy tarde 400 días antes del inicio de la ventana (04/11/2024 para el 09/12/2026)")
c, m = empresas.completo_pagos([leido], hoy, "2025-10-17")
ok(c is False and m == "el histórico de comunicados empieza el 17/10/2025: un pago de la ventana pudo comunicarse antes",
   f"Histórico del 17/10/2025 (el de hoy): incompleto, con el motivo ({m})")
c, m = empresas.completo_pagos([leido, sinleer], hoy, "2024-01-01")
ok(c is False and m == "anuncios sin leer en la ventana: 3083", f"Un anuncio sin leer deja el recuento incompleto ({m})")
ok(empresas.completo_pagos([], hoy, None) == (False, "sin histórico de comunicados"), "Sin histórico, incompleto")
r = empresas.pagos_12m([leido, sinleer], hoy, "2024-01-01", anuncios=[leido])
ok(set(r) == {"n", "completo", "motivo", "pagos"} and r["completo"] is True and r["n"] == 1,
   "pagos_12m lleva n, completo, motivo y pagos; el «sin leer» se mira en los anuncios de la ventana")
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    por = {x["isin"]: x for x in empresas.generar(raiz, HOY)}
    ok(all(x["pagos_12m"]["completo"] is False for x in por.values())
       and por[REP]["fuentes"]["registro_oficial"]["inicio_historico"] == "2025-10-10"
       and por[REP]["pagos_12m"]["motivo"].startswith("el histórico de comunicados empieza el 10/10/2025"),
       "Con el histórico de la prueba (IP desde el 10/10/2025, OIR desde el 08/10/2025), ninguna ficha está completa")

# Relleno de pagos en la caché (1.3.2; cnmv/relleno_pagos.py): los pagos de la ventana comunicados antes del histórico
# público cuentan, y el alcance del relleno adelanta el inicio del histórico para `completo`
TEF = "ES0178430E18"
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    hoy = date(2026, 12, 9)          # ventana desde el 09/12/2025; hace falta histórico desde el 04/11/2024
    cache = raiz / "cache" / "cnmv" / "pagos"
    cache.mkdir(parents=True)
    escribe(raiz, "cache/cnmv/pagos/estado.json", json.dumps({"IP": {"desde": "2024-11-01", "completo": True},
                                                              "OIR": {"desde": "2024-10-20", "completo": True}}))
    cab = "canal,nreg,fecha_comunicado,isin,empresa,tipo,importe_bruto,moneda,fecha_ex,fecha_registro,fecha_pago,extraccion,intentos,enlace,lector\n"
    filas = (f"OIR,34001,2025-04-10,{TEF},Telefónica,Dividendo,0.15,EUR,2025-12-16,2025-12-17,2025-12-18,completa,1,https://cnmv/oir/34001,x\n"
             f"OIR,34000,2025-04-10,{TEF},Telefónica,Dividendo,0.15,EUR,2025-06-17,2025-06-18,2025-06-19,completa,1,https://cnmv/oir/34000,x\n")
    escribe(raiz, "cache/cnmv/pagos/dividendos.csv", cab + filas)
    antes = empresas.PAGOS_CNMV
    empresas.PAGOS_CNMV = cache
    try:
        por = {x["isin"]: x for x in empresas.generar(raiz, hoy)}
        tf = por[TEF]
        ok(tf["pagos_12m"]["n"] == 1 and tf["pagos_12m"]["pagos"][0]["fecha"] == "2025-12-18" and tf["dividendos"] == [],
           f"Pago de la ventana comunicado antes del histórico público: cuenta; el de junio de 2025, fuera de la ventana, no ({tf['pagos_12m']})")
        ok(tf["fuentes"]["registro_oficial"]["inicio_historico"] == "2024-11-01" and tf["pagos_12m"]["completo"] is True
           and por[REP]["pagos_12m"]["completo"] is True,
           "Con el relleno completo (IP desde el 01/11/2024, OIR desde el 20/10/2024), el inicio es el 01/11/2024 y las fichas están completas")
        escribe(raiz, "cache/cnmv/pagos/dividendos.csv", cab + filas +
                f"OIR,35000,2025-03-01,{TEF},Telefónica,Dividendo,,,,,,sin documento,3,https://cnmv/oir/35000,x\n"
                f"OIR,30000,2024-06-01,{TEF},Telefónica,Dividendo,,,,,,sin documento,3,https://cnmv/oir/30000,x\n")
        tf = {x["isin"]: x for x in empresas.generar(raiz, hoy)}[TEF]
        ok(tf["pagos_12m"]["completo"] is False and tf["pagos_12m"]["motivo"] == "anuncios sin leer en la ventana: 35000",
           f"Un comunicado del relleno sin leer, de menos de 400 días antes de la ventana, deja la ficha incompleta; uno más antiguo, no ({tf['pagos_12m']['motivo']})")
        escribe(raiz, "cache/cnmv/pagos/estado.json", json.dumps({"IP": {"desde": "2025-06-01", "completo": False}, "OIR": {"desde": "2024-10-20"}}))
        escribe(raiz, "cache/cnmv/pagos/dividendos.csv", cab + filas)
        tf = {x["isin"]: x for x in empresas.generar(raiz, hoy)}[TEF]
        ok(tf["pagos_12m"]["completo"] is False and tf["fuentes"]["registro_oficial"]["inicio_historico"] == "2025-06-01",
           "Relleno a medias: el inicio es el del canal que menos ha avanzado y la ficha sigue incompleta")
    finally:
        empresas.PAGOS_CNMV = antes

# Dividendos comprobados a mano (1.3.3; cnmv/dividendos_comprobados.csv): el extraordinario de Sabadell va en un
# comunicado de operaciones corporativas que el colector no clasifica como dividendo; entra igual en `dividendos`
SAB = "ES0113860A34"
with tempfile.TemporaryDirectory() as d:
    raiz = Path(d)
    fuentes(raiz)
    hoy = date(2026, 12, 9)
    divs = (raiz / "cnmv/datos/dividendos.csv").read_text(encoding="utf-8")
    escribe(raiz, "cnmv/datos/dividendos.csv", divs.replace("intentos,enlace\n", "intentos,enlace,lector\n") +
            f"OIR,40611,2026-05-01,{SAB},Sabadell,Dividendo,0.5,EUR,,,2026-05-29,completa,0,https://cnmv/oir/40611,a mano 2026-12-09\n"
            f"IP,2700,2025-06-01,{SAB},Sabadell,Dividendo,0.07,EUR,,,2025-12-29,completa,0,https://cnmv/ip/2700,a mano 2026-12-09\n"
            f"OIR,40612,2026-05-01,{SAB},Sabadell,Dividendo,0.9,EUR,,,2026-05-29,completa,1,https://cnmv/oir/40612,2026-11-24a\n")
    escribe(raiz, "cnmv/datos/comunicados.csv", "canal,nreg,fecha,emisor,categoria,texto,enlace\n"
            "OIR,40611,2026-05-01T08:00:00,SABADELL,Sobre operaciones corporativas,Banco Sabadell informa que ha transmitido TSB.,https://cnmv/oir/40611\n")
    sb = {x["isin"]: x for x in empresas.generar(raiz, hoy)}[SAB]
    ok([(x["nreg"], x["importe"], x["estado_pago"]) for x in sb["dividendos"]] == [("40611", 0.5, "pagado")]
       and sb["dividendos"][0]["titulo"] == "Banco Sabadell informa que ha transmitido TSB.",
       f"Comprobado a mano fuera de la caja de dividendos: entra con su título de la CNMV ({sb['dividendos']})")
    ok([(p["fecha"], p["importe"]) for p in sb["pagos_12m"]["pagos"]] == [("2026-05-29", 0.5), ("2025-12-29", 0.07)],
       f"Y sus pagos cuentan, también el comunicado antes de la ventana; una fila automática fuera de la caja de dividendos, no ({sb['pagos_12m']['pagos']})")

# Control con pandas de los pagos de doce meses: filtrar por fecha efectiva y quitar duplicados de fecha da lo mismo
casos = pd.DataFrame([("2026-01-05", "2026-02-01", None, 0.5), ("2026-01-20", "2026-02-01", None, 0.5), ("2026-03-01", None, "2026-03-05", 0.2),
                      ("2026-04-01", None, None, 0.9), ("2026-11-30", "2026-12-20", "2026-12-15", 0.4), ("2025-06-01", "2025-07-01", None, 0.1)],
                     columns=["fecha_comunicado", "fecha_pago", "fecha_ex", "importe"])
casos["f"] = casos["fecha_pago"].fillna(casos["fecha_ex"])
hoy = date(2026, 12, 8)
esperado = casos[(casos["f"].notna()) & (casos["f"] >= "2025-12-08") & (casos["f"] <= "2026-12-08")].drop_duplicates("f")["f"].nunique()
lista = [{**r, "nreg": str(i), "fecha_pago": r["fecha_pago"] if isinstance(r["fecha_pago"], str) else None,
          "fecha_ex": r["fecha_ex"] if isinstance(r["fecha_ex"], str) else None} for i, r in casos.drop(columns="f").iterrows()]
ok(empresas.pagos_12m(lista, hoy)["n"] == esperado == 2, f"Control con pandas de los pagos de doce meses ({esperado})")

# Utilidades
ok(empresas._eur(30100) == "30.100 €" and empresas._eur(None) == "—" and empresas._pct(0.5) == "0,50 %" and empresas._fecha_es("2026-11-06T08:59") == "06/11/2026", "Formatos de euros, porcentajes y fechas")
ok(empresas._dia("2026-11-06T08:59:25") == "2026-11-06" and empresas._dia(None) == "" and empresas._num("") is None and empresas._num("1.5") == 1.5, "Utilidades de fecha y número")
ok(empresas._num("nan") is None and empresas._num("inf") is None, "Sin NaN ni infinitos: el JSON es siempre válido")
_u = {u["isin"]: u for u in empresas.universo()}
ok(len(_u) == 37 and sum(u["ibex35"] for u in _u.values()) == 35, "El universo del repositorio: las 35 del IBEX y 2 fuera del índice con ficha")
ok(_u["ES0178165017"]["ibex35"] and not _u["ES0105563003"]["ibex35"] and not _u["ES0105630315"]["ibex35"]
   and _u["ES0105630315"]["ficha"] == "cie-automotive",
   "1.4.0: Técnicas Reunidas en el IBEX 35 desde el 21/12/2026; Acciona Energía y CIE Automotive, fuera, con su ficha")
ok(empresas.es_entidad("Marshall Wace LLP") and empresas.es_entidad("Caisse de dépôt et placement du Québec") and not empresas.es_entidad("GARCIA PEREZ, JUAN"),
   "Regla de persona jurídica para tenedores de cortos")

# Dividendos anunciados en resultados con los formatos de Logista y Naturgy (25/11/2026)
ok(empresas.lectura_resultados("solo pago") == "importe y fecha de pago leídos de la nota, que no da la fecha ex"
   and empresas.lectura_resultados("anunciado: pago previsto en el primer trimestre de 2027")
   == "propuesto, pendiente de la junta; pago previsto en el primer trimestre de 2027, sin fecha exacta"
   and empresas.lectura_resultados("completa") == "leído del comunicado"
   and empresas.lectura_resultados("parcial") == "parcial: el resto, en el comunicado",
   "lectura de los dividendos anunciados en resultados: completa, solo pago, anunciado y parcial")

print(f"{TOTAL - len(FALLOS)}/{TOTAL} comprobaciones superadas")
sys.exit(1 if FALLOS else 0)
