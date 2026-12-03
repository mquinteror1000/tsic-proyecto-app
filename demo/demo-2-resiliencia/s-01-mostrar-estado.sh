#!/usr/bin/env bash
# Paso 1: muestra el estado de partida (y sirve también al final): volúmenes persistentes,
# pods de la tienda y Applications de Argo CD.
set -uo pipefail
source "$(dirname "$0")/config.sh"

paso "Volúmenes persistentes (todos deben estar Bound)"
kver get pvc -A -o custom-columns=NAMESPACE:.metadata.namespace,PVC:.metadata.name,ESTADO:.status.phase,TAMANO:.status.capacity.storage,STORAGECLASS:.spec.storageClassName
paso "Pods de la tienda"
kver -n "$NS" get pods -o custom-columns=POD:.metadata.name,ESTADO:.status.phase,NODO:.spec.nodeName,CREADO:.metadata.creationTimestamp
paso "Applications de Argo CD"
kver -n argocd get applications
