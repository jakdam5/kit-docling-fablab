"""Mise en forme après Docling pour un Word (.docx). Local, sans IA ni réseau (python-docx, installé avec Docling).

Docling lit très bien le texte d'un Word, mais quand l'auteur a fait ses titres « à la main »
(style Normal + gras + plus grand ou en couleur, comme dans la plupart des CV), il n'en fait que du gras.
Ce module relit le .docx pour :
1. retrouver ces titres « visuels » et leur niveau (taille puis couleur) ;
2. défaire un tableau de mise en page (une ligne, une seule cellule avec du texte, ex. en-tête de CV avec photo) ;
3. écrire les puces « • » tapées à la main en liste Markdown.
Il ne change aucun mot : il ne fait que déplacer des marques de structure.
"""
import re
from collections import Counter

import docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.text.hyperlink import Hyperlink

PUCE = re.compile(r"^[•▪●◦‣∙·–]\s+")


def _runs(p):
    return [r for r in p.runs if r.text.strip()]


def _taille(r, p, defaut):
    if r.font.size:
        return r.font.size.pt
    st = p.style
    while st is not None:
        if st.font is not None and st.font.size:
            return st.font.size.pt
        st = st.base_style
    return defaut


def _couleur(r):
    try:
        if r.font.color is not None and r.font.color.type is not None and r.font.color.rgb is not None:
            c = str(r.font.color.rgb)
            return None if c in ("000000", "auto") else c
    except (AttributeError, ValueError):
        pass
    return None


def _gras(r, p):
    if r.bold is not None:
        return r.bold
    st = p.style
    while st is not None:
        if st.font is not None and st.font.bold is not None:
            return st.font.bold
        st = st.base_style
    return False


def _tous_paragraphes(d):
    for el in d.element.body.iterchildren():
        if el.tag == qn("w:p"):
            yield Paragraph(el, d), None
        elif el.tag == qn("w:tbl"):
            t = Table(el, d)
            for row in t.rows:
                for c in row.cells:
                    for p in c.paragraphs:
                        yield p, t


def analyser(chemin):
    d = docx.Document(chemin)
    paras = list(_tous_paragraphes(d))
    # Taille du corps de texte : la plus fréquente, pondérée par le nombre de caractères.
    tailles = Counter()
    for p, _ in paras:
        for r in _runs(p):
            tailles[_taille(r, p, 11.0)] += len(r.text)
    corps = tailles.most_common(1)[0][0] if tailles else 11.0
    candidats = []
    for p, t in paras:
        txt = p.text.strip()
        rs = _runs(p)
        if not rs or len(txt) > 120 or PUCE.match(txt) or p.style.name.lower().startswith(("heading", "titre", "title")):
            continue
        if not all(_gras(r, p) for r in rs):
            continue
        tl = max(_taille(r, p, corps) for r in rs)
        col = _couleur(rs[0])
        if tl > corps + 0.1 or col is not None:
            candidats.append((txt, (tl, col is not None)))
    cles = sorted({k for _, k in candidats}, key=lambda k: (-k[0], not k[1]))
    niveaux = {k: min(i + 1, 6) for i, k in enumerate(cles)}
    titres = [(txt, niveaux[k]) for txt, k in candidats]
    # Tableaux de mise en page : une ligne, une seule cellule contenant du texte.
    mise_en_page = []
    for el in d.element.body.iterchildren():
        if el.tag != qn("w:tbl"):
            continue
        t = Table(el, d)
        if len(t.rows) != 1:
            continue
        pleines = [c for c in t.rows[0].cells if c.text.strip()]
        if len(pleines) == 1:
            mise_en_page.append([p for p in pleines[0].paragraphs if p.text.strip()])
    return titres, mise_en_page


def _md_paragraphe(p):
    """Rend un paragraphe Word en Markdown (gras d'ensemble, liens)."""
    morceaux = []
    for x in p.iter_inner_content():
        if isinstance(x, Hyperlink):
            url = x.address or ""
            morceaux.append(f"[{x.text}]({url})" if url else x.text)
        else:
            morceaux.append(x.text)
    txt = "".join(morceaux).strip()
    rs = _runs(p)
    if rs and all(_gras(r, p) for r in rs) and "[" not in txt:
        txt = f"**{txt}**"
    return txt


def _cle(s):
    return re.sub(r"[\W_]+", "", re.sub(r"\]\([^)]*\)", "", s)).lower()


def mettre_en_forme(md, chemin, bilan):
    titres, mise_en_page = analyser(chemin)
    lignes = md.split("\n")
    # 2. Tableau de mise en page -> paragraphes (un par ligne Word).
    for paras in mise_en_page:
        debut = _cle(paras[0].text)[:30]
        for i, l in enumerate(lignes):
            if l.startswith("|") and debut and debut in _cle(l):
                j = i
                while j < len(lignes) and lignes[j].startswith("|"):
                    j += 1
                nouveau = [_md_paragraphe(p) for p in paras]
                lignes[i:j] = ["\n".join(nouveau)]
                bilan["tableaux_mise_en_page"] += 1
                break
    md = "\n".join(lignes)
    # 1. Titres visuels.
    niveau_de = {_cle(t): n for t, n in titres}
    sortie = []
    for l in md.split("\n"):
        s = l.strip()
        nu = re.sub(r"^\*\*(.*)\*\*$", r"\1", s)
        k = _cle(nu)
        if k and k in niveau_de and not s.startswith(("#", "|", "-")) and (s.startswith("**") or nu == s):
            sortie.append("#" * niveau_de[k] + " " + nu.replace("**", ""))
            bilan["titres_docx"] += 1
            if sortie[-1] and len(sortie) > 1 and sortie[-2].strip():
                sortie.insert(len(sortie) - 1, "")
            continue
        sortie.append(l)
    md = "\n".join(sortie)
    # 3. Puces tapées à la main -> liste Markdown, sans ligne vide entre deux puces.
    md, n = re.subn(r"^[•▪●◦‣∙]\s+", "- ", md, flags=re.M)
    bilan["puces"] += n
    md = re.sub(r"(?m)^(- .*)\n\n(?=- )", r"\1\n", md)
    md = re.sub(r"(?m)^(- .*)\n\n(?=- )", r"\1\n", md)
    return md
