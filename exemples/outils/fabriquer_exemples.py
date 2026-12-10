"""Fabrique les 3 PDF d'exemple et leurs résultats attendus.

Données 100 % fictives. Lancé une fois pour produire les fichiers
livrés dans exemples/ ; inutile de le relancer (demande reportlab
et Pillow). Usage : python3 -I fabriquer_exemples.py <dossier exemples/>
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

POLICE = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
POLICE_GRAS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
pdfmetrics.registerFont(TTFont("DV", POLICE))
pdfmetrics.registerFont(TTFont("DVB", POLICE_GRAS))

# --- 01 : texte simple, deux pages ------------------------------------------
DOC01 = [
    ("titre", "Contrat fictif de location saisonnière"),
    ("texte", "Entre les soussignés : Jean Exemple, demeurant 12 rue des Mouettes,"),
    ("texte", "29900 Concarneau, ci-après « le bailleur », et Marie Fictive,"),
    ("texte", "joignable à marie.fictive@exemple.fr ou au 06 12 34 56 78."),
    ("sous-titre", "Article 1 — Durée et prix"),
    ("texte", "La location débute le 14 juillet 2027 et se termine le 28 juillet 2027."),
    ("texte", "Le loyer s'élève à 1 250,00 € pour la période, charges comprises."),
    ("texte", "Un dépôt de garantie de 400 € est versé à la remise des clés."),
    ("saut", ""),
    ("sous-titre", "Article 2 — Obligations du locataire"),
    ("puce", "Utiliser le logement en « bon père de famille »."),
    ("puce", "Signaler tout dégât sous 48 heures."),
    ("puce", "Restituer les clés avant 10 h le jour du départ."),
    ("texte", "Paiement par virement sur le compte FR76 3000 6000 0112 3456 7890 189."),
    ("texte", "Fait à Concarneau, le 2 décembre 2026, en deux exemplaires."),
]

# --- 02 : texte + tableau ----------------------------------------------------
TABLEAU = [
    ["Mois", "Recettes (€)", "Dépenses (€)", "Solde (€)", "Évolution"],
    ["Janvier", "4 820,50", "3 912,10", "908,40", "+2,3 %"],
    ["Février", "5 104,00", "4 250,75", "853,25", "-6,1 %"],
    ["Mars", "6 330,20", "4 875,00", "1 455,20", "+70,5 %"],
    ["Total", "16 254,70", "13 037,85", "3 216,85", "—"],
]
DOC02_AVANT = [
    ("titre", "Bilan trimestriel fictif — Camping des Écureuils"),
    ("texte", "Le tableau ci-dessous résume l'activité du premier trimestre 2027."),
]
DOC02_APRES = [
    ("texte", "Le solde de mars s'explique par l'ouverture anticipée des emplacements."),
    ("texte", "Prochaine révision prévue le 15 avril 2027 à 9 h 30."),
]

# --- 03 : page scannée (image seule) -----------------------------------------
DOC03 = [
    ("titre", "Attestation fictive de séjour"),
    ("texte", "Je soussigné, Paul Témoin, gérant du Camping des Écureuils,"),
    ("texte", "atteste que la famille Dupré a séjourné du 3 au 17 août 2026"),
    ("texte", "sur l'emplacement numéro 42, pour un montant total de 865,40 €."),
    ("texte", "Cette attestation est délivrée pour servir et valoir ce que de droit."),
    ("texte", "Fait à Trégunc, le 18 août 2026."),
]


def ecrire_pdf(chemin, blocs, tableau=None, apres=None):
    c = canvas.Canvas(str(chemin), pagesize=A4)
    c.setTitle(chemin.stem)
    larg, haut = A4
    y = haut - 25 * mm

    def ligne(genre, texte):
        nonlocal y
        if genre == "saut":
            c.showPage()
            y = haut - 25 * mm
            return
        if genre == "titre":
            c.setFont("DVB", 16); y -= 4 * mm; c.drawString(20 * mm, y, texte); y -= 10 * mm
        elif genre == "sous-titre":
            c.setFont("DVB", 12); y -= 3 * mm; c.drawString(20 * mm, y, texte); y -= 8 * mm
        elif genre == "puce":
            c.setFont("DV", 11); c.drawString(24 * mm, y, "•"); c.drawString(29 * mm, y, texte); y -= 6.5 * mm
        else:
            c.setFont("DV", 11); c.drawString(20 * mm, y, texte); y -= 6.5 * mm

    for g, t in blocs:
        ligne(g, t)
    if tableau:
        y -= 4 * mm
        cols = [35 * mm, 35 * mm, 35 * mm, 30 * mm, 30 * mm]
        h = 8 * mm
        x0 = 20 * mm
        for i, row in enumerate(tableau):
            x = x0
            for j, cell in enumerate(row):
                c.rect(x, y - h + 2 * mm, cols[j], h)
                c.setFont("DVB" if i == 0 or row[0] == "Total" else "DV", 10)
                c.drawString(x + 2 * mm, y - 3.5 * mm, cell)
                x += cols[j]
            y -= h
        y -= 8 * mm
    for g, t in apres or []:
        ligne(g, t)
    c.showPage()
    c.save()


def ecrire_scan(chemin, blocs, dpi=200):
    w, h = int(8.27 * dpi), int(11.69 * dpi)
    img = Image.new("L", (w, h), 250)
    d = ImageDraw.Draw(img)
    f_titre = ImageFont.truetype(POLICE_GRAS, int(16 / 72 * dpi))
    f_texte = ImageFont.truetype(POLICE, int(11 / 72 * dpi))
    y = int(1.0 * dpi)
    for genre, texte in blocs:
        f = f_titre if genre == "titre" else f_texte
        d.text((int(0.8 * dpi), y), texte, fill=20, font=f)
        y += int((0.45 if genre == "titre" else 0.27) * dpi)
    img = img.rotate(0.4, fillcolor=250)  # légère inclinaison, comme un vrai scan
    img.convert("RGB").save(chemin, "PDF", resolution=dpi)


def texte_attendu(*listes):
    lignes = []
    for blocs in listes:
        for g, t in blocs:
            if g != "saut":
                lignes.append(t)
    return "\n".join(lignes) + "\n"


def main():
    dossier = Path(sys.argv[1])
    att = dossier / "attendus"
    att.mkdir(parents=True, exist_ok=True)
    ecrire_pdf(dossier / "01-texte-simple.pdf", DOC01)
    ecrire_pdf(dossier / "02-texte-tableau.pdf", DOC02_AVANT, TABLEAU, DOC02_APRES)
    ecrire_scan(dossier / "03-scan.pdf", DOC03)
    (att / "01-texte-simple.txt").write_text(texte_attendu(DOC01), encoding="utf-8")
    lignes_tab = [" ".join(r) for r in TABLEAU]
    (att / "02-texte-tableau.txt").write_text(
        texte_attendu(DOC02_AVANT) + "\n".join(lignes_tab) + "\n" + texte_attendu(DOC02_APRES),
        encoding="utf-8")
    (att / "02-texte-tableau.tableau.json").write_text(
        json.dumps(TABLEAU, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (att / "03-scan.txt").write_text(texte_attendu(DOC03), encoding="utf-8")
    print("ok")


if __name__ == "__main__":
    main()
