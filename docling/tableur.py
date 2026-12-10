#!/usr/bin/env python3
"""Classeur Excel (.xlsx) -> Markdown, en local (openpyxl, déjà installé avec Docling). Aucune IA, aucun réseau.

Usage : python3 -I tableur.py <classeur.xlsx> [<titre>]   (Markdown sur la sortie standard, bilan sur la sortie d'erreur)

Pourquoi pas Docling pour les tableurs : il répète une cellule fusionnée dans toutes les colonnes qu'elle
couvre (une ligne de 2 300 caractères), écrit « 1.0 » au lieu de « 1 », ignore les formats (€, dates)
et ne donne pas le nom des feuilles (banc du 10/12).

Règles (celles des références du banc) :
- une section « ## <feuille> » par feuille visible, dans l'ordre du classeur ;
- valeurs telles qu'affichées : résultat des formules, formats nombre/monétaire/date à la française ;
- blocs séparés par une ligne vide ; colonnes vides retirées ; lignes de titre (une seule cellule) en paragraphe ;
  bloc d'une seule colonne en paragraphes ; sinon tableau Markdown (1re ligne = en-tête) ;
- cellule fusionnée : valeur écrite une fois ;
- images : signalées « à vérifier » (leur texte n'est pas lu).
"""
import datetime as dt, os, re, sys

import openpyxl


def _section(fmt, v):
    parts = fmt.split(";")
    if isinstance(v, (int, float)) and v < 0 and len(parts) > 1:
        return parts[1], True
    if isinstance(v, (int, float)) and v == 0 and len(parts) > 2:
        return parts[2], False
    return parts[0], False


def _litteraux(f):
    """Sépare le format en (préfixe, code numérique, suffixe) en gardant les textes entre guillemets."""
    f = re.sub(r"\[(?:Red|Black|Blue|Green|Color\d+|Rouge|Noir|Bleu|Vert)\]", "", f, flags=re.I)
    f = re.sub(r"\[\$([^\]-]*)(?:-[0-9A-Fa-f]+)?\]", lambda m: '"' + m.group(1) + '"', f)
    f = f.replace("_)", "").replace("_(", "").replace("*", "")
    toks = re.findall(r'"[^"]*"|\\.|[^"\\]', f)
    pre, code, suf = [], [], []
    for t in toks:
        lit = t[1:-1] if t.startswith('"') else (t[1:] if t.startswith("\\") else None)
        if lit is None and re.match(r"[0#?.,%Ee+\-]", t):
            if suf and not code:
                pass
            code.append(t)
        else:
            txt = lit if lit is not None else t
            (suf if code else pre).append(txt)
    return "".join(pre), "".join(code), "".join(suf)


def _nombre(v, code):
    pct = "%" in code
    if pct:
        v = v * 100
    code = code.replace("%", "")
    dec = len(code.split(".", 1)[1].rstrip(",").replace("#", "0").replace("?", "0")) if "." in code else 0
    mille = "," in code.split(".")[0]
    s = f"{abs(v):,.{dec}f}" if mille else f"{abs(v):.{dec}f}"
    s = s.replace(",", "\u202f" if False else " ").replace(".", ",")
    return ("-" if v < 0 else "") + s + ("%" if pct else "")


def _date(v, fmt):
    f = re.sub(r'"[^"]*"|\[[^\]]*\]', "", fmt).lower()
    if not re.search(r"[dmyhs]", f):
        return None
    out = fmt
    rep = [("yyyy", "%Y"), ("yy", "%y"), ("mmmm", "%B"), ("mmm", "%b"), ("dddd", "%A"), ("ddd", "%a"),
           ("dd", "%d"), ("hh", "%H"), ("ss", "%S")]
    out = re.sub(r'"([^"]*)"', r"\1", out)
    out = re.sub(r"\[[^\]]*\]", "", out)
    low = out.lower()
    res, i = "", 0
    while i < len(low):
        for k, r in rep:
            if low.startswith(k, i):
                res += r; i += len(k); break
        else:
            c = low[i]
            if c == "m":
                n = 2 if low.startswith("mm", i) else 1
                # « mm » après h ou avant s = minutes
                avant = res.rstrip(":")[-2:]
                res += "%M" if avant in ("%H",) or low[i + n:i + n + 1] == ":" and "s" in low[i:] else "%m"
                i += n
            elif c == "d":
                res += "%-d"; i += 1
            elif c == "h":
                res += "%-H"; i += 1
            elif c == "s":
                res += "%S"; i += 1
            elif c == "y":
                res += "%y"; i += 1
            else:
                res += out[i]; i += 1
    try:
        return v.strftime(res)
    except ValueError:
        return v.strftime("%d/%m/%Y")


