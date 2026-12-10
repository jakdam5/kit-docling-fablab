"""Remise en page d'un PDF après Docling, à partir de son export JSON (positions des blocs) et de la couche
texte du PDF (tailles et graisse des caractères). Local, sans IA ni réseau (docling-core et pypdfium2,
installés avec Docling).

Usage : python3 -I forme_pdf.py <document.json> [<source.pdf>]   (Markdown sur la sortie standard, bilan sur stderr)

Ce que Docling fait mal sur les formulaires et courriers (banc du 10/12), et ce qui est corrigé ici :
1. En-têtes répétés en haut de chaque page (titre, références client) : gardés une fois.
2. Zones « libellé : valeur » côte à côte (partie A | partie B) : Docling les lit colonne par colonne.
   -> tableau à deux colonnes aligné ligne par ligne ; si les deux moitiés ne sont pas alignées
   (encadré « caractéristiques du contrat »), moitié gauche puis moitié droite, en « libellé | valeur ».
   Une zone que Docling range en fin de page est remise à sa hauteur.
3. Deux colonnes de texte lues comme une seule ligne -> recoupées à la gouttière, colonne gauche puis droite.
4. Niveaux de titres : 1er titre en haut de la 1re page en « # », les autres d'après la taille de police ;
   un « titre » de la taille du texte et en minuscules (« Indication des sources : ») redevient du gras.
5. Cases à cocher : une puce « • » n'est pas une case ; le « X » ou « C] » lu dans la case est retiré.
6. Tableau coupé par un saut de page (même en-tête) : recollé.
Aucun mot n'est réécrit : seuls l'ordre, la structure et les doublons d'en-tête changent.
"""
import copy, ctypes, math, re, statistics, sys
from collections import Counter, defaultdict

from docling_core.types.doc import (DoclingDocument, DocItemLabel, GroupLabel, TableItem, PictureItem, ListItem,
                                    SectionHeaderItem, TextItem, TitleItem)

try:
    import pypdfium2 as pdfium
except ImportError:  # sans pypdfium2 : pas de tailles de police, le reste fonctionne
    pdfium = None


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", s.lower())).strip()


def entete_probable(b):
    """Titre de colonne : étiqueté titre par Docling, ou en majuscules ET en gras (un nom en majuscules n'en est pas un)."""
    return b.kind == "titre" or (majuscules(b.text) and getattr(b, "part_gras", 0) >= 0.9)


def majuscules(s):
    lettres = [c for c in s if c.isalpha()]
    return len(lettres) >= 3 and sum(c.isupper() for c in lettres) / len(lettres) > 0.8


class Polices:
    """Taille et graisse des caractères de chaque page (couche texte du PDF)."""

    def __init__(self, pdf):
        self.pages = {}
        if not pdfium or not pdf:
            return
        try:
            doc = pdfium.PdfDocument(pdf)
        except Exception:
            return
        raw = pdfium.raw
        self.noms = {}
        buf = ctypes.create_string_buffer(256)
        for i in range(len(doc)):
            tp = doc[i].get_textpage()
            car, noms = [], []
            mat = raw.FS_MATRIX()
            for k in range(tp.count_chars()):
                try:
                    l, b, r, t = tp.get_charbox(k)
                except Exception:
                    continue
                n = raw.FPDFText_GetFontInfo(tp.raw, k, buf, 256, None)
                nom = buf.value.decode("latin-1", "replace") if 0 < n <= 256 else ""
                poids = raw.FPDFText_GetFontWeight(tp.raw, k)
                # graisse absente ou mal renseignée : le nom de la police le dit souvent
                if poids < 600 and re.search(r"bold|black|heavy|semibold|demi", nom, re.I):
                    poids = 700
                # Taille réelle = taille de police x échelle de la matrice (certains PDF écrivent en corps 1 agrandi).
                taille = raw.FPDFText_GetFontSize(tp.raw, k)
                if raw.FPDFText_GetMatrix(tp.raw, k, mat):
                    echelle = math.hypot(mat.c, mat.d)
                    if echelle > 0:
                        taille *= echelle
                car.append(((l + r) / 2, (b + t) / 2, taille, poids))
                noms.append(nom)
            self.pages[i + 1] = (car, tp)
            self.noms[i + 1] = noms

    def police(self, page, bb):
        """Police la plus fréquente dans la boîte (nom), ou None."""
        car, _ = self.pages.get(page, ([], None))
        c = Counter(n for (x, y, s, w), n in zip(car, self.noms.get(page, [])) if n and s > 0
                    and bb.l - 1 <= x <= bb.r + 1 and bb.b - 1 <= y <= bb.t + 1)
        return c.most_common(1)[0][0] if c else None

    def mesure(self, page, bb):
        """(taille médiane, part de gras) des caractères dans la boîte (repère PDF, origine en bas)."""
        car, _ = self.pages.get(page, ([], None))
        sel = [(s, w) for x, y, s, w in car if bb.l - 1 <= x <= bb.r + 1 and bb.b - 1 <= y <= bb.t + 1 and s > 0]
        if not sel:
            return None, 0
        return statistics.median(s for s, _ in sel), sum(1 for _, w in sel if w >= 600) / len(sel)

    def lignes(self, page, bb):
        """Texte de la boîte ligne par ligne, de haut en bas (l'ordre du fichier peut être inversé)."""
        car, tp = self.pages.get(page, ([], None))
        ys = sorted({round(y) for x, y, s, w in car if bb.l - 1 <= x <= bb.r + 1 and bb.b - 1 <= y <= bb.t + 1}, reverse=True)
        bandes = []
        for y in ys:
            if bandes and bandes[-1][0] - y <= 4.5:
                bandes[-1].append(y)
            else:
                bandes.append([y])
        out = []
        for bd in bandes:
            t = tp.get_text_bounded(left=bb.l - 1, bottom=min(bd) - 1, right=bb.r + 1, top=max(bd) + 1)
            t = re.sub(r"\s+", " ", t or "").strip()
            if t:
                out.append(t)
        return out

    def police_symbole_au_debut(self, page, bb):
        """Le 1er caractère de la boîte est-il dans une police de symboles (puce « l » de Wingdings) ?"""
        car, tp = self.pages.get(page, ([], None))
        if tp is None:
            return False
        for k in range(tp.count_chars()):
            l, b, r, t = tp.get_charbox(k)
            if bb.l - 1 <= (l + r) / 2 <= bb.r + 1 and bb.b - 1 <= (b + t) / 2 <= bb.t + 1:
                buf = ctypes.create_string_buffer(128)
                n = pdfium.raw.FPDFText_GetFontInfo(tp.raw, k, buf, 128, None)
                nom = buf.raw[:max(n - 1, 0)].decode("latin-1", "replace") if n else ""
                return bool(re.search(r"wingding|symbol|dingbat|zapf", nom, re.I))
        return False

    def texte(self, page, l, b, r, t):
        _, tp = self.pages.get(page, (None, None))
        return tp.get_text_bounded(left=l, bottom=b, right=r, top=t) if tp is not None else None


