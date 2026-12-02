#!/bin/bash
# Descarga los informes anuales de la CNMV en castellano y los pasa a texto.
D="$1"; cd "$D" || exit 1
while read ruta; do
  f="pdfs/$(basename "$ruta")"
  [ -s "$f" ] || curl -s -L --max-time 180 -o "$f" "https://www.cnmv.es$ruta"
  head -c 5 "$f" | grep -q "%PDF" || { echo "NO PDF: $ruta"; continue; }
  [ -s "${f%.*}.txt" ] || pdftotext -layout "$f" "${f%.*}.txt" 2>/dev/null
  printf '%-45s %8s KB  %6s líneas\n' "$(basename "$ruta")" "$(( $(stat -c %s "$f") / 1024 ))" "$(wc -l < "${f%.*}.txt")"
  sleep 1
done < es.txt
