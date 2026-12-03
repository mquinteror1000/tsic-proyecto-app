#!/usr/bin/env bash
# Paso 1: lo que hay hoy en producción (abre también cafetsic.com en el navegador).
set -uo pipefail
source "$(dirname "$0")/config.sh"
cd "$APP_DIR"

paso "En el repo (frontend/src/app/core/anuncio.ts)"
echo "  anuncio: '$(valor ANUNCIO)'"
echo "  versión: $(valor VERSION_TIENDA)"

paso "En producción"
sha=$(sha_en_cluster)
echo "  imagen del frontend: tsic-frontend:${sha:0:7}  →  commit: $(git log -1 --format='%h %s' "$sha" 2>/dev/null || echo "$sha")"
en_tienda "$(valor VERSION_TIENDA)" && echo "  la tienda muestra la versión $(valor VERSION_TIENDA) (pie de página)"
echo
echo "  Abre $URL_TIENDA y fíjate en el banner superior y en la versión del pie de página."