class Bloc:
    def __init__(self, kind, text, page=None, bb=None, groupe=None):
        self.kind, self.text, self.page, self.bb, self.groupe = kind, text, page, bb, groupe
        self.niveau = None
        self.gras = False
        self.marque = ""
        self.tableau = None
        self.supprime = False
        self.colonne = None

    @property
    def yc(self):
        return (self.bb.t + self.bb.b) / 2


def _groupe_kv(item, doc):
    p = item.parent
    while p is not None:
        g = p.resolve(doc)
        if getattr(g, "label", None) == GroupLabel.KEY_VALUE_AREA:
            return g.self_ref
        p = getattr(g, "parent", None)
    return None


NUM_PAGE = re.compile(r"^\s*(page\s*)?\d{1,4}\s*(/|sur|of)\s*\d{1,4}\s*$|^\s*(page\s*)?\d{1,4}\s*$", re.I)


def entetes_pieds(doc):
    """En-têtes et pieds de page (rangés à part par Docling) : chacun une fois, sans les numéros de page."""
    tetes, pieds, vus = [], [], set()
    for t in doc.texts:
        if t.label not in (DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER):
            continue
        txt = t.text.strip()
        k = re.sub(r"\d+", "", norm(txt)).strip()  # « 12 Partie 3 … » et « Partie 3 … 13 » : même en-tête
        if not k or k in vus or NUM_PAGE.match(txt):
            continue
        vus.add(k)
        (tetes if t.label == DocItemLabel.PAGE_HEADER else pieds).append(txt)
    return tetes, pieds


NOMBRE = re.compile(r"^[-+]?\d{1,3}(?:[ \u00a0\u202f.]\d{3})*(?:,\d+)?%?$|^\d+(?:[.,]\d+)?$|^\d{1,2}/\d{1,2}/\d{2,4}$")


def _nb_nombres(t):
    """Nombre de valeurs (nombres, dates) dans une cellule : « 7 8 » = 2, « 1 234,56 » = 1."""
    t = t.strip()
    if not t:
        return 0
    if NOMBRE.match(t):
        return 1
    parts = t.split()
    # regrouper les milliers « 1 234,56 »
    n, i = 0, 0
    while i < len(parts):
        j = i + 1
        while j < len(parts) and re.fullmatch(r"\d{3}(,\d+)?", parts[j]) and re.fullmatch(r"\d{1,3}", parts[j - 1] if j - 1 == i else "x"):
            j += 1
        if NOMBRE.match(" ".join(parts[i:j])):
            n += 1
        else:
            return 0  # texte : pas une cellule de valeurs
        i = j
    return n


def reparer_tableau(item, doc, polices, page):
    """Tableau de valeurs (échéancier…) dont Docling a fusionné ou coupé des lignes (« 7 8 » dans une case) :
    corps reconstruit depuis la couche texte, ligne par ligne, avec les colonnes trouvées par Docling.
    Accepté seulement si l'on retrouve exactement les mêmes mots. Sinon None."""
    if pdfium is None or page not in polices.pages:
        return None
    data = item.data
    cells = data.table_cells
    if not cells:
        return None
    suspect = any(not c.column_header and _nb_nombres(c.text) >= 2 for c in cells)
    if not suspect:
        return None
    H = doc.pages[page].size.height
    bb = item.prov[0].bbox
    if bb.coord_origin.name != "BOTTOMLEFT":
        bb = bb.to_bottom_left_origin(page_height=H)
    cb = lambda c: c.bbox.to_bottom_left_origin(page_height=H) if c.bbox.coord_origin.name != "BOTTOMLEFT" else c.bbox
    ncol = data.num_cols
    gauche, droite = [1e9] * ncol, [-1e9] * ncol
    for c in cells:
        if c.bbox is None or c.col_span != 1:
            continue
        x = cb(c)
        gauche[c.start_col_offset_idx] = min(gauche[c.start_col_offset_idx], x.l)
        droite[c.start_col_offset_idx] = max(droite[c.start_col_offset_idx], x.r)
    if any(g > 1e8 for g in gauche):
        return None
    bornes = [bb.l - 2] + [(droite[i] + gauche[i + 1]) / 2 for i in range(ncol - 1)] + [bb.r + 2]
    if any(a >= b for a, b in zip(bornes, bornes[1:])):
        return None
    entetes = [c for c in cells if c.column_header and c.bbox is not None]
    bas_entete = min((cb(c).b for c in entetes), default=bb.t)
    corps_bb = type(bb)(l=bb.l, t=bas_entete - 0.5, r=bb.r, b=bb.b, coord_origin=bb.coord_origin)
    car, tp = polices.pages[page]
    ys = sorted({round(y, 1) for x, y, _, _ in car if corps_bb.l <= x <= corps_bb.r and corps_bb.b <= y <= corps_bb.t}, reverse=True)
    bandes = []
    for y in ys:
        if bandes and bandes[-1][0] - y <= 4.5:  # une ligne : centres des glyphes à moins de 4,5 pt
            bandes[-1].append(y)
        else:
            bandes.append([y])
    lignes = []
    for bd in bandes:
        ligne = []
        for i in range(ncol):
            t = tp.get_text_bounded(left=bornes[i], bottom=min(bd) - 1.5, right=bornes[i + 1], top=max(bd) + 1.5)
            ligne.append(re.sub(r"\s+", " ", t or "").strip())
        if any(ligne):
            lignes.append(ligne)
    docling_corps = [c.text for c in cells if not c.column_header]
    mots = lambda xs: sorted(w for x in xs for w in x.split())
    if mots(docling_corps) != mots([v for l in lignes for v in l]):
        return None
    # en-tête : texte des cellules d'en-tête par colonne
    tete = [""] * ncol
    for c in sorted(entetes, key=lambda c: c.start_row_offset_idx):
        i = c.start_col_offset_idx
        tete[i] = (tete[i] + " " + c.text).strip() if c.text not in tete[i] else tete[i]
    md = ["| " + " | ".join(tete) + " |", "|" + "---|" * ncol]
    md += ["| " + " | ".join(v.replace("|", "\\|") for v in l) + " |" for l in lignes]
    return "\n".join(md)


