#!/usr/bin/env bash
# Paso 5: espera a que la API deje de fallar y recuerda cuándo llega el "resuelto".
set -uo pipefail
source "$(dirname "$0")/config.sh"

paso "Esperando a que $SERVICIO deje de responder 500…"
esperar_normalidad 300 || { aviso "Sigue fallando: revisa que s-04 hizo push y el estado en Argo CD"; exit 1; }
cat <<EOF

  ${N}Qué mostrar ahora:${X}
   - Dashboard 2: el % de 5xx baja a 0 en ~2 min (la gráfica usa una ventana de 2 min)
   - Telegram: mensaje RESUELTO ~2-3 min después de esto
   - Ya puedes detener el tráfico (Ctrl+C en la terminal de s-01)
EOF
