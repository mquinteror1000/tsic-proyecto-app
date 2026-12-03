#!/usr/bin/env bash
# Paso 4: corrige la falla por GitOps (FALLA_5XX_PORCENTAJE="0", commit y push).
# También sirve como "botón de emergencia": se puede correr las veces que sea, no rompe nada.
set -euo pipefail
source "$(dirname "$0")/config.sh"

paso "Corregir falla: $SERVICIO vuelve a $VARIABLE=\"0\""
actualizar_gitops 0 "demo 3: corregir errores 5xx en $SERVICIO"
cat <<EOF

  Qué sigue:
    ./s-05-esperar-recuperacion.sh  (avisa cuando la API ya no falla; ~1 min)
    Mensaje de RESUELTO en Telegram: ~3-4 min después de este push
EOF
