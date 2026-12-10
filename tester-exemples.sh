#!/usr/bin/env bash
# Convertit les 3 PDF d'exemple (sans réseau) et calcule les scores.
# Usage : ./tester-exemples.sh [fichier-scores.json]
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/lib.sh"
cd "$ICI"
scores="${1:-sortie/scores-exemples.json}"
for ex in exemples/0*.pdf; do
  ./convertir.sh "$ex"
done
echo
python3 -I exemples/comparer.py sortie --json "$scores"
echo
echo "Référence (mesurée le 04/12/2026) : exemples/attendus/scores-reference.json"
