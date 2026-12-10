# Kit Docling Fab Lab : consignes pour un agent IA

**But :** convertir PDF, docx et xlsx en Markdown avec Docling, dans Docker, sans réseau. Public visé : bénévoles d'un Fab Lab.

## Règles
- Tout reste local : aucun document n'est envoyé en ligne. Les conversions tournent avec `--network none`.
- Internet n'est permis que pour `./construire.sh`.
- La version de Docling est figée dans `versions.env`. Ne pas lancer `./maj.sh --appliquer` sans accord explicite.
- Avant et après tout changement : `./tester-exemples.sh`, puis comparer à `exemples/attendus/scores-reference.json`. Aucun score ne doit baisser.
- Ne jamais committer de documents réels. `entree/` et `sortie/` sont ignorés par git ; n'utiliser que les exemples fictifs.
- Ne modifier les expressions régulières des correcteurs que si les exemples le justifient.
- Expliquer simplement, en français.

## Où regarder
- `README.md` : présentation, installation et usage, limites.
- `docs/schema-conversion.excalidraw` : schéma du fonctionnement.
- `lib.sh` : lancement isolé du conteneur. `convertir.sh`, `convertir-tout.sh` : conversion.
- `verifier-isolement.sh` : preuve de l'absence de réseau.
- `docling/` : `Dockerfile` et correcteurs (`forme_pdf.py`, `forme_docx.py`, `tableur.py`, `ameliorer.py`).
- `exemples/` : PDF fictifs, résultats attendus, `comparer.py`.
- `grille-controle.md` : contrôle manuel d'un document converti.
