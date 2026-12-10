#!/usr/bin/env bash
# Convertit TOUS les fichiers déposés dans entree/ ET ses sous-dossiers (PDF, docx, xlsx, pptx, csv, jpg, png),
# sans taper leur nom. Toujours SANS RÉSEAU (via convertir.sh).
# Les résultats reprennent l'arborescence : entree/A/B/rapport.docx -> sortie/A/B/rapport_docx/rapport_docx.md
# Les fichiers déjà convertis (.md présent) sont sautés.
# Usage : ./convertir-tout.sh             ./convertir-tout.sh --refaire   (reconvertit tout)
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
cd "$ICI"
source "$ICI/lib.sh"
refaire="${1:-}"

fichiers=(); ignores=()
while IFS= read -r -d '' f; do
  case " $EXTENSIONS_OK " in
    *" $(extension_de "$f") "*) fichiers+=("$f") ;;
    *) ignores+=("$f") ;;
  esac
done < <(find entree -type f -not -name '.*' -print0 | sort -z)

# Fichiers présents mais non pris en charge (.doc, .xls, .ods…) : signalés, jamais ignorés en silence.
for f in "${ignores[@]}"; do echo "-- non pris en charge, ignoré : ${f#entree/}"; done
if [[ ${#fichiers[@]} -eq 0 ]]; then
  echo "Aucun fichier à convertir dans entree/ : dépose tes fichiers dans $ICI/entree/ puis relance."
  exit 0
fi
echo "${#fichiers[@]} fichier(s) à examiner, ${#ignores[@]} non pris en charge."

faits=0; sautes=0; echecs=0; echoues=()
for f in "${fichiers[@]}"; do
  rel="$(dirname "${f#entree/}")"; [[ "$rel" == "." ]] && rel=""
  nom="$(nom_sortie "$f")"
  cible="sortie/${rel:+$rel/}$nom"
  if [[ -s "$cible/$nom.md" && "$refaire" != "--refaire" ]]; then
    echo "-- déjà converti, sauté : ${rel:+$rel/}$nom"; sautes=$((sautes + 1)); continue
  fi
  echo "== ${rel:+$rel/}$nom"
  if SOUS_DOSSIER="$rel" ./convertir.sh "$f"; then faits=$((faits + 1)); else echecs=$((echecs + 1)); echoues+=("${f#entree/}"); fi
done

echo
echo "Bilan : $faits converti(s), $sautes déjà fait(s), $echecs échec(s), ${#ignores[@]} non pris en charge. Résultats dans $ICI/sortie/"
for f in "${echoues[@]}"; do echo "ÉCHEC : $f"; done
[[ $echecs -eq 0 ]]
