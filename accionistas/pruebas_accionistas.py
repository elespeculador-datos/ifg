"""Comprobaciones sin red del colector de accionistas (indicador 13): solo personas jurídicas.

  python accionistas/pruebas_accionistas.py

El clasificador por la forma del nombre, el filtro que cuenta y descarta a las personas físicas, la lista cerrada de
titulares revisados, la barrera que bloquea la escritura si se cuela una persona física, los avisos y errores sin
nombres de personas, la frase por empresa, la huella y la escritura (ningún fichero lleva una persona física).

Los nombres de personas físicas de estas pruebas son inventados: en el repositorio no se guarda ninguno real
(regla de Legal del 08/12/2026). Los de entidades son reales, como los publica la CNMV.
"""
from __future__ import annotations

import csv
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duenos as d  # noqa: E402

FALLOS: list[str] = []
N = 0


def ok(cond: bool, texto: str) -> None:
    global N
    N += 1
    if not cond:
        FALLOS.append(texto)
        print(f"FALLO  {texto}")


def lanza(fn, excepcion, *args, **kw):
    try:
        fn(*args, **kw)
    except excepcion as e:
        return e
    return None


JURIDICAS = ["BLACKROCK INC.", "TUSSEN DE GRACHTEN BV", "WIT EUROPESE INVESTERING, BV", "ACCIONA, S.A.", "ARCONAS INTERNATIONAL LTD",
             "CORPORACION FINANCIERA ALBA, S.A.", "FUNDACIO PRIVADA DANIEL BRAVO ANDREU", "INDUSTRIAL DEVELOPMENT CORPORATION (I.D.C.)",
             "THE GOLDMAN SACHS GROUP, INC.", "ACCION CONCERTADA", "CRITERIA CAIXA, S.A.U.", "FUNDACION BANCARIA CAIXA D ESTALVIS I PENSIONS DE BARCELONA",
             "ENAIRE", "FIDELITY INTERNATIONAL LIMITED", "THE CHILDREN'S INVESTMENT MASTER FUND", "NORGES BANK", "QATAR INVESTMENT AUTHORITY",
             "PONTEGADEA INVERSIONES, S.L.", "SOCIEDAD ESTATAL DE PARTICIPACIONES INDUSTRIALES (SEPI)", "AMUNDI", "T. ROWE PRICE ASSOCIATES, INC.",
             "KUTXABANK, S.A.", "CAPITAL RESEARCH AND MANAGEMENT COMPANY", "MUTUA MADRILEÑA AUTOMOVILISTA", "STATE STREET CORPORATION",
             "GOBIERNO DE NORUEGA", "ELLIOTT", "BANK OF AMERICA CORPORATION", "MELIA, S.A.", "UBS GROUP AG", "DODGE & COX", "FROB", "SONATRACH",
             "ALBA EUROPE, SARL", "TCI LUXEMBOURG, S.A.R.L.", "ENEL S.P.A.", "EDIZIONE S.R.L.", "SAPA PLACENCIA S.L.", "ING GROEP N.V.",
             "SANTA LUCIA S.A CIA DE SEGUROS", "PISCINE LUXEMBOURG HOLDINGS 1, S.A R.L.", "RHÔNE CAPITAL L.L.C.", "FLAT FOOTED LLC.",
             "BANCO SANTANDER, S.A.", "INDUMENTA PUERI, S.L.", "EUROPACIFIC GROWTH FUND"]
# Inventados. Cubren la forma de la CNMV con y sin espacio antes de la coma, apellidos que coinciden con palabras o
# siglas de entidades (REAL, SÁ, CAJA, CAPITAL) o con marcas (SANTANDER, ROVI), y nombres sin coma.
FISICAS = ["PEREZ GOMEZ, LUIS", "SMITH , JOHN ANDREW", "KING , JOHN", "DE LA FUENTE Y GARCIA-ROMERO , PABLO", "SANTANDER , ANA",
           "ROVI , ANA", "REAL MARTIN , ANA", "SA PEREIRA , JOAO", "SÁ PEREIRA , JOÃO", "CAJA RUIZ , PEDRO", "CAPITAL GOMEZ , LUIS",
           "MARIA REAL LOPEZ", "JOAO SA PEREIRA", "JUAN MARTIN GOMEZ", "SANTANDER", "MÜLLER , HANS P.", "O'BRIEN , SEAN"]


