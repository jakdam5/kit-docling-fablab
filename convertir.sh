#!/usr/bin/env bash
# Convertit un fichier (PDF, docx, xlsx, pptx, csv, jpg, png) en Markdown avec Docling, SANS RÉSEAU (voir lancer_isole dans lib.sh).
# Usage : ./convertir.sh <fichier>
# Résultat : sortie/<nom>/<nom>.md (pour un non-PDF : sortie/<nom>_<ext>/<nom>_<ext>.md) et sortie/<nom>/infos.txt (version, mode OCR, durée)
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/lib.sh"

# Ancienne syntaxe « ./convertir.sh docling <pdf> » encore acceptée.
[[ "${1:-}" == "docling" ]] && shift
pdf="${1:-}"
[[ -n "$pdf" ]] || { echo "Usage : $0 <fichier.pdf>" >&2; exit 1; }
[[ -f "$pdf" ]] || { echo "Fichier introuvable : $pdf" >&2; exit 1; }
image_existe "${IMAGE_DOCLING}:actuelle" || { echo "Image Docling absente : lancer ./construire.sh" >&2; exit 1; }

pdf_abs="$(realpath "$pdf")"
dossier_pdf="$(dirname "$pdf_abs")"
fichier="$(basename "$pdf_abs")"
nom="$(nom_sortie "$fichier")"
ext="$(extension_de "$fichier")"
case " $EXTENSIONS_OK " in *" $ext "*) ;; *) echo "Format non pris en charge : .$ext (formats : $EXTENSIONS_OK). Anciens .doc/.xls/.ods : réenregistrer en .docx/.xlsx." >&2; exit 1 ;; esac
# SOUS_DOSSIER (posé par convertir-tout.sh) : reprend l'arborescence de entree/ dans sortie/.
sortie="$ICI/sortie/${SOUS_DOSSIER:+$SOUS_DOSSIER/}$nom"
mkdir -p "$sortie"
infos="$sortie/infos.txt"
echo "Fichier : $fichier — $(date '+%d/%m/%Y %H:%M')" > "$infos"

# Détecte un PDF « image » (scan) : moins de 50 caractères de texte par page en moyenne.
# Dans ce cas, Docling relit toute la page (OCR pleine page) : essai du 04/12, sans mots inventés,
# contrairement au mode par défaut. Forçable : OCR_MODE=full_page|default ./convertir.sh …
mode_ocr() {
  if [[ -n "${OCR_MODE:-}" ]]; then echo "$OCR_MODE"; return; fi
  local r
  r=$(lancer_isole -v "$dossier_pdf":/entree:ro --entrypoint python3 "${IMAGE_DOCLING}:actuelle" -I -c '
import sys, pypdfium2 as pdfium
d = pdfium.PdfDocument(sys.argv[1]); n = len(d)
c = sum(len(d[i].get_textpage().get_text_range().strip()) for i in range(n))
print("full_page" if c < 50 * max(n, 1) else "default")' "/entree/$fichier" 2>/dev/null) || true
  [[ "$r" == "full_page" || "$r" == "default" ]] || r=default
  echo "$r"
}

debut=$SECONDS
image="${IMAGE_DOCLING}:actuelle"
# Outils de mise en forme du 10/12 (tableur.py, forme_pdf.py, forme_docx.py) : présents si l'image est récente.
outils=0
lancer_isole --entrypoint sh "$image" -c 'test -f /opt/forme_pdf.py' 2>/dev/null && outils=1
py() {  # lance un script Python de l'image, sans réseau, avec le fichier en lecture seule
  lancer_isole -v "$dossier_pdf":/entree:ro -v "$sortie":/sortie:rw --entrypoint python3 "$image" -I "$@"
}

# Tableur : lecteur dédié (Docling répète les cellules fusionnées et perd les formats €/dates).
if [[ "$ext" == "xlsx" && "$outils" == 1 ]]; then
  if py /opt/tableur.py "/entree/$fichier" > "$sortie/$nom.md" 2> "$sortie/corrections.txt"; then
    echo "Tableur (lecteur local) — $((SECONDS - debut)) s" | tee -a "$infos"
    tee -a "$infos" < "$sortie/corrections.txt"
    echo "Résultat : $sortie/$nom.md"
    exit 0
  fi
  echo "Tableur : ÉCHEC, conversion par Docling à la place (voir corrections.txt)" | tee -a "$infos"
fi

# Options propres au type de fichier : OCR pour PDF et images, rien de spécial pour docx/xlsx/pptx/csv.
case "$ext" in
  pdf) mode=$(mode_ocr)
       if [[ "$mode" == "full_page" ]]; then echo "PDF de type image détecté : OCR pleine page" | tee -a "$infos"; fi
       # --heading-hierarchy : niveaux de titres (Section > 1 > 1.1) au lieu de tout en « ## » (banc du 10/12).
       opts=(--ocr-engine tesseract --ocr-lang fra --ocr-mode "$mode" --heading-hierarchy) ;;
  jpg|jpeg|png) echo "Image : OCR pleine page" | tee -a "$infos"
       opts=(--ocr-engine tesseract --ocr-lang fra --ocr-mode full_page) ;;
  *) opts=() ;;