def blocs_du_document(doc, polices=None):
    out = []
    for item, _ in doc.iterate_items(with_groups=False):
        p = getattr(item, "prov", None)
        page, bb = (p[0].page_no, p[0].bbox) if p else (None, None)
        if bb is not None and bb.coord_origin.name != "BOTTOMLEFT":
            bb = bb.to_bottom_left_origin(page_height=doc.pages[page].size.height)
        lab = item.label
        if isinstance(item, PictureItem) or lab in (DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER):
            continue
        if isinstance(item, TableItem):
            b = Bloc("table", "", page, bb)
            refait = reparer_tableau(item, doc, polices, page) if polices is not None else None
            b.tableau = refait or item.export_to_markdown(doc=doc)
            if refait:
                b.refait = True
            out.append(b); continue
        if not isinstance(item, TextItem) or not item.text.strip():
            continue
        parent = item.parent.resolve(doc) if item.parent is not None else None
        if isinstance(parent, TableItem):  # légende : déjà écrite avec le tableau
            continue
        txt = item.text.strip()
        g = _groupe_kv(item, doc)
        if lab in (DocItemLabel.CHECKBOX_SELECTED, DocItemLabel.CHECKBOX_UNSELECTED):
            b = Bloc("case", txt, page, bb, g)
            b.marque = "- [x]" if lab == DocItemLabel.CHECKBOX_SELECTED else "- [ ]"
        elif isinstance(item, ListItem):
            b = Bloc("liste", txt, page, bb, g)
            m = (item.marker or "").strip()
            b.marque = m if re.fullmatch(r"\(?\w{1,3}[.)]", m) else "-"
        elif isinstance(item, (SectionHeaderItem, TitleItem)):
            b = Bloc("titre", txt, page, bb, g)
            b.niveau_docling = getattr(item, "level", None) if isinstance(item, SectionHeaderItem) else 0
        else:
            b = Bloc("texte", txt, page, bb, g)
        out.append(b)
    return out


# 1. En-têtes répétés ---------------------------------------------------------------------------------
def retirer_entetes_repetes(blocs, bilan, furniture=()):
    """En-tête répété : même texte déjà vu sur une page précédente ET placé, sur sa page, au-dessus de tout
    contenu propre à cette page. Paragraphe long (≥ 25 caractères) répété mot pour mot sur une autre page
    (notes sous un tableau) : gardé une fois."""
    textes = defaultdict(set)
    for b in blocs:
        if b.kind != "table" and b.bb is not None:
            textes[norm(b.text)].add(b.page)
    uniques = defaultdict(list)  # page -> [(haut, bloc)] des blocs propres à la page
    for b in blocs:
        if b.bb is None:
            continue
        if b.kind == "table" or len(textes[norm(b.text)]) == 1:
            uniques[b.page].append((b.bb.t, b))
    haut_unique = lambda b: max((t for t, x in uniques[b.page] if x is not b), default=-1e9)
    vus = defaultdict(set)  # texte -> pages
    cles_pieds = {re.sub(r"\d+", "", norm(t)).strip() for t in furniture}
    for b in blocs:
        if b.kind != "table" and b.bb is not None and re.sub(r"\d+", "", norm(b.text)).strip() in cles_pieds \
                and len(norm(b.text)) >= 8:
            b.supprime = True; bilan["entetes_repetes"] += 1
    candidats = defaultdict(list)
    positions = defaultdict(list)  # texte -> [(page, haut)]
    for b in blocs:
        if b.supprime or b.kind == "table" or b.bb is None:
            continue
        k = norm(b.text)
        anciens = [(p, t) for p, t in positions[k] if p < b.page]
        if len(k) >= 4 and anciens:
            if len(k) >= 25 and b.kind == "texte":
                b.supprime = True; bilan["entetes_repetes"] += 1
            elif b.bb.b > haut_unique(b) - 2:
                # en haut de page : en-tête si à la même hauteur qu'avant, ou si d'autres répétitions l'entourent
                candidats[b.page].append((b, any(abs(t - b.bb.t) < 25 for _, t in anciens)))
        positions[k].append((b.page, b.bb.t))
    for page, cs in candidats.items():
        for b, meme_hauteur in cs:
            if meme_hauteur or len(cs) >= 2:
                b.supprime = True; bilan["entetes_repetes"] += 1
    # Ligne d'en-tête recoupée autrement (« … électronique réf. AB12 ») : en haut de page, au-dessus du contenu
    # propre, tous ses mots déjà vus sur la page précédente à la même hauteur.
    for b in blocs:
        if b.supprime or b.bb is None or b.page == 1 or b.kind == "table" or b.bb.b <= haut_unique(b) - 2:
            continue
        voisins = set()
        for x in blocs:
            if x.page == b.page - 1 and x.bb is not None and x.kind != "table" and abs(x.bb.t - b.bb.t) < 25:
                voisins |= set(norm(x.text).split())
        m = set(norm(b.text).split())
        if m and len(m) >= 2 and m <= voisins:
            b.supprime = True; bilan["entetes_repetes"] += 1


