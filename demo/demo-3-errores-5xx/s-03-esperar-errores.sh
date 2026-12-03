#!/usr/bin/env bash
# Paso 3: espera a que la falla esté desplegada (aparecen 5xx en la API pública) y muestra
# dónde verla en Grafana. Uso: ./s-03-esperar-errores.sh
set -uo pipefail
source "$(dirname "$0")/config.sh"

paso "Esperando a que $SERVICIO empiece a responder 500…"
esperar_errores 300 || { aviso "¿Se hizo el push? Revisa Argo CD (app cafetsic-$SERVICIO)"; exit 1; }
cat <<EOF

  ${N}Qué mostrar ahora:${X}
   1. Dashboard 2 (Aplicación): % errores 5xx y "Errores 5xx por servicio"
        $GRAFANA/d/cafetsic-app?from=now-15m&to=now
   2. Logs ERROR en Loki (Explore → Loki), pega esta consulta:
        {namespace="tienda"} |= "falla inyectada"
      abre un log y haz clic en el enlace TraceID → traza en Tempo con el error
   3. Dashboard 4 (Trazas): "Trazas con errores" y el mapa (svc-catalogo en rojo)
        $GRAFANA/d/cafetsic-trazas?from=now-15m&to=now
   4. Telegram: alerta "Tasa de errores 5xx > 5%" (critical, $SERVICIO) ~1-2 min más

  Cuando quieras corregir:  ./s-04-corregir-falla.sh
EOF
