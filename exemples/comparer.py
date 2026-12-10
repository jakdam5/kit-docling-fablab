"""Compare les Markdown produits aux résultats attendus des PDF d'exemple.

Tout est local, aucune dépendance hors Python standard.
Usage : python3 -I exemples/comparer.py <dossier sortie/> [--json fichier]
Pour chaque exemple (sortie/<exemple>/<exemple>.md, produit par Docling) :
  - mots      : part des mots attendus retrouvés dans le bon ordre (0-100)
  - nombres   : part des nombres attendus retrouvés (0-100)
  - accents   : part des mots accentués attendus retrouvés (0-100)
  - signes    : part des signes attendus retrouvés (€ % — – - + « » : ') (0-100)
  - tableau   : (exemple 02) part des lignes du tableau retrouvées en ligne de tableau Markdown
Code retour : 0 si toutes les sorties existent, 2 sinon.
"""
import argparse
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ICI = Path(__file__).resolve().parent
ATTENDUS = ICI / "attendus"
EXEMPLES = ["01-texte-simple", "02-texte-tableau", "03-scan"]
OUTILS = ["docling"]

MOT = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
NOMBRE = re.compile(r"\d+(?:[ \u00a0\u202f]\d{3})*(?:,\d+)?")


def nettoyer_md(texte):
    texte = re.sub(r"<!--.*?-->", " ", texte, flags=re.S)
    texte = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", texte)
    texte = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texte)
    texte = texte.replace("\\", "")
    texte = re.sub(r"^\s*\|?\s*:?-{3,}.*$", " ", texte, flags=re.M)  # séparateurs de tableau
    texte = re.sub(r"[#*_`|>]", " ", texte)
    return texte


def mots(texte):
    return [m.lower() for m in MOT.findall(texte)]


def nombres(texte):
    return Counter(re.sub(r"[ \u00a0\u202f]", "", n) for n in NOMBRE.findall(texte))


def pct(a, b):
    return round(100.0 * a / b, 1) if b else 100.0


def score_mots(att, obt):
    sm = difflib.SequenceMatcher(None, att, obt, autojunk=False)
    return pct(sum(b.size for b in sm.get_matching_blocks()), len(att))


def score_nombres(att, obt):
    return pct(sum((att & obt).values()), sum(att.values()))


def score_accents(att, obt):
    acc = Counter(m for m in att if re.search(r"[^\x00-\x7f]", m))
    return pct(sum((acc & Counter(obt)).values()), sum(acc.values()))


SIGNES = "€%—–-+«»:'’"


def signes(texte):
    return Counter(c for c in texte if c in SIGNES)


def score_signes(att_txt, obt_txt):
    att, obt = signes(att_txt), signes(obt_txt)
    return pct(sum((att & obt).values()), sum(att.values()))


def score_tableau(md, tableau):
    lignes_md = [l for l in md.splitlines() if l.strip().startswith("|")]
    norm = lambda s: re.sub(r"\s+", " ", s.replace("\u00a0", " ").replace("\u202f", " ").replace("**", "")).strip().lower()
    trouvees = 0
    for row in tableau:
        cellules = [norm(c) for c in row]
        for l in lignes_md:
            cases = [norm(c) for c in l.strip().strip("|").split("|")]
            if all(any(c == x for x in cases) for c in cellules):
                trouvees += 1
                break
    return pct(trouvees, len(tableau))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("sortie", type=Path)
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    resultats, manquants = {}, []
    for ex in EXEMPLES:
        att_txt = (ATTENDUS / f"{ex}.txt").read_text(encoding="utf-8")
        att_m, att_n = mots(att_txt), nombres(att_txt)
        tab_f = ATTENDUS / f"{ex}.tableau.json"
        tableau = json.loads(tab_f.read_text(encoding="utf-8")) if tab_f.exists() else None
        for outil in OUTILS:
            f = a.sortie / ex / f"{ex}.md"
            if not f.exists():
                manquants.append(str(f))
                continue
            md = f.read_text(encoding="utf-8", errors="replace")
            propre = nettoyer_md(md)
            r = {
                "mots": score_mots(att_m, mots(propre)),
                "nombres": score_nombres(att_n, nombres(propre)),
                "accents": score_accents(att_m, mots(propre)),
                "signes": score_signes(att_txt, propre),
            }
            if tableau:
                r["tableau"] = score_tableau(md, tableau)
            resultats.setdefault(ex, {})[outil] = r
    print(f"{'Exemple':<18} {'Outil':<8} {'Mots':>6} {'Nombres':>8} {'Accents':>8} {'Signes':>7} {'Tableau':>8}")
    for ex, par_outil in resultats.items():
        for outil, r in par_outil.items():
            tab = f"{r['tableau']:>8}" if "tableau" in r else f"{'-':>8}"
            print(f"{ex:<18} {outil:<8} {r['mots']:>6} {r['nombres']:>8} {r['accents']:>8} {r['signes']:>7} {tab}")
    for m in manquants:
        print(f"MANQUANT : {m}")
    if a.json:
        a.json.write_text(json.dumps(resultats, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.exit(2 if manquants else 0)


if __name__ == "__main__":
    main()