# 2. Zones « libellé : valeur » -----------------------------------------------------------------------
def lignes_par_hauteur(bs, tol=4):
    lignes = []
    for b in sorted(bs, key=lambda b: -b.yc):
        if lignes and abs(lignes[-1][0] - b.yc) < tol:
            lignes[-1][1].append(b)
        else:
            lignes.append([b.yc, [b]])
    return [sorted(l, key=lambda b: b.bb.l) for _, l in lignes]


def gouttiere_entre(bs):
    """Abscisse libre séparant les blocs en deux moitiés (aucun bloc ne la traverse)."""
    if len(bs) < 3:
        return None
    l0, r0 = min(b.bb.l for b in bs), max(b.bb.r for b in bs)
    W = r0 - l0
    if W <= 0:
        return None
    meilleur = None
    x = l0 + 0.25 * W
    while x < l0 + 0.75 * W:
        if all(b.bb.r <= x or b.bb.l >= x for b in bs):
            g = sum(1 for b in bs if b.bb.r <= x); d = len(bs) - g
            if g and d and (meilleur is None or abs(x - (l0 + W / 2)) < abs(meilleur - (l0 + W / 2))):
                meilleur = x
        x += 1
    return meilleur


def cel(bs):
    return " ".join(b.text for b in bs).replace("|", "\\|")


def table_md(rangs, entete=None):
    h = entete or ["", ""]
    out = ["| " + " | ".join(h) + " |", "|---|---|"]
    out += ["| " + " | ".join(r) + " |" for r in rangs]
    return "\n".join(out)


def moitie_en_lignes(bs):
    """Une moitié de zone en lignes « libellé | valeur » ; une ligne de suite (« contrat », « (2) »)
    est recollée à la précédente."""
    if not bs:
        return []
    l0, r0 = min(b.bb.l for b in bs), max(b.bb.r for b in bs)
    milieu = (l0 + r0) / 2
    suite = lambda t: bool(re.match(r"[a-zàâéèêîôûç(]", t))
    rangs = []
    for ln in lignes_par_hauteur(bs):
        if len(ln) >= 2:
            r = [cel(ln[:1]), cel(ln[1:])]
        elif ln[0].bb.l > milieu:  # valeur seule, alignée à droite
            r = ["", cel(ln)]
        else:
            r = [cel(ln), ""]
        if rangs and all(not c or suite(c) for c in r) and any(r) and (
                (r[0] and rangs[-1][0] and not rangs[-1][0].endswith(":")) or (not r[0] and r[1] and rangs[-1][1])):
            rangs[-1] = [(a + " " + c).strip() for a, c in zip(rangs[-1], r)]
            continue
        rangs.append(r)
    return rangs


def zones_kv(blocs, bilan):
    groupes = defaultdict(list)
    for b in blocs:
        if b.groupe is not None and b.kind in ("texte", "titre") and b.bb is not None and not b.supprime:
            groupes[(b.groupe, b.page)].append(b)
    for (_, page), bs in groupes.items():
        if len(bs) < 4:
            continue
        L = max(b.bb.r for b in bs) - min(b.bb.l for b in bs)
        larges = [b for b in bs if b.kind == "titre" and b.bb.r - b.bb.l > 0.4 * L]  # titre centré de l'encadré
        corps = [b for b in bs if b not in larges]
        g = gouttiere_entre(corps)
        if g is None:
            continue
        gauche = [b for b in corps if b.bb.r <= g]
        droite = [b for b in corps if b.bb.l >= g]
        lignes = lignes_par_hauteur(corps)
        doubles = [ln for ln in lignes if any(b.bb.r <= g for b in ln) and any(b.bb.l >= g for b in ln)]
        md = []
        alignee = None
        for t in larges:
            md.append("## " + t.text)
        if len(doubles) >= 0.6 * len(lignes):
            premiere = lignes[0]
            entete = None
            if premiere in doubles and all(entete_probable(b) for b in premiere):
                entete = [cel([b for b in premiere if b.bb.r <= g]), cel([b for b in premiere if b.bb.l >= g])]
                lignes = lignes[1:]
            rangs = [[cel([b for b in ln if b.bb.r <= g]), cel([b for b in ln if b.bb.l >= g])] for ln in lignes]
            md.append(table_md(rangs, entete))
            bilan["zones_alignees"] += 1
            alignee = (g, rangs, entete, larges)
        else:
            md.append(table_md(moitie_en_lignes(gauche) + moitie_en_lignes(droite)))
            bilan["zones_libelle_valeur"] += 1
        premier = min(bs, key=lambda b: blocs.index(b))
        for b in bs:
            b.supprime = True
        premier.supprime, premier.kind, premier.tableau = False, "table", "\n\n".join(md)
        premier.bb = type(premier.bb)(l=min(b.bb.l for b in bs), t=max(b.bb.t for b in bs), r=max(b.bb.r for b in bs),
                                      b=min(b.bb.b for b in bs), coord_origin=premier.bb.coord_origin)
        premier.groupe = ("zone", id(premier))
        premier.alignee = alignee


