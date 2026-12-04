import html, re, sys
def filas(path):
    t = open(path, encoding="utf-8", errors="replace").read()
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    ent = re.search(r"Folletos de admisi[oó]n\s*</[^>]+>\s*(?:<[^>]+>\s*)*([A-ZÁÉÍÓÚÑ0-9][^<]{3,120})<", t)
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        c = [html.unescape(re.sub(r"<[^>]+>|\s+", " ", x)).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if c and re.match(r"\d{2}/\d{2}/\d{4}$", c[0]):
            out.append(c)
    return out
if __name__ == "__main__":
    solo = sys.argv[1] == "--acciones"
    for p in sys.argv[2 if solo else 1:]:
        fs = filas(p)
        print("==", p.split("/")[-1], len(fs), "filas")
        for c in fs:
            if not solo or "ACCION" in " ".join(c).upper():
                print("   ", " | ".join(x for x in c if x)[:170])
