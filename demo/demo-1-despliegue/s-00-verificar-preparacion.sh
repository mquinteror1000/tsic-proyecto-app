#!/usr/bin/env bash
# Paso 0 (antes de presentar): revisa que todo esté listo para la Demo 1. No cambia nada.
set -uo pipefail
source "$(dirname "$0")/config.sh"
fallas=0
falla() { error "$*"; fallas=$((fallas + 1)); }

paso "Repo de la app ($APP_DIR)"
cd "$APP_DIR"
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] && ok "rama main" || falla "no está en main"
[ -z "$(git status --porcelain)" ] && ok "sin cambios pendientes" || falla "tiene cambios sin commit (git status)"
if git fetch -q origin main 2>/dev/null; then
  ok "conexión con GitHub"
  git push --dry-run -q origin HEAD:refs/heads/demo-prueba-permiso 2>/dev/null && ok "permiso de push (prueba en seco)" || falla "no se puede hacer push"
else falla "no se pudo contactar GitHub"; fi
[ -f "$ARCHIVO" ] && ok "anuncio: '$(valor ANUNCIO)'  versión: $(valor VERSION_TIENDA)" || falla "no existe $ARCHIVO"

paso "CI/CD"
if k get ns tienda >/dev/null 2>&1; then
  [ "$KUBECTL_LOCAL" = 1 ] && ok "kubectl local (solo para observar)" || ok "kubectl por SSH en $SSH_K8S (solo para observar)"
  el=$(k -n tekton-pipelines get pods -l eventlistener=github-listener -o jsonpath='{.items[0].status.containerStatuses[0].ready}')
  [ "$el" = true ] && ok "EventListener de Tekton (recibe el webhook de GitHub) listo" || falla "EventListener no está listo"
  ultima=$(k -n tekton-pipelines get pipelinerun --sort-by=.metadata.creationTimestamp -o jsonpath='{range .items[*]}{.metadata.name} {.status.conditions[0].reason}{"\n"}{end}' | tail -1)
  case "$ultima" in *Succeeded) ok "última PipelineRun: $ultima" ;; *Running) aviso "hay una PipelineRun corriendo: $ultima (espera a que termine)" ;; *Cancelled) aviso "última PipelineRun cancelada: $ultima (no impide la demo)" ;; *) falla "última PipelineRun: $ultima" ;; esac
  app=$(k -n argocd get application cafetsic-frontend -o jsonpath='{.status.sync.status} {.status.health.status}')
  [ "$app" = "Synced Healthy" ] && ok "Argo CD cafetsic-frontend Synced/Healthy" || falla "Argo CD cafetsic-frontend: $app"
  sha=$(sha_en_cluster)
  if git diff --quiet "$sha" origin/main -- frontend svc-catalogo svc-pedidos svc-lealtad 2>/dev/null; then
    ok "producción (${sha:0:7}) tiene el código al día"
  else
    aviso "producción corre ${sha:0:7} y hay cambios de código posteriores en main"
  fi
else
  falla "sin acceso a kubectl para observar (ssh $SSH_K8S)"
fi

paso "Tienda"
c=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL_TIENDA/"); [ "$c" = 200 ] && ok "$URL_TIENDA responde" || falla "la tienda respondió $c"
en_tienda "$(valor VERSION_TIENDA)" && ok "la tienda publica la versión $(valor VERSION_TIENDA)" || aviso "la tienda aún no publica la versión $(valor VERSION_TIENDA) del repo"

paso "Resultado"
if [ "$fallas" = 0 ]; then ok "todo listo para la Demo 1"; else error "$fallas problema(s): corrígelos antes de presentar"; fi
exit "$fallas"