def afficher(c):
    v = c.value
    if v is None:
        return ""
    fmt = c.number_format or "General"
    if isinstance(v, bool):
        return "VRAI" if v else "FAUX"
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        if fmt == "General":
            return v.strftime("%d/%m/%Y" if not isinstance(v, dt.time) else "%H:%M")
        r = _date(v, fmt)
        return r if r is not None else v.strftime("%d/%m/%Y")
    if isinstance(v, (int, float)):
        if fmt in ("General", "@"):
            if float(v).is_integer():
                return str(int(v))
            return repr(round(v, 10)).replace(".", ",")
        sec, neg = _section(fmt, v)
        pre, code, suf = _litteraux(sec)
        if not code:
            return (pre + suf) or str(v)
        s = _nombre(abs(v) if neg else v, code)
        return pre + s + suf
    return str(v)


def cellule(t):
    return " ".join(t.replace("\r", "").split()).replace("|", "\\|")


def blocs(grille):
    b, cur = [], []
    for l in grille:
        if any(l):
            cur.append(l)
        elif cur:
            b.append(cur); cur = []
    if cur:
        b.append(cur)
    return b


def rendre(bl):
    cols = [j for j in range(len(bl[0])) if any(l[j] for l in bl)]
    bl = [[l[j] for j in cols] for l in bl]
    out = []
    while len(bl) > 1 and len(cols) > 1 and sum(1 for c in bl[0] if c) == 1:
        out.append(next(c for c in bl[0] if c)); bl = bl[1:]
    if len(cols) == 1 or all(sum(1 for c in l if c) <= 1 for l in bl):
        out += [next((c for c in l if c), "") for l in bl]
        return "\n\n".join(x for x in out if x) + "\n"
    lignes = ["| " + " | ".join(bl[0]) + " |", "|" + "---|" * len(bl[0])]
    lignes += ["| " + " | ".join(l) + " |" for l in bl[1:]]
    return ("\n\n".join(out) + "\n\n" if out else "") + "\n".join(lignes) + "\n"


def convertir(chemin, titre=None):
    bilan = {"feuilles": 0, "feuilles_masquees": 0, "images": 0, "formules_sans_valeur": 0}
    wb_v = openpyxl.load_workbook(chemin, data_only=True)
    wb_f = openpyxl.load_workbook(chemin, data_only=False)
    parts = [f"# {titre or os.path.splitext(os.path.basename(chemin))[0]}\n"]
    for ws in wb_v.worksheets:
        if ws.sheet_state != "visible":
            bilan["feuilles_masquees"] += 1; continue
        bilan["feuilles"] += 1
        wf = wb_f[ws.title]
        parts.append(f"## {ws.title}\n")
        grille = []
        for r, row in enumerate(ws.iter_rows(), 1):
            l = []
            for c in row:
                t = afficher(c)
                if c.value is None:
                    f = wf.cell(row=c.row, column=c.column).value
                    if isinstance(f, str) and f.startswith("="):
                        bilan["formules_sans_valeur"] += 1; t = f
                l.append(cellule(t))
            grille.append(l)
        if grille:
            n = max(len(l) for l in grille)
            grille = [l + [""] * (n - len(l)) for l in grille]
        for bl in blocs(grille):
            parts.append(rendre(bl))
        nimg = len(getattr(wf, "_images", []))
        if nimg:
            bilan["images"] += nimg
            parts.append(f"> [!warning] À vérifier : {nimg} image(s) dans cette feuille ; leur texte éventuel n'est pas converti.\n")
    return "\n".join(parts), bilan


def main(a):
    if not a:
        print(__doc__, file=sys.stderr); return 1
    md, bilan = convertir(a[0], a[1] if len(a) > 1 else None)
    sys.stdout.write(md)
    print("Tableur : " + ", ".join(f"{k}={v}" for k, v in bilan.items()), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
