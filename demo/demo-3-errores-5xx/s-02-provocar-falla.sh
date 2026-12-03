#!/usr/bin/env bash
# Paso 2: provoca errores 5xx por GitOps. Cambia FALLA_5XX_PORCENTAJE del servicio con sed,
# hace commit y push; Argo CD lo despliega. Uso: ./s-02-provocar-falla.sh [porcentaje]   (def. 50)
set -euo pipefail
source "$(dirname "$0")/config.sh"
PORCENTAJE="${1:-$PORCENTAJE}"
[[ "$PORCENTAJE" =~ ^[0-9]+$ ]] && [ "$PORCENTAJE" -ge 1 ] && [ "$PORCENTAJE" -le 100 ] || { error "porcentaje inválido: $PORCENTAJE (1-100)"; exit 1; }

paso "Provocar falla: $PORCENTAJE% de las peticiones /api/ de $SERVICIO responderán 500"
actualizar_gitops "$PORCENTAJE" "demo 3: provocar errores 5xx en $SERVICIO ($PORCENTAJE%)"
cat <<EOF

  Qué sigue:
    ./s-03-esperar-errores.sh       (avisa cuando ya hay 5xx; ~1 min)
    Alerta en Telegram: ~2-3 min después de este push
EOF
