#!/usr/bin/env bash
# Pruebas de servidor/ejecutar.sh: el commit de producción fijado (decisión del 08/12/2026) y el modo de siempre.
#
#   bash servidor/pruebas_ejecutar.sh
#
# Monta en una carpeta temporal un repositorio «origen» con un colector de prueba (demo/demo.py escribe su versión),
# lo clona como haría el servidor y ejecuta ejecutar.sh con un entorno propio (sin GH_TOKEN: los avisos van al registro).
set -u
# Nunca hablar con GitHub desde las pruebas: sin token y con un repositorio inexistente, avisar.sh solo escribe en el
# registro. (El 21/12/2026 una primera versión heredó el token de la sesión y abrió incidencias «demo» de verdad.)
unset GH_TOKEN GITHUB_TOKEN
export ESPEC_REPO_GH=prueba/no-existe
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
N=0; FALLOS=0
ok() { N=$((N+1)); if eval "$1"; then :; else FALLOS=$((FALLOS+1)); echo "FALLA: $2"; fi; }

export GIT_AUTHOR_NAME=prueba GIT_AUTHOR_EMAIL=p@p GIT_COMMITTER_NAME=prueba GIT_COMMITTER_EMAIL=p@p
git init -q -b main "$T/trabajo"
mkdir -p "$T/trabajo/servidor" "$T/trabajo/demo"
cp "$AQUI/ejecutar.sh" "$AQUI/avisar.sh" "$T/trabajo/servidor/"
version() {  # version <n>: commit en el que demo.py escribe «v<n>»
  cat > "$T/trabajo/demo/demo.py" <<EOF
import sys, pathlib
salida = pathlib.Path(sys.argv[sys.argv.index("--salida") + 1]); salida.mkdir(parents=True, exist_ok=True)
(salida / "version.txt").write_text("v$1")
EOF
  git -C "$T/trabajo" add -A && git -C "$T/trabajo" commit -q -m "v$1" && git -C "$T/trabajo" rev-parse HEAD
}
V1="$(version 1)"; V2="$(version 2)"
git clone -q --bare "$T/trabajo" "$T/origen.git"
git -C "$T/trabajo" remote add origin "$T/origen.git"
git clone -q "$T/origen.git" "$T/servidor"

DATOS="$T/datos"; FIJ="$T/commit-produccion"
cat > "$T/entorno" <<EOF
GH_TOKEN=
ESPEC_DATOS_DIR=$DATOS
ESPEC_DATOS_BASE=https://datos.ejemplo/
SMPRO_COMMIT_PRODUCCION=$FIJ
EOF
pasar() { SMPRO_ENTORNO="$T/entorno" bash "$T/servidor/servidor/ejecutar.sh" demo; }
leida() { cat "$DATOS/demo/version.txt"; }
registro() { cat "$DATOS"/registro/demo-*.log; }

# 1. Sin fichero: main de siempre, con avance rápido
pasar; ok '[ "$(leida)" = v2 ]' "sin fichero ejecuta main (v2)"
V3="$(version 3)"; git -C "$T/trabajo" push -q origin main
pasar; ok '[ "$(leida)" = v3 ]' "sin fichero trae lo nuevo de main (v3)"

# 2. Con fichero: el commit fijado, aunque main vaya por delante
echo "$V1" > "$FIJ"
pasar; ok '[ "$(leida)" = v1 ]' "con fichero ejecuta el commit fijado (v1)"
ok '[ "$(git -C "$T/servidor" rev-parse HEAD)" = "$V1" ]' "el checkout queda en el commit fijado"
ok 'grep -q "\"commit\":\"${V1:0:7}\"" "$DATOS/estado/demo.json"' "estado/demo.json lleva el commit fijado"
V4="$(version 4)"; git -C "$T/trabajo" push -q origin main
pasar; ok '[ "$(leida)" = v1 ]' "una fusión en main no cambia lo que se ejecuta"
printf '  %s\n\n' "${V3:0:12}" > "$FIJ"
pasar; ok '[ "$(leida)" = v3 ]' "hash corto con espacios: pasa al commit nuevo (v3)"

# 3. Fichero incorrecto: no cambia nada y avisa
echo "no-es-un-hash" > "$FIJ"
pasar; ok '[ "$(leida)" = v3 ]' "contenido inválido: sigue con el código actual"
ok 'registro | grep -q "no es un hash de commit"' "contenido inválido: aviso en el registro"
ok 'registro | grep -q "AVISO  sin GH_TOKEN"' "las pruebas no abren incidencias en GitHub"
git -C "$T/trabajo" checkout -q -b otra && FUERA="$(version 9)" && git -C "$T/trabajo" push -q origin otra && git -C "$T/trabajo" checkout -q main
git -C "$T/servidor" fetch -q origin otra   # el commit está en el clon, pero no en main
echo "$FUERA" > "$FIJ"
pasar; ok '[ "$(leida)" = v3 ]' "commit fuera de main: no se ejecuta"
ok 'registro | grep -q "no está en main"' "commit fuera de main: aviso en el registro"
echo "0123456789abcdef0123456789abcdef01234567" > "$FIJ"
pasar; ok '[ "$(leida)" = v3 ]' "commit inexistente: sigue con el código actual"
ok 'registro | grep -q "no existe en el repositorio"' "commit inexistente: aviso en el registro"

# 4. Se borra el fichero: vuelve a main y lo trae
rm -f "$FIJ"
pasar; ok '[ "$(leida)" = v4 ]' "sin fichero otra vez: vuelve a main (v4)"
ok 'git -C "$T/servidor" symbolic-ref -q HEAD >/dev/null' "el checkout vuelve a la rama main"
: > "$FIJ"
V5="$(version 5)"; git -C "$T/trabajo" push -q origin main
pasar; ok '[ "$(leida)" = v5 ]' "fichero vacío = sin fichero (v5)"

echo "$((N - FALLOS))/$N comprobaciones correctas"
[ "$FALLOS" -eq 0 ]
