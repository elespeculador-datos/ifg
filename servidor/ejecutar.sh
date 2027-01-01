#!/usr/bin/env bash
# Ejecuta un colector en el servidor smpro-datos-1 con el código de main de GitHub.
#
#   servidor/ejecutar.sh <colector>      colector: cortos, cnmv, accionistas, letras, bonos, estres y los que sigan la convención
#
# Qué hace, en orden:
#   1. carga el entorno (/etc/smpro/entorno o $SMPRO_ENTORNO): ESPEC_DATOS_DIR, ESPEC_DATOS_BASE, GH_TOKEN
#      y, si el servidor usa un entorno virtual, SMPRO_PYTHON (el intérprete de ese entorno);
#   2. trae el código: si existe el fichero del commit de producción (/etc/smpro/commit-produccion o
#      $SMPRO_COMMIT_PRODUCCION), ejecuta ese commit, que tiene que estar en main; si no existe, trae main con avance
#      rápido, como siempre (si el servidor tuviera commits propios, avisa y sigue con lo que hay);
#   3. ejecuta el colector escribiendo en $ESPEC_DATOS_DIR/<colector>, fuera del git;
#   4. deja el estado de la pasada en $ESPEC_DATOS_DIR/estado/<colector>.json (público, para el Mapa de sistemas),
#      con el número de avisos que la pasada ha escrito en el registro;
#   5. si falla, abre o comenta la incidencia <colector>-fallido en GitHub (servidor/avisar.sh); si va bien, la cierra.
# El registro de cada pasada queda en $ESPEC_DATOS_DIR/registro/<colector>-AAAA-MM-DD.log.
set -u
COLECTOR="${1:?Uso: servidor/ejecutar.sh <colector>}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENTORNO="${SMPRO_ENTORNO:-/etc/smpro/entorno}"
if [ -f "$ENTORNO" ]; then set -a; . "$ENTORNO"; set +a; fi
: "${ESPEC_DATOS_DIR:?Falta ESPEC_DATOS_DIR en $ENTORNO}"
: "${ESPEC_DATOS_BASE:?Falta ESPEC_DATOS_BASE en $ENTORNO}"
export ESPEC_DATOS_DIR ESPEC_DATOS_BASE
PYTHON="${SMPRO_PYTHON:-python3}"
mkdir -p "$ESPEC_DATOS_DIR/registro" "$ESPEC_DATOS_DIR/estado"
REGISTRO="$ESPEC_DATOS_DIR/registro/$COLECTOR-$(date -u +%F).log"
# Dónde empieza esta pasada en el registro del día, para contar solo sus avisos.
DESDE="$(wc -c 2>/dev/null <"$REGISTRO" || echo 0)"; DESDE="${DESDE//[^0-9]/}"; DESDE="${DESDE:-0}"
exec >>"$REGISTRO" 2>&1
echo "== $(date -u +'%F %T') UTC · $COLECTOR · inicio"
INICIO_ISO="$(date -u +'%FT%TZ')"

# Una pasada a la vez por colector (22/11/2026): si la anterior sigue en marcha (relleno de la CNMV, muchos PDF),
# esta se salta sin tocar nada. Dos pasadas a la vez leerían el mismo CSV y la última en escribir borraría lo
# que añadió la otra. Sin flock en el sistema, se sigue como antes.
if command -v flock >/dev/null 2>&1; then
  exec 9>"${TMPDIR:-/tmp}/smpro-$COLECTOR.lock"
  if ! flock -n 9; then
    echo "== $(date -u +'%F %T') UTC · $COLECTOR · la pasada anterior sigue en marcha: esta se salta"
    exit 0
  fi
fi

# estado <resultado> <codigo>: escribe $ESPEC_DATOS_DIR/estado/<colector>.json de forma atómica (sin rutas ni texto del registro).
# «avisos» es cuántas líneas de aviso ha dejado esta pasada en el registro (las que empiezan por «::warning::» o por
# «AVISO»): solo el número, nunca el texto. Una pasada puede terminar bien y estar usando un respaldo; hasta el
# 29/12/2026 eso solo se veía leyendo el registro en el servidor (así pasó un mes el IPC armonizado por IPC en ahorro).
estado() {
  local tmp="$ESPEC_DATOS_DIR/estado/.$COLECTOR.json.tmp" avisos
  avisos="$(tail -c "+$((DESDE + 1))" "$REGISTRO" 2>/dev/null | grep -c -E '^(::warning::|AVISO)')"
  [[ "$avisos" =~ ^[0-9]+$ ]] || avisos=0
  printf '{"colector":"%s","inicio":"%s","fin":"%s","resultado":"%s","codigo":%s,"commit":"%s","avisos":%s}\n' \
    "$COLECTOR" "$INICIO_ISO" "$(date -u +'%FT%TZ')" "$1" "$2" "$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo desconocido)" "$avisos" >"$tmp" \
    && mv -f "$tmp" "$ESPEC_DATOS_DIR/estado/$COLECTOR.json"
}

