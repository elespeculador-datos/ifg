"""Estado de hoy en FIRDS (ESMA) de las acciones de las 70 salidas, en los centros de BME."""
import csv, io, json, subprocess, time, urllib.parse, urllib.request, os
S = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/indice12/"
URL = "https://registers.esma.europa.eu/solr/esma_registers_firds/select?"
BME = ("XMAD", "XMCE", "XBAR", "XBIL", "XVAL", "BMEX", "XMRV", "SBMX")  # mercados de BME; se anotan todos los MIC que aparezcan
reg = list(csv.DictReader(io.StringIO(subprocess.run(["git","-C","/home/claude/ifg","show","todas/salidas-borrador:salidas_bolsa/registro.csv"],capture_output=True,text=True,check=True).stdout)))
res = []
for r in reg:
    isin = r["isin"].strip()
    if not isin:
        res.append({"empresa_48": r["empresa"], "isin": "", "estado_48": r["estado_hoy"], "firds": "sin ISIN en la #48",
                    "mic_bme": "", "registros_firds": 0, "nombre_firds": ""})
        continue
    cache = S + f"firds/{isin}.json"
    if not os.path.exists(cache):
        q = urllib.parse.urlencode({"q": f"isin:{isin}", "wt": "json", "rows": "400", "fl": "isin,mic,gnr_full_name,mrkt_trdng_start_date,mrkt_trdng_trmination_date,status,publication_date,latest_received_flag"})
        with urllib.request.urlopen(URL + q, timeout=60) as resp:
            open(cache, "wb").write(resp.read())
        time.sleep(0.4)
    docs = json.load(open(cache))["response"]["docs"]
    bme = [d for d in docs if d.get("mic") in BME]
    vivos = [d for d in bme if not d.get("mrkt_trdng_trmination_date") or d["mrkt_trdng_trmination_date"].startswith("9999")]
    term = sorted((d["mrkt_trdng_trmination_date"][:10] for d in bme if d.get("mrkt_trdng_trmination_date") and not d["mrkt_trdng_trmination_date"].startswith("9999")), reverse=True)
    if vivos:
        est = "admitida en BME"
    elif term:
        est = f"terminada en BME el {term[0]}"
    elif docs:
        est = "en FIRDS, sin centro de BME"
    else:
        est = "sin registro en FIRDS"
    res.append({"empresa_48": r["empresa"], "isin": isin, "estado_48": r["estado_hoy"], "firds": est,
                "mic_bme": " ".join(sorted({d["mic"] for d in bme})), "registros_firds": len(docs),
                "nombre_firds": (bme[0] if bme else (docs[0] if docs else {})).get("gnr_full_name", "")})
with open(S + "firds_estado.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(res[0].keys())); w.writeheader(); w.writerows(res)
for x in res:
    flag = "" if (x["firds"].startswith("sin ISIN") or (x["estado_48"] == "cotiza") == x["firds"].startswith("admitida")) else "  <-- DISTINTO"
    print(f"{x['empresa_48'][:34]:34} {x['isin']} #48:{x['estado_48']:8} FIRDS: {x['firds']:32} {x['mic_bme']}{flag}")
