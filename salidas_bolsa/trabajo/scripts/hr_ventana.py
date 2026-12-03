"""Hechos relevantes de la CNMV de una entidad en una ventana de fechas; descarga y extrae texto de cada documento.
Uso: hr_ventana.py ETIQUETA "NOMBRE" dd/mm/aaaa dd/mm/aaaa"""
import html, http.cookiejar, os, re, subprocess, sys, time, urllib.parse, urllib.request
BASE = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/indice12/hrv/"
UA = {"User-Agent": "Mozilla/5.0 (datos elespeculador)"}
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
def get(url, data=None, binario=False):
    for intento in range(3):
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            with op.open(req, timeout=150) as r:
                b = r.read()
                return r.geturl(), (b if binario else b.decode("utf-8", "replace"))
        except Exception as e:
            print("  reintento", intento, type(e).__name__, str(e)[:80], file=sys.stderr); time.sleep(5)
            if data is not None: raise
    raise RuntimeError("sin respuesta: " + url)
def entradas(t):
    out = []
    for m in re.finditer(r'liFechaRegistro" class="fecha-con-hora">\s*(\d{2}/\d{2}/\d{4})\s*</li>(.*?)Número de registro:\s*(\d+)', t, re.S):
        cuerpo = m.group(2)
        ent = re.search(r'<a[^>]*href="[^"]*nif=[^"]*"[^>]*>(.*?)</a>', cuerpo, re.S)
        sub = re.search(r'subtituloRegistroEnlace" href="([^"]+)"[^>]*><span[^>]*>(.*?)</span>', cuerpo, re.S)
        out.append(dict(fecha=m.group(1), nreg=m.group(3),
                        entidad=html.unescape(re.sub(r"<[^>]+>|\s+", " ", ent.group(1))).strip() if ent else "?",
                        texto=html.unescape(re.sub(r"\s+", " ", sub.group(2))).strip() if sub else "",
                        url=html.unescape(sub.group(1)) if sub else ""))
    return out
def buscar(nombre, desde, hasta):
    for intento in range(4):
        try:
            return _buscar(nombre, desde, hasta)
        except Exception as e:
            print("  búsqueda de nuevo", intento, type(e).__name__, str(e)[:80], file=sys.stderr)
            cj.clear(); time.sleep(20)
    raise RuntimeError("búsqueda fallida")
def _buscar(nombre, desde, hasta):
    url0 = "https://www.cnmv.es/Portal/hr/busquedahr?lang=es"
    _, t = get(url0)
    campos = dict(re.findall(r'<input[^>]+type="hidden"[^>]+name="([^"]+)"[^>]+value="([^"]*)"', t))
    campos.update({"ctl00$ContentPrincipal$wFechas$fecha_desde": desde, "ctl00$ContentPrincipal$wFechas$fecha_hasta": hasta,
                   "ctl00$ContentPrincipal$wNombreEntidad$txtDenominacion": nombre, "ctl00$ContentPrincipal$btnOk": "Buscar"})
    campos = {k: html.unescape(v) for k, v in campos.items()}
    u, t = get(url0, urllib.parse.urlencode(campos).encode())
    if "ResultadoBusquedaHR" not in u:
        ops = [(v.strip(), html.unescape(l).strip()) for v, l in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]{0,120})', t)]
        ops = [o for o in ops if re.match(r"^[A-Z]\d{8}$|^[A-Z]\d{7}[A-Z0-9]$", o[0])]
        print("  candidatas:", ops, file=sys.stderr)
        elegida = [o for o in ops if o[1].upper().startswith(nombre.upper()) and not re.search(r"\b(FI|SICAV|FII|FIL)\b", o[1].upper())]
        if os.environ.get("NIF"):
            elegida = [o for o in ops if o[0] == os.environ["NIF"]] or [(os.environ["NIF"], "?")]
        if not elegida:
            raise RuntimeError("sin entidad para " + nombre + ": " + str(ops))
        nif = elegida[0][0]
        u = (f"https://www.cnmv.es/portal/HR/ResultadoBusquedaHR?division=1&nif={nif[0]}-{nif[1:]}"
             f"&fechaDesde={desde}&fechaHasta={hasta}")
        print("  elegida:", elegida[0], file=sys.stderr)
        _, t = get(u)
    todas = entradas(t)
    # la paginación empieza en 0 o en 1 según la dirección: se sigue mientras aparezcan registros nuevos
    for n in range(1, 40):
        if len(todas) < 10:
            break
        _, t2 = get(u + f"&page={n}")
        vistos = {e["nreg"] for e in todas}
        nuevas = [e for e in entradas(t2) if e["nreg"] not in vistos]
        if not nuevas and n > 1:
            break
        todas += nuevas
    return u, todas