def zones_geometriques(blocs, largeur, bilan):
    """Blocs côte à côte que Docling n'a pas regroupés : appariés par hauteur, de part et d'autre d'une gouttière."""
    par_page = defaultdict(list)
    for b in blocs:
        if not b.supprime and b.bb is not None:
            par_page[b.page].append(b)
    for page, bs in par_page.items():
        W = largeur(page)
        # Un bloc qui chevauche le milieu de la page (titre centré) sépare les zones.
        cands = [b for b in bs if b.kind in ("texte", "titre") and b.bb.r - b.bb.l < 0.55 * W
                 and not (b.bb.l < W / 2 - 10 and b.bb.r > W / 2 + 10)]
        autres = [b for b in bs if b not in cands]
        lignes = lignes_par_hauteur(cands)
        # suites de lignes non coupées par un bloc pleine largeur
        suites, cur = [], []
        for ln in lignes:
            y = statistics.mean(b.yc for b in ln)
            if cur:
                y0 = cur[-1][1]
                if any(y < x.yc < y0 for x in autres):
                    suites.append(cur); cur = []
            cur.append((ln, y))
        if cur:
            suites.append(cur)
        for suite in suites:
            items = [b for ln, _ in suite for b in ln]
            g = gouttiere_entre(items)
            if g is None:
                continue
            double = lambda ln: any(b.bb.r <= g for b in ln) and any(b.bb.l >= g for b in ln)
            entete = lambda ln: double(ln) and all(entete_probable(b) for b in ln)
            segs, seg = [], []
            for ln, y in suite:
                if seg and entete(ln):
                    segs.append(seg); seg = []
                if not seg and not double(ln):
                    continue
                seg.append((ln, y))
            if seg:
                segs.append(seg)
            for seg in segs:
                # lignes à un seul côté en fin de segment : gardées si elles suivent de près
                ecarts = [a[1] - b[1] for a, b in zip(seg, seg[1:])]
                pas = statistics.median(ecarts) if ecarts else 12
                while seg and not double(seg[-1][0]) and len(seg) > 1 and seg[-2][1] - seg[-1][1] > 1.6 * pas:
                    seg.pop()
                while seg and not double(seg[-1][0]) and len(seg) > 1 and not double(seg[-2][0]):
                    seg.pop()
                lns = [ln for ln, _ in seg]
                n2 = sum(1 for ln in lns if double(ln) and not entete(ln))
                if n2 < 3 or n2 < 0.6 * len(lns):
                    continue
                h = None
                if entete(lns[0]):
                    h = [cel([b for b in lns[0] if b.bb.r <= g]), cel([b for b in lns[0] if b.bb.l >= g])]
                    lns = lns[1:]
                rangs = [[cel([b for b in ln if b.bb.r <= g]), cel([b for b in ln if b.bb.l >= g])] for ln in lns]
                tous = [b for ln, _ in seg for b in ln]
                premier = min(tous, key=lambda b: blocs.index(b))
                for b in tous:
                    b.supprime = True
                premier.supprime, premier.kind, premier.tableau = False, "table", table_md(rangs, h)
                premier.bb = type(premier.bb)(l=min(b.bb.l for b in tous), t=max(b.bb.t for b in tous),
                                              r=max(b.bb.r for b in tous), b=min(b.bb.b for b in tous),
                                              coord_origin=premier.bb.coord_origin)
                premier.alignee = (g, rangs, h, [])
                bilan["zones_alignees"] += 1


def entetes_de_zones(blocs, bilan):
    """Lignes appariées juste au-dessus d'un tableau aligné (Civilité: M. | Civilité: Mme), et deux titres
    (PARTIE A | PARTIE B) : rattachés au tableau, les titres comme en-tête."""
    for z in [b for b in blocs if not b.supprime and getattr(b, "alignee", None)]:
        g, rangs, h, larges = z.alignee
        if h is not None or larges:
            continue
        haut, ajout = z.bb.t, []
        while True:
            dessus = [b for b in blocs if not b.supprime and b is not z and b.page == z.page and b.bb is not None
                      and b.kind in ("texte", "titre") and 0 < b.bb.b - haut < 25 and (b.bb.r <= g or b.bb.l >= g)]
            gch = [b for b in dessus if b.bb.r <= g]; drt = [b for b in dessus if b.bb.l >= g]
            if not (len(gch) == 1 and len(drt) == 1 and abs(gch[0].yc - drt[0].yc) < 4):
                break
            gch[0].supprime = drt[0].supprime = True
            haut = max(gch[0].bb.t, drt[0].bb.t)
            if all(entete_probable(b) for b in (gch[0], drt[0])):
                h = [gch[0].text, drt[0].text]
                break
            ajout.insert(0, [gch[0].text, drt[0].text])
        if h is not None or ajout:
            z.tableau = z.tableau.replace(table_md(rangs, None), table_md(ajout + rangs, h))
            z.alignee = (g, ajout + rangs, h, larges)
            bilan["entetes_de_zone"] += 1


def remettre_dans_ordre(blocs, polices, bilan):
    """Texte d'un bloc dont les lignes sont rangées à l'envers dans le fichier (« 29000 VILLE 12 RUE DES MOUETTES …
    Monsieur … ») : remis de haut en bas, seulement si ce sont exactement les mêmes mots.
    Puce dessinée avec une police de symboles (« l » de Wingdings) : devient une puce de liste."""
    for b in blocs:
        if b.kind not in ("texte", "titre") or b.bb is None:
            continue
        if re.match(r"^[lnquv§] ", b.text) and polices.police_symbole_au_debut(b.page, b.bb):
            b.text, b.kind, b.marque = b.text[2:], "liste", "-"
            bilan["puces_symboles"] += 1
            continue
        if b.bb.t - b.bb.b < 12:
            continue
        lg = polices.lignes(b.page, b.bb)
        if len(lg) < 2:
            continue
        t = " ".join(lg)
        if t != b.text and sorted(t.split()) == sorted(b.text.split()):
            b.text = "\n".join(lg) if b.kind == "texte" and all(len(x) < 60 for x in lg) else t
            bilan["lignes_remises_dans_ordre"] += 1


