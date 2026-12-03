# Configuración y funciones comunes de la Demo 3 (errores 5xx). Los scripts s-0X la cargan.
# Todo se puede cambiar con variables de entorno, p. ej.:  PORCENTAJE=30 ./s-02-provocar-falla.sh

DEMO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "$DEMO_DIR/../.." && pwd)"
# Por defecto el repo GitOps está junto al de la app (…/proyecto/tsic-proyecto-gitops)
GITOPS_DIR="${GITOPS_DIR:-$(cd "$APP_DIR/.." && pwd)/tsic-proyecto-gitops}"
SERVICIO="${SERVICIO:-svc-catalogo}"
PORCENTAJE="${PORCENTAJE:-50}"
URL_TIENDA="${URL_TIENDA:-https://cafetsic.com}"
RUTA_API="${RUTA_API:-/api/catalogo/productos}"
GRAFANA="${GRAFANA:-https://grafana.cafetsic.com}"
MANIFIESTO="$GITOPS_DIR/tienda/$SERVICIO.yaml"
VARIABLE="FALLA_5XX_PORCENTAJE"

if [ -t 1 ]; then V=$'\e[32m'; A=$'\e[33m'; R=$'\e[31m'; N=$'\e[1m'; X=$'\e[0m'; else V=; A=; R=; N=; X=; fi
paso()  { printf '\n%s▶ %s%s\n' "$N" "$*" "$X"; }
ok()    { printf '  %s✔%s %s\n' "$V" "$X" "$*"; }
aviso() { printf '  %s!%s %s\n' "$A" "$X" "$*"; }
error() { printf '  %s✘ %s%s\n' "$R" "$*" "$X" >&2; }
hora()  { date +%H:%M:%S; }

# Valor actual de FALLA_5XX_PORCENTAJE en el manifiesto del servicio (vacío si no se encuentra)
valor_actual() {
  grep -A1 "name: $VARIABLE" "$MANIFIESTO" | sed -n 's/.*value: "\([^"]*\)".*/\1/p'
}

# Cambia el valor con sed, hace commit y push al repo GitOps. Argo CD lo despliega solo.
#   actualizar_gitops <valor> <mensaje de commit>
actualizar_gitops() {
  local nuevo="$1" mensaje="$2" actual rama
  [ -f "$MANIFIESTO" ] || { error "No existe $MANIFIESTO (¿GITOPS_DIR correcto?)"; return 1; }
  cd "$GITOPS_DIR"
  rama=$(git rev-parse --abbrev-ref HEAD)
  [ "$rama" = main ] || { error "El repo GitOps está en la rama '$rama', debe estar en main"; return 1; }
  if [ -n "$(git status --porcelain)" ]; then
    error "El repo GitOps tiene cambios sin commit; revísalos antes de seguir:"; git status --short >&2; return 1
  fi
  git pull -q --rebase || { error "git pull falló (¿red o credenciales?)"; return 1; }
  actual=$(valor_actual)
  if [ "$actual" = "$nuevo" ]; then
    aviso "$SERVICIO ya tiene $VARIABLE=\"$nuevo\": no hay nada que cambiar"; return 0
  fi
  sed -i "/name: $VARIABLE/{n;s/value: \"[^\"]*\"/value: \"$nuevo\"/}" "$MANIFIESTO"
  [ "$(valor_actual)" = "$nuevo" ] || { error "sed no pudo cambiar el valor; se deshace"; git checkout -- "$MANIFIESTO"; return 1; }
  ok "tienda/$SERVICIO.yaml: $VARIABLE \"$actual\" → \"$nuevo\""
  git --no-pager diff -U0 "$MANIFIESTO" | grep -E '^[-+][^-+]' | sed 's/^/      /'
  git commit -q -m "$mensaje" "$MANIFIESTO"
  if ! git push -q origin main; then
    error "git push falló. El commit quedó local; reintenta con: (cd $GITOPS_DIR && git pull --rebase && git push)"; return 1
  fi
  ok "$(hora) push hecho: $(git log --oneline -1)"
  ok "Argo CD lo aplica en ~15 s y los pods se renuevan en ~1 min"
}

# Sondea la API pública cada segundo y espera a que se cumpla una condición.
#   esperar_errores    -> termina cuando hay >= 3 respuestas 5xx entre las últimas 20
#   esperar_normalidad -> termina tras 30 respuestas seguidas sin 5xx
_sondear() {
  local modo="$1" limite="${2:-300}" inicio ventana="" codigo t cinco seguidas=0
  inicio=$(date +%s)
  while :; do
    t=$(( $(date +%s) - inicio ))
    [ "$t" -ge "$limite" ] && { echo; aviso "pasaron ${limite}s sin cumplirse la condición"; return 1; }
    codigo=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL_TIENDA$RUTA_API")
    case "$codigo" in 5??) ventana="${ventana}X"; seguidas=0 ;; 2??) ventana="${ventana}."; seguidas=$((seguidas + 1)) ;; *) ventana="${ventana}?" ;; esac
    # (ojo: "${ventana: -20}" da cadena vacía si hay menos de 20 caracteres)
    [ "${#ventana}" -gt 20 ] && ventana="${ventana:$(( ${#ventana} - 20 ))}"
    cinco=$(tr -cd X <<<"$ventana" | wc -c)
    printf '\r  t+%3ss  últimas 20: %-20s  5xx=%2d ' "$t" "$ventana" "$cinco"
    if [ "$modo" = errores ] && [ "$cinco" -ge 3 ]; then echo; ok "$(hora) ya hay errores 5xx (t+${t}s)"; return 0; fi
    if [ "$modo" = normal ] && [ "$seguidas" -ge 30 ]; then echo; ok "$(hora) 30 respuestas seguidas sin error (t+${t}s)"; return 0; fi
    sleep 1
  done
}
esperar_errores()    { _sondear errores "${1:-300}"; }
esperar_normalidad() { _sondear normal "${1:-300}"; }
