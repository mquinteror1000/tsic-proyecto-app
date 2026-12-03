#!/usr/bin/env bash
# Paso 3: borra el pod de Postgres. El StatefulSet crea otro con el MISMO nombre y lo conecta
# al MISMO PersistentVolumeClaim: los datos no se pierden. Mide cuánto tarda en volver.
set -uo pipefail
source "$(dirname "$0")/config.sh"

paso "Antes de borrar"
uid_antes=$(k -n "$NS" get pod "$POD_BD" -o jsonpath='{.metadata.uid}')
vol=$(k -n "$NS" get pvc "$PVC_BD" -o jsonpath='{.spec.volumeName}')
k -n "$NS" get pod "$POD_BD" -o wide
echo "  volumen de datos: $PVC_BD → $vol"

paso "Borrar el pod de la base de datos"
inicio=$(date +%s)
kver -n "$NS" delete pod "$POD_BD" --wait=false
echo

paso "Esperando al pod nuevo (lo crea el StatefulSet)…"
estado=""
while :; do
  t=$(( $(date +%s) - inicio ))
  [ "$t" -gt 300 ] && { error "pasaron 5 min y el pod no está listo"; exit 1; }
  linea=$(k -n "$NS" get pod "$POD_BD" -o jsonpath='{.metadata.uid} {.status.phase} {.status.containerStatuses[0].ready}' 2>/dev/null)
  read -r uid fase listo <<<"$linea"
  nuevo=$([ -n "$uid" ] && [ "$uid" != "$uid_antes" ] && echo nuevo || echo viejo)
  e="pod=$nuevo fase=${fase:-—} listo=${listo:-false}"
  [ "$e" != "$estado" ] && printf '  t+%3ss  %s\n' "$t" "$e"; estado="$e"
  [ "$nuevo" = nuevo ] && [ "$listo" = true ] && break
  sleep 1
done
ok "$(hora) $POD_BD de vuelta y listo en ${t}s"
vol2=$(k -n "$NS" get pvc "$PVC_BD" -o jsonpath='{.spec.volumeName}')
k -n "$NS" get pod "$POD_BD" -o wide
[ "$vol2" = "$vol" ] && ok "usa el mismo volumen: $vol" || aviso "el volumen cambió: $vol → $vol2"
echo
echo "  Siguiente: ./s-04-verificar-pedido.sh"