def prueba_clasificador():
    for n in JURIDICAS:
        ok(d.persona_juridica(n), f"jurídica no reconocida: {n}")
    for n in FISICAS:
        ok(not d.persona_juridica(n), f"persona física tomada por jurídica: {n}")
    ok(d.persona_juridica("BANCO SANTANDER, S.A.") and not d.persona_juridica("SANTANDER , ANA"), "palabras enteras: Santander como banco sí, como apellido no")
    ok(not d.persona_juridica("KING , JOHN"), "ING no vale dentro de KING")
    ok(d.persona_juridica("FOO CAPITAL, LP") and not d.persona_juridica("FOO , LP SMITH"), "tras la coma: forma societaria sí, nombre de pila no")


def prueba_lista_revisados():
    revisados = d.cargar_revisados()
    ok(len(revisados) >= 80, f"lista de revisados: {len(revisados)} titulares")
    ok(all(d.persona_juridica(n) for n in revisados), "todos los titulares revisados pasan el clasificador")
    ok(not any(d.FORMA_PERSONA.match(d._sin_tildes(n)) and not d._tras_la_coma_es_forma(n) for n in revisados),
       "ningún titular revisado tiene la forma «APELLIDOS , NOMBRE»")
    with d.REVISADOS.open(encoding="utf-8", newline="") as fh:
        filas = list(csv.DictReader(fh))
    ok(all(r["revisado"] for r in filas), "cada titular revisado lleva fecha de revisión")
    e = lanza(d.cargar_revisados, d.PersonaFisicaEnSalida, Path(tempfile.mkdtemp()) / "no-existe.csv")
    ok(e is not None, "sin lista de revisados no se publica nada (falla cerrado)")


def fila(nombre, a, b, fecha, info=""):
    return {"accionista": nombre, "acciones": a, "directo": a, "indirecto": 0.0, "instrumentos": b, "total": round(a + b, 3),
            "fecha": fecha, "info": info}


def datos_simulados() -> dict:
    return {"empresas": [
        {"isin": "ES0167050915", "empresa": "ACS", "nombre_cnmv": "ACS, ACTIVIDADES DE CONSTRUCCION Y SERVICIOS, S.A.", "fuera": False, "consulta": "2026-11-18",
         "accionistas": [fila("ACCION CONCERTADA", 4.774, 0.0, "2026-05-21", "Acción concertada entre GOMEZ RUIZ , LUIS y otros"),
                         fila("BLACKROCK INC.", 4.641, 0.416, "2025-07-04"),
                         fila("CRITERIA CAIXA, S.A.U.", 10.648, 0.0, "2026-05-21"), fila("PEREZ GOMEZ, LUIS", 15.015, 0.0, "2026-08-10")],
         "derechos_voto": 277097885, "fecha_derechos_voto": "2026-07-16"},
        {"isin": "ES0148396007", "empresa": "Inditex", "nombre_cnmv": "INDUSTRIA DE DISEÑO TEXTIL, S.A.", "fuera": False, "consulta": "2026-11-18",
         "accionistas": [fila("PONTEGADEA INVERSIONES, S.L.", 50.01, 0.0, "2015-01-01"), fila("REAL MARTIN , ANA", 59.29, 0.0, "2015-01-01"),
                         fila("BLACKROCK INC.", 2.3, 0.1, "2026-01-01")],
         "derechos_voto": 3116652000, "fecha_derechos_voto": "2015-01-01"},
        {"isin": "ES0105777017", "empresa": "Puig", "nombre_cnmv": "PUIG BRANDS, S.A.", "fuera": False, "consulta": "2026-11-18",
         "accionistas": [fila("SA PEREIRA , JOAO", 1.5, 0.0, "2024-05-03")], "derechos_voto": 100, "fecha_derechos_voto": "2024-05-03"},
        {"isin": "NL0015001FS8", "empresa": "Ferrovial", "fuera": True, "pais": "Países Bajos", "supervisor": "la AFM, el supervisor neerlandés"},
    ]}


INVENTADOS = ("PEREZ GOMEZ", "REAL MARTIN", "SA PEREIRA", "GOMEZ RUIZ", "GARCIA LOPEZ")


