#!/usr/bin/env python3
"""Corrections locales après Docling. Aucune IA, aucun réseau. Ne réécrit pas le texte :
répare seulement des défauts mécaniques prouvés, et compte chaque correction.

Usage : python3 -I ameliorer.py <fichier.md> [<source.pdf>] [--dico /usr/share/dict/french]
Écrit le Markdown corrigé sur la sortie standard ; le bilan (comptages seuls) sur la sortie d'erreur.

1. Ligatures perdues : certains PDF codent « fi », « fl », « ff »… par un glyphe privé (U+E000-U+F8FF)
   que Docling supprime (« financiers » devient « nanciers »). On relit la couche texte du PDF pour
   trouver les mots touchés, on choisit pour chaque glyphe la valeur qui donne des mots du dictionnaire,
   puis on remplace uniquement ces formes abîmées, et seulement si elles ne sont pas elles-mêmes des mots.
2. « 1 er janvier » -> « 1er janvier » (exposant séparé).
3. Césures « exem- ple » -> « exemple » si le mot recollé est au dictionnaire (sinon « peut-être » garde son tiret).
"""
import re, sys, unicodedata
from collections import Counter, defaultdict

PRIVE = re.compile(r"[\ue000-\uf8ff]")
CANDIDATS = ["fi", "fl", "ff", "ffi", "ffl", "ft", "st", "tt"]
LIG_UNICODE = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"}
LETTRE = "A-Za-zÀ-ÖØ-öø-ÿŒœ"


