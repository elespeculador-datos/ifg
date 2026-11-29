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
    ok([f["id"] for f in es["fuentes"]] == ["ine", "tesoro"] and all(f["estado"] == "leida" for f in es["fuentes"]), f"es: fuentes leídas: {es['fuentes']}")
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
    ok(not (salida / "zonas" / "us.json").exists() and not (salida / "zonas" / "jp.json").exists(), "publicar: fase 1, sin us ni jp")
    zonas.publicar(res["todas"], res["fuentes"], HOY, salida, ahora=AHORA + timedelta(days=1))
    es2 = json.loads((salida / "zonas" / "es.json").read_text(encoding="utf-8"))
    ok(es2["generado"] != es["generado"] and es2["huella"] == es["huella"], "publicar: reescribe cada pasada; generado avanza, huella igual")
    ok(not list((salida / "zonas").glob("*.tmp")), "publicar: escritura atómica, sin temporales")
    esquema = json.loads((salida / "zonas" / "esquema-1.json").read_text(encoding="utf-8"))
    ok(set(esquema["required"]) == set(es) and set(esquema["properties"]["citas"]["items"]["required"]) == set(es["citas"][0]),
       "esquema: los campos obligatorios coinciden con el JSON")


def prueba_pasada_completa():
    """agenda.py de punta a punta con --local: escribe las zonas y deja la agenda igual que sin ellas."""
    raiz = Path(tempfile.mkdtemp())
    loc = pa.carpeta_local(raiz)
    pa.tesoro_csvs(raiz)
    script = Path(__file__).resolve().parent / "agenda.py"
    cmd = [sys.executable, str(script), "--salida", str(raiz / "agenda"), "--local", str(loc), "--fecha", HOY.isoformat(), "--tesoro", str(raiz)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    ok(r.returncode == 0 and "Calendario por zona: es " in r.stdout, f"pasada completa: termina bien y escribe las zonas: {r.stdout[-300:]} {r.stderr[-300:]}")
    j = json.loads((raiz / "agenda" / "datos" / "eventos.json").read_text(encoding="utf-8"))
    ok(j["version"] == "1.0.1", "la agenda conserva su versión: su página no se reescribe por este cambio")
    r2 = subprocess.run(cmd, capture_output=True, text=True)
    ok(r2.returncode == 0 and "Sin cambios." in r2.stdout and "Calendario por zona" in r2.stdout,
       "segunda pasada: la agenda no cambia y las zonas se escriben igual")

if __name__ == "__main__":
    prueba_zonas_con_la_agenda()
    prueba_ventana_y_tope()
    prueba_huella_y_generado()
    prueba_validacion_y_sin_regla()
    prueba_publicar()
    prueba_pasada_completa()
    if FALLOS:
        print(f"{len(FALLOS)} de {N} comprobaciones fallan.")
        sys.exit(1)
    print(f"Todas las comprobaciones pasan ({N}).")
