"""Otra información relevante (OIR) de la CNMV por NIF, entre dos fechas; recorre páginas hasta pasar la fecha inicial."""
import datetime as dt, html, os, re, sys, time, urllib.request
C = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/indice12/oir/"
os.makedirs(C, exist_ok=True)
def pagina(nif, n):
    f = C + f"{nif}_{n}.html"
    if not os.path.exists(f):
        url = f"https://www.cnmv.es/portal/otra-informacion-relevante/resultado-oir?nif={nif}&lang=es&page={n}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=90) as r:
            open(f, "wb").write(r.read())
        time.sleep(1)
    t = open(f, encoding="utf-8", errors="replace").read()
    out = []
    for m in re.finditer(r'liFechaRegistro" class="fecha-con-hora">\s*(\d{2}/\d{2}/\d{4})\s*</li>(.*?)(?:Número de registro:\s*(\d+))', t, re.S):
        sub = re.search(r'href="([^"]*verdocumento[^"]*)"[^>]*>\s*<span[^>]*>(.*?)</span>', m.group(2), re.S)
        out.append((dt.datetime.strptime(m.group(1), "%d/%m/%Y").date(),
                    html.unescape(re.sub(r"\s+", " ", sub.group(2))).strip() if sub else re.sub(r"<[^>]+>|\s+", " ", m.group(2))[:200],
                    html.unescape(sub.group(1)) if sub else "", m.group(3)))
    return out
nif, desde, hasta = sys.argv[1], dt.date.fromisoformat(sys.argv[2]), dt.date.fromisoformat(sys.argv[3])
for n in range(0, 40):
    try:
        es = pagina(nif, n)
    except Exception as ex:
        print("error en la página", n, ex); break
    if not es:
        print("página vacía", n); break
    for f, txt, url, reg in es:
        if desde <= f <= hasta:
            print(f"  p{n} {f} [{reg}] {txt[:260]}")
    if min(e[0] for e in es) < desde:
        break