def titres_avant_leur_contenu(blocs, bilan):
    """Titre placé par Docling après les lignes qu'il chapeaute (même colonne, juste en dessous) : remis avant."""
    out = list(blocs)
    for h in [b for b in blocs if b.kind == "titre" and b.bb is not None]:
        i = out.index(h)
        chaine, bas = [], h.bb.b
        for _ in range(12):
            suiv = [x for x in out[:i] if x.page == h.page and x.bb is not None and x not in chaine and x.kind != "table"
                    and abs(x.bb.l - h.bb.l) < 8 and 0 <= bas - x.bb.t < 9]
            if not suiv:
                break
            x = max(suiv, key=lambda x: x.bb.t)
            chaine.append(x); bas = x.bb.b
        if chaine:
            j = min(out.index(x) for x in chaine)
            out.remove(h)
            for x in chaine:
                out.remove(x)
            out[j:j] = [h] + sorted(chaine, key=lambda x: -x.bb.t)
            bilan["titres_remis_avant"] += 1
    return out


def remonter_colonnes(blocs, bilan):
    """Bloc de colonne que Docling a rejeté plus bas (après un tableau ou des notes situés sous lui) :
    remis juste après les blocs de l'autre colonne qui sont à sa hauteur."""
    out = list(blocs)
    i = 1
    while i < len(out):
        b, prec = out[i], out[i - 1]
        if b.bb is None or prec.bb is None or b.page != prec.page or b.bb.b < prec.bb.t + 20:
            i += 1; continue
        # suite descendante de blocs qui remontent ainsi
        run, j = [b], i + 1
        while j < len(out) and out[j].page == b.page and out[j].bb is not None and out[j].bb.t <= run[-1].bb.t + 2 \
                and out[j].bb.t > run[-1].bb.b - 30 and out[j].kind != "table":
            run.append(out[j]); j += 1
        haut, bas = max(x.bb.t for x in run), min(x.bb.b for x in run)
        l0, r0 = min(x.bb.l for x in run), max(x.bb.r for x in run)
        avant = [x for x in out[:i] if x.page == b.page and x.bb is not None]
        mal_places = [x for x in avant if x.bb.t < bas - 5 and min(x.bb.r, r0) - max(x.bb.l, l0) > 0.3 * (r0 - l0)]
        if not mal_places:
            i = j; continue
        cotes = [x for x in avant if x.bb.b < haut and x.bb.t > bas and min(x.bb.r, r0) - max(x.bb.l, l0) <= 0]
        k = (max(out.index(x) for x in cotes) + 1) if cotes else out.index(mal_places[0])
        if k >= i:
            i = j; continue
        for x in run:
            out.remove(x)
        out[k:k] = run
        bilan["colonnes_remontees"] += 1
        i = j
    return out


def replacer_groupes(blocs, bilan):
    """Une zone que Docling a rangée en fin de page est remise juste avant le premier bloc situé sous elle."""
    out = list(blocs)
    deja = set()
    for b in list(out):
        if b.groupe is None or b.supprime or b.bb is None or (b.groupe, b.page) in deja:
            continue
        deja.add((b.groupe, b.page))
        membres = [x for x in out if x.groupe == b.groupe and x.page == b.page]
        bas = min(x.bb.b for x in membres)
        sous = lambda x: x.page == b.page and x.groupe != b.groupe and not x.supprime and x.bb is not None and x.bb.t < bas - 5
        cible = next((j for j, x in enumerate(out) if sous(x)), None)
        if cible is not None and cible < out.index(membres[0]):
            for x in membres:
                out.remove(x)
            cible = next(j for j, x in enumerate(out) if sous(x))
            out[cible:cible] = membres
            bilan["zones_replacees"] += 1
    return out


