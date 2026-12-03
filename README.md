# cafetsic.com · Código de la aplicación

Cafetería en línea **cafetsic.com**: proyecto final de *Temas Selectos de Ingeniería en
Computación 2*. Este repositorio contiene el **código** (frontend y 3 microservicios) y el
**pipeline de Tekton** que lo construye. Los manifiestos que Argo CD despliega viven en el repo
[tsic-proyecto-gitops](https://github.com/mquinteror1000/tsic-proyecto-gitops).

> Tekton construye · Argo CD despliega · Prometheus vigila · Telegram avisa

Equipo: Alicia Aislinn González Nava (SRE/Observabilidad) · Miguel Alberto Bazán Silva
(Desarrollo/CI) · Martin Quintero Rubio (Plataforma/CD)

## Arquitectura

```mermaid
flowchart LR
    dev([Desarrollador]) -- git push --> app[(Repo app<br/>GitHub)]
    app -- webhook --> tk[Tekton<br/>clonar · compilar · construir]
    tk -- imagen tag = SHA --> dh[(Docker Hub)]
    tk -- nuevo tag --> gitops[(Repo GitOps)]
    gitops -- observa --> argo[Argo CD<br/>sync automático]

    subgraph k8s[Clúster Kubernetes]
        direction TB
        subgraph tienda[ns: tienda]
            fe[frontend<br/>Angular + nginx] --> cat[svc-catalogo]
            fe --> ped[svc-pedidos]
            fe --> lea[svc-lealtad]
            ped -- acreditar / canjear puntos --> lea
            cat & ped & lea --> db[(PostgreSQL<br/>StatefulSet + PVC)]
        end
        subgraph mon[ns: monitoring]
            prom[Prometheus] --> am[Alertmanager]
            graf[Grafana]
            loki[Loki]
            tempo[Tempo]
        end
        prom -. scrape /metrics .-> tienda
        tienda -. logs stdout · Alloy .-> loki
        tienda -. trazas OTLP .-> tempo
    end
    argo -- despliega --> tienda
    am -- alerta y resuelta --> tg([Telegram])
    user([Cliente]) -- https · túnel Cloudflare --> fe
```

## Microservicios

| Servicio | Imagen (Docker Hub) | Responsabilidad | Réplicas |
|---|---|---|---|
| `frontend` | `mquinteror1000/tsic-frontend` | Tienda en Angular 21 servida por nginx (+ sidecar `nginx-prometheus-exporter`) | 2 |
| `svc-catalogo` | `mquinteror1000/tsic-svc-catalogo` | Menú: productos, inventario, imágenes; administración para trabajadores | 2 |
| `svc-pedidos` | `mquinteror1000/tsic-svc-pedidos` | Pedidos (normal o con puntos), tablero de trabajadores, métrica de negocio | 2 |
| `svc-lealtad` | `mquinteror1000/tsic-svc-lealtad` | **Distintivo**: cuentas (JWT) y puntos (10 % de cada compra, 1 punto = $1) | 1 |

Todos los backend son Python 3.12 + Flask + gunicorn (2 workers) y exponen:

- `GET /health`: liveness y readiness probes.
- `GET /metrics`: formato Prometheus (`prometheus_client` en modo multiproceso).

### Endpoints principales

| Servicio | Rutas |
|---|---|
| svc-catalogo | `GET /api/catalogo/productos`, `GET /api/catalogo/productos/<id>/imagen`, `GET/POST/PUT/PATCH/DELETE /api/catalogo/admin/productos[/<id>]` (trabajador) |
| svc-pedidos | `POST /api/pedidos`, `POST /api/pedidos/con-puntos`, `GET /api/pedidos/mios`, `GET /api/pedidos/tablero` (trabajador), `PATCH /api/pedidos/<id>/estado` (trabajador) |
| svc-lealtad | `POST /api/auth/registro`, `POST /api/auth/login`, `GET /api/auth/yo`, `GET /api/lealtad/mis-puntos`; internos (no publicados en el Ingress): `POST /interno/lealtad/acreditar`, `POST /interno/lealtad/canjear` |

### Métricas

| Métrica | Tipo | Dónde |
|---|---|---|
| `http_requests_total{service,method,endpoint,status}` | Counter | los 3 backend |
| `http_request_duration_seconds{service,endpoint}` | Histogram | los 3 backend (latencia p95) |
| `cafetsic_pedidos_creados_total` | Counter | svc-pedidos (**métrica de negocio**: pedidos por minuto) |
| `cafetsic_ventas_pesos_total` | Counter | svc-pedidos |
| `cafetsic_pedidos_en_curso` | Gauge | svc-pedidos |
| `cafetsic_puntos_acreditados_total`, `cafetsic_puntos_canjeados_total`, `cafetsic_usuarios_registrados_total` | Counter | svc-lealtad |

### Logs y trazas

- Logs en **stdout, una línea JSON** por evento: `level`, `service`, `method`, `path`, `status`,
  `duration_ms`, `trace_id`, `span_id`. Los errores no controlados salen con `level: ERROR`.
- Trazas con **OpenTelemetry** (`telemetria.py`, idéntico en los 3 servicios): instrumenta Flask,
  psycopg2 (consultas a la BD) y requests (llamadas entre servicios), y exporta por **OTLP/HTTP**.
- Cambiar de Tempo a Jaeger u otro backend OTLP = cambiar solo `OTEL_EXPORTER_OTLP_ENDPOINT`.
- Interruptor: `OTEL_SDK_DISABLED=true` apaga las trazas sin afectar el servicio.

### Variables de entorno

| Variable | Origen en el clúster | Uso |
|---|---|---|
| `DB_HOST`, `DB_PORT`, `POSTGRES_DB` | ConfigMap `postgres-config` | conexión a la BD |
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | Secret `postgres-secret` | conexión a la BD |
| `JWT_SECRET`, `TRABAJADORES_PASSWORD` | Secret `cafetsic-auth-secret` | firma de sesiones; contraseña inicial de trabajadores |
| `LEALTAD_URL` | manifiesto de svc-pedidos | URL interna de svc-lealtad |
| `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_SERVICE_NAME`, `OTEL_SDK_DISABLED` | manifiestos | trazas |
| (frontend) `core/telemetria.ts` | código | trazas del navegador: cada llamada a `/api/` crea un span `frontend-web` y envía `traceparent`; exporta a `/otlp/v1/traces` (se apaga en localhost) |
| `FALLA_5XX_PORCENTAJE` | manifiestos | Demo 3: % de peticiones `/api/` que responden 500 (0 = apagado; `/health` y `/metrics` no fallan). Guion y scripts de la demo: `demo/demo-3-errores-5xx/` |

Los servicios crean y migran su esquema solos al arrancar (con un *advisory lock* de Postgres
para que varias réplicas no lo hagan a la vez).

## Estructura del repositorio

```text
tsic-proyecto-app/
├── frontend/        # Angular 21 · Containerfile.ci (usa el build de Tekton) · nginx.conf
├── svc-catalogo/    # app.py · telemetria.py · requirements.txt · Containerfile
├── svc-pedidos/
├── svc-lealtad/
├── tekton/          # Tasks, Pipeline, Triggers, RBAC, Ingress del webhook y pruner
└── README.md
```

## CI con Tekton

Cada `git push` a `main` dispara, por webhook de GitHub, este pipeline (`tsic-frontend-pipeline`):

```text
fetch-source ─┬─ build-frontend-app (npm ci · pruebas · build) ── build-frontend (kaniko) ──┐
              ├─ test-catalogo (pytest) ── build-catalogo (kaniko) ──────────────────────┤
              ├─ test-pedidos  (pytest) ── build-pedidos  (kaniko) ──────────────────────┤
              └─ test-lealtad  (pytest) ── build-lealtad  (kaniko) ──────────────────────┤
                                                                                         ▼
          update-gitops-frontend → update-gitops-catalogo → update-gitops-pedidos → update-gitops-lealtad
```

- **Pruebas primero**: pytest en cada backend (task `python-tests`) y vitest en el frontend
  (dentro de `npm-build`). Si una prueba falla, no se construye esa imagen y **no se despliega
  nada**: la actualización del repo GitOps espera a que pasen todas las pruebas (todo o nada).
- Las imágenes se publican en Docker Hub con **tag = SHA del commit**.
- `update-gitops-manifest` cambia **solo** la imagen de su servicio en el repo GitOps (no toca
  sidecars) y reintenta el push si otro paso escribió antes. Argo CD despliega el cambio.
- El frontend se compila con la task `npm-build` y kaniko solo copia el resultado
  (`Containerfile.ci`): compilar Angular dentro de kaniko saturaba los workers.
- Un CronJob (`pipelinerun-pruner`) conserva solo las últimas 10 corridas.
- El webhook entra por `https://webhook.cafetsic.com` (túnel de Cloudflare → ingress-nginx →
  EventListener `github-listener`).

| Archivo en `tekton/` | Contenido |
|---|---|
| `task-git-clone-simple.yaml` | clona el repo |
| `task-python-tests.yaml` | corre pytest de un backend |
| `task-npm-build.yaml` | instala dependencias, corre las pruebas y compila el frontend |
| `task-kaniko-build-subdir.yaml` | construye y publica una imagen |
| `task-update-gitops-manifest.yaml` | actualiza el tag en el repo GitOps |
| `pipeline.yaml` | el pipeline completo |
| `triggers.yaml` | TriggerBinding, TriggerTemplate y EventListener |
| `rbac.yaml` | ServiceAccounts y permisos |
| `webhook-ingress.yaml` | Ingress de `webhook.cafetsic.com` |
| `pipelinerun-pruner.yaml` | limpieza de corridas viejas |

### Reproducir la instalación de Tekton

Versiones: Tekton Pipelines **v0.65.2**, Tekton Triggers **v0.30.1** (probadas en Kubernetes v1.30.14).

```bash
# 1. Tekton Pipelines y Triggers (release YAML oficial, versión fija)
kubectl apply -f https://storage.googleapis.com/tekton-releases/pipeline/previous/v0.65.2/release.yaml
kubectl apply -f https://storage.googleapis.com/tekton-releases/triggers/previous/v0.30.1/release.yaml
kubectl apply -f https://storage.googleapis.com/tekton-releases/triggers/previous/v0.30.1/interceptors.yaml

# 2. Secrets (los valores reales NUNCA van a Git)
kubectl -n tekton-pipelines create secret docker-registry dockerhub-kaniko \
  --docker-server=https://index.docker.io/v1/ --docker-username='<USUARIO>' --docker-password='<TOKEN>'
kubectl -n tekton-pipelines create secret generic dockerhub-credentials --type=kubernetes.io/basic-auth \
  --from-literal=username='<USUARIO>' --from-literal=password='<TOKEN>'
kubectl -n tekton-pipelines create secret generic github-credentials --type=kubernetes.io/basic-auth \
  --from-literal=username='<USUARIO>' --from-literal=password='<TOKEN_GITHUB>'
kubectl -n tekton-pipelines annotate secret github-credentials tekton.dev/git-0=https://github.com
kubectl -n tekton-pipelines annotate secret dockerhub-credentials tekton.dev/docker-0=https://index.docker.io/v1/

# 3. Recursos de este repo
kubectl apply -f tekton/
```

Después, en GitHub: *Settings → Webhooks* del repo de la app → `https://webhook.cafetsic.com/`,
tipo `application/json`, evento *push*.

## Pruebas

| Dónde | Herramienta | Qué cubren |
|---|---|---|
| `svc-catalogo/tests/` | pytest | validación de productos, permisos de trabajador (JWT), `/health`, `/metrics` |
| `svc-pedidos/tests/` | pytest | carrito válido, **10 % en puntos**, inventario insuficiente, flujo de estados, permisos, métrica de negocio |
| `svc-lealtad/tests/` | pytest | registro, sesiones JWT (8 h, vencidas), freno a fuerza bruta, acreditar/canjear puntos |
| `frontend/src/app/app.spec.ts` | vitest | carrito (total y puntos), inventario, horario, íconos |

Las pruebas de backend no necesitan Postgres: `tests/conftest.py` usa una conexión de BD falsa.

```bash
cd svc-pedidos
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q

cd frontend && npm test -- --watch=false
```

## Desarrollo local

Requisitos: Podman (o Docker), Node 22+ para el frontend.

```bash
# BD local
podman run -d --name pg -p 5432:5432 -e POSTGRES_DB=cafetsic \
  -e POSTGRES_USER=cafetsic_user -e POSTGRES_PASSWORD=local postgres:15-alpine

# Un backend (repetir con svc-pedidos en 5102 y svc-lealtad en 5103)
cd svc-catalogo
podman build -t svc-catalogo -f Containerfile .
podman run --rm -p 5101:5000 -e DB_HOST=host.containers.internal -e POSTGRES_DB=cafetsic \
  -e POSTGRES_USER=cafetsic_user -e POSTGRES_PASSWORD=local -e JWT_SECRET=dev-secreto svc-catalogo

# Frontend con proxy hacia los backend locales
cd frontend && npm ci && npm run start:local
```

Detalles del frontend en [frontend/README.md](frontend/README.md).

## Reglas

- Ningún secreto en Git: solo nombres de Secrets.
- Todo cambio entra por Git: Tekton construye, Argo CD despliega. Nadie aplica manifiestos a mano.
