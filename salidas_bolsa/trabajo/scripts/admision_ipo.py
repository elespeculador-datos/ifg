"""Fila de admisión de acciones en el registro de folletos de admisión de la CNMV cercana a una fecha de referencia.
Uso: admision_ipo.py ETIQUETA NIF AAAA-MM-DD [dias_despues]"""
import datetime as dt, html, os, re, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from filas_adm import filas
C = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/indice12/adm/"
def bajar(nif, page):
    f = C + f"p_{nif}_{page}.html"
    if not os.path.exists(f) or os.path.getsize(f) < 5000:
        url = f"https://www.cnmv.es/portal/consultas/folletos/folletosadmision.aspx?nif={nif}&page={page}"
        for i in range(4):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (datos elespeculador)"})
                with urllib.request.urlopen(req, timeout=150) as r:
                    open(f, "wb").write(r.read()); break
            except Exception as e:
                print("  reintento", i, e, file=sys.stderr); time.sleep(10)
        time.sleep(1)
    return f
def ultima(f):
    t = open(f, encoding="utf-8", errors="replace").read()
    ps = [int(x) for x in re.findall(r"page=(\d+)", t)]
    return max(ps) if ps else 0
def fecha(s): return dt.datetime.strptime(s, "%d/%m/%Y").date()
def buscar(nif, ref, despues=90):
    """Devuelve (variante de NIF, última página, [(fecha, celdas)]) de las filas de acciones cercanas a ref."""
    elegido = None
    for variante in (nif, nif[0] + "-" + nif[1:]):
        f0 = bajar(variante, 0)
        if filas(f0):
            elegido = variante; break
    if not elegido:
        return None, 0, []
    n = ultima(C + f"p_{elegido}_0.html")
    hallado = []
    for p in range(n, -1, -1):
        fs = filas(bajar(elegido, p))
        if not fs: continue
        for c in fs:
            d = fecha(c[0])
            if ref - dt.timedelta(days=15) <= d <= ref + dt.timedelta(days=despues) and "ACCION" in " ".join(c).upper():
                hallado.append((d, c))
        if min(fecha(c[0]) for c in fs) > ref + dt.timedelta(days=despues):
            break
    hallado.sort()
    return elegido, n, hallado
if __name__ == "__main__":
    etq, nif, ref = sys.argv[1], sys.argv[2], dt.date.fromisoformat(sys.argv[3])
    despues = int(sys.argv[4]) if len(sys.argv) > 4 else 90
    elegido, n, hallado = buscar(nif, ref, despues)
    if not elegido:
        print(f"{etq} {nif}: sin filas en el registro de admisión"); sys.exit(0)
    print(f"{etq} {elegido} (páginas 0-{n}): {len(hallado)} filas de acciones entre {ref - dt.timedelta(days=15)} y {ref + dt.timedelta(days=despues)}")
    for d, c in hallado:
        print("   ", d, "|", " | ".join(x for x in c[1:] if x)[:150])
