#!/usr/bin/env bash
# Paso 2: elige el pedido que vamos a "salvar". Haz antes un pedido en la tienda; el script
# muestra los últimos y anota el más reciente (o el id que le pases).
#   ./s-02-anotar-pedido.sh        # el último pedido
#   ./s-02-anotar-pedido.sh 123    # un pedido concreto
set -uo pipefail
source "$(dirname "$0")/config.sh"

paso "Últimos pedidos guardados en Postgres"
sql "SELECT id, nombre_vaso, total, estado, (creado_en AT TIME ZONE 'America/Mexico_City')::timestamp(0) AS creado FROM pedidos ORDER BY id DESC LIMIT 5" || { error "no se pudo consultar la BD"; exit 1; }
id="${1:-$(sql "SELECT max(id) FROM pedidos" -tA | tr -d '[:space:]')}"
[[ "$id" =~ ^[0-9]+$ ]] || { error "no hay pedidos; haz uno en la tienda primero"; exit 1; }
echo "$id" > "$ARCHIVO_PEDIDO"
ok "pedido anotado: #$id   (después de borrar el pod lo buscaremos con ./s-04-verificar-pedido.sh)"
