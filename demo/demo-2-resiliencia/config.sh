# Configuración y funciones comunes de la Demo 2 (resiliencia). Los scripts s-0X la cargan.
# kubectl: si hay un kubeconfig local que funcione se usa directo; si no, por SSH en el
# control plane (SSH_K8S, por defecto root@pmaster).

DEMO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SSH_K8S="${SSH_K8S:-root@pmaster}"
NS="${NS:-tienda}"
POD_BD="${POD_BD:-postgres-0}"
PVC_BD="${PVC_BD:-pgdata-postgres-0}"
DEPLOY="${DEPLOY:-frontend}"          # Deployment que se escala a mano
REPLICAS_MANUAL="${REPLICAS_MANUAL:-5}"
URL_TIENDA="${URL_TIENDA:-https://cafetsic.com}"
ARCHIVO_PEDIDO="${TMPDIR:-/tmp}/cafetsic-demo2-pedido"

if [ -t 1 ]; then V=$'\e[32m'; A=$'\e[33m'; R=$'\e[31m'; C=$'\e[36m'; N=$'\e[1m'; X=$'\e[0m'; else V=; A=; R=; C=; N=; X=; fi
paso()  { printf '\n%s▶ %s%s\n' "$N" "$*" "$X"; }
ok()    { printf '  %s✔%s %s\n' "$V" "$X" "$*"; }
aviso() { printf '  %s!%s %s\n' "$A" "$X" "$*"; }
error() { printf '  %s✘ %s%s\n' "$R" "$*" "$X" >&2; }
hora()  { date +%H:%M:%S; }

if [ -z "${KUBECTL_LOCAL:-}" ]; then
  if command -v kubectl >/dev/null && timeout 5 kubectl get ns "$NS" >/dev/null 2>&1; then KUBECTL_LOCAL=1; else KUBECTL_LOCAL=0; fi
fi

# k <args de kubectl>: corre kubectl (local o por SSH) sin mostrar el comando
k() {
  if [ "$KUBECTL_LOCAL" = 1 ]; then kubectl "$@"
  else ssh -o BatchMode=yes -o ConnectTimeout=8 "$SSH_K8S" "kubectl $(printf '%q ' "$@")"; fi
}
# kver <args>: igual que k, pero primero muestra el comando (para que el público lo vea)
kver() { printf '  %s$ kubectl %s%s\n' "$C" "$*" "$X"; k "$@"; }

# sql "<consulta>" [opciones de psql]: corre la consulta dentro del pod de la BD. La consulta va
# por la entrada estandar (sin comillas anidadas por ssh/kubectl). Usuario y base salen de las
# variables del propio pod: aqui no se escribe ninguna credencial.
sql() {
  local consulta="$1"; shift
  printf '%s\n' "$consulta" | k -n "$NS" exec -i "$POD_BD" -- \
    sh -c 'psql -U "$POSTGRES_USER" -d "${POSTGRES_DB:-cafetsic}" -P pager=off -v ON_ERROR_STOP=1 "$@"' psql "$@"
}
