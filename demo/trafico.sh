#!/usr/bin/env bash
# Genera tráfico de "clientes" contra la API pública para la Demo 3 (observabilidad).
# La alerta Errores5xxAltos mide el % de 5xx sobre peticiones reales (sin /health ni /metrics),
# así que durante la demo necesita tráfico constante. Ctrl+C para detener.
#
#   ./demo/trafico.sh                         # svc-catalogo, 2 peticiones/s
#   ./demo/trafico.sh /api/catalogo/productos 0.25
set -u
RUTA="${1:-/api/catalogo/productos}"
PAUSA="${2:-0.5}"
URL="${CAFETSIC_URL:-https://cafetsic.com}${RUTA}"

ok=0; err=0; otros=0
trap 'echo; echo "Total: $ok OK, $err con 5xx, $otros otros"; exit 0' INT
echo "Tráfico a $URL cada ${PAUSA}s (Ctrl+C para detener)"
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