def prueba_filtro_y_escritura():
    datos = d.solo_juridicas(datos_simulados())
    acs, ind, puig = datos["empresas"][0], datos["empresas"][1], datos["empresas"][2]
    ok([f["accionista"] for f in acs["accionistas"]] == ["ACCION CONCERTADA", "BLACKROCK INC.", "CRITERIA CAIXA, S.A.U."] and acs["fisicas_excluidas"] == 1, f"filtro ACS: {acs}")
    ok([f["accionista"] for f in ind["accionistas"]] == ["PONTEGADEA INVERSIONES, S.L.", "BLACKROCK INC."] and ind["fisicas_excluidas"] == 1, "filtro Inditex (apellido REAL)")
    ok(ind["accionistas"] and d.principal(ind)[0]["accionista"] == "PONTEGADEA INVERSIONES, S.L.", "principal: la mayor jurídica")
    ok(puig["accionistas"] == [] and puig["fisicas_excluidas"] == 1, "filtro Puig (apellido SÁ): vacía")
    ok("fisicas_excluidas" not in datos["empresas"][3], "las de fuera no se tocan")
    ok(all(f["info"] == "" for e in datos["empresas"] if not e.get("fuera") for f in e["accionistas"]), "la información adicional se vacía")
    d.solo_juridicas(datos)
    ok(acs["fisicas_excluidas"] == 1 and len(acs["accionistas"]) == 3, "filtro idempotente: una segunda pasada suma 0")
    frase = d.frase_empresa(acs)
    ok("participación de una persona física, que no se muestra aquí" in frase and "PEREZ" not in frase, f"frase ACS: {frase}")
    ok("no recoge participaciones significativas de personas jurídicas; las 1 que recoge son de personas físicas" in d.frase_empresa(puig), f"frase Puig: {d.frase_empresa(puig)}")
    raiz = Path(tempfile.mkdtemp())
    cambia = d.escribir(datos, "2026-11-19", raiz)
    ok(cambia, "escribir: primera vez")
    for nombre in ("fragmento-wp.html", "index.html", "datos/ultima.json", "datos/accionistas.csv"):
        texto = (raiz / nombre).read_text(encoding="utf-8")
        ok(not any(x in texto for x in INVENTADOS), f"{nombre}: sin personas físicas")
    frag = (raiz / "fragmento-wp.html").read_text(encoding="utf-8")
    ok("Solo personas jurídicas" in frag and "las 3 participaciones de personas físicas del registro se cuentan" in frag, "fragmento: aviso de cabecera")
    ok("no se publican, por decisión editorial" in frag, "fragmento: pie")
    h1 = d.huella(datos, "2026-11-19")
    datos2 = d.solo_juridicas(datos_simulados())
    datos2["empresas"][0]["fisicas_excluidas"] = 2
    ok(h1 != d.huella(datos2, "2026-11-19") and h1 == d.huella(d.solo_juridicas(datos_simulados()), "2026-11-19"), "huella: cuenta las excluidas y es estable")
    datos3 = d.solo_juridicas(datos_simulados())
    datos3["empresas"][0]["pendientes_revision"] = 1
    ok(h1 != d.huella(datos3, "2026-11-19"), "huella: cuenta los pendientes de revisión")
    j = json.loads((raiz / "datos" / "ultima.json").read_text(encoding="utf-8"))
    ok(j["empresas"][0]["fisicas_excluidas"] == 1 and len(j["empresas"][0]["accionistas"]) == 3, "JSON: cuenta sin nombres")


def prueba_avisos_sin_nombres():
    d.AVISOS.clear()
    persona = fila("PEREZ GOMEZ, LUIS", 3.0, 0.0, "")
    entidad = fila("BLACKROCK INC.", 3.0, 0.0, "")
    d.revisar_filas([persona, entidad], "ACS")
    texto = " ".join(d.AVISOS)
    ok("PEREZ" not in texto and "una participación de persona física" in texto and "BLACKROCK INC." in texto,
       f"avisos sin nombres de personas: {texto}")
    mala = fila("PEREZ GOMEZ, LUIS", 3.0, 0.0, "2026-01-01")
    mala["total"] = 9.0
    e = lanza(d.revisar_filas, d.DatosRaros, [mala], "ACS")
    ok(e is not None and "PEREZ" not in str(e), f"error sin nombre de persona: {e}")
    mala["total"], mala["acciones"] = 3.0, 140.0
    e = lanza(d.revisar_filas, d.DatosRaros, [mala], "ACS")
    ok(e is not None and "PEREZ" not in str(e), f"error de rango sin nombre de persona: {e}")
    d.AVISOS.clear()