# 3. Deux colonnes de texte lues comme une ligne --------------------------------------------------------
def recouper_gouttieres(blocs, polices, largeur, bilan):
    par_page = defaultdict(list)
    for b in blocs:
        if b.kind == "texte" and b.bb is not None and not b.supprime and b.groupe is None:
            par_page[b.page].append(b)
    nouveaux = {}
    for page, bs in par_page.items():
        for b in bs:
            # Gouttière confirmée par des voisins proches entièrement à gauche et entièrement à droite.
            # Les deux colonnes doivent être larges (au moins 30 % de la page chacune) : sinon c'est un
            # « libellé  valeur » d'une même colonne, pas deux colonnes de texte.
            W = largeur(page)
            proches = [x for x in bs if x is not b and abs(x.yc - b.yc) < 160]
            meilleur = None
            for y in proches:
                g_items = [x for x in proches if x.bb.r < y.bb.l and y.bb.l - x.bb.r < 25 and abs(x.bb.l - b.bb.l) < 5]
                if len(g_items) < 2:
                    continue
                g = (max(x.bb.r for x in g_items) + y.bb.l) / 2
                if g - b.bb.l >= 0.3 * W and y.bb.r - g >= 0.3 * W and b.bb.r > g + 20:
                    meilleur = g
            if meilleur is None:
                continue
            gt = polices.texte(page, b.bb.l - 1, b.bb.b - 1, meilleur, b.bb.t + 1)
            dt = polices.texte(page, meilleur, b.bb.b - 1, b.bb.r + 1, b.bb.t + 1)
            if not gt or not dt or not gt.strip() or not dt.strip():
                continue
            nett = lambda s: re.sub(r"\s+", " ", re.sub(r"[\ufffe\u00ad]\r?\n", "", s)).strip()
            bg, bd = copy.copy(b), copy.copy(b)
            bg.text, bd.text = nett(gt), nett(dt)
            bg.bb = type(b.bb)(l=b.bb.l, t=b.bb.t, r=meilleur, b=b.bb.b, coord_origin=b.bb.coord_origin)
            bd.bb = type(b.bb)(l=meilleur, t=b.bb.t, r=b.bb.r, b=b.bb.b, coord_origin=b.bb.coord_origin)
            bg.colonne, bd.colonne = ("g", meilleur), ("d", meilleur)
            nouveaux[id(b)] = [bg, bd]
            bilan["gouttieres"] += 1
    if not nouveaux:
        return blocs
    out = []
    for b in blocs:
        out += nouveaux.get(id(b), [b])
    # Suite de blocs en deux colonnes autour des blocs recoupés : la gauche d'abord.
    res, i = [], 0
    while i < len(out):
        b = out[i]
        if b.colonne is None:
            res.append(b); i += 1; continue
        g = b.colonne[1]
        cote_ok = lambda x: x.kind == "texte" and x.page == b.page and x.bb is not None and (
            x.colonne is not None or x.bb.r <= g + 3 or x.bb.l >= g - 3)
        debut = len(res)
        while debut > 0 and cote_ok(res[debut - 1]) and res[debut - 1].bb.b < b.bb.t + 40:
            debut -= 1
        groupe = res[debut:]; del res[debut:]
        j = i
        while j < len(out) and cote_ok(out[j]):
            groupe.append(out[j]); j += 1
        cote = lambda x: x.colonne[0] if x.colonne else ("g" if x.bb.r <= g + 3 else "d")
        gauche = sorted([x for x in groupe if cote(x) == "g"], key=lambda x: -x.bb.t)
        droite = sorted([x for x in groupe if cote(x) == "d"], key=lambda x: -x.bb.t)
        res += fusionner_suites(gauche) + fusionner_suites(droite)
        i = j
    return res


def fusionner_suites(bs):
    """Recolle une phrase coupée en deux blocs (fin sans ponctuation, suite en minuscule)."""
    out = []
    for b in bs:
        if out and not re.search(r"[.:;!?»)]$", out[-1].text) and re.match(r"[a-zàâéèêîôûç]", b.text):
            out[-1].text += " " + b.text
        else:
            out.append(b)
    return out


# 4. Titres et gras ---------------------------------------------------------------------------------
def titres_et_gras(blocs, polices, hauteur, largeur, bilan):
    corps = Counter()
    mesures = {}
    for b in blocs:
        if b.bb is not None and b.kind in ("texte", "titre", "liste", "case"):
            mesures[id(b)] = polices.mesure(b.page, b.bb)
            if b.kind == "texte" and mesures[id(b)][0]:
                corps[round(mesures[id(b)][0], 1)] += len(b.text)
    taille_corps = corps.most_common(1)[0][0] if corps else None
    pc = Counter()
    for b in blocs:
        if b.kind == "texte" and b.bb is not None and len(b.text) > 80:
            pc[polices.police(b.page, b.bb)] += len(b.text)
    police_corps = pc.most_common(1)[0][0] if pc else None
    # Ligne seule, toute en gras, centrée, sans ponctuation finale : un titre que Docling a pris pour du texte.
    for b in blocs:
        if b.kind == "texte" and b.bb is not None and id(b) in mesures and mesures[id(b)][1] >= 0.9 \
                and b.bb.t - b.bb.b < 2.2 * (mesures[id(b)][0] or 10) and len(b.text) < 160 \
                and not re.search(r"[:.;,]$", b.text):
            W = largeur(b.page)
            if abs((b.bb.l + b.bb.r) / 2 - W / 2) < 15 and b.bb.l > 0.1 * W:
                b.kind, b.centre = "titre", True; bilan["titres_centres"] += 1
    titres = [b for b in blocs if b.kind == "titre" and not b.supprime]
    premier = None
    hauts = [b for b in titres if b.page == 1 and b.bb is not None and b.bb.t > 0.6 * hauteur(1)]
    if hauts:  # titre du document : le plus grand en haut de la 1re page (le premier à égalité)
        premier = max(hauts, key=lambda b: (round(mesures.get(id(b), (0, 0))[0] or 0, 1), -titres.index(b)))
    # « Titre » de la taille du texte, en minuscules, qui est en fait un libellé (« Indication des sources : »)
    # ou une ligne en gras partiel (« Numéro d'enregistrement consultable sur le site … ») -> gras.
    for b in titres:
        s, g = mesures.get(id(b), (None, 0))
        # du texte courant (pas une police de titre) : en gras avec « : » final, gras partiel,
        # ou même police que le texte courant avec « : » final
        libelle = (b.text.rstrip().endswith(":") and (g >= 0.9 or (police_corps and polices.police(b.page, b.bb) == police_corps))) \
            or 0 < g < 0.9
        if b is not premier and not getattr(b, "centre", False) and taille_corps and s and s <= taille_corps + 0.3 \
                and not majuscules(b.text) and libelle:
            b.kind, b.gras = "texte", True; bilan["titres_en_gras"] += 1
    titres = [b for b in titres if b.kind == "titre"]
    if premier is not None:
        premier.niveau = 1
    autres = [b for b in titres if b is not premier]
    # Titres numérotés (Section 1, 1, 1.1…) : Docling en déduit déjà bien les niveaux (--heading-hierarchy).
    numerote = re.compile(r"^(section|partie|chapitre|titre|annexe)\s+\w+|^\d+(\.\d+)*\.?\s|^[IVX]+[.)]?\s|^[A-H][.)]\s", re.I)
    if autres and sum(1 for b in autres if numerote.match(b.text)) >= 0.4 * len(autres) and \
            any(getattr(b, "niveau_docling", None) for b in autres):
        for b in autres:
            b.niveau = min((getattr(b, "niveau_docling", None) or 1) + 1, 6)
        bilan["titres"] += len(titres)
        bilan["niveaux_docling"] = 1
        return _gras_paragraphes(blocs, mesures, bilan)
    # Titre sans couche texte sur une page qui en a une : texte d'une image (bandeau publicitaire) lu par OCR,
    # pas un titre du document -> gras.
    for b in list(autres):
        if not mesures.get(id(b), (None, 0))[0] and polices.pages.get(b.page, ([], None))[0]:
            b.kind, b.gras = "texte", True; autres.remove(b); bilan["titres_d_image_en_gras"] += 1
    tailles = {id(b): round(mesures.get(id(b), (0, 0))[0] or 0) for b in autres}
    rang = {t: i for i, t in enumerate(sorted(set(tailles.values()), reverse=True))}
    for b in autres:
        b.niveau = min(2 + rang[tailles[id(b)]], 6)
    bilan["titres"] += len(titres)
    _gras_paragraphes(blocs, mesures, bilan)


