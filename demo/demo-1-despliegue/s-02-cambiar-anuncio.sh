#!/usr/bin/env bash
# Paso 2: cambia el banner de la tienda (y sube la versión) con sed, hace commit y push.
# El push dispara el webhook de GitHub -> Tekton. No se toca kubectl.
#   ./s-02-cambiar-anuncio.sh "¡2x1 en lattes hoy!"          # versión: sube el último número
#   ./s-02-cambiar-anuncio.sh "¡2x1 en lattes hoy!" 2.0.0    # versión elegida
#   ./s-02-cambiar-anuncio.sh ""                              # quitar el banner
set -euo pipefail
source "$(dirname "$0")/config.sh"
[ $# -ge 1 ] || { error "uso: $0 \"texto del anuncio\" [versión]"; exit 1; }
texto="$1"

# El texto va entre comillas simples en TypeScript y en un reemplazo de sed: se rechazan los
# caracteres que romperían cualquiera de los dos.
case "$texto" in *"'"*|*'\'*|*'|'*|*'&'*) error "el anuncio no puede llevar ' \\ | &"; exit 1 ;; esac
[ "${#texto}" -le 120 ] || { error "máximo 120 caracteres (tiene ${#texto})"; exit 1; }

cd "$APP_DIR"
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || { error "el repo de la app debe estar en main"; exit 1; }
[ -z "$(git status --porcelain)" ] || { error "el repo tiene cambios sin commit:"; git status --short >&2; exit 1; }
git pull -q --rebase || { error "git pull falló (¿red?)"; exit 1; }

antes_txt=$(valor ANUNCIO); antes_ver=$(valor VERSION_TIENDA)
if [ $# -ge 2 ]; then ver="$2"; else IFS=. read -r ma mi pa <<<"$antes_ver"; ver="$ma.$mi.$((pa + 1))"; fi
[[ "$ver" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { error "versión inválida: $ver (usa MAYOR.MENOR.PARCHE)"; exit 1; }

paso "Cambio en el código (frontend/src/app/core/anuncio.ts)"
sed -i -e "s|^export const ANUNCIO = '.*';\$|export const ANUNCIO = '$texto';|" \
       -e "s|^export const VERSION_TIENDA = '.*';\$|export const VERSION_TIENDA = '$ver';|" "$ARCHIVO"
if [ "$(valor ANUNCIO)" != "$texto" ] || [ "$(valor VERSION_TIENDA)" != "$ver" ]; then
  error "sed no pudo aplicar el cambio; se deshace"; git checkout -- "$ARCHIVO"; exit 1
fi
git --no-pager diff -U0 "$ARCHIVO" | grep -E '^[-+][^-+]' | sed 's/^/      /'

paso "Commit y push"
if [ -n "$texto" ]; then msg="demo 1: anuncio «$texto» (v$ver)"; else msg="demo 1: quitar anuncio (v$ver)"; fi
git commit -q -m "$msg" "$ARCHIVO"
git push -q origin main || { error "git push falló; reintenta: (cd $APP_DIR && git pull --rebase && git push)"; exit 1; }
sha=$(git rev-parse HEAD)
printf '%s %s %s\n' "$sha" "$(date +%s)" "$ver" > "$ESTADO_DEMO"
ok "$(hora) push hecho: $(git log --oneline -1)"
ok "GitHub avisa a Tekton por webhook; la imagen se etiquetará con el commit ${sha:0:7}"
echo
echo "  Siguiente: ./s-03-seguir-despliegue.sh   (unos 4-8 min hasta verlo en la tienda)"
