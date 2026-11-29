"""Sonda de AIReF para el indicador 20e (nowcast del PIB): dónde está la evolución de MIPred en formato
reutilizable (Excel, según AIReF desde el 23/09/2022), cómo se llama cada fichero y qué columnas trae, y el
aviso legal leído en la página directa. Solo lectura y solo de airef.es; se ejecuta en el flujo de validación,
porque el entorno de Datos no llega a airef.es. No escribe nada fuera de salida/."""
from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

import requests

CAB = {"User-Agent": "Mozilla/5.0 (compatible; ElEspeculadorDatos/1.0; +https://elespeculador.com/)"}
BASE = "https://www.airef.es"
PAGINAS = ["/robots.txt", "/es/prevision-trimestral-del-pib-espana/", "/en/quarterly-gdp-forecast-spain/",
           "/es/datalab/", "/es/acceso-a-datos/datos-economicos/", "/en/data-access/economic-data/",
           "/es/aviso-legal/", "/en/legal-advice/"]
SALIDA = Path("salida/nowcast"); SALIDA.mkdir(parents=True, exist_ok=True)
s = requests.Session()


def get(url: str, **kw):
    try:
        r = s.get(url, headers=CAB, timeout=60, **kw)
        print(f"GET {url} → {r.status_code} {r.headers.get('content-type', '')} {len(r.content)} B")
        return r
    except requests.RequestException as e:
        print(f"GET {url} → ERROR {type(e).__name__}: {str(e)[:160]}")
        return None


enlaces = set()
for p in PAGINAS:
    r = get(BASE + p)
    if r is None or r.status_code != 200:
        continue
    t = r.text
    if p == "/robots.txt":
        print(t[:800]); continue
    for m in re.finditer(r"""(?:href|src|data-[a-z-]+)=["']([^"']+)["']""", t):
        u = m.group(1)
        if re.search(r"mipred|tiempo-real|xlsx?$|\.csv|\.json|wp-json|api", u, re.I):
            enlaces.add(u if u.startswith("http") else BASE + u)
    if "aviso-legal" in p or "legal-advice" in p:
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)))
        for clave in ("reutiliza", "reuse", "Origen de los datos", "comercial", "commercial", "1495/2011", "datos.gob.es"):
            for m in re.finditer(re.escape(clave), txt, re.I):
                print(f"   [{clave}] …{txt[max(0, m.start() - 300): m.start() + 500]}…")
                break
print("===== enlaces candidatos")
for u in sorted(enlaces):
    print("  ", u)

print("===== API de WordPress de airef.es (medios con «mipred»)")
for q in ("mipred", "tiempo real", "PIB tiempo real"):
    r = get(f"{BASE}/wp-json/wp/v2/media", params={"search": q, "per_page": 50, "orderby": "date", "order": "desc",
                                                    "_fields": "id,date,source_url,mime_type,title"})
    if r is not None and r.status_code == 200:
        try:
            for m in r.json():
                print("  ", m.get("date"), m.get("mime_type"), m.get("source_url"))
        except ValueError:
            print("   (no es JSON)", r.text[:200])

xlsx = sorted({u for u in enlaces if re.search(r"\.xlsx?($|\?)", u, re.I)})
print("===== Excel encontrados:", xlsx[-5:])
for u in xlsx[-2:]:
    r = get(u)
    if r is None or r.status_code != 200:
        continue
    (SALIDA / Path(u).name).write_bytes(r.content)
    import pandas as pd
    hojas = pd.read_excel(io.BytesIO(r.content), sheet_name=None, header=None)
    for nombre, df in hojas.items():
        print(f"----- hoja «{nombre}»: {df.shape}")
        print(df.head(40).to_string(max_cols=14, max_colwidth=28))
        print("   ...")
        print(df.tail(8).to_string(max_cols=14, max_colwidth=28))
sys.exit(0)
