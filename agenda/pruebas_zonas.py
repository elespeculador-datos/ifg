"""Comprobaciones sin red del calendario de mercado por zona (15b).

  python agenda/pruebas_zonas.py

Usa las respuestas simuladas de pruebas_agenda.py (formato real de cada fuente) y comprueba el contrato
1.0 con Tecnología: cada zona solo lleva sus fuentes, ninguna cita sin fuente, hora_tipo, ventana de 21
días alargada hasta 42 si hay pocas citas, tope de citas, `generado` en cada pasada y `huella` estable,
validación, y que la pasada completa de la agenda escribe las zonas sin cambiar la agenda.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agenda  # noqa: E402
import pruebas_agenda as pa  # noqa: E402
import zonas  # noqa: E402

FALLOS: list[str] = []
N = 0
HOY = pa.HOY            # miércoles 25/11/2026
AHORA = datetime(2026, 11, 25, 6, 20, 8, tzinfo=zonas.MADRID)


def ok(cond: bool, texto: str) -> None:
    global N
    N += 1
    if not cond:
        FALLOS.append(texto)
        print(f"FALLO  {texto}")


def resultado_agenda(raiz: Path) -> tuple[dict, Path]:
    loc = pa.carpeta_local(raiz)
    pa.tesoro_csvs(raiz)
    salida = raiz / "agenda"
    return agenda.calcular(salida, HOY, raiz, loc), salida


def ev(fecha, fuente, titulo, hora=None, habitual=False, detalle=""):
    return agenda.evento(fecha, fuente, titulo, 2, "https://example.org", hora=hora, hora_habitual=habitual, detalle=detalle)


def prueba_zonas_con_la_agenda():
    res, salida = resultado_agenda(Path(tempfile.mkdtemp()))
    ok(all(e["fecha"] >= HOY.isoformat() for e in res["todas"]), "todas: desde el día de la pasada")
    ok(any(e["fecha"] == "2026-12-23" for e in res["todas"]), "todas: más allá de las dos semanas de la agenda")
    es = zonas.construir("es", res["todas"], res["fuentes"], HOY, AHORA)
    eu = zonas.construir("eu", res["todas"], res["fuentes"], HOY, AHORA)
    ok({c["fuente"]["id"] for c in es["citas"]} <= {"ine", "tesoro"} and es["citas"], f"es: solo INE y Tesoro: {[c['id'] for c in es['citas']]}")
    ok({c["fuente"]["id"] for c in eu["citas"]} <= {"eurostat", "bce"} and eu["citas"], f"eu: solo Eurostat y BCE: {[c['id'] for c in eu['citas']]}")
    ok(not any(c["fuente"]["id"] == "fed" for z in (es, eu) for c in z["citas"]), "ninguna zona europea lleva citas de EE. UU.")
    ipc = [c for c in es["citas"] if c["evento"].startswith("IPC de noviembre") and c["fecha"] == "2026-11-27"]
    ok(len(ipc) == 1 and ipc[0]["hora"] == "09:00" and ipc[0]["hora_tipo"] == "oficial" and ipc[0]["impacto"] == "alto"
       and ipc[0]["categoria"] == "Inflación" and ipc[0]["fuente"]["url"] == zonas.URL_INE_CALENDARIO,
       f"es: el IPC avance del 27/11 a las 09:00, oficial, alto: {ipc}")
    ok(ipc and ipc[0]["evento"] == "IPC de noviembre de 2026 (avance)", f"es: texto del evento sin el prefijo del organismo: {ipc}")
    letras = [c for c in es["citas"] if c["fuente"]["id"] == "tesoro" and c["fecha"] == "2026-12-01"]
    ok(letras and letras[0]["hora"] is None and letras[0]["hora_tipo"] == "sin_hora" and letras[0]["evento"] == "Subasta de Letras (a 6 y 12 meses)"
       and letras[0]["fuente"]["url"] == zonas.URL_TESORO_CALENDARIO, f"es: subasta de Letras sin hora, con el calendario del Tesoro: {letras}")
    bce = [c for c in eu["citas"] if c["fuente"]["id"] == "bce"]
    ok(bce and bce[0]["fecha"] == "2026-12-03" and bce[0]["hora"] == "14:15" and bce[0]["hora_tipo"] == "habitual"
       and bce[0]["categoria"] == "Política monetaria", f"eu: decisión del BCE, hora habitual: {bce}")
    flash = [c for c in eu["citas"] if "estimación preliminar" in c["evento"] and c["categoria"] == "Inflación"]
    ok(flash and flash[0]["impacto"] == "alto", f"eu: inflación preliminar, impacto alto: {flash}")
    ok(es["generado"] == "2026-11-25T06:20:08+01:00" and es["huso"] == "Europe/Madrid" and es["desde"] == "2026-11-25", f"es: generado y ventana: {es['generado']} {es['desde']}")
    en_21 = [c for c in es["citas"] if c["fecha"] <= (HOY + timedelta(days=zonas.DIAS_VENTANA - 1)).isoformat()]
    ok(len(en_21) < zonas.MIN_CITAS and es["hasta"] > (HOY + timedelta(days=zonas.DIAS_VENTANA - 1)).isoformat()
       and (len(es["citas"]) >= zonas.MIN_CITAS or es["hasta"] == (HOY + timedelta(days=zonas.DIAS_MAXIMO - 1)).isoformat()),
       f"es: con pocas citas en 21 días la ventana se alarga por semanas: {len(en_21)} en 21 días, {len(es['citas'])} hasta {es['hasta']}")
    ok([f["id"] for f in es["fuentes"]] == ["ine", "tesoro", "bde"] and all(f["estado"] == "leida" for f in es["fuentes"][:2]),
       f"es: INE y Tesoro leídos (el Banco de España se lee aparte): {es['fuentes']}")
    for clave, doc in (("es", es), ("eu", eu)):
        try:
            zonas.validar(doc, clave)
            ok(True, "")
        except AssertionError as e:
            ok(False, f"{clave}: no valida: {e}")


def prueba_ventana_y_tope():
    muchas = [ev((HOY + timedelta(days=i)).isoformat(), "ine", "INE: hipotecas de octubre", hora="09:00") for i in range(10)]
    muchas += [ev((HOY + timedelta(days=i)).isoformat(), "ine", "INE: IPC de noviembre", hora="09:00") for i in range(10)]
    doc = zonas.construir("es", muchas, {}, HOY, AHORA)
    ok(len(doc["citas"]) == zonas.MAX_CITAS, f"tope: {len(doc['citas'])} citas")
    ok(sum(c["impacto"] == "alto" for c in doc["citas"]) == 10, "tope: se quitan primero las de impacto bajo")
    ok(doc["hasta"] == (HOY + timedelta(days=zonas.DIAS_VENTANA - 1)).isoformat(), f"con citas de sobra, ventana de 21 días: {doc['hasta']}")
    lejos = [ev((HOY + timedelta(days=i)).isoformat(), "ine", "INE: IPC de x", hora="09:00") for i in (1, 30, 50)]
    doc = zonas.construir("es", lejos, {}, HOY, AHORA)
    ok([c["fecha"] for c in doc["citas"]] == [(HOY + timedelta(days=d)).isoformat() for d in (1, 30)], "ventana: hasta 42 días, nunca más")
    pasado = [ev((HOY - timedelta(days=1)).isoformat(), "ine", "INE: IPC de x", hora="09:00")]
    ok(zonas.construir("es", pasado, {}, HOY, AHORA)["citas"] == [], "ventana: nada anterior al día de la pasada")


def prueba_huella_y_generado():
    base = [ev("2026-11-27", "ine", "INE: IPC de noviembre de 2026", hora="09:00")]
    a = zonas.construir("es", base, {}, HOY, AHORA)
    b = zonas.construir("es", base, {"ine": {"estado": "leída", "consultado": "2026-11-26"}}, HOY, AHORA + timedelta(days=1))
    ok(a["huella"] == b["huella"] and a["generado"] != b["generado"], "huella estable aunque cambien generado y la lectura de las fuentes")
    ok(re.fullmatch(r"[0-9a-f]{12}", a["huella"]) is not None, "huella: 12 caracteres hexadecimales")
    c = zonas.construir("es", base + [ev("2026-11-28", "ine", "INE: hipotecas de septiembre de 2026", hora="09:00")], {}, HOY, AHORA)
    ok(c["huella"] != a["huella"], "huella: cambia si cambian las citas")


def prueba_validacion_y_sin_regla():
    zonas.AVISOS.clear()
    raro = zonas.construir("es", [ev("2026-11-27", "ine", "INE: algo nuevo", hora="09:00")], {}, HOY, AHORA)
    ok(raro["citas"][0]["categoria"] == "Otros" and raro["citas"][0]["impacto"] == "bajo" and zonas.AVISOS, "sin regla: «Otros», impacto bajo y aviso")
    malo = json.loads(json.dumps(raro))
    malo["citas"][0]["fuente"]["url"] = ""
    try:
        zonas.validar(malo, "es")
        ok(False, "validar: acepta una cita sin fuente")
    except AssertionError:
        ok(True, "")
    try:
        zonas.validar(raro, "eu")
        ok(False, "validar: acepta una zona que no coincide")
    except AssertionError:
        ok(True, "")


def prueba_publicar():
    raiz = Path(tempfile.mkdtemp())
    res, salida = resultado_agenda(raiz)
    zonas.publicar(res["todas"], res["fuentes"], HOY, salida, ahora=AHORA)
    es = json.loads((salida / "zonas" / "es.json").read_text(encoding="utf-8"))
    ok((salida / "zonas" / "eu.json").exists() and (salida / "zonas" / "esquema-1.json").exists(), "publicar: es, eu y el esquema")
    ok((salida / "zonas" / "us.json").exists() and not (salida / "zonas" / "jp.json").exists(),
       "publicar: sin las fuentes de Japón no se escribe jp; us sale con la Fed de la agenda")
    zonas.publicar(res["todas"], res["fuentes"], HOY, salida, ahora=AHORA + timedelta(days=1))
    es2 = json.loads((salida / "zonas" / "es.json").read_text(encoding="utf-8"))
    ok(es2["generado"] != es["generado"] and es2["huella"] == es["huella"], "publicar: reescribe cada pasada; generado avanza, huella igual")
    ok(not list((salida / "zonas").glob("*.tmp")), "publicar: escritura atómica, sin temporales")
    esquema = json.loads((salida / "zonas" / "esquema-1.json").read_text(encoding="utf-8"))
    ok(set(esquema["required"]) == set(es) and set(esquema["properties"]["citas"]["items"]["required"]) == set(es["citas"][0]),
       "esquema: los campos obligatorios coinciden con el JSON")


# --------------------------------------------------------------------------- lectores de EE. UU. y Japón (formato real, 29/11/2026)
BLS_ICS = "\r\n".join([
    "BEGIN:VCALENDAR", "PRODID:-//BLS//Release Schedule//EN", "VERSION:2.0", "X-WR-TIMEZONE:US-Eastern",
    "BEGIN:VTIMEZONE", "TZID:US-Eastern", "BEGIN:STANDARD", "DTSTART:19671029T020000", "TZOFFSETFROM:-0400", "TZOFFSETTO:-0500", "END:STANDARD", "END:VTIMEZONE",
    "BEGIN:VEVENT", "SEQUENCE:0", "CLASS:PUBLIC", "UID:1d8ac89d@bls", "DTSTART;TZID=US-Eastern:20261201T100000", "DURATION:PT0H0M0S",
    "SUMMARY:Job Openings and Labor Turnover Survey", "LOCATION:Washington, DC", "END:VEVENT",
    "BEGIN:VEVENT", "UID:2@bls", "DTSTART;TZID=US-Eastern:20261204T083000", "SUMMARY:Employment Situation", "END:VEVENT",
    "BEGIN:VEVENT", "UID:3@bls", "DTSTART;TZID=US-Eastern:20261210T083000", "SUMMARY:Consumer Price Index", "END:VEVENT",
    "BEGIN:VEVENT", "UID:4@bls", "DTSTART;TZID=US-Eastern:20261210T083000", "SUMMARY:Real Earnings", "END:VEVENT",
    "BEGIN:VEVENT", "UID:5@bls", "DTSTART;TZID=US-Eastern:20270318T083000", "SUMMARY:Consumer Price Index", "END:VEVENT",
    "END:VCALENDAR", ""])
BEA_ICS = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//BEA//EN", "X-WR-TIMEZONE:America/New_York",
    "BEGIN:VEVENT", "SUMMARY:GDP by County and Personal Income by County\\, 2025", "DTSTART:20261202T133000Z", "UID:a@bea", "END:VEVENT",
    "BEGIN:VEVENT", "SUMMARY:U.S. International Trade in Goods and Services\\, October 2026", "DTSTART:20261208T133000Z", "UID:b@bea", "END:VEVENT",
    "BEGIN:VEVENT", "SUMMARY:GDP (Third Estimate)\\, Industries\\, Corporate Profits\\, State GDP\\, and State Personal Income\\, 3",
    " rd Quarter 2026", "DTSTART:20261223T133000Z", "UID:c@bea", "END:VEVENT",
    "BEGIN:VEVENT", "SUMMARY:Personal Income and Outlays\\, November 2026", "DTSTART:20261223T133000Z", "UID:d@bea", "END:VEVENT",
    "END:VCALENDAR", ""])


def _fila_census(nombre, clave, hora, periodo):
    return (f'<tr height="20" class=" even">\n<td height="20"><a href="/x.html">{nombre}</a></td>\n<td sorttable_customkey="{clave}">x</td>\n'
            f'<td>{hora}</td>\n<td>{periodo}</td>\n<td class="hiden">A{clave}</td>\n</tr>')


CENSUS_HTML = ("<table><tr height=\"20\"><th>Indicator</th><th>Release Date</th><th>Time</th><th>Period</th></tr>"
               + _fila_census("Business Formation Statistics", "202612111000", "10:00 AM", "November 2026")
               + _fila_census("U.S. International Trade in Goods and Services", "202612080830", "8:30 AM", "October 2026")
               + _fila_census("Advance Monthly Sales for Retail and Food Services", "202612160830", "8:30 AM", "November 2026")
               + _fila_census("New Residential Construction", "202612170830", "8:30 AM", "November 2026") + "</table>")


def _fila_mof(fecha, emision):
    return (f'<tr style="height: 15px;">\n<td style="width: 14.33%;">{fecha}</td>\n<td class="sente">{emision}</td>\n'
            f'<td><a href="https://www.mof.go.jp/x.htm">Detail</a></td>\n</tr>')


MOF_HTML = ('<table class="table2a"><thead><tr><th>Auction Date</th><th>Issue</th></tr></thead><tbody>'
            + _fila_mof("Dec. 3, 2026", "10-year") + _fila_mof("Dec. 4, 2026", "Treasury Discount Bills (3-month)(1423)")
            + _fila_mof("Dec. 15, 2026", "Liquidity Enhancement Auction<br>(remaining maturities of 5-11 years)")
            + _fila_mof("Dec. 17, 2026", "20-year") + "</tbody></table>")
STAT_HTML = ("<table><tr><th colspan=2>Japan</th><th colspan=2>Ku-area of Tokyo (preliminary)</th><th rowspan=2>Remarks</th></tr>"
             "<tr><th>Survey month</th><th>Date of release</th><th>Survey month</th><th>Date of release</th></tr>"
             + "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td><td>{e}</td></tr>" for a, b, c, d, e in [
                 ("December, 2025", "January 23, 2026", "January, 2026", "January 30, 2026", "2025 yearly average"),
                 ("October", "November 20", "November", "November 27", ""),
                 ("November", "December 18", "December", "December 25", "2026 yearly average"),
                 ("December", "January 22, 2027", "January, 2027", "January 29, 2027", ""),
                 ("January, 2027", "February 19", "February", "February 26", "")]) + "</table>")


def prueba_lectores_externos():
    desde, hasta = date(2026, 11, 29), date(2027, 3, 31)
    bls = zonas.leer_bls(BLS_ICS, desde, hasta)
    ok([(e["fecha"], e["hora"], e["titulo"]) for e in bls] == [
        ("2026-12-01", "16:00", "BLS: vacantes de empleo (JOLTS)"), ("2026-12-04", "14:30", "BLS: informe de empleo"),
        ("2026-12-10", "14:30", "BLS: IPC de Estados Unidos"), ("2027-03-18", "13:30", "BLS: IPC de Estados Unidos")],
       f"BLS: citas seguidas, hora de Washington a Madrid (con el desfase de marzo): {[(e['fecha'], e['hora'], e['titulo']) for e in bls]}")
    bea = zonas.leer_bea(BEA_ICS, desde, hasta)
    ok([(e["fecha"], e["hora"], e["titulo"]) for e in bea] == [
        ("2026-12-08", "14:30", "BEA: balanza comercial de octubre de 2026"),
        ("2026-12-23", "14:30", "BEA: PIB de EE. UU. (tercera estimación) del tercer trimestre de 2026"),
        ("2026-12-23", "14:30", "BEA: renta y gasto personal (PCE) de noviembre de 2026")],
       f"BEA: PIB con línea plegada, PCE y balanza; fuera lo regional: {[(e['fecha'], e['hora'], e['titulo']) for e in bea]}")
    cen = zonas.leer_census(CENSUS_HTML, desde, hasta)
    ok([(e["fecha"], e["hora"], e["titulo"]) for e in cen] == [
        ("2026-12-16", "14:30", "Oficina del Censo: ventas minoristas de noviembre de 2026"),
        ("2026-12-17", "14:30", "Oficina del Censo: construcción residencial (viviendas iniciadas y permisos) de noviembre de 2026")],
       f"Censo: ventas minoristas y construcción; la balanza sale del BEA: {[(e['fecha'], e['hora'], e['titulo']) for e in cen]}")
    mof = zonas.leer_mof(MOF_HTML, desde, hasta)
    ok([(e["fecha"], e["hora"], e["titulo"]) for e in mof] == [
        ("2026-12-03", None, "Hacienda de Japón: subasta de bonos a 10 años"), ("2026-12-17", None, "Hacienda de Japón: subasta de bonos a 20 años")],
       f"Hacienda de Japón: solo bonos con cupón, sin hora: {[(e['fecha'], e['titulo']) for e in mof]}")
    stat = zonas.leer_stat_ipc(STAT_HTML, desde, hasta)
    ok([(e["fecha"], e["titulo"]) for e in stat] == [
        ("2026-12-18", "Estadística de Japón: IPC de Japón de noviembre de 2026"),
        ("2026-12-25", "Estadística de Japón: IPC de Tokio (preliminar) de diciembre de 2026"),
        ("2027-01-22", "Estadística de Japón: IPC de Japón de diciembre de 2026"),
        ("2027-01-29", "Estadística de Japón: IPC de Tokio (preliminar) de enero de 2027"),
        ("2027-02-19", "Estadística de Japón: IPC de Japón de enero de 2027"),
        ("2027-02-26", "Estadística de Japón: IPC de Tokio (preliminar) de febrero de 2027")],
       f"Estadística de Japón: años arrastrados y cambio de año: {[(e['fecha'], e['titulo']) for e in stat]}")
    for lector, texto in ((zonas.leer_bls, "<html>"), (zonas.leer_bea, "nada"), (zonas.leer_census, "<table></table>"),
                          (zonas.leer_mof, "<html></html>"), (zonas.leer_stat_ipc, "<p>sin tabla</p>")):
        try:
            lector(texto, desde, hasta)
            ok(False, f"{lector.__name__}: acepta una respuesta sin la forma esperada")
        except agenda.DatosRaros:
            ok(True, "")
    zonas.AVISOS.clear()
    todo = bls + bea + cen + mof + stat
    est = {n: {"estado": "leída", "consultado": "2026-11-29"} for n in ("fed", "bls", "bea", "census", "mof", "stat_jp")}
    us = zonas.construir("us", todo, est, date(2026, 11, 29), AHORA)
    jp = zonas.construir("jp", todo, est, date(2026, 11, 29), AHORA)
    ok({c["fuente"]["id"] for c in us["citas"]} == {"bls", "bea", "census"} and {c["fuente"]["id"] for c in jp["citas"]} == {"mof", "stat_jp"},
       "us y jp: cada una con sus fuentes")
    ok(not zonas.AVISOS, f"todas las citas de EE. UU. y Japón tienen regla de clasificación: {zonas.AVISOS}")
    emp = [c for c in us["citas"] if c["evento"] == "Informe de empleo"]
    ok(emp and emp[0]["impacto"] == "alto" and emp[0]["categoria"] == "Empleo" and emp[0]["hora_tipo"] == "oficial" and emp[0]["mercado"] == "EE. UU.",
       f"us: informe de empleo, alto, hora oficial: {emp}")
    ok(all(c["hora_tipo"] == "sin_hora" for c in jp["citas"]) and jp["citas"][0]["mercado"] == "Japón", "jp: sin hora, mercado Japón")
    for clave, doc in (("us", us), ("jp", jp)):
        try:
            zonas.validar(doc, clave)
            ok(True, "")
        except AssertionError as e:
            ok(False, f"{clave}: no valida: {e}")


# Formato real del iCalendar del Banco de España (calendario-bde.ics, leído el 03/12/2026): CRLF, TZID=Europe/Madrid,
# todas a las 10:15 y el periodo en «Última observación publicada».
def _ev_bde(fecha, resumen, obs, frec="Mensual"):
    desc = f"<strong>{resumen}</strong><br><strong>Última observación publicada</strong>: {obs}<br><strong>Frecuencia</strong>: {frec}<br>https://www.bde.es/x"
    return ("BEGIN:VEVENT\r\nDTSTAMP:20261106T022457Z\r\nUID:1-1-4039@bde.es\r\n"
            f"DTSTART;TZID=Europe/Madrid:{fecha}T101500\r\nDTEND;TZID=Europe/Madrid:{fecha}T101500\r\n"
            f"SUMMARY:{resumen}\r\nDESCRIPTION:{desc}\r\nX-ALT-DESC;FMTTYPE=text/html:{desc}\r\nEND:VEVENT\r\n")


BDE_ICS = ("BEGIN:VCALENDAR\r\nPRODID:-//Banco de España//Calendario de Publicaciones\r\nVERSION:2.0\r\nX-WR-TIMEZONE:Europe/Madrid\r\n"
           + _ev_bde("20261201", "Tipos de cambio mensuales", "11/2026")
           + _ev_bde("20261201", "Indicadores de liquidez y financiación de sociedades no financieras y hogares e ISFLSH", "10/2026")
           + _ev_bde("20261215", "Deuda de las Administraciones Públicas según el Protocolo de Déficit Excesivo (PDE)", "3TR2026", "Trimestral")
           + _ev_bde("20261215", "Deuda de las Administraciones Públicas según el Protocolo de Déficit Excesivo (PDE) por sectores de contrapartida, monedas y plazos", "3TR2026", "Trimestral")
           + _ev_bde("20261217", "Tipos de interés legales y otros tipos de referencia del mercado hipotecario", "11/2026")
           + _ev_bde("20261218", "Deuda de las Administraciones Públicas según el Protocolo de Déficit Excesivo (PDE) (Avance mensual)", "10/2026")
           + _ev_bde("20261223", "Balanza de Pagos y Posición de Inversión Internacional (Datos trimestrales)", "3TR2026", "Trimestral")
           + _ev_bde("20261230", "Balanza de pagos (Datos mensuales)", "10/2026")
           + _ev_bde("20270217", "Balanza de pagos (Datos mensuales)", "12/2026")
           + "END:VCALENDAR\r\n")

# Formato real de la página de cambios de día del Departamento de Trabajo (claims_arch.asp, leída el 03/12/2026).
DOL_HTML = ("<p>The following is a list of dates when the weekly news release will be published on a day other than Thursday:</p>"
            "<table><tr><th>Release Date</th><th>Release Time</th></tr>"
            "<tr><td>Wednesday, November 25, 2026</td><td>8:30 AM EST</td></tr>"
            "<tr><td>Wednesday, November 10, 2027</td><td>8:30 AM EST</td></tr>"
            "<tr><td>Wednesday, November 24, 2027</td><td>8:30 AM EST</td></tr></table>")


def prueba_bde_y_dol():
    zonas.AVISOS.clear()
    desde, hasta = date(2026, 11, 16), date(2027, 3, 31)
    bde = zonas.leer_bde(BDE_ICS, desde, hasta)
    ok([(e["fecha"], e["titulo"]) for e in bde] == [
        ("2026-12-15", "Banco de España: deuda pública (PDE) del tercer trimestre de 2026"),
        ("2026-12-17", "Banco de España: Euríbor y tipos oficiales de referencia hipotecaria de noviembre de 2026"),
        ("2026-12-18", "Banco de España: deuda pública (PDE), avance mensual de octubre de 2026"),
        ("2026-12-23", "Banco de España: balanza de pagos y posición de inversión internacional del tercer trimestre de 2026"),
        ("2026-12-30", "Banco de España: balanza de pagos de octubre de 2026"),
        ("2027-02-17", "Banco de España: balanza de pagos de diciembre de 2026")],
       f"Banco de España: solo las estadísticas elegidas, sin variantes, con su periodo: {[(e['fecha'], e['titulo']) for e in bde]}")
    ok(all(e["hora"] is None for e in bde), "Banco de España: sin hora (el calendario oficial no la da)")
    ok(zonas._periodo_bde("3TR2026") == "del tercer trimestre de 2026" and zonas._periodo_bde("1/2027") == "de enero de 2027"
       and zonas._periodo_bde("raro") == "", "Banco de España: periodos mensual y trimestral")
    try:
        zonas.leer_bde("<html>mantenimiento</html>", desde, hasta)
        ok(False, "Banco de España: acepta una respuesta que no es un iCalendar")
    except agenda.DatosRaros:
        ok(True, "")

    dol = zonas.leer_dol(DOL_HTML, date(2026, 11, 16), date(2026, 12, 31))
    ok([(e["fecha"], e["hora"]) for e in dol] == [("2026-11-19", "14:30"), ("2026-11-25", "14:30"), ("2026-12-03", "14:30"),
                                                ("2026-12-10", "14:30"), ("2026-12-17", "14:30"), ("2026-12-24", "14:30"),
                                                ("2026-12-31", "14:30")],
       f"Departamento de Trabajo: cada jueves a las 14:30 de Madrid y el miércoles de Acción de Gracias: {[(e['fecha'], e['hora']) for e in dol]}")
    ok(dol[1]["detalle"] == "semana al 21 de noviembre" and dol[2]["detalle"] == "semana al 28 de noviembre",
       f"Departamento de Trabajo: semana que termina el sábado anterior: {[e['detalle'] for e in dol[:3]]}")
    marzo = zonas.leer_dol(DOL_HTML, date(2027, 3, 8), date(2027, 3, 31))
    ok([(e["fecha"], e["hora"]) for e in marzo] == [("2027-03-11", "14:30"), ("2027-03-18", "13:30"), ("2027-03-25", "13:30")],
       f"Departamento de Trabajo: 13:30 entre el cambio de hora de EE. UU. y el de España: {[(e['fecha'], e['hora']) for e in marzo]}")
    vet = zonas.leer_dol(DOL_HTML, date(2027, 11, 8), date(2027, 11, 14))
    ok([e["fecha"] for e in vet] == ["2027-11-10"], f"Departamento de Trabajo: Día de los Veteranos en jueves, publica el miércoles: {[e['fecha'] for e in vet]}")
    zonas.AVISOS.clear()
    sin = zonas.leer_dol("<table><tr><th>Release Date</th><th>Release Time</th></tr></table>", date(2026, 11, 23), date(2026, 11, 29))
    ok(sin == [] and any("festivo federal" in a for a in zonas.AVISOS),
       "Departamento de Trabajo: jueves festivo sin cambio anunciado: no sale y se avisa")
    ok({date(2026, 11, 26), date(2026, 12, 25), date(2026, 7, 3), date(2026, 1, 1)} <= zonas.festivos_federales(2026),
       "festivos federales de 2026 (con el 4 de julio observado el viernes 3)")
    try:
        zonas.leer_dol("<html>Access Denied</html>", date(2026, 11, 16), date(2026, 12, 31))
        ok(False, "Departamento de Trabajo: acepta una página sin la tabla")
    except agenda.DatosRaros:
        ok(True, "")

    zonas.AVISOS.clear()
    res, _ = resultado_agenda(Path(tempfile.mkdtemp()))
    todo = res["todas"] + bde + zonas.leer_dol(DOL_HTML, HOY, HOY + timedelta(days=56))
    est = {**res["fuentes"], "bde": {"estado": "leída", "consultado": "2026-11-25"}, "dol": {"estado": "leída", "consultado": "2026-11-25"}}
    es = zonas.construir("es", todo, est, HOY, AHORA)
    us = zonas.construir("us", todo, est, HOY, AHORA)
    pde = [c for c in es["citas"] if c["fuente"]["id"] == "bde" and c["evento"].startswith("Deuda pública (PDE) del")]
    ok(pde and pde[0]["mercado"] == "España" and pde[0]["hora_tipo"] == "sin_hora" and pde[0]["impacto"] == "medio"
       and pde[0]["categoria"] == "Finanzas públicas", f"es: deuda pública del Banco de España, sin hora, impacto medio: {pde}")
    paro = [c for c in us["citas"] if c["fuente"]["id"] == "dol"]
    ok(paro and all(c["impacto"] == "medio" and c["categoria"] == "Empleo" and c["hora_tipo"] == "oficial" for c in paro)
       and len({c["id"] for c in paro}) == len(paro), f"us: peticiones semanales, una por semana, impacto medio: {[c['id'] for c in paro]}")
    ok(not [a for a in zonas.AVISOS if "sin regla" in a], f"todas las citas del Banco de España y del Departamento de Trabajo tienen regla: {zonas.AVISOS}")
    ok("Banco de España" in es["nota_fuentes"] and "Departamento de Trabajo" in us["nota_fuentes"], "notas de fuentes con los organismos nuevos")
    for clave, doc in (("es", es), ("us", us)):
        try:
            zonas.validar(doc, clave)
            ok(True, "")
        except AssertionError as e:
            ok(False, f"{clave}: no valida: {e}")


def prueba_pasada_completa():
    """agenda.py de punta a punta con --local: escribe las zonas y deja la agenda igual que sin ellas."""
    raiz = Path(tempfile.mkdtemp())
    loc = pa.carpeta_local(raiz)
    pa.tesoro_csvs(raiz)
    for nombre, texto in (("bls.ics", BLS_ICS), ("bea.ics", BEA_ICS), ("census.html", CENSUS_HTML), ("mof.htm", MOF_HTML), ("stat_ipc.htm", STAT_HTML),
                          ("bde.ics", BDE_ICS), ("dol.html", DOL_HTML)):
        (loc / nombre).write_text(texto, encoding="utf-8")
    script = Path(__file__).resolve().parent / "agenda.py"
    cmd = [sys.executable, str(script), "--salida", str(raiz / "agenda"), "--local", str(loc), "--fecha", HOY.isoformat(), "--tesoro", str(raiz)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    ok(r.returncode == 0 and "Calendario por zona: es " in r.stdout and all((raiz / "agenda" / "zonas" / f"{z}.json").exists() for z in ("es", "eu", "us", "jp", "global")), f"pasada completa: termina bien y escribe las zonas: {r.stdout[-300:]} {r.stderr[-300:]}")
    j = json.loads((raiz / "agenda" / "datos" / "eventos.json").read_text(encoding="utf-8"))
    ok(j["version"] == "1.0.1", "la agenda conserva su versión: su página no se reescribe por este cambio")
    r2 = subprocess.run(cmd, capture_output=True, text=True)
    ok(r2.returncode == 0 and "Sin cambios." in r2.stdout and "Calendario por zona" in r2.stdout,
       "segunda pasada: la agenda no cambia y las zonas se escriben igual")


def prueba_global():
    """Zona compuesta (1.1): España, zona euro y EE. UU. juntas, cada cita con su mercado; sin Japón; mismo tope."""
    res, _ = resultado_agenda(Path(tempfile.mkdtemp()))
    desde, hasta = HOY, HOY + timedelta(days=56)
    ext = (zonas.leer_bls(BLS_ICS, desde, hasta) + zonas.leer_bea(BEA_ICS, desde, hasta) + zonas.leer_census(CENSUS_HTML, desde, hasta)
           + zonas.leer_mof(MOF_HTML, desde, hasta) + zonas.leer_stat_ipc(STAT_HTML, desde, hasta))
    todo = res["todas"] + ext
    est = {**res["fuentes"], **{n: {"estado": "leída", "consultado": "2026-11-25"} for n in ("bls", "bea", "census", "mof", "stat_jp")}}
    g = zonas.construir("global", todo, est, HOY, AHORA)
    simples = {z: zonas.construir(z, todo, est, HOY, AHORA) for z in ("es", "eu", "us")}
    ok([f["id"] for f in g["fuentes"]] == ["ine", "tesoro", "bde", "eurostat", "bce", "fed", "bls", "bea", "census", "dol"], f"global: fuentes de es, eu y us: {[f['id'] for f in g['fuentes']]}")
    ids = {c["fuente"]["id"] for c in g["citas"]}
    ok(not ids & {"mof", "stat_jp"}, "global: sin Japón")
    ok({"ine", "eurostat"} <= ids and ids & {"bls", "bea", "census", "fed"}, f"global: mezcla las tres zonas: {sorted(ids)}")
    mercados = {c["fuente"]["id"]: c["mercado"] for c in g["citas"]}
    ok(mercados.get("ine") == "España" and mercados.get("eurostat") == "Zona euro"
       and all(mercados[f] == "EE. UU." for f in ("fed", "bls", "bea", "census") if f in mercados),
       f"global: cada cita con el mercado de su zona: {mercados}")
    ok(len(g["citas"]) <= zonas.MAX_CITAS, f"global: tope de {zonas.MAX_CITAS}: {len(g['citas'])}")
    ventana = [c for z in simples.values() for c in z["citas"] if c["fecha"] <= g["hasta"]]
    altas = {c["id"] for c in ventana if c["impacto"] == "alto"}
    ok(len(ventana) > zonas.MAX_CITAS and altas <= {c["id"] for c in g["citas"]},
       f"global: con más de {zonas.MAX_CITAS} citas, no se cae ninguna de impacto alto ({len(ventana)} en la ventana)")
    por_id = {c["id"]: c for z in simples.values() for c in z["citas"]}
    ok(all(por_id.get(c["id"], c) == c for c in g["citas"]), "global: cada cita es idéntica a la de su zona")
    try:
        zonas.validar(g, "global")
        ok(True, "")
    except AssertionError as e:
        ok(False, f"global: no valida: {e}")
    ok(g["version"] == "1.1.0" and g["zona"] == "global" and "BLS" in g["nota_fuentes"] and "Japón" not in g["nota_fuentes"], "global: versión 1.1.0 y nota de fuentes")
    ok("global" in zonas.ESQUEMA["properties"]["zona"]["enum"], "esquema: admite la zona global")
    solo_es = {k: v for k, v in est.items() if k in ("ine", "tesoro")}
    g2 = zonas.construir("global", res["todas"], solo_es, HOY, AHORA)
    ok({f["id"]: f["estado"] for f in g2["fuentes"]}["bls"] == "sin_datos" and g2["citas"], "global: sale aunque falte una fuente")


if __name__ == "__main__":
    prueba_zonas_con_la_agenda()
    prueba_ventana_y_tope()
    prueba_huella_y_generado()
    prueba_validacion_y_sin_regla()
    prueba_publicar()
    prueba_lectores_externos()
    prueba_global()
    prueba_bde_y_dol()
    prueba_pasada_completa()
    if FALLOS:
        print(f"{len(FALLOS)} de {N} comprobaciones fallan.")
        sys.exit(1)
    print(f"Todas las comprobaciones pasan ({N}).")