esac
# PDF : export JSON en plus (positions des blocs) pour la remise en page.
formats=(--to md); [[ "$ext" == "pdf" && "$outils" == 1 ]] && formats=(--to md --to json)
souche="${fichier%.*}"
rm -f "$sortie/$souche.md" "$sortie/$souche.json"
if lancer_isole -v "$dossier_pdf":/entree:ro -v "$sortie":/sortie:rw "$image" \
    convert "/entree/$fichier" "${formats[@]}" "${opts[@]}" \
    --artifacts-path /opt/modeles --device cpu --image-export-mode placeholder \
    --output /sortie >"$sortie/docling.log" 2>&1 && [[ -s "$sortie/$souche.md" ]]; then
  echo "Docling : $(version_image "$image" docling) — $((SECONDS - debut)) s" | tee -a "$infos"
  mv "$sortie/$souche.md" "$sortie/docling-brut.md"
  [[ -f "$sortie/$souche.json" ]] && mv "$sortie/$souche.json" "$sortie/docling.json"
  # Correcteurs locaux (aucune IA, aucun réseau). Le brut de Docling reste dans docling-brut.md.
  if lancer_isole --entrypoint sh "$image" -c 'test -f /opt/ameliorer.py' 2>/dev/null; then
    : > "$sortie/corrections.txt"
    a_corriger=/sortie/docling-brut.md
    if [[ "$ext" == "pdf" && -f "$sortie/docling.json" ]]; then
      if py /opt/forme_pdf.py /sortie/docling.json "/entree/$fichier" > "$sortie/mise-en-page.md" 2>> "$sortie/corrections.txt" \
          && [[ -s "$sortie/mise-en-page.md" ]]; then
        a_corriger=/sortie/mise-en-page.md
      else
        echo "Mise en page : ÉCHEC, texte de Docling gardé tel quel (voir corrections.txt)" | tee -a "$infos"
      fi
    fi
    source_doc=(); [[ "$ext" == "pdf" || "$ext" == "docx" ]] && source_doc=("/entree/$fichier")
    if py /opt/ameliorer.py "$a_corriger" "${source_doc[@]}" > "$sortie/$nom.md" 2>> "$sortie/corrections.txt"; then
      grep -E '^(Mise en page|Corrections) :' "$sortie/corrections.txt" | tee -a "$infos"
    else
      echo "Correcteur : ÉCHEC, résultat brut de Docling conservé (voir corrections.txt)" | tee -a "$infos"
      cp "$sortie/docling-brut.md" "$sortie/$nom.md"
    fi
    rm -f "$sortie/mise-en-page.md"
  else
    cp "$sortie/docling-brut.md" "$sortie/$nom.md"
  fi
  echo "Résultat : $sortie/$nom.md"
else
  echo "Docling : ÉCHEC (voir $sortie/docling.log)" | tee -a "$infos"
  exit 1
fi
