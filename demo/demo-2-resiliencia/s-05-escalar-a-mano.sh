#!/usr/bin/env bash
# Paso 5: "alguien" escala un Deployment a mano con kubectl. Argo CD detecta que el clúster ya
# no coincide con Git (OutOfSync) y, por selfHeal, lo regresa a las réplicas del repo GitOps.
#   ./s-05-escalar-a-mano.sh            # frontend a 5 réplicas
#   ./s-05-escalar-a-mano.sh 0          # o a 0 (la tienda se cae unos segundos y vuelve sola)
set -uo pipefail
source "$(dirname "$0")/config.sh"
REPLICAS_MANUAL="${1:-$REPLICAS_MANUAL}"
app="cafetsic-$DEPLOY"

git_replicas=$(k -n "$NS" get deploy "$DEPLOY" -o jsonpath='{.spec.replicas}')
paso "Estado según Git: $DEPLOY con $git_replicas réplicas"
[ "$REPLICAS_MANUAL" = "$git_replicas" ] && { error "elige un número distinto de $git_replicas"; exit 1; }

paso "Cambio manual (lo que NO se debe hacer en GitOps)"
inicio=$(date +%s)
kver -n "$NS" scale deploy "$DEPLOY" --replicas="$REPLICAS_MANUAL"

paso "Viendo cómo reacciona Argo CD…"
estado=""; visto_cambio=0
while :; do
  t=$(( $(date +%s) - inicio ))
  [ "$t" -gt 180 ] && { error "Argo CD no lo corrigió en 3 min"; exit 1; }
  r=$(k -n "$NS" get deploy "$DEPLOY" -o jsonpath='{.spec.replicas} {.status.replicas} {.status.readyReplicas}')
  s=$(k -n argocd get application "$app" -o jsonpath='{.status.sync.status}')
  read -r deseadas actuales listas <<<"$r"
  e="Argo=$s  réplicas deseadas=$deseadas  pods=${actuales:-0}  listos=${listas:-0}"
  [ "$e" != "$estado" ] && printf '  t+%3ss  %s\n' "$t" "$e"; estado="$e"
  [ "$deseadas" = "$REPLICAS_MANUAL" ] && visto_cambio=1
  if [ "$deseadas" = "$git_replicas" ] && [ "$s" = Synced ] && { [ "$visto_cambio" = 1 ] || [ "$t" -ge 5 ]; } && [ "${listas:-0}" = "$git_replicas" ] && [ "${actuales:-0}" = "$git_replicas" ]; then break; fi
  sleep 1
done
ok "$(hora) Argo CD regresó $DEPLOY a $git_replicas réplicas (como dice Git) en ${t}s"
echo "  En la interfaz de Argo CD (argocd.cafetsic.com → $app) se ve el evento de sincronización."
