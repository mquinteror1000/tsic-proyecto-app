# Demo 2 — Resiliencia (3 min)

Dos pruebas de que la plataforma se recupera sola:

1. **Datos persistentes**: se borra el pod de Postgres; el StatefulSet crea otro con el mismo
   nombre y el mismo PersistentVolumeClaim, y el pedido sigue existiendo.
2. **GitOps se autocorrige**: alguien escala un Deployment a mano con `kubectl`; Argo CD detecta
   que el clúster ya no coincide con Git y lo regresa (`selfHeal`).

Rúbrica: *"kubectl get pvc -A en Bound; borrar el pod de la BD y el pedido sigue existiendo"* y
*"Applications en Synced/Healthy; un cambio manual se revierte solo"*.

## Scripts

| Script | Qué hace |
|---|---|
| `s-00-verificar-preparacion.sh` | Revisa acceso a kubectl, BD Ready, PVC Bound, Argo CD Synced/Healthy con selfHeal y la tienda. **No cambia nada.** |
| `s-01-mostrar-estado.sh` | `kubectl get pvc -A`, pods de la tienda y Applications de Argo CD (al inicio y al final) |
| `s-02-anotar-pedido.sh [id]` | Muestra los últimos pedidos y anota el más reciente (o el id dado) |
| `s-03-borrar-pod-bd.sh` | `kubectl delete pod postgres-0` y cuenta los segundos hasta que el pod nuevo está listo; confirma que usa el mismo volumen |
| `s-04-verificar-pedido.sh` | Busca el pedido anotado en la BD (pod nuevo) y revisa que la tienda responda |
| `s-05-escalar-a-mano.sh [n]` | `kubectl scale deploy frontend --replicas=5` (o `n`) y muestra cómo Argo CD lo regresa a 2 |

`kubectl` se usa local si hay kubeconfig; si no, por SSH en `root@pmaster` (`SSH_K8S`).
Los comandos que importan al público se imprimen antes de ejecutarse (`$ kubectl …`).

## Guion (tiempos medidos en el ensayo del 2026-12-03)

| Acción | Qué se ve | Tiempo |
|---|---|---|
| Antes: `./s-00-verificar-preparacion.sh` y **hacer un pedido en la tienda** | todo en ✔ | |
| `./s-01-mostrar-estado.sh` | PVC **Bound**; apps **Synced/Healthy** | ~5 s |
| `./s-02-anotar-pedido.sh` | el pedido recién hecho (#id, nombre en el vaso, total) | ~3 s |
| `./s-03-borrar-pod-bd.sh` | pod viejo → nuevo Pending → Running → listo; **mismo volumen** | **14 s** |
| `./s-04-verificar-pedido.sh` | el pedido sigue ahí; (opcional) *Mis pedidos* en la tienda | ~3 s |
| Abrir Argo CD → app `cafetsic-frontend` (vista de árbol) **antes** del paso siguiente | | |
| `./s-05-escalar-a-mano.sh` | réplicas 5 → Argo **OutOfSync** → vuelve a 2 → **Synced** | **5 s** |
| `./s-01-mostrar-estado.sh` | todo como al principio | ~5 s |

Argo CD corrige tan rápido (5 s) que conviene tener su interfaz abierta en la app antes de
escalar: se ven aparecer los 3 pods extra y desaparecer. Con `./s-05-escalar-a-mano.sh 0` el
efecto es más dramático (la tienda se cae ~10 s y vuelve sola; medido: 11 s).

Mientras la BD se reinicia (~14 s) la tienda no puede leer el catálogo; es parte de la demo.
Al final de esta demo se arranca la Demo 3 (ver `../demo-3-errores-5xx/`).

## Si algo sale mal

- `s-03` dice que el pod no está listo en 5 min: `kubectl -n tienda describe pod postgres-0`
  (en el ensayo nunca tardó más de 15 s).
- Argo CD no revierte el escalado: revisar que la app tenga `selfHeal` (`s-00` lo comprueba).
- Sin acceso a kubectl: `ssh root@pmaster` debe funcionar sin contraseña (llave SSH).
