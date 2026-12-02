"""FIRDS por nombre (una palabra distintiva) en XMAD: ISIN, inicio y fin de negociación de acciones."""
import json, sys, time, urllib.parse, urllib.request, os
S = "/tmp/claude-0/-home-claude/59990471-d309-55ce-b9c5-0153425a7e6f/scratchpad/indice12/firds_nombre/"
os.makedirs(S, exist_ok=True)
URL = "https://registers.esma.europa.eu/solr/esma_registers_firds/select?"
for palabra in sys.argv[1:]:
    cache = S + palabra + ".json"
    if not os.path.exists(cache):
        q = urllib.parse.urlencode({"q": f"mic:XMAD AND gnr_full_name:*{palabra}*", "wt": "json", "rows": "50",
             "fl": "isin,gnr_full_name,gnr_cfi_code,mrkt_trdng_start_date,mrkt_trdng_trmination_date"})
        try:
            with urllib.request.urlopen(URL + q, timeout=45) as r:
                open(cache, "wb").write(r.read())
        except Exception as e:
            print(f"{palabra:18} ERROR {e}"); continue
        time.sleep(0.5)
    docs = json.load(open(cache))["response"]["docs"]
    acc = [d for d in docs if (d.get("gnr_cfi_code") or "").startswith("ES")]
    print(f"{palabra:18}", [(d["isin"], d["gnr_full_name"][:34], (d.get("mrkt_trdng_start_date") or "")[:10], (d.get("mrkt_trdng_trmination_date") or "")[:10]) for d in acc][:5])
