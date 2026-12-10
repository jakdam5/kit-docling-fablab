#!/usr/bin/env bash
# Mises à jour de Docling, à lancer quand tu veux.
#   ./maj.sh               (= --verifier) affiche version installée / disponible. Ne change rien.
#   ./maj.sh --appliquer   met à jour après ton « o » : garde l'ancienne version en secours,
#                          reconstruit, revérifie l'isolement, relance les exemples, note dans journal-maj.md.
#   ./maj.sh --retour      remet la version précédente (image + versions.env).
# Internet n'est utilisé que pour lire le numéro de version (PyPI) et reconstruire.
# Aucun document n'est concerné.
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/lib.sh"
cd "$ICI"
# shellcheck source=versions.env
source versions.env

derniere_version() {  # $1 = paquet PyPI ; lit seulement le numéro de version publié
  python3 -I -c '
import json, sys, urllib.request
with urllib.request.urlopen(f"https://pypi.org/pypi/{sys.argv[1]}/json", timeout=15) as r:
    print(json.load(r)["info"]["version"])' "$1"
}

verifier() {
  echo "Lecture de la version publiée sur PyPI…"
  NOUV_DOCLING=$(derniere_version docling)
  printf "%-10s installée : %-10s disponible : %s\n" "Docling" "$DOCLING_VERSION" "$NOUV_DOCLING"
  if image_existe "${IMAGE_DOCLING}:actuelle"; then
    echo "Image ${IMAGE_DOCLING}:actuelle construite le $(docker image inspect -f '{{.Created}}' "${IMAGE_DOCLING}:actuelle" | cut -c1-10)"
  fi
  if [[ "$NOUV_DOCLING" == "$DOCLING_VERSION" ]]; then
    echo "=> À jour. (« ./maj.sh --appliquer » reconstruit quand même, pour les correctifs du système de base.)"
  else
    echo "=> Mise à jour disponible : « ./maj.sh --appliquer » pour l'installer."
  fi
}

retour() {
  image_existe "${IMAGE_DOCLING}:precedente" || { echo "Pas de version précédente : retour impossible." >&2; exit 1; }
  docker tag "${IMAGE_DOCLING}:precedente" "${IMAGE_DOCLING}:actuelle"
  if [[ -f versions.env.precedente ]]; then cp versions.env.precedente versions.env; fi
  echo "$(date '+%d/%m/%Y %H:%M') | RETOUR à la version précédente" >> journal-maj.md
  echo "RETOUR EFFECTUÉ. Vérifie avec ./maj.sh"
}

appliquer() {
  verifier
  echo
  read -r -p "Mettre à jour vers Docling $NOUV_DOCLING ? (o/N) " rep
  [[ "$rep" == "o" || "$rep" == "O" ]] || { echo "Rien changé."; exit 0; }

  # 1. Secours : l'actuelle devient « precedente »
  cp versions.env versions.env.precedente
  if image_existe "${IMAGE_DOCLING}:actuelle"; then docker tag "${IMAGE_DOCLING}:actuelle" "${IMAGE_DOCLING}:precedente"; fi
  # 2. Nouvelle version + reconstruction (avec mise à jour de l'image Python de base)
  sed -i "s/^DOCLING_VERSION=.*/DOCLING_VERSION=$NOUV_DOCLING/" versions.env
  if ! ./construire.sh --pull; then
    echo "Construction en échec : retour automatique à la version précédente." >&2
    retour; exit 1
  fi
  # 3. Contrôles : isolement puis exemples
  ./verifier-isolement.sh || { echo "ISOLEMENT EN ÉCHEC : retour automatique." >&2; retour; exit 1; }
  ./tester-exemples.sh sortie/scores-apres-maj.json
  echo "$(date '+%d/%m/%Y %H:%M') | Docling $DOCLING_VERSION -> $NOUV_DOCLING | isolement OK | scores : sortie/scores-apres-maj.json" >> journal-maj.md
  echo
  echo "MISE À JOUR FAITE. Compare les scores ci-dessus avec exemples/attendus/scores-reference.json."
  echo "Si un score baisse : ./maj.sh --retour"
}

case "${1:---verifier}" in
  --verifier) verifier ;;
  --appliquer) appliquer ;;
  --retour) retour ;;
  *) echo "Usage : $0 [--verifier|--appliquer|--retour]" >&2; exit 1 ;;
esac
