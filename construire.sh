#!/usr/bin/env bash
# Construit l'image Docling à la version de versions.env. SEULE étape qui utilise Internet.
# Aucun PDF à toi n'est utilisé ici (seulement les exemples fictifs pour la chauffe).
# Usage : ./construire.sh [--pull]
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/lib.sh"
cd "$ICI"
# shellcheck source=versions.env
source versions.env

option_pull=()
[[ "${1:-}" == "--pull" ]] && option_pull=(--pull)

echo "== Construction de ${IMAGE_DOCLING}:actuelle (Docling ${DOCLING_VERSION}) — long la première fois"
docker build "${option_pull[@]}" -f docling/Dockerfile \
  --build-arg PYTHON_IMAGE="$PYTHON_IMAGE" --build-arg DOCLING_VERSION="$DOCLING_VERSION" \
  -t "${IMAGE_DOCLING}:actuelle" .

echo
docker image ls --format '{{.Repository}}:{{.Tag}}  {{.Size}}' | grep -E "^${IMAGE_DOCLING}:" || true
echo "CONSTRUCTION OK"
