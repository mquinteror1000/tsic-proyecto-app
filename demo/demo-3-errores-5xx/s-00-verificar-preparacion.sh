#!/usr/bin/env bash
# Paso 0 (antes de presentar): revisa que todo esté listo para la Demo 3. No cambia nada.
set -uo pipefail
source "$(dirname "$0")/config.sh"
fallas=0
falla() { error "$*"; fallas=$((fallas + 1)); }

paso "Herramientas"
for c in git curl sed; do command -v "$c" >/dev/null && ok "$c" || falla "falta $c"; done

paso "Repo GitOps ($GITOPS_DIR)"
if [ -d "$GITOPS_DIR/.git" ]; then
  ok "existe"
  cd "$GITOPS_DIR"
  [ "$(git rev-parse --abbrev-ref HEAD)" = main ] && ok "rama main" || falla "no está en main"
  [ -z "$(git status --porcelain)" ] && ok "sin cambios pendientes" || falla "tiene cambios sin commit (git status)"
  if git fetch -q origin main 2>/dev/null; then
    ok "conexión con GitHub (fetch)"
    [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && ok "al día con origin/main" || aviso "no está al día: los scripts harán git pull --rebase"
    git push --dry-run -q origin HEAD:refs/heads/demo-prueba-permiso 2>/dev/null && ok "permiso de push (prueba en seco, no crea nada)" || falla "no se puede hacer push (credenciales/SSH)"
  else
    falla "no se pudo contactar GitHub"
  fi
  v=$(git show origin/main:"tienda/$SERVICIO.yaml" 2>/dev/null | grep -A1 "name: $VARIABLE" | sed -n 's/.*value: "\([^"]*\)".*/\1/p')
  [ "$v" = 0 ] && ok "$SERVICIO tiene $VARIABLE=\"0\" (falla apagada)" || falla "$SERVICIO tiene $VARIABLE=\"$v\" en GitHub; apágala con ./s-04-corregir-falla.sh"
else
  falla "no existe; clónalo o usa GITOPS_DIR=/ruta ./s-00-verificar-preparacion.sh"
fi

paso "Tienda ($URL_TIENDA$RUTA_API)"
malos=0; for i in $(seq 1 10); do c=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL_TIENDA$RUTA_API"); [ "${c:0:1}" = 2 ] || malos=$((malos + 1)); done
[ "$malos" = 0 ] && ok "10/10 respuestas correctas" || aviso "$malos de 10 respuestas no fueron 2xx"
c=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$GRAFANA/api/health"); [ "$c" = 200 ] && ok "Grafana responde" || aviso "Grafana respondió $c"

paso "Resultado"
if [ "$fallas" = 0 ]; then ok "todo listo para la Demo 3"; else error "$fallas problema(s): corrígelos antes de presentar"; fi
exit "$fallas"
