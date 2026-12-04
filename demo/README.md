# Demos de la presentación

Cada demo tiene su carpeta con scripts numerados (`s-00`, `s-01`, …) que se corren en orden y
un `README.md` con el guion, los tiempos medidos y qué hacer si algo sale mal. El `s-00` de
cada carpeta solo revisa que todo esté listo: córrelo antes de presentar.

| Demo | Carpeta | Duración |
|---|---|---|
| 1. Despliegue: cambio de banner → commit → Tekton → Argo CD → visible en la tienda | [`demo-1-despliegue/`](demo-1-despliegue/) | 4 min (el pipeline tarda ~3 min) |
| 2. Resiliencia: borrar el pod de la BD; escalar a mano y que Argo CD lo corrija | [`demo-2-resiliencia/`](demo-2-resiliencia/) | 3 min |
| 3. Observabilidad: errores 5xx → Grafana → log → traza → Telegram → resuelto | [`demo-3-errores-5xx/`](demo-3-errores-5xx/) | 4 min |
