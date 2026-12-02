"""Hechos relevantes de la CNMV alrededor de una fecha, por NIF (búsqueda binaria de la página)."""
import datetime as dt, html, os, re, sys, time, urllib.request
C = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/indice12/hr/"
os.makedirs(C, exist_ok=True)
def pagina(nif, n):
    f = C + f"{nif}_{n}.html"
    if not os.path.exists(f):
        url = f"https://www.cnmv.es/Portal/hr/resultadobusquedahr?division=3&nif={nif}&page={n}&lang=es&ihr=2"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (datos elespeculador)"})
        with urllib.request.urlopen(req, timeout=90) as r:
            open(f, "wb").write(r.read())
        time.sleep(1)
    t = open(f, encoding="utf-8", errors="replace").read()
    out = []
    for m in re.finditer(r'liFechaRegistro" class="fecha-con-hora">\s*(\d{2}/\d{2}/\d{4})\s*</li>(.*?)Número de registro:\s*(\d+)', t, re.S):
        fecha = dt.datetime.strptime(m.group(1), "%d/%m/%Y").date()
        cuerpo = m.group(2)
        sub = re.search(r'subtituloRegistroEnlace" href="([^"]+)"[^>]*><span[^>]*>(.*?)</span>', cuerpo, re.S)
        tipo = re.search(r'liTipoRegistro[^>]*>(.*?)</li>', cuerpo, re.S)
        out.append((fecha, html.unescape(re.sub(r"\s+", " ", sub.group(2))).strip() if sub else "", sub.group(1) if sub else "", m.group(3),
                    html.unescape(re.sub(r"<[^>]+>|\s+", " ", tipo.group(1))).strip() if tipo else ""))
    return out
def buscar(nif, objetivo, antes=25, despues=10, maxp=400):
    """Páginas en orden cronológico inverso: la 1 es la más reciente."""
    lo, hi = 1, maxp
    # ajustar hi a la última página con datos
    while not pagina(nif, hi) and hi > 1:
        hi = hi // 2 if hi > 2 else 1
        if pagina(nif, hi): break
    # extender si la última página aún es posterior al objetivo
    while pagina(nif, hi) and min(e[0] for e in pagina(nif, hi)) > objetivo:
        lo, hi = hi, hi * 2
        if not pagina(nif, hi):
            # buscar la última no vacía entre lo y hi
            a, b = lo, hi
            while b - a > 1:
                m = (a + b) // 2
                if pagina(nif, m): a = m
                else: b = m
            hi = a; break
    # búsqueda binaria: primera página cuyo mínimo <= objetivo
    a, b = 1, hi
    while a < b:
        m = (a + b) // 2
        es = pagina(nif, m)
        if es and min(e[0] for e in es) <= objetivo: b = m
        else: a = m + 1
    res = []
    for n in (a - 1, a, a + 1):
        if n < 1: continue
        for e in pagina(nif, n):
            if objetivo - dt.timedelta(days=antes) <= e[0] <= objetivo + dt.timedelta(days=despues):
                res.append((n,) + e)
    return sorted(set(res), key=lambda x: x[1])
if __name__ == "__main__":
    nif, fecha = sys.argv[1], dt.date.fromisoformat(sys.argv[2])
    for n, f, txt, url, reg, tipo in buscar(nif, fecha):
        print(f"  p{n} {f} [{reg}] {txt[:230]}")
