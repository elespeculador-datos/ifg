"""Sonda de AIReF para el indicador 20e (nowcast del PIB): dónde está la evolución de MIPred en formato
reutilizable (Excel, según AIReF desde el 23/09/2022), cómo se llama cada fichero y qué columnas trae, y el
aviso legal leído en la página directa. Solo lectura y solo de airef.es; se ejecuta en el flujo de validación,
porque el entorno de Datos no llega a airef.es. No escribe nada fuera de salida/.

Segunda pasada (29/11/2026): texto completo de las condiciones de reutilización, qué página enlaza el Excel
(y con qué texto), cabeceras del Excel (Last-Modified, ETag) y texto de los PDF de AIReF que explican las
siglas de los indicadores."""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

import requests

CAB = {"User-Agent": "Mozilla/5.0 (compatible; ElEspeculadorDatos/1.0; +https://elespeculador.com/)"}
BASE = "https://www.airef.es"
PAGINAS = ["/es/datalab/previsiones-del-pib-en-tiempo-real/", "/en/quarterly-gdp-forecast-spain/", "/es/datalab/",
           "/es/acceso-a-datos/datos-economicos/", "/en/data-access/economic-data/"]
PDFS = ["/wp-content/uploads/2026/11/MIPRED/Prevision-PIB-tiempo-real-20-11-2026-Web.pdf",
        "/wp-content/uploads/2024/11/MIPRED/Nuevo-MIPred-2.pdf",
        "/wp-content/uploads/2024/241016_Revisión_modelo_MIPRED.pdf"]
SIGLAS = ("PMIS", "PMI", "IPI", "VGE", "RBT", "AFI", "IMPB", "IASS", "EPA", "CNTR", "PIB(av)", "avance")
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


def texto_html(t: str) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
    t = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"&#8220;|&#8221;|&laquo;|&raquo;", "\"", t).replace("&nbsp;", " ").replace("&#8211;", "–").replace("&amp;", "&")
    return "\n".join(re.sub(r"[ \t]+", " ", x).strip() for x in t.splitlines() if x.strip())


print("===== 1. Aviso legal: condiciones de reutilización, texto completo")
r = get(BASE + "/es/aviso-legal/")
if r is not None and r.status_code == 200:
    txt = texto_html(r.text)
    i = txt.upper().find("CONDICIONES GENERALES PARA LA REUTILIZACI")
    j = txt.find("Información adicional", i + 1) if i >= 0 else -1
    print(txt[i: (j if j > i else i + 9000)] if i >= 0 else "(no encontrado)")
    for clave in ("propiedad intelectual", "terceros", "exclu", "salvo", "excepto"):
        for m in re.finditer(clave, txt, re.I):
            print(f"   [{clave}] …{txt[max(0, m.start() - 250): m.start() + 350]}…".replace("\n", " "))

print("\n===== 2. Qué página enlaza el Excel de MIPred y con qué texto")
for p in PAGINAS:
    r = get(BASE + p)
    if r is None or r.status_code != 200:
        continue
    for m in re.finditer(r"""<a\b[^>]*href=["']([^"']*\.xlsx)["'][^>]*>(.*?)</a>""", r.text, re.I | re.S):
        ancla = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(2))).strip()
        contexto = texto_html(r.text[max(0, m.start() - 1500): m.start()])[-400:].replace("\n", " | ")
        print(f"   {p}: {m.group(1)}  ancla «{ancla[:80]}»\n      antes: …{contexto}")
    if "previsiones-del-pib" in p or "quarterly" in p:
        t = texto_html(r.text)
        k = t.find("MIPred")
        print("   texto de la página (desde la primera mención de MIPred):\n" + t[max(0, k - 200): k + 3500] if k >= 0 else "   (sin «MIPred»)")

print("\n===== 3. Cabeceras del Excel (para saber si hay dato nuevo sin descargarlo)")
u = BASE + "/wp-content/uploads/2026/11/MIPRED/Datos_MIPred-20261120.xlsx"
try:
    h = s.head(u, headers=CAB, timeout=60, allow_redirects=True)
    print(f"HEAD {u} → {h.status_code}", {k: h.headers.get(k) for k in ("last-modified", "etag", "content-length", "content-type", "cache-control")})
except requests.RequestException as e:
    print("HEAD → ERROR", e)

print("\n===== 4. PDF de AIReF: comunicación y siglas")
from pypdf import PdfReader  # noqa: E402
for p in PDFS:
    r = get(BASE + p)
    if r is None or r.status_code != 200 or not r.content.startswith(b"%PDF"):
        continue
    (SALIDA / Path(p).name).write_bytes(r.content)
    try:
        pdf = PdfReader(io.BytesIO(r.content))
        t = "\n".join((pg.extract_text() or "") for pg in pdf.pages)
    except Exception as e:  # noqa: BLE001
        print("   no se pudo leer:", e); continue
    print(f"   {Path(p).name}: {len(pdf.pages)} páginas, {len(t)} caracteres")
    print("   --- principio:\n" + t[:3000])
    vistas = set()
    for sig in SIGLAS:
        for m in re.finditer(re.escape(sig), t):
            linea = t[max(0, m.start() - 160): m.start() + 220].replace("\n", " ")
            if linea[:60] in vistas:
                continue
            vistas.add(linea[:60])
            print(f"   [{sig}] …{linea}…")
            break
sys.exit(0)
