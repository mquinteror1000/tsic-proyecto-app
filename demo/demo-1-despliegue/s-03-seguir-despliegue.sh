#!/usr/bin/env bash
# Paso 3: sigue el cambio del paso 2 de punta a punta, sin intervenir:
#   PipelineRun de Tekton (pruebas, build, imágenes) -> commit en el repo GitOps ->
#   Argo CD sincroniza -> pods nuevos -> la tienda publica la versión nueva.
set -uo pipefail
source "$(dirname "$0")/config.sh"
read -r SHA INICIO VER < "$ESTADO_DEMO" 2>/dev/null || { error "no hay cambio registrado; corre ./s-02-cambiar-anuncio.sh"; exit 1; }
t() { echo "t+$(( $(date +%s) - INICIO ))s"; }

paso "1/4 Tekton: esperando la PipelineRun del commit ${SHA:0:7}"
pr=""
for _ in $(seq 1 60); do
  pr=$(k -n tekton-pipelines get pipelinerun -o jsonpath='{range .items[*]}{.metadata.name} {.spec.params[?(@.name=="git-revision")].value}{"\n"}{end}' | awk -v s="$SHA" '$2 == s {print $1}' | head -1)
  [ -n "$pr" ] && break; sleep 2
done
[ -n "$pr" ] || { error "no apareció la PipelineRun en 2 min (¿llegó el webhook? revisa GitHub → Settings → Webhooks)"; exit 1; }
ok "$(t) PipelineRun $pr creada por el webhook"

declare -A visto
while :; do
  while read -r tarea razon; do
    [ -z "$tarea" ] && continue
    if [ "${visto[$tarea]:-}" != "$razon" ]; then
      visto[$tarea]="$razon"
      case "$razon" in
        Succeeded) printf '  %s✔%s %-8s %s\n' "$V" "$X" "$(t)" "$tarea" ;;
        Running|Pending) printf '    %-8s %s… (%s)\n' "$(t)" "$tarea" "$razon" ;;
        ExceededNodeResources) printf '  %s…%s %-8s %s espera CPU/RAM libre en el nodo (normal)\n' "$A" "$X" "$(t)" "$tarea" ;;
        *) printf '  %s✘%s %-8s %s (%s)\n' "$R" "$X" "$(t)" "$tarea" "$razon" ;;
      esac
    fi
  done < <(k -n tekton-pipelines get taskrun -l "tekton.dev/pipelineRun=$pr" -o jsonpath='{range .items[*]}{.metadata.labels.tekton\.dev/pipelineTask} {.status.conditions[0].reason}{"\n"}{end}' 2>/dev/null)
  estado=$(k -n tekton-pipelines get pipelinerun "$pr" -o jsonpath='{.status.conditions[0].reason}')
  case "$estado" in
    Succeeded|Completed) ok "$(t) PipelineRun terminada: pruebas OK, imágenes publicadas y repo GitOps actualizado"; break ;;
    Failed|PipelineRunTimeout|Cancelled|CouldntGetPipeline)
      error "$(t) la PipelineRun falló ($estado). Si fue una prueba, el pipeline NO despliega nada (así debe ser)."
      echo "    Ver logs: ssh $SSH_K8S kubectl -n tekton-pipelines logs -l tekton.dev/pipelineRun=$pr --all-containers --tail=30"
      exit 1 ;;
  esac
  sleep 3
done

paso "2/4 Argo CD: sincronizando la imagen nueva"
while :; do
  img=$(sha_en_cluster)
  [ "$img" = "$SHA" ] && break
  [ $(( $(date +%s) - INICIO )) -gt 900 ] && { error "Argo CD no aplicó la imagen nueva"; exit 1; }
  sleep 2
done
ok "$(t) Argo CD aplicó tienda/frontend-deployment.yaml con tsic-frontend:${SHA:0:7}"

paso "3/4 Kubernetes: reemplazando los pods del frontend (sin cortar el servicio)"
while :; do
  r=$(k -n tienda get deploy frontend -o jsonpath='{.status.updatedReplicas} {.status.readyReplicas} {.status.replicas} {.spec.replicas}')
  read -r act listas total des <<<"$r"
  [ "${act:-0}" = "$des" ] && [ "${listas:-0}" = "$des" ] && [ "${total:-0}" = "$des" ] && break
  sleep 2
done
ok "$(t) $des pods nuevos listos"

paso "4/4 La tienda publica la versión $VER"
until en_tienda "$VER"; do
  [ $(( $(date +%s) - INICIO )) -gt 900 ] && { error "la tienda no muestra la versión $VER"; exit 1; }
  sleep 2
done
ok "$(t) $URL_TIENDA ya sirve la versión $VER"
echo
printf '  %sRecarga la tienda en el navegador (Ctrl+Shift+R): banner nuevo y "versión %s" en el pie.%s\n' "$N" "$VER" "$X"
echo "  Nadie corrió kubectl apply: todo salió del commit ${SHA:0:7}."
