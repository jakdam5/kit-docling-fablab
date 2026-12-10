# Kit Docling : convertir des documents en Markdown, en local

Ce kit convertit des PDF, des fichiers Word (.docx) et Excel (.xlsx) en Markdown avec [Docling](https://github.com/docling-project/docling), dans Docker.

**Principe :** Internet sert seulement à *construire* l'image Docker. Chaque conversion se fait ensuite dans un conteneur **sans réseau** (`--network none`, système en lecture seule, aucun droit). Aucun document ne sort de la machine.

## Prérequis

- Une machine Linux avec **Docker utilisable sans sudo** (`docker ps` doit marcher).
- Environ **8 Go** de disque libre et **4 Go** de mémoire vive.
- `python3` (pour comparer les scores).
- Internet **uniquement pour la construction**.

## Installation, étape par étape

```bash
git clone https://github.com/jakdam5/kit-docling-fablab.git
cd kit-docling-fablab
chmod u+x *.sh
mkdir -p entree sortie
```

1. **Construire l'image** (10 à 30 minutes, c'est long car les modèles sont téléchargés) :
   `./construire.sh > construction.log 2>&1; tail -4 construction.log`
   Attendu : **CONSTRUCTION OK**.
2. **Prouver l'isolement** : `./verifier-isolement.sh`
   Attendu : **ISOLEMENT OK**. Sinon, ne convertir aucun document.
3. **Tester sur les exemples fictifs** : `./tester-exemples.sh`
   Attendu : scores identiques à `exemples/attendus/scores-reference.json`.
   (L'exemple 04 sert aux césures ; il n'a pas de score de référence.)
4. **Convertir un fichier** : `./convertir.sh entree/MON-FICHIER.pdf`
   Résultat : `sortie/<nom>/<nom>.md` (+ `infos.txt`, `corrections.txt`). Pour un docx/xlsx : `sortie/<nom>_docx/`, `sortie/<nom>_xlsx/`.
5. **Tout convertir** : déposer les fichiers dans `entree/`, puis `./convertir-tout.sh` (`--refaire` pour reconvertir ce qui existe déjà).

Formats : pdf, docx, xlsx (testés) ; pptx, csv, images existent mais n'ont pas été retestés. Les scans PDF sont détectés et passés en OCR pleine page.

## Ce que font les correcteurs (dossier `docling/`)

- `forme_pdf.py` : remet en forme les PDF (en-têtes répétés, blocs côte à côte en tableau, colonnes, titres, cases à cocher, tableaux coupés).
- `forme_docx.py` : retrouve les titres faits à la main dans un Word, défait les faux tableaux d'en-tête, écrit les puces en liste.
- `tableur.py` : lit les Excel (une section par feuille, valeurs affichées, cellules fusionnées).
- `ameliorer.py` : répare ligatures perdues, « 1 er », mots coupés en fin de ligne (dictionnaire français, sans IA).

Tous tournent dans le conteneur isolé, sans réseau et sans réécrire de mots.

## Résultats mesurés

Sur 8 documents réels de test (PDF, Word, Excel, non publiés) : de 54-82 % à 99-100 % de fidélité avec les correcteurs. Les règles sont réglées sur peu de mises en page : la généralité n'est pas prouvée. Contrôlez toujours le résultat avec `grille-controle.md`.

## Limites

- GPU non testé (le kit fonctionne sur processeur seul).
- pptx, csv et images non retestés.
- Les correcteurs sont réglés sur Docling **2.156.0** (voir `versions.env`). **Ne lancez pas `./maj.sh --appliquer`** : il change cette version figée. `./maj.sh` seul affiche les versions sans rien changer.
- Le tiret long « — » devient « - » ; le texte dans les images n'est pas extrait.

## Dépannage

- `permission denied` avec Docker : ajoutez-vous au groupe docker (`sudo usermod -aG docker $USER`), puis rouvrez la session.
- La construction semble bloquée : c'est le téléchargement des modèles, elle est longue ; relancez `./construire.sh` si elle échoue.
- Un score baisse : ne changez rien d'autre, relancez `./tester-exemples.sh` et comparez à la référence.

## Licence

MIT, voir `LICENSE`.
