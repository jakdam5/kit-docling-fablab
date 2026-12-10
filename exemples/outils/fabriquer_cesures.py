"""Fabrique l'exemple 04 : texte fictif avec césures en fin de ligne.

Contient des coupures syllabiques (« conver-/sion »), une coupure sur un vrai trait
d'union (« porte-/monnaie ») et des mots composés en milieu de ligne, pour tester
recoller_cesures.py. Usage : python3 -I fabriquer_cesures.py <dossier exemples/>
"""
import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(TTFont("DV", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DVB", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))

TITRE = "Note fictive sur la gestion du camping"
LIGNES = [
    "La saison 2027 demande une organisation rigoureuse de l'accueil et une conver-",
    "sion progressive des réservations papier vers le logiciel. Les infor-",
    "mations recueillies auprès des vacanciers seront conservées dans le porte-",
    "monnaie numérique du camping, c'est-à-dire un espace sécurisé et lisible.",
    "Chaque responsable vérifiera les arrivées quoti-",
    "diennes, les départs anticipés et les demandes par-",
    "ticulières, en lien avec l'équipe d'entretien. Le budget prévisionnel s'élève",
    "à 12 500 € pour l'avant-saison et 8 300 € pour l'arrière-",
    "saison, soit une augmen-",
    "tation de 4,5 % par rapport à l'année précédente.",
]
# Texte attendu après recollage correct des césures.
ATTENDU = (
    "Note fictive sur la gestion du camping\n"
    "La saison 2027 demande une organisation rigoureuse de l'accueil et une conversion "
    "progressive des réservations papier vers le logiciel. Les informations recueillies "
    "auprès des vacanciers seront conservées dans le porte-monnaie numérique du camping, "
    "c'est-à-dire un espace sécurisé et lisible. Chaque responsable vérifiera les arrivées "
    "quotidiennes, les départs anticipés et les demandes particulières, en lien avec "
    "l'équipe d'entretien. Le budget prévisionnel s'élève à 12 500 € pour l'avant-saison "
    "et 8 300 € pour l'arrière-saison, soit une augmentation de 4,5 % par rapport à "
    "l'année précédente.\n"
)


def main():
    d = Path(sys.argv[1])
    c = canvas.Canvas(str(d / "04-cesures.pdf"), pagesize=A4)
    y = A4[1] - 30 * mm
    c.setFont("DVB", 15); c.drawString(20 * mm, y, TITRE); y -= 12 * mm
    c.setFont("DV", 11)
    for l in LIGNES:
        c.drawString(20 * mm, y, l); y -= 6.5 * mm
    c.showPage(); c.save()
    (d / "attendus" / "04-cesures.txt").write_text(ATTENDU, encoding="utf-8")
    print("ok")


if __name__ == "__main__":
    main()
