# Demo 1 — Despliegue automático (4 min)

Un cambio visible en la tienda llega a producción **solo con un commit**:

```
s-02: sed + git push ─► webhook de GitHub ─► Tekton (pruebas, 4 imágenes, Docker Hub)
      ─► commit en tsic-proyecto-gitops ─► Argo CD sincroniza ─► pods nuevos ─► cafetsic.com
```

El cambio es el banner de la tienda y la versión del pie de página, que viven en
`frontend/src/app/core/anuncio.ts`. Nadie corre `kubectl apply`: `kubectl` solo se usa (por SSH)
para **observar** el avance desde la terminal.

Rúbrica: *"Cambio visible en la tienda (precio, banner, versión) → commit → PipelineRun en Tekton
→ Argo CD sincroniza → el cambio aparece sin tocar `kubectl`"*.

## Scripts

| Script | Qué hace |
|---|---|
| `s-00-verificar-preparacion.sh` | Repo en main y limpio, permiso de push, EventListener listo, última corrida, Argo CD Synced/Healthy, versión publicada. **No cambia nada.** |
| `s-01-mostrar-estado.sh` | Banner y versión en el repo, imagen (commit) que corre en producción |
| `s-02-cambiar-anuncio.sh "texto" [versión]` | Cambia el banner con `sed`, sube la versión (último número, o la dada), commit y push |
| `s-03-seguir-despliegue.sh` | Sigue el commit: PipelineRun y cada tarea → Argo CD → pods nuevos → la tienda sirve la versión nueva (con tiempos `t+Ns`) |
| `s-04-quitar-anuncio.sh` | Después de presentar: quita el banner con otro commit (en GitOps no se regresa a mano) |

El texto del anuncio admite acentos, signos y emojis, hasta 120 caracteres, pero no `' \ | &`.

## Lo importante: el pipeline tarda más que la demo

| Ensayo (2026-12-03) | Push → PipelineRun | Pruebas OK | Pipeline terminado | Argo CD + pods | Visible en la tienda |
|---|---|---|---|---|---|
| Clúster tranquilo | 2 s | 1 min | 5 min 24 s | +1 s | **5 min 28 s** |
| Tras reiniciar los workers (banner) | 3 s | 49 s | 2 min 57 s | +1 s | **2 min 59 s** |
| Tras reiniciar los workers (quitar banner) | 3 s | — | 2 min 40 s | +19 s | **2 min 59 s** |
| fed45 saturado | 4 s | 2 min 20 s | falló a los 11 min ¹ | — | — |

¹ Vitest no alcanzó a arrancar en 60 s; el pipeline ahora reintenta las pruebas una vez en ese
caso. Aun así falló **sin desplegar nada**: la tienda siguió con la versión anterior.

Con el clúster sano tarda ~3 min: **haz el push al empezar** y explica el flujo mientras `s-03`
va marcando las tareas. Si fed45 se ve lento (`s-00` o `uptime`), haz el push al terminar la demo
anterior. Si lleva muchas horas encendido y lento, reinicia los workers uno por uno antes de presentar. Dos
pipelines a la vez saturan fed45: **no hagas otro push al repo de la app** mientras uno corre.
Los commits con `[skip ci]` en el mensaje no disparan el pipeline.

## Guion

| Acción | Qué se ve |
|---|---|
| `./s-00-verificar-preparacion.sh` (antes de presentar) | Todo en ✔ |
| Navegador en cafetsic.com | Sin banner; pie: "versión 1.0.x" |
| `./s-02-cambiar-anuncio.sh "¡2x1 en lattes hoy! ☕"` | El diff (`-` / `+`) y el commit subido |
| `./s-03-seguir-despliegue.sh` | La PipelineRun creada por el webhook; pruebas y builds en paralelo; actualización del repo GitOps; Argo CD; pods |
| Mientras corre: GitHub → commit en `tsic-proyecto-gitops` hecho por Tekton | La línea `image: …:<sha>` cambiada por el pipeline |
| Mientras corre: Argo CD → `cafetsic-frontend` | La revisión nueva y el rolling update |
| Al terminar `s-03`: **Ctrl+Shift+R** en la tienda | Banner nuevo y "versión 1.0.y" en el pie |

Si una prueba falla, el pipeline se detiene y **no despliega nada**: también es una buena
demostración de la regla de negocio, porque la tienda queda intacta.

## Si algo sale mal

| Síntoma | Qué hacer |
|---|---|
| `s-03`: no aparece la PipelineRun en 2 min | GitHub → repo → Settings → Webhooks → Recent Deliveries (¿llegó al túnel?) |
| `s-03`: `… espera CPU/RAM libre en el nodo` | Normal: Tekton espera a que haya recursos; sigue solo |
| `s-03`: la PipelineRun falló | Ver logs: `ssh root@pmaster kubectl -n tekton-pipelines logs -l tekton.dev/pipelineRun=<pr> --all-containers --tail=30` |
| `s-02`: `git push falló` | Red: reintenta con `git pull --rebase && git push` y luego `s-03` |
| La tienda no cambia en el navegador | La caché: **Ctrl+Shift+R** (el `s-03` ya confirmó que el sitio sirve la versión nueva) |
