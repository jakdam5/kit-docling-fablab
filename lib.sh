# Fonctions communes, chargées par les autres scripts (ne pas lancer directement).
# shellcheck shell=bash

ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE_DOCLING="conversion-docling"

# Lance un conteneur SANS RÉSEAU et sans droits. Tous les scripts passent par ici.
#   --network none   : aucune carte réseau, seulement « lo » (rien ne peut sortir)
#   --read-only      : le système du conteneur est en lecture seule
#   --cap-drop ALL + no-new-privileges : aucun droit système
#   --tmpfs /tmp     : seul espace de travail, effacé à la fin
lancer_isole() {
  docker run --rm --network none --read-only \
    --tmpfs /tmp:rw,size=2g \
    --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" \
    --memory 8g --pids-limit 512 \
    "$@"
}

image_existe() {
  docker image inspect "$1" >/dev/null 2>&1
}

version_image() {  # $1 = image, $2 = nom du paquet Python
  lancer_isole --entrypoint sh "$1" -c "grep -i '^$2==' /opt/versions.txt" 2>/dev/null | head -1
}

# Formats acceptés (Docling lit .docx/.xlsx/.pptx/.csv/images sans conversion préalable).
# Les anciens .doc/.xls/.ods ne sont PAS lus : les réenregistrer en .docx/.xlsx.
EXTENSIONS_OK="pdf docx xlsx pptx csv jpg jpeg png"

extension_de() {  # $1 = nom de fichier -> extension en minuscules
  local f="${1##*/}"; echo "${f##*.}" | tr 'A-Z' 'a-z'
}

# Nom du dossier de résultat : « rapport » pour un PDF (comme avant), « rapport_docx » pour les autres.
# Évite qu'un rapport.pdf et un rapport.docx s'écrasent mutuellement.
nom_sortie() {  # $1 = nom de fichier
  local f="${1##*/}" e; e="$(extension_de "$f")"
  if [[ "$e" == "pdf" ]]; then echo "${f%.*}"; else echo "${f%.*}_${e}"; fi
}
