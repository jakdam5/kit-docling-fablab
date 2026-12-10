# Docling (IBM) — conversion locale, modèles intégrés à l'image, mode hors ligne forcé.
# Construit par construire.sh depuis la racine du paquet (contexte = dossier conversion-pdf/).
ARG PYTHON_IMAGE=python:3.12-slim-bookworm
FROM ${PYTHON_IMAGE}
ARG DOCLING_VERSION

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1

# Tesseract + français pour l'OCR des PDF de type image ; wfrench = dictionnaire français
# (/usr/share/dict/french) utilisé par ameliorer.py pour réparer ligatures et césures.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra wfrench libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

# torch en version processeur seul (sans carte graphique), puis Docling à la version figée.
RUN pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu \
 && pip install "docling==${DOCLING_VERSION}" --extra-index-url https://download.pytorch.org/whl/cpu

# Modèles téléchargés MAINTENANT (construction, sans aucun PDF à toi), rangés dans l'image.
# HF_HUB_DISABLE_XET=1 : téléchargement HTTP classique (le protocole « xet » s'est bloqué au 1er essai).
# Les gros fichiers se figent parfois (constaté sur deux machines) : chaque essai est limité
# à 5 min et relancé jusqu'à 6 fois ; le téléchargement reprend là où il s'était arrêté.
RUN ok=0; for i in 1 2 3 4 5 6; do \
      HF_HUB_DISABLE_XET=1 HF_HUB_DOWNLOAD_TIMEOUT=60 timeout 300 docling-tools models download -o /opt/modeles \
        && { ok=1; break; }; echo "Téléchargement des modèles interrompu, nouvel essai ($i/6)"; \
    done; [ "$ok" = 1 ] \
 && chmod -R a+rX /opt/modeles \
 && rm -rf /root/.cache

# À partir d'ici : tout téléchargement est interdit par réglage, en plus du réseau coupé au lancement.
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 \
    DOCLING_ARTIFACTS_PATH=/opt/modeles HOME=/tmp OMP_NUM_THREADS=4

# Chauffe : conversion des exemples 01 et 03 (fictifs) en mode hors ligne, pour échouer dès la construction
# si une ressource manquait.
COPY exemples/01-texte-simple.pdf exemples/03-scan.pdf /tmp/chauffe/
RUN for f in /tmp/chauffe/*.pdf; do \
      docling convert "$f" --to md --ocr-engine tesseract --ocr-lang fra --artifacts-path /opt/modeles \
        --device cpu --image-export-mode placeholder --output-file /tmp/chauffe/sortie.md || exit 1; \
    done \
 && rm -rf /tmp/chauffe /tmp/.cache \
 && pip freeze > /opt/versions.txt

# Correcteurs locaux passés après Docling : aucun réseau, aucune IA (banc du 10/12).
#   ameliorer.py : ligatures « fi », césures, « 1 er » ; titres et puces des Word (forme_docx.py)
#   forme_pdf.py : remise en page des PDF depuis le JSON de Docling (tableaux côte à côte, en-têtes répétés…)
#   tableur.py   : lecteur Excel (.xlsx) à la place de Docling
COPY docling/ameliorer.py docling/forme_pdf.py docling/forme_docx.py docling/tableur.py /opt/
RUN python3 -I /opt/ameliorer.py /dev/null >/dev/null && test -s /usr/share/dict/french \
 && python3 -I -c "import sys; sys.path.insert(0, '/opt'); import forme_pdf, forme_docx, tableur"

USER 1000:1000
WORKDIR /tmp
ENTRYPOINT ["docling"]
