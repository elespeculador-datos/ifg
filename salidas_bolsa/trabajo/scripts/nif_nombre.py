"""NIF de una entidad por su denominación (formulario de hechos relevantes de la CNMV). Uso: nif_nombre.py "NOMBRE" ..."""
import html, http.cookiejar, re, sys, time, urllib.parse, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (datos elespeculador)"}
def una(nombre, desde="01/01/2000", hasta="02/01/2000"):
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    def get(url, data=None):
        req = urllib.request.Request(url, data=data, headers=UA)
        with op.open(req, timeout=150) as r:
            return r.geturl(), r.read().decode("utf-8", "replace")
    url0 = "https://www.cnmv.es/Portal/hr/busquedahr?lang=es"
    _, t = get(url0)
    campos = dict(re.findall(r'<input[^>]+type="hidden"[^>]+name="([^"]+)"[^>]+value="([^"]*)"', t))
    campos.update({"ctl00$ContentPrincipal$wFechas$fecha_desde": desde, "ctl00$ContentPrincipal$wFechas$fecha_hasta": hasta,
                   "ctl00$ContentPrincipal$wNombreEntidad$txtDenominacion": nombre, "ctl00$ContentPrincipal$btnOk": "Buscar"})
    campos = {k: html.unescape(v) for k, v in campos.items()}
    u, t = get(url0, urllib.parse.urlencode(campos).encode())
    m = re.search(r"nif=([A-Z0-9\-]+)", u)
    if m:
        return [(m.group(1).replace("-", ""), "(única)")]
    ops = [(v.strip(), html.unescape(l).strip()) for v, l in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]{0,120})', t)]
    return [o for o in ops if re.match(r"^[A-Z]\d{7}[A-Z0-9]$", o[0])]
for arg in sys.argv[1:]:
    nombre, desde, hasta = (arg.split("|") + ["01/01/2000", "02/01/2000"])[:3]
    for i in range(3):
        try:
            print(nombre, "=>", una(nombre, desde, hasta)); break
        except Exception as e:
            print("  reintento", nombre, e, file=sys.stderr); time.sleep(15)