def charger_dico(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            return {l.strip().lower() for l in f if l.strip()}
    except OSError:
        return set()


MOT = rf"[{LETTRE}\ue000-\uf8ff]+"
APRES_MOT = r"[:;!?»%)€$0-9]"  # ponctuation précédée d'une espace fine en typographie française


def mots_prives(pdf):
    """(mot, caractère qui suit, mot suivant) pour chaque mot de la couche texte contenant un glyphe privé."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return []
    doc = pdfium.PdfDocument(pdf)
    out = []
    for i in range(len(doc)):
        t = doc[i].get_textpage().get_text_range()
        t = re.sub(r"[\ufffe\u00ad]\r?\n", "", t)  # césure de fin de ligne
        ms = list(re.finditer(MOT, t))
        for k, m in enumerate(ms):
            if PRIVE.search(m.group()) and re.search(f"[{LETTRE}]", m.group()):
                apres = t[m.end():m.end() + 1]
                avant = t[m.start() - 1] if m.start() else ""
                out.append((m.group(), apres, ms[k + 1].group() if k + 1 < len(ms) else "", avant))
    return out


def ligatures(g, valeur):
    """Ligatures possibles pour un glyphe : sa valeur habituelle d'abord, puis les autres
    (un même code peut valoir « fi » dans une police et « fl » dans une autre : « □ux » = « flux »)."""
    v = [valeur[g]] if g in valeur else []
    return v + [c for c in CANDIDATS if c not in v]


def resoudre(mot, apres, valeur, dico, avant=""):
    """Remplace les glyphes privés d'un mot : ligature si elle donne un mot du dictionnaire,
    sinon espace si elle sépare deux vrais mots (« Il□peut »), espace fine avant « : ; ! ? »."""
    gl = [m.start() for m in PRIVE.finditer(mot)]
    if len(gl) > 4:
        return None
    options = []
    for pos in gl:
        g = mot[pos]
        fin = pos == len(mot) - 1 or not re.search(f"[{LETTRE}]", mot[pos + 1:])
        debut = not re.search(f"[{LETTRE}]", mot[:pos])
        if fin:
            options.append([" " if re.match(APRES_MOT, apres or "") else ""])
        elif debut:
            # « 8□ans », « –□de » : après un chiffre ou un signe, le glyphe peut être une espace.
            sep = [" "] if avant and not avant.isspace() and not avant.isalpha() else []
            reste = re.sub(r"[\ue000-\uf8ff]", "", mot[pos + 1:])
            if reste[:1].isupper():  # « □CSG » : sigle, pas de ligature
                options.append(sep or [""])
            else:
                options.append(ligatures(g, valeur) + (sep or ([] if g in valeur else [""])))
        else:
            options.append(ligatures(g, valeur) + [" "])
    meilleur, score_max = None, -1
    def combos(i, acc):
        if i == len(options):
            yield acc; return
        for o in options[i]:
            yield from combos(i + 1, acc + [o])
    for c in combos(0, []):
        s = list(mot)
        for pos, o in zip(gl, c):
            s[pos] = o
        r = "".join(s)
        ws = [w for w in r.split() if w]
        score = sum(w.lower() in dico for w in ws) * 10 - r.count(" ")
        if all(w.lower() in dico for w in ws):
            score += 100
        if score > score_max:  # strictement : à égalité, le premier essai (valeur habituelle) gagne
            meilleur, score_max = r, score
    return meilleur


def reparer_ligatures(md, pdf, dico, bilan):
    for k, v in LIG_UNICODE.items():
        n = md.count(k)
        if n:
            md = md.replace(k, v); bilan["ligatures_unicode"] += n
    if not pdf or not dico:
        return md
    occ = mots_prives(pdf)
    if not occ:
        return md
    # Valeur de chaque glyphe privé : la ligature qui produit le plus de mots du dictionnaire (au moins 2).
    par_glyphe = defaultdict(list)
    for m, *_ in occ:
        for g in set(PRIVE.findall(m)):
            par_glyphe[g].append(m)
    valeur = {}
    for g, ms in par_glyphe.items():
        score = {c: sum(1 for m in ms if PRIVE.sub(lambda x: c if x.group() == g else x.group(), m).lower() in dico) for c in CANDIDATS}
        meilleur = max(score, key=score.get)
        if score[meilleur] >= 2:
            valeur[g] = meilleur
    # 1) Glyphes restés dans le Markdown (« spéci□cité », « 8□ans ») : résolus mot par mot.
    morceaux, fin = [], 0
    for x in re.finditer(rf"[{LETTRE}\ue000-\uf8ff]*[\ue000-\uf8ff][{LETTRE}\ue000-\uf8ff]*", md):
        mot = x.group()
        prec = md[x.start() - 1] if x.start() else ""
        suiv = md[x.end()] if x.end() < len(md) else ""
        r = resoudre(mot, suiv, valeur, dico, prec) if re.search(f"[{LETTRE}]", mot) else None
        if r is not None and not PRIVE.search(r):
            bilan["ligatures_reparees"] += 1
            if prec.isspace() or not prec:
                r = r.lstrip()
            morceaux += [md[fin:x.start()], r]
        else:
            morceaux += [md[fin:x.end()]]
        fin = x.end()
    md = "".join(morceaux) + md[fin:]
    # 2) Glyphes supprimés par Docling (« nanciers ») : retrouvés grâce à la couche texte du PDF.
    for (m, apres, suivant, prec), fois in Counter(occ).items():
        repare = resoudre(m, apres, valeur, dico, prec)
        abime = PRIVE.sub("", m)
        if not repare or PRIVE.search(repare) or not abime or repare.strip() == abime:
            continue
        # Prudence : ne jamais transformer un vrai mot en un mot inconnu.
        if abime.lower() in dico and not all(w.lower() in dico for w in repare.split()):
            bilan["ligatures_douteuses"] += 1
            continue
        repare = repare.rstrip()
        # Forme abîmée : glyphe supprimé, ou remplacé par une espace (« dé scalisés »).
        corps = r"(?:-? ?)".join(re.escape(x) for x in re.split(r"[\ue000-\uf8ff]+", m) if x)
        avant = rf"(?<![{LETTRE}\ue000-\uf8ff]){corps}"
        # Avec le mot suivant comme repère : sûr même pour un mot court (« An de » -> « Afin de »),
        # et jamais plus de remplacements que d'occurrences dans le PDF.
        n = 0
        s = PRIVE.sub("", suivant)
        if s:
            md, n = re.subn(avant + rf"(?=[^{LETTRE}]{{1,8}}{re.escape(s)}(?![{LETTRE}]))", repare, md, count=fois)
        # Sans repère : seulement si la forme abîmée n'est pas un mot et la forme réparée en est un.
        if n == 0 and len(abime) >= 3 and abime.lower() not in dico and repare.lower() in dico:
            md, n = re.subn(avant + rf"(?![{LETTRE}])", repare, md)
        if n:
            bilan["ligatures_reparees"] += n
        else:
            bilan["ligatures_non_retrouvees"] += 1
    # 3) Glyphe isolé entre chiffres et unité (« 25 000□€ ») : espace fine.
    md, n = re.subn(r"(?<=[0-9])[\ue000-\uf8ff](?=[€%$])", " ", md)
    bilan["espaces_fines"] += n
    # Glyphe restant hors d'un mot (à côté d'une espace ou d'une ponctuation) : c'est une espace.
    md, n = re.subn(rf"(?<![{LETTRE}])[\ue000-\uf8ff]|[\ue000-\uf8ff](?![{LETTRE}])", " ", md)
    bilan["espaces_fines"] += n
    # Doubles espaces laissés par les réparations, hors tableaux et blocs de code.
    md = "\n".join(l if l.lstrip().startswith("|") or l.startswith("    ") else re.sub(r"(?<=\S)  +(?=\S)", " ", l)
                   for l in md.split("\n"))
    bilan["glyphes_prives_restants"] = len(PRIVE.findall(md))
    return md


def reparer_exposants(md, bilan):
    md, n = re.subn(r"(?<![\d,.])(\d{1,2}) (er|ère|re)(?![" + LETTRE + r"])", r"\1\2", md)
    bilan["exposants"] += n
    return md


OUTILS = {"de", "du", "des", "un", "une", "et", "ou", "à", "au", "aux", "par", "pour", "sur", "dans", "avec", "que", "qui", "mais", "donc", "car", "ni", "sans", "chez"}
PRONOMS = {"je", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles", "le", "la", "les", "moi", "toi", "lui", "leur", "y", "en", "ce", "t"}
VERBE = r"(ons|ez|ais|ait|ois|oit|uis|est|ont|a|e|é|ai|as|dit|fait|peut|veut|faut|doit|sait|vaut)$"


def reparer_cesures(md, dico, bilan):
    if not dico:
        return md
    # Docling laisse « exem- ple » (césure) mais aussi « peut- être » (vrai trait d'union en fin de ligne).
    def f(x):
        a, b = x.group(1), x.group(2)
        if (a + b).lower() in dico and f"{a}-{b}".lower() not in dico:
            bilan["cesures"] += 1
            return a + b
        if f"{a}-{b}".lower() not in dico:
            # Ligature perdue ET coupée en fin de ligne : « modi- cation » -> « modification »
            for c in CANDIDATS:
                if (a + c + b).lower() in dico:
                    bilan["cesures"] += 1; bilan["ligatures_reparees"] += 1
                    return a + c + b
        if b.lower() in OUTILS:  # « valeurs – de » : un tiret, pas un mot composé
            return x.group(0)
        if b.lower() in PRONOMS and not re.search(VERBE, a.lower()) and f"{a}-{b}".lower() not in dico:
            return x.group(0)  # « investissements – on »
        bilan["traits_union"] += 1
        return f"{a}-{b}"
    return re.sub(rf"(?<![{LETTRE}])([{LETTRE}]{{2,}})- ([a-zà-öø-ÿœ]{{2,}})(?![{LETTRE}])", f, md)


def _module(nom):
    """Modules voisins (forme_docx, forme_pdf) : chargés depuis le dossier de ce script (lancé avec -I)."""
    import importlib, os
    ici = os.path.dirname(os.path.abspath(__file__))
    if ici not in sys.path:
        sys.path.insert(0, ici)
    return importlib.import_module(nom)


def ameliorer(md, source=None, dico_chemin="/usr/share/dict/french"):
    bilan = Counter()
    dico = charger_dico(dico_chemin)
    md = unicodedata.normalize("NFC", md)
    ext = source.lower().rsplit(".", 1)[-1] if source else ""
    pdf = source if ext == "pdf" else None
    if ext == "docx":
        try:
            md = _module("forme_docx").mettre_en_forme(md, source, bilan)
        except Exception as e:  # la mise en forme ne doit jamais faire perdre la conversion
            bilan["forme_docx_erreur"] = 1
            print(f"forme_docx : {type(e).__name__}: {e}", file=sys.stderr)
    # PDF : la remise en page (forme_pdf.py) est faite avant, depuis l'export JSON de Docling.
    md = reparer_ligatures(md, pdf, dico, bilan)
    md = reparer_exposants(md, bilan)
    md = reparer_cesures(md, dico, bilan)
    if not dico:
        bilan["dico_absent"] = 1
    return md, bilan


def main(argv):
    args, dico = [], "/usr/share/dict/french"
    it = iter(argv)
    for a in it:
        if a == "--dico":
            dico = next(it)
        else:
            args.append(a)
    if not args:
        print(__doc__, file=sys.stderr); return 1
    md = open(args[0], encoding="utf-8").read()
    md, bilan = ameliorer(md, args[1] if len(args) > 1 else None, dico)
    sys.stdout.write(md)
    print("Corrections : " + (", ".join(f"{k}={v}" for k, v in sorted(bilan.items())) or "aucune"), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