cd "$REPO" || exit 2
# Commit de producción (decisión del 08/12/2026): Tecnología escribe en este fichero el commit que debe ejecutarse, y
# fusionar en main deja de ser desplegar. Sin el fichero, todo sigue como antes (main en cada pasada).
FIJADO="${SMPRO_COMMIT_PRODUCCION:-/etc/smpro/commit-produccion}"
if [ -s "$FIJADO" ]; then
  OBJETIVO="$(tr -d '[:space:]' < "$FIJADO")"
  MOTIVO=""
  if ! [[ "$OBJETIVO" =~ ^[0-9a-f]{7,40}$ ]]; then
    MOTIVO="el contenido de $FIJADO no es un hash de commit"
  elif ! git fetch --quiet origin main; then
    MOTIVO="git fetch ha fallado"
  elif ! git cat-file -e "$OBJETIVO^{commit}" 2>/dev/null; then
    MOTIVO="el commit $OBJETIVO no existe en el repositorio"
  elif ! git merge-base --is-ancestor "$OBJETIVO" origin/main; then
    MOTIVO="el commit $OBJETIVO no está en main"
  elif ! git show "$OBJETIVO:servidor/ejecutar.sh" 2>/dev/null | grep -q 'SMPRO_COMMIT_PRODUCCION'; then
    # Un commit anterior a esta lógica trae un ejecutar.sh que no conoce el fichero: correría una pasada con él y la
    # siguiente volvería sola a la punta de main. El primero que se puede fijar es b4c58bf (27/12/2026).
    MOTIVO="el commit $OBJETIVO es anterior al commit de producción fijado (su ejecutar.sh no conoce este fichero); el primero que vale es b4c58bf"
  elif [ "$(git rev-parse HEAD)" != "$(git rev-parse "$OBJETIVO^{commit}")" ] && ! git checkout --quiet --detach "$OBJETIVO"; then
    MOTIVO="git checkout del commit $OBJETIVO ha fallado"
  fi
  if [ -n "$MOTIVO" ]; then
    echo "AVISO  commit de producción: $MOTIVO. Se ejecuta el código actual."
    "$REPO/servidor/avisar.sh" "$COLECTOR" abrir "Commit de producción: $MOTIVO. Código ejecutado: $(git rev-parse --short HEAD)." || true
  else
    echo "commit de producción fijado en $FIJADO"
  fi
else
  # Si una pasada anterior dejó el checkout fijado en un commit (HEAD separado), se vuelve a main antes de traerlo.
  if ! git symbolic-ref -q HEAD >/dev/null; then git checkout --quiet main || true; fi
  if ! git pull --ff-only --quiet origin main; then
    echo "AVISO  git pull --ff-only ha fallado: el servidor no está en main limpio. Se ejecuta el código actual."
    "$REPO/servidor/avisar.sh" "$COLECTOR" abrir "git pull --ff-only ha fallado en el servidor: hay commits locales o conflicto. Código ejecutado: $(git rev-parse --short HEAD)." || true
  fi
fi
echo "código: $(git rev-parse --short HEAD) ($(git log -1 --format=%cd --date=short)) · intérprete: $PYTHON"

# Convención: el colector <nombre> vive en <nombre>/<nombre>.py y admite --salida (letras, bonos,
# estres y los que vengan). Las excepciones van explícitas.
case "$COLECTOR" in
  cortos)      ORDEN=("$PYTHON" cortos/rastreador.py) ;;
  cnmv)        ORDEN=("$PYTHON" cnmv/comunicados.py) ;;
  cnmv_pagos)  ORDEN=("$PYTHON" cnmv/relleno_pagos.py) ;;   # relleno de madrugada solo para pagos (09/12/2026): escribe en la caché, nada servido
  accionistas) ORDEN=("$PYTHON" accionistas/duenos.py --salida "$ESPEC_DATOS_DIR/accionistas") ;;
  opas|dividendos|ibex) echo "ERROR  $COLECTOR lee la API de BME sin licencia: no se ejecuta (P3 del catálogo)."; estado rechazado 3; exit 3 ;;
  *)
    if [ -f "$COLECTOR/$COLECTOR.py" ]; then
      ORDEN=("$PYTHON" "$COLECTOR/$COLECTOR.py" --salida "$ESPEC_DATOS_DIR/$COLECTOR")
    else
      echo "ERROR  colector desconocido: $COLECTOR (no existe $COLECTOR/$COLECTOR.py)"; estado desconocido 2; exit 2
    fi ;;
esac

if "${ORDEN[@]}"; then
  echo "== $(date -u +'%F %T') UTC · $COLECTOR · correcto"
  estado correcto 0
  "$REPO/servidor/avisar.sh" "$COLECTOR" cerrar "Pasada correcta el $(date -u +%F) a las $(date -u +%H:%M) UTC." || true
  # Escritura directa en la página de WordPress (sustituye al escenario DIARIO de Make). Apagada salvo ESPEC_WP_ESCRIBIR=1
  # con usuario y contraseña de aplicación en el entorno; nunca cambia el resultado de la pasada del colector.
  if [ -f "$REPO/servidor/escribir_wp.py" ]; then
    "$PYTHON" "$REPO/servidor/escribir_wp.py" "$COLECTOR"; WEB=$?
    case "$WEB" in
      0)  "$REPO/servidor/avisar.sh" "$COLECTOR-web" cerrar "Página de $COLECTOR al día el $(date -u +%F) a las $(date -u +%H:%M) UTC." || true ;;
      10) : ;;
      *)  "$REPO/servidor/avisar.sh" "$COLECTOR-web" abrir "No se ha podido escribir la página de $COLECTOR en WordPress el $(date -u +%F) a las $(date -u +%H:%M) UTC (código $WEB). La página sigue como estaba. Últimas líneas del registro $REGISTRO:
$(tail -n 8 "$REGISTRO" | sed 's/^/    /')" || true ;;
    esac
  fi
  exit 0
else
  CODIGO=$?
  echo "== $(date -u +'%F %T') UTC · $COLECTOR · FALLO (código $CODIGO)"
  estado fallo "$CODIGO"
  "$REPO/servidor/avisar.sh" "$COLECTOR" abrir "La pasada del $(date -u +%F) a las $(date -u +%H:%M) UTC ha fallado (código $CODIGO). Últimas líneas del registro $REGISTRO:
$(tail -n 15 "$REGISTRO" | sed 's/^/    /')" || true
  exit "$CODIGO"
fi
