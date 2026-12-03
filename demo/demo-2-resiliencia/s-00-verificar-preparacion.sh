#!/usr/bin/env bash
# Paso 0 (antes de presentar): revisa que todo esté listo para la Demo 2. No cambia nada.
set -uo pipefail
source "$(dirname "$0")/config.sh"
fallas=0
falla() { error "$*"; fallas=$((fallas + 1)); }

paso "Acceso a kubectl"
if k get ns "$NS" >/dev/null 2>&1; then
  [ "$KUBECTL_LOCAL" = 1 ] && ok "kubectl local" || ok "kubectl por SSH en $SSH_K8S"
else
  falla "no hay acceso a kubectl (ni local ni por ssh $SSH_K8S)"; exit 1
fi

paso "Base de datos"
listo=$(k -n "$NS" get pod "$POD_BD" -o jsonpath='{.status.containerStatuses[0].ready}' 2>/dev/null)
[ "$listo" = true ] && ok "$POD_BD Ready" || falla "$POD_BD no está Ready"
fase=$(k -n "$NS" get pvc "$PVC_BD" -o jsonpath='{.status.phase}' 2>/dev/null)
[ "$fase" = Bound ] && ok "PVC $PVC_BD Bound" || falla "PVC $PVC_BD en estado '$fase'"
n=$(sql "SELECT count(*) FROM pedidos" -tA 2>/dev/null | tr -d '[:space:]')
[[ "$n" =~ ^[0-9]+$ ]] && ok "la BD responde ($n pedidos guardados)" || falla "no se pudo consultar la BD"

paso "Argo CD"
malas=$(k -n argocd get applications -o jsonpath='{range .items[*]}{.metadata.name} {.status.sync.status} {.status.health.status}{"\n"}{end}' | grep -v "Synced Healthy")
[ -z "$malas" ] && ok "todas las Applications Synced/Healthy" || { falla "Applications con problemas:"; echo "$malas" | sed 's/^/      /'; }
app="cafetsic-$DEPLOY"
heal=$(k -n argocd get application "$app" -o jsonpath='{.spec.syncPolicy.automated.selfHeal}' 2>/dev/null)
[ "$heal" = true ] && ok "$app con selfHeal (revierte cambios manuales)" || falla "$app sin selfHeal"
deseadas=$(k -n "$NS" get deploy "$DEPLOY" -o jsonpath='{.spec.replicas}')
listas=$(k -n "$NS" get deploy "$DEPLOY" -o jsonpath='{.status.readyReplicas}')
[ "$deseadas" = "$listas" ] && ok "Deployment $DEPLOY: $listas/$deseadas réplicas listas" || falla "Deployment $DEPLOY: $listas/$deseadas réplicas listas"

paso "Tienda"
c=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL_TIENDA/api/catalogo/productos"); [ "$c" = 200 ] && ok "$URL_TIENDA responde" || falla "la API respondió $c"

paso "Resultado"
if [ "$fallas" = 0 ]; then ok "todo listo para la Demo 2"; else error "$fallas problema(s): corrígelos antes de presentar"; fi
exit "$fallas"
