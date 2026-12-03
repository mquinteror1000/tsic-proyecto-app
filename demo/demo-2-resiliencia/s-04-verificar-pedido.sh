#!/usr/bin/env bash
# Paso 4: el pedido anotado en el paso 2 sigue en la base de datos después de borrar su pod.
set -uo pipefail
source "$(dirname "$0")/config.sh"

id="${1:-$(cat "$ARCHIVO_PEDIDO" 2>/dev/null)}"
[[ "$id" =~ ^[0-9]+$ ]] || { error "no hay pedido anotado; corre ./s-02-anotar-pedido.sh"; exit 1; }

paso "Buscando el pedido #$id en el pod nuevo de Postgres"
k -n "$NS" get pod "$POD_BD" -o custom-columns=POD:.metadata.name,CREADO:.metadata.creationTimestamp,NODO:.spec.nodeName
fila=$(sql "SELECT count(*) FROM pedidos WHERE id = $id" -tA 2>/dev/null | tr -d '[:space:]')
sql "SELECT p.id, p.nombre_vaso, p.total, p.estado, (p.creado_en AT TIME ZONE 'America/Mexico_City')::timestamp(0) AS creado, count(i.*) AS productos FROM pedidos p LEFT JOIN pedido_items i ON i.pedido_id = p.id WHERE p.id = $id GROUP BY p.id"
if [ "$fila" = 1 ]; then ok "el pedido #$id sigue existiendo: los datos viven en el PVC, no en el pod"
else error "no se encontró el pedido #$id"; exit 1; fi

c=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL_TIENDA/api/catalogo/productos")
[ "$c" = 200 ] && ok "la tienda vuelve a responder ($URL_TIENDA)" || aviso "la API respondió $c (puede tardar unos segundos en reconectar)"
echo "  También se puede ver en la tienda: Mis pedidos (con la cuenta que hizo el pedido)"