def _gras_paragraphes(blocs, mesures, bilan):
    for b in blocs:
        if b.kind == "texte" and not b.gras and id(b) in mesures and mesures[id(b)][1] >= 0.9 and len(b.text) < 300:
            b.gras = True; bilan["paragraphes_gras"] += 1


# 5. Cases à cocher -------------------------------------------------------------------------------------
def cases(blocs, bilan):
    for b in blocs:
        if b.kind != "case":
            continue
        if re.match(r"^[•·▪●]\s*", b.text):  # une puce, pas une case
            b.kind, b.marque, b.text = "texte", "", "• " + re.sub(r"^[•·▪●]\s*", "", b.text)
            bilan["fausses_cases"] += 1
            continue
        t = re.sub(r"\s+(X|x|C\]|\[\]|O|☐|☒|✓|✔)$", "", b.text)
        t = re.sub(r"^(X|x|C\]|\[\]|☐|☒)\s+", "", t)
        if t != b.text:
            b.text = t; bilan["cases_nettoyees"] += 1


# 6. Rendu ------------------------------------------------------------------------------------------
def rendre(blocs, bilan):
    md = []
    for b in blocs:
        if b.supprime:
            continue
        if b.kind == "table":
            md.append(("table", b.tableau.strip()))
        elif b.kind == "titre":
            md.append(("titre", "#" * (b.niveau or 2) + " " + b.text))
        elif b.kind in ("liste", "case"):
            t = re.sub(r"^[°•·o*+\-]\s+", "", b.text) if b.kind == "liste" else b.text  # puce lue en double
            md.append(("liste", f"{b.marque} {t}"))
        else:
            md.append(("texte", f"**{b.text}**" if b.gras and "**" not in b.text else b.text))
    # Tableau coupé par un saut de page : même en-tête -> recollé ; les notes placées sous la 1re partie
    # (« Les montants sont exprimés en Euros ») passent après le tableau entier.
    out = []
    for kind, txt in md:
        if kind == "table":
            k = len(out) - 1
            notes = []
            while k >= 0 and out[k][0] != "table" and len(notes) < 6:
                notes.insert(0, out[k]); k -= 1
            if k >= 0 and out[k][0] == "table":
                a, c = out[k][1].split("\n"), txt.split("\n")
                if len(a) > 2 and len(c) > 2 and norm(a[0]) == norm(c[0]) and norm(a[0]):
                    out[k] = ("table", "\n".join(a + c[2:]))
                    del out[k + 1:]
                    out += notes
                    bilan["tableaux_recolles"] += 1
                    continue
        out.append((kind, txt))
    res = []
    for i, (k, t) in enumerate(out):
        if res and k == "liste" and out[i - 1][0] == "liste":
            res[-1] += "\n" + t
        else:
            res.append(t)
    return "\n\n".join(res) + "\n"


def mettre_en_forme_json(json_path, pdf, bilan):
    doc = DoclingDocument.load_from_json(json_path)
    polices = Polices(pdf)
    hauteur = lambda p: doc.pages[p].size.height if p in doc.pages else 842
    largeur = lambda p: doc.pages[p].size.width if p in doc.pages else 595
    blocs = blocs_du_document(doc, polices)
    bilan["tableaux_refaits"] += sum(1 for b in blocs if getattr(b, "refait", False))
    for b in blocs:
        if b.bb is not None and b.kind != "table":
            b.part_gras = polices.mesure(b.page, b.bb)[1]
    tetes, pieds = entetes_pieds(doc)
    retirer_entetes_repetes(blocs, bilan, tetes + pieds)
    blocs = [b for b in blocs if not b.supprime]
    zones_kv(blocs, bilan)
    zones_geometriques(blocs, largeur, bilan)
    entetes_de_zones(blocs, bilan)
    blocs = [b for b in blocs if not b.supprime]
    blocs = replacer_groupes(blocs, bilan)
    remettre_dans_ordre(blocs, polices, bilan)
    blocs = titres_avant_leur_contenu(blocs, bilan)
    blocs = recouper_gouttieres(blocs, polices, largeur, bilan)
    blocs = remonter_colonnes(blocs, bilan)
    cases(blocs, bilan)
    titres_et_gras(blocs, polices, hauteur, largeur, bilan)
    corps = rendre(blocs, bilan)
    if tetes:
        corps = "\n\n".join(tetes) + "\n\n" + corps
    if pieds:
        corps = corps + "\n" + "\n".join(pieds) + "\n"
    return corps


def main(a):
    if len(a) < 1:
        print(__doc__, file=sys.stderr); return 1
    bilan = Counter()
    md = mettre_en_forme_json(a[0], a[1] if len(a) > 1 else None, bilan)
    sys.stdout.write(md)
    print("Mise en page : " + ", ".join(f"{k}={v}" for k, v in sorted(bilan.items())), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
