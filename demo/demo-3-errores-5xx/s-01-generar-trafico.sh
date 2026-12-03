#!/usr/bin/env bash
# Paso 1: tráfico constante de "clientes" contra la API pública. Déjalo corriendo en su propia
# terminal durante toda la demo: la alerta Errores5xxAltos mide el % de 5xx sobre peticiones
# reales (sin /health ni /metrics), y sin tráfico no hay nada que medir. Ctrl+C para detener.
#   ./s-01-generar-trafico.sh                 # 2 peticiones/s a svc-catalogo
#   ./s-01-generar-trafico.sh /api/catalogo/productos 0.25
set -u
source "$(dirname "$0")/config.sh"
RUTA="${1:-$RUTA_API}"
PAUSA="${2:-0.5}"
URL="$URL_TIENDA$RUTA"

ok=0; err=0; otros=0
trap 'echo; echo "Total: $ok OK, $err con 5xx, $otros otros"; exit 0' INT
echo "Tráfico a $URL cada ${PAUSA}s (Ctrl+C para detener)   . = OK   X = error 5xx   ? = otro"
while true; do
  codigo=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL")
  case "$codigo" in
    2??) ok=$((ok + 1)); marca="." ;;
    5??) err=$((err + 1)); marca="X" ;;
    *)   otros=$((otros + 1)); marca="?" ;;
  esac
  printf '%s' "$marca"
  total=$((ok + err + otros))
  if (( total % 40 == 0 )); then
    printf '  %s  OK=%d  5xx=%d (%d%%)\n' "$(date +%T)" "$ok" "$err" $((err * 100 / total))
  fi
  sleep "$PAUSA"
done