def prueba_retencion():
    d.AVISOS.clear()
    datos = d.solo_juridicas(datos_simulados())
    datos["empresas"][0]["accionistas"].append(fila("NUEVO FONDO DE EJEMPLO LLC", 3.1, 0.0, "2026-12-01"))
    revisados = d.cargar_revisados()
    n = d.retener_no_revisados(datos, revisados)
    acs = datos["empresas"][0]
    ok(n == 1 and acs["pendientes_revision"] == 1 and "NUEVO FONDO DE EJEMPLO LLC" not in [f["accionista"] for f in acs["accionistas"]],
       "titular sin revisar: se retiene y se cuenta")
    ok("NUEVO FONDO" not in " ".join(d.AVISOS) and "titular nuevo sin revisar" in " ".join(d.AVISOS), "aviso de retención sin el nombre")
    ok("1 participación nueva en revisión" not in d.frase_empresa(acs) and "Hay una participación nueva en revisión" in d.frase_empresa(acs),
       "frase: avisa de la participación en revisión")
    d.comprobar_publicable(datos, revisados)
    ok(True, "tras retener, la barrera deja pasar")
    d.AVISOS.clear()


def prueba_barrera():
    revisados = d.cargar_revisados()
    limpio = d.solo_juridicas(datos_simulados())
    ok(lanza(d.comprobar_publicable, d.PersonaFisicaEnSalida, limpio, revisados) is None, "barrera: datos limpios pasan")
    # 1. Falla el filtro y alguien mete por error a una persona en la lista de revisados: la barrera la para por la forma.
    colada = d.solo_juridicas(datos_simulados())
    colada["empresas"][0]["accionistas"].append(fila("GARCIA LOPEZ , MARIA", 2.0, 0.0, "2026-12-01"))
    e = lanza(d.comprobar_publicable, d.PersonaFisicaEnSalida, colada, revisados | {"GARCIA LOPEZ , MARIA"})
    ok(e is not None and "GARCIA" not in str(e), f"barrera: persona con forma de la CNMV, aunque esté en la lista: {e}")
    # 2. Persona sin coma que el clasificador rechaza y no está revisada.
    colada = d.solo_juridicas(datos_simulados())
    colada["empresas"][1]["accionistas"].append(fila("MARIA GARCIA LOPEZ", 2.0, 0.0, "2026-12-01"))
    ok(lanza(d.comprobar_publicable, d.PersonaFisicaEnSalida, colada, revisados) is not None, "barrera: persona sin coma")
    # 3. Entidad no revisada (fallo en la retención).
    colada = d.solo_juridicas(datos_simulados())
    colada["empresas"][1]["accionistas"].append(fila("NUEVO FONDO DE EJEMPLO LLC", 2.0, 0.0, "2026-12-01"))
    ok(lanza(d.comprobar_publicable, d.PersonaFisicaEnSalida, colada, revisados) is not None, "barrera: titular sin revisar")
    # 4. Información adicional que nombra a alguien.
    colada = d.solo_juridicas(datos_simulados())
    colada["empresas"][0]["accionistas"][0]["info"] = "Acción concertada entre GOMEZ RUIZ , LUIS y otros"
    e = lanza(d.comprobar_publicable, d.PersonaFisicaEnSalida, colada, revisados)
    ok(e is not None and "GOMEZ" not in str(e), "barrera: información adicional")
    # 5. Un campo nuevo en la fila (por ejemplo, si la CNMV añade columnas).
    colada = d.solo_juridicas(datos_simulados())
    colada["empresas"][0]["accionistas"][1]["representante"] = "GOMEZ RUIZ , LUIS"
    ok(lanza(d.comprobar_publicable, d.PersonaFisicaEnSalida, colada, revisados) is not None, "barrera: campos inesperados")
    # 6. La barrera no depende del clasificador: con persona_juridica roto (todo es entidad), sigue parando la forma.
    original = d.persona_juridica
    try:
        d.persona_juridica = lambda n: True  # noqa: E731
        colada = d.solo_juridicas(datos_simulados())  # con el clasificador roto, el filtro deja pasar a las personas
        ok(lanza(d.comprobar_publicable, d.PersonaFisicaEnSalida, colada, revisados) is not None,
           "barrera: para a las personas aunque el clasificador falle")
        # 7. Peor caso: clasificador roto y la persona metida por error en la lista. Solo queda la forma, y para.
        ok(lanza(d.comprobar_publicable, d.PersonaFisicaEnSalida, colada, revisados | {"PEREZ GOMEZ, LUIS", "REAL MARTIN , ANA",
                                                                                         "SA PEREIRA , JOAO"}) is not None,
           "barrera: para por la forma aunque fallen el clasificador y la lista")
    finally:
        d.persona_juridica = original


def _main(args: list[str]) -> int | Exception:
    viejo = sys.argv
    sys.argv = ["duenos.py", *args]
    try:
        return d.main()
    except (d.PersonaFisicaEnSalida, d.DatosRaros) as e:
        return e
    finally:
        sys.argv = viejo
        d.AVISOS.clear()


