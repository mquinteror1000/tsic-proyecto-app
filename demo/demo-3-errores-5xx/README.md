# Demo 3 — Observabilidad: errores 5xx

Se provoca una falla **por GitOps** (un commit), se ve en Grafana, se sigue la petición fallida
del log a su traza, llega la alerta a Telegram, se corrige con otro commit y llega el "resuelto".

La falla la produce la variable `FALLA_5XX_PORCENTAJE` del servicio (por defecto `svc-catalogo`)
en el repo GitOps: ese % de las peticiones `/api/` responde 500. `/health` y `/metrics` nunca
fallan, así que el pod sigue *Ready* (no es una caída, son errores de aplicación).

## Scripts

| Script | Qué hace | Dónde |
|---|---|---|
| `s-00-verificar-preparacion.sh` | Revisa repo GitOps (main, limpio, push), que la falla esté apagada y que la tienda y Grafana respondan. **No cambia nada.** | antes de presentar |
| `s-01-generar-trafico.sh` | Tráfico constante a la API (`.` OK, `X` 5xx). Ctrl+C para detener. | **terminal 1**, toda la demo |
| `s-02-provocar-falla.sh [%]` | `sed` → `FALLA_5XX_PORCENTAJE: "50"`, commit y push al repo GitOps | terminal 2 |
| `s-03-esperar-errores.sh` | Espera a ver 5xx en la API y muestra qué abrir en Grafana | terminal 2 |
| `s-04-corregir-falla.sh` | `sed` → `"0"`, commit y push. **Botón de emergencia**: se puede correr siempre | terminal 2 |
| `s-05-esperar-recuperacion.sh` | Espera a que la API deje de fallar | terminal 2 |

Configuración en `config.sh` (se puede cambiar con variables de entorno):
`GITOPS_DIR` (por defecto el repo hermano `../tsic-proyecto-gitops`), `SERVICIO`, `PORCENTAJE`.

## Guion y tiempos (medidos en los ensayos del 2026-12-03)

| Tiempo | Acción | Qué se ve |
|---|---|---|
| antes | `./s-00-verificar-preparacion.sh` | todo en ✔ |
| **final de la Demo 2** | terminal 1: `./s-01-generar-trafico.sh` · terminal 2: `./s-02-provocar-falla.sh` | puntos `.` |
| +0:15 | Argo CD aplica el commit | app `cafetsic-svc-catalogo` *Progressing* |
| +1:00 | `./s-03-esperar-errores.sh` termina | `X` en la terminal 1; sube el % 5xx en el **dashboard 2** |
| +1:00 a +2:30 | Loki: `{namespace="tienda"} \|= "falla inyectada"` → log ERROR → **TraceID** → traza en Tempo con la excepción. Dashboard 4: *Trazas con errores* | |
| **+2:20 a +2:45** | | **alerta en Telegram** (critical, svc-catalogo) |
| ~+3:00 | `./s-04-corregir-falla.sh` | |
| s-04 + 1:30 | `./s-05-esperar-recuperacion.sh` termina | sin `X`; el % baja en ~2 min |
| **s-04 + 3:10** | | **"resuelto" en Telegram** |

El ciclo completo (~6½ min) no cabe en los 4 min de la Demo 3: por eso la falla se provoca al
final de la Demo 2, y el "resuelto" llega durante el cierre.

## Si algo sale mal

- **Cualquier duda → `./s-04-corregir-falla.sh`**: deja la falla apagada (si ya lo estaba, no hace nada).
- `git push` falló: el script dice el comando para reintentar (`git pull --rebase && git push`).
- "tiene cambios sin commit": alguien editó el repo GitOps a mano; `git -C ../../../tsic-proyecto-gitops status`.
- No aparecen errores en 5 min: revisar Argo CD (`argocd.cafetsic.com`, app `cafetsic-svc-catalogo`).
- La alerta no llega: necesita tráfico real; confirmar que la terminal 1 sigue imprimiendo.