def texto_doc(etq, e):
    d = BASE + etq + "/"
    os.makedirs(d, exist_ok=True)
    f = d + e["nreg"]
    if not os.path.exists(f + ".bin"):
        url = e["url"] if e["url"].startswith("http") else urllib.parse.urljoin("https://www.cnmv.es/portal/HR/", e["url"])
        _, b = get(url, binario=True)
        open(f + ".bin", "wb").write(b)
    b = open(f + ".bin", "rb").read()
    if not b.startswith(b"%PDF"):
        return re.sub(r"<[^>]+>|\s+", " ", b.decode("utf-8", "replace"))[:4000]
    if not os.path.exists(f + ".txt"):
        subprocess.run(["pdftotext", "-layout", f + ".bin", f + ".txt"], check=False)
        t = open(f + ".txt", encoding="utf-8", errors="replace").read() if os.path.exists(f + ".txt") else ""
        if len(t.strip()) < 80:
            subprocess.run(["pdftoppm", "-r", "200", "-png", "-l", "4", f + ".bin", f + "_p"], check=False)
            ocr = ""
            for p in sorted(x for x in os.listdir(d) if x.startswith(e["nreg"] + "_p") and x.endswith(".png")):
                r = subprocess.run(["tesseract", d + p, "-", "-l", "spa"], capture_output=True, text=True)
                ocr += r.stdout
            open(f + ".txt", "w").write(ocr)
    return open(f + ".txt", encoding="utf-8", errors="replace").read()
PAT = re.compile(r"[^.\n]*(exclusi[óo]n de (la )?(negociaci|cotizaci)|[úu]ltim[oa] (d[ií]a|sesi[óo]n) de (negociaci|cotizaci)|"
                 r"comenzar[áa]n? a (cotizar|negociar)|inicio de (la )?(cotizaci|negociaci)|primer d[ií]a de (cotizaci|negociaci)|"
                 r"admisi[óo]n a (negociaci[óo]n|cotizaci[óo]n)[^.\n]*(\d{1,2} de [a-z]+|\d{1,2}/\d{1,2}/\d{2,4})|"
                 r"empez[óo]? a cotizar|comenz[óo] a (cotizar|negociar)|a partir del? (d[ií]a )?\d{1,2}|quedar[áa]n? admitidas)[^.\n]*", re.I)
if __name__ == "__main__":
    etq, nombre, desde, hasta = sys.argv[1:5]
    u, es = buscar(nombre, desde, hasta)
    print("URL", u, "|", len(es), "HR")
    for e in sorted(es, key=lambda x: int(x["nreg"])):
        print(f"- {e['fecha']} [{e['nreg']}] {e['entidad'][:40]} | {e['texto'][:200]}")
        if os.environ.get("FILTRO") and not re.search(os.environ["FILTRO"], e["texto"], re.I):
            continue
        try:
            t = texto_doc(etq, e)
        except Exception as ex:
            print("    (sin documento:", ex, ")"); continue
        vistos = set()
        for m in PAT.finditer(t):
            s = re.sub(r"\s+", " ", m.group(0)).strip()[:300]
            if s not in vistos:
                vistos.add(s); print("    >>", s)