def prueba_extremo_a_extremo():
    raiz = Path(tempfile.mkdtemp())
    salida, entrada = raiz / "salida", raiz / "entrada.json"
    entrada.write_text(json.dumps(datos_simulados(), ensure_ascii=False), encoding="utf-8")
    ok(_main(["--salida", str(salida), "--local", str(entrada), "--fecha", "2026-12-08"]) == 0, "pasada limpia: código 0")
    antes = {p.name: p.read_bytes() for p in salida.rglob("*") if p.is_file()}
    ok(len(antes) == 4, f"pasada limpia: cuatro ficheros ({sorted(antes)})")
    # Fallan a la vez el filtro y la retención: la barrera para y no se toca ningún fichero.
    mala = datos_simulados()
    mala["empresas"][0]["accionistas"].append(fila("GARCIA LOPEZ , MARIA", 2.0, 0.0, "2026-12-01"))
    entrada.write_text(json.dumps(mala, ensure_ascii=False), encoding="utf-8")
    filtro, retener = d.filtrar_empresa, d.retener_no_revisados
    try:
        d.filtrar_empresa = lambda e: e  # noqa: E731
        d.retener_no_revisados = lambda datos, revisados: 0  # noqa: E731
        r = _main(["--salida", str(salida), "--local", str(entrada), "--fecha", "2026-12-09"])
    finally:
        d.filtrar_empresa, d.retener_no_revisados = filtro, retener
    ok(isinstance(r, d.PersonaFisicaEnSalida) and "GARCIA" not in str(r), f"barrera en main: {r!r}")
    despues = {p.name: p.read_bytes() for p in salida.rglob("*") if p.is_file()}
    ok(antes == despues, "barrera en main: no se escribe nada, se queda la última salida buena")
    # Titular nuevo sin revisar: se escribe sin él y la pasada termina con código 1 (incidencia).
    nueva = datos_simulados()
    nueva["empresas"][1]["accionistas"].append(fila("NUEVO FONDO DE EJEMPLO LLC", 2.0, 0.0, "2026-12-01"))
    entrada.write_text(json.dumps(nueva, ensure_ascii=False), encoding="utf-8")
    ok(_main(["--salida", str(salida), "--local", str(entrada), "--fecha", "2026-12-10"]) == d.CODIGO_PENDIENTES, "titular nuevo: código 1")
    j = json.loads((salida / "datos" / "ultima.json").read_text(encoding="utf-8"))
    ok(j["empresas"][1].get("pendientes_revision") == 1 and "NUEVO FONDO" not in json.dumps(j), "titular nuevo: no se publica, se cuenta")


def prueba_auditor():
    import auditar_copias as a
    js = json.dumps(d.solo_juridicas(datos_simulados()), ensure_ascii=False)
    ok(a.contar("ultima.json", js) == 0, "auditor: salida filtrada limpia")
    ok(a.contar("ultima.json", json.dumps(datos_simulados(), ensure_ascii=False)) == 3, "auditor: salida vieja con tres personas")
    ok(a.contar("x.csv", "empresa,accionista\nACS,PEREZ GOMEZ, LUIS\nACS,BLACKROCK INC.\n") == 1, "auditor: CSV mal entrecomillado también cuenta")
    ok(a.contar("x.csv", 'empresa,accionista\nACS,"PEREZ GOMEZ, LUIS"\nACS,BLACKROCK INC.\n') == 1, "auditor: CSV")
    ok(a.contar("f.html", "<td>REAL MARTIN , ANA</td><td>BLACKROCK INC.</td><td>4,5 %</td>") == 1, "auditor: HTML")
    log = ("::warning::ACS: PEREZ GOMEZ, LUIS sin fecha de registro\n::warning::ACS: BLACKROCK INC. sin fecha de registro\n"
           "::error::Inditex: A + B no cuadra con el total en REAL MARTIN , ANA\n"
           "::warning::ACS: una participación de persona física sin fecha de registro")
    ok(a.contar("accionistas-2026-11-20.log", log) == 2, "auditor: registros")


if __name__ == "__main__":
    prueba_clasificador()
    prueba_lista_revisados()
    prueba_filtro_y_escritura()
    prueba_avisos_sin_nombres()
    prueba_retencion()
    prueba_barrera()
    prueba_extremo_a_extremo()
    prueba_auditor()
    if FALLOS:
        print(f"{len(FALLOS)} de {N} comprobaciones fallan.")
        sys.exit(1)
    print(f"Todas las comprobaciones pasan ({N}).")
