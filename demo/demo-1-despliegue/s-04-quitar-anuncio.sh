#!/usr/bin/env bash
# Paso 4 (después de la presentación): quita el banner con otro commit (la versión vuelve a
# subir; en GitOps no se "regresa" el clúster a mano, se hace otro commit).
set -euo pipefail
exec "$(dirname "$0")/s-02-cambiar-anuncio.sh" "" "$@"
