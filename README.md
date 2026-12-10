# Kit Docling : convertir des documents en Markdown, en local

Ce kit convertit des PDF, des fichiers Word (.docx) et Excel (.xlsx) en Markdown avec [Docling](https://github.com/docling-project/docling), dans Docker.

**Principe :** Internet sert seulement à *construire* l'image Docker. Chaque conversion se fait ensuite dans un conteneur **sans réseau** (`--network none`, système en lecture seule, aucun droit). Aucun document ne sort de la machine.

Schéma du fonctionnement : `docs/schema-conversion.excalidraw`, à ouvrir sur [excalidraw.com](https://excalidraw.com) (menu > Ouvrir) ou dans Obsidian avec l'extension Excalidraw.

## Présenter le kit en deux minutes

1. Docling convertit PDF, Word et images en Markdown, le format le plus simple à donner à une IA locale (RAG).
2. Pour un **scan**, il lit le texte avec l'OCR **Tesseract, en français**.
3. De petits modèles de vision repèrent la mise en page et les tableaux. Ils sont déjà entraînés, tournent hors ligne et n'écrivent pas de texte.
4. Des **correcteurs à règles fixes** (sans IA) remettent ensuite en forme : c'est ce qui fait passer la fidélité de 54-82 % à 99-100 % sur nos documents de test.
5. Tout est téléchargé **une fois**, à la construction. Ensuite, chaque conversion tourne **sans réseau**, et on le prouve (`verifier-isolement.sh`).

### Si Docling tourne déjà sur la machine : réglages à vérifier

Première question : **comment Docling est-il lancé ici** (commande, Docker, docling-serve) ?

| Réglage | Pourquoi | Ligne de commande | docling-serve (à vérifier sur `/docs`) |
|---|---|---|---|
| Langue OCR : français | sinon liste par défaut, lecture moins bonne | `--ocr-lang fra` | `ocr_lang` |
| Moteur OCR : Tesseract | choisi pour le français | `--ocr-engine tesseract` | `ocr_engine` |
| Scans : relire toute la page | le mode par zones a inventé des mots | `--ocr-mode full_page` | proche de `force_ocr` (à tester) |
| Modèles préchargés, hors ligne | plus aucun téléchargement à l'usage | `--artifacts-path <dossier>` + `HF_HUB_OFFLINE=1` | variables du conteneur |
| Appareil de calcul | processeur ici ; GPU **non testé** | `--device cpu` (ou `cuda`) | à vérifier |
| Titres hiérarchisés | sinon tous les titres en `##` | `--heading-hierarchy` | à vérifier |

Les correcteurs du dossier `docling/` lisent le JSON de Docling **2.156.0** : avec une autre version, les tester d'abord sur les exemples.

### À ne pas affirmer

- Un gain de vitesse avec un GPU : non mesuré.
- Que Docling est meilleur qu'un autre outil (PyMuPDF4LLM…) : non comparé de façon chiffrée.
- Que les correcteurs marchent sur toutes les mises en page : réglés sur peu de documents.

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
