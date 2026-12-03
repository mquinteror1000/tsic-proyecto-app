# Configuración y funciones comunes de la Demo 1 (despliegue automático). Los scripts s-0X la cargan.
# El despliegue NO usa kubectl: commit -> webhook -> Tekton -> repo GitOps -> Argo CD.
# kubectl solo se usa (por SSH en el control plane) para OBSERVAR el avance desde la terminal.

DEMO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "$DEMO_DIR/../.." && pwd)"
ARCHIVO="$APP_DIR/frontend/src/app/core/anuncio.ts"
URL_TIENDA="${URL_TIENDA:-https://cafetsic.com}"
SSH_K8S="${SSH_K8S:-root@pmaster}"
ESTADO_DEMO="${TMPDIR:-/tmp}/cafetsic-demo1"   # guarda el commit y la hora del último cambio

if [ -t 1 ]; then V=$'\e[32m'; A=$'\e[33m'; R=$'\e[31m'; C=$'\e[36m'; N=$'\e[1m'; X=$'\e[0m'; else V=; A=; R=; C=; N=; X=; fi
paso()  { printf '\n%s▶ %s%s\n' "$N" "$*" "$X"; }
ok()    { printf '  %s✔%s %s\n' "$V" "$X" "$*"; }
aviso() { printf '  %s!%s %s\n' "$A" "$X" "$*"; }
error() { printf '  %s✘ %s%s\n' "$R" "$*" "$X" >&2; }
hora()  { date +%H:%M:%S; }

if [ -z "${KUBECTL_LOCAL:-}" ]; then
  if command -v kubectl >/dev/null && timeout 5 kubectl get ns tienda >/dev/null 2>&1; then KUBECTL_LOCAL=1; else KUBECTL_LOCAL=0; fi
fi
k() {
  if [ "$KUBECTL_LOCAL" = 1 ]; then kubectl "$@"
  else ssh -o BatchMode=yes -o ConnectTimeout=8 "$SSH_K8S" "kubectl $(printf '%q ' "$@")"; fi
}

# valor ANUNCIO | VERSION_TIENDA  -> lo que dice frontend/src/app/core/anuncio.ts
valor() { sed -n "s/^export const $1 = '\(.*\)';\$/\1/p" "$ARCHIVO"; }

# Descarga el JavaScript que sirve hoy la tienda (para saber qué versión está publicada)
js_tienda() {
  local main
  main=$(curl -s -m 10 "$URL_TIENDA/" | grep -o 'main-[A-Za-z0-9]*\.js' | head -1)
  [ -n "$main" ] && curl -s -m 10 "$URL_TIENDA/$main"
}
# en_tienda "<texto>" -> éxito si la tienda publicada contiene ese texto entre comillas
en_tienda() { js_tienda | grep -qF "\"$1\""; }

# Commit (SHA completo) de la imagen del frontend que corre en el clúster
sha_en_cluster() {
  k -n tienda get deploy frontend -o jsonpath='{.spec.template.spec.containers[0].image}' | sed 's/.*://'
}
