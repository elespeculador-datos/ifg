"""Clasificación sectorial propia de El Especulador (ocho sectores) para los agregados por sector de los
indicadores de cortos (1) y de directivos (10). La tabla está en `cortos/sectores.csv` y la asigna Datos
a mano a partir de la actividad que declara cada empresa; no usa la clasificación de BME ni la de la CNMV.

Uso:
    from cortos import sectores
    tabla = sectores.cargar()                 # {isin: fila}
    sectores.sector_de("ES0173516115", tabla) # "energia-utilities"
    sectores.sin_sector(isines, tabla)        # ISIN que no están en la tabla (abren aviso, no incidencia)
    sectores.sector_de_emisor(isin, nif, tabla)  # por el NIF del emisor si lo hay; si no, por el ISIN

1.1.0 (09/12/2026): columna `nif` (el del emisor, tal como lo da la CNMV) y `sector_de_emisor`, para los indicadores
que traen el NIF (directivos). Sirve cuando el ISIN de la operación no es el de la acción (bonos, derechos, ADR) o la
CNMV lo registra mal (Enagás aparece como «ESO130960018», con O en lugar de cero; Naturhouse, con el ISIN de FCC).
"""

import csv
import os

VERSION = "1.1.0"
RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sectores.csv")

SECTORES = {
    "energia-utilities": "Energía y utilities",
    "industria-construccion": "Industria y construcción",
    "consumo": "Consumo, medios y ocio",
    "financiero-seguros": "Financiero y seguros",
    "inmobiliario": "Inmobiliario",
    "tecnologia-telecomunicaciones": "Tecnología y telecomunicaciones",
    "salud-farmacia": "Salud y farmacia",
    "turismo-transporte": "Turismo y transporte",
}
SIN_SECTOR = "sin-sector"


def cargar(ruta=RUTA):
    """Tabla {isin: fila} del CSV; para si un sector no está en la lista o un ISIN se repite."""
    tabla = {}
    with open(ruta, encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            isin = fila["isin"].strip().upper()
            if fila["sector"] not in SECTORES:
                raise ValueError(f"sector desconocido en sectores.csv: {fila['sector']} ({isin})")
            if isin in tabla:
                raise ValueError(f"ISIN repetido en sectores.csv: {isin}")
            tabla[isin] = fila
    return tabla


def sector_de(isin, tabla):
    """Clave del sector del ISIN, o 'sin-sector' si no está clasificado."""
    fila = tabla.get((isin or "").strip().upper())
    return fila["sector"] if fila else SIN_SECTOR


_INDICES_NIF = {}


def _por_nif(tabla):
    """Índice {nif: fila} de la tabla (se calcula una vez por tabla)."""
    clave = id(tabla)
    if clave not in _INDICES_NIF:
        indice = {}
        for fila in tabla.values():
            nif = (fila.get("nif") or "").strip().upper()
            if nif:
                indice.setdefault(nif, fila)
        _INDICES_NIF[clave] = (tabla, indice)
    return _INDICES_NIF[clave][1]


def sector_de_emisor(isin, nif, tabla):
    """Sector por el NIF del emisor si está en la tabla; si no, por el ISIN; si no, 'sin-sector'."""
    fila = _por_nif(tabla).get((nif or "").strip().upper())
    return fila["sector"] if fila else sector_de(isin, tabla)


def nombre_sector(clave):
    return SECTORES.get(clave, "Sin sector")


def sin_sector(isines, tabla):
    """ISIN (sin repetir, ordenados) que no están en la tabla: el colector avisa y los agrega como 'sin-sector'."""
    return sorted({(i or "").strip().upper() for i in isines if (i or "").strip().upper() not in tabla})


def agregar(filas, tabla, isin="isin", valor="valor"):
    """Suma `valor` por sector a partir de filas con ISIN. Devuelve {sector: {"valor": suma, "emisores": n}}."""
    salida = {}
    vistos = {}
    for fila in filas:
        clave = sector_de(fila.get(isin), tabla)
        grupo = salida.setdefault(clave, {"valor": 0.0, "emisores": 0})
        grupo["valor"] += float(fila.get(valor) or 0)
        vistos.setdefault(clave, set()).add((fila.get(isin) or "").strip().upper())
    for clave, grupo in salida.items():
        grupo["emisores"] = len(vistos[clave])
        grupo["valor"] = round(grupo["valor"], 6)
    return salida
