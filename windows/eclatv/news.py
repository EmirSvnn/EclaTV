"""« Nouveautés » : montrées une seule fois, après chaque mise à jour."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from eclatv import APP_NAME, VERSION
from eclatv.i18n import tr
from eclatv.update import numbers

# La plus récente en premier. Une version se rajoute en haut, avec ses phrases dans « langues ».
def news() -> dict:
    return {
        "1.0.9": (
            (tr("Petites améliorations"),
             tr("La télé s'ouvre plus vite et ne recharge plus ses chaînes à chaque fois. Sur PC, c'était déjà le cas.")),
        ),
        "1.0.8": (
            (tr("Petites améliorations"),
             tr("La chaîne en petit pendant que tu cherches arrive sur la télé. Sur PC, elle y était déjà.")),
        ),
        "1.0.7": (
            (tr("Connexions permises"),
             tr("Choisis le nombre de connexions que ta source accepte vraiment, si elle annonce moins. Utile pour Composer et le multi-écran.")),
        ),
        "1.0.6": (
            (tr("Le meilleur de chaque version"),
             tr("Prends l'image d'une version, le son d'une autre et les sous-titres d'une troisième. Sur la fiche : Audio et sous-titres › Composer.")),
        ),
        "1.0.5": (
            (tr("Nouveau logo"),
             tr("EclaTV change de logo, sur la télé et sur le PC.")),
        ),
        "1.0.4": (
            (tr("Plusieurs sources"),
             tr("Ajoute-en autant que tu veux et choisis celle que tu regardes : point vert, elle est active ; point rouge, elle est désactivée.")),
            (tr("Mélanger deux sources"),
             tr("Dans Réglages › Sources. La principale passe d'abord, l'autre la complète et la remplace si une chaîne ne répond pas.")),
            (tr("Sport mieux rangé"),
             tr("En direct, 24 heures et demain en premier. Dedans : le foot, puis la boxe et le MMA, puis les autres sports.")),
        ),
        "1.0.3": (
            (tr("Plus rapide"),
             tr("Le démarrage et les grosses listes figent beaucoup moins l'écran.")),
        ),
        "1.0.2": (
            (tr("Intro et générique"),
             tr("EclaTV passe tout seul l'intro et le résumé, et propose l'épisode suivant dès le générique, quand TheIntroDB connaît la série.")),
            (tr("Me prévenir"),
             tr("Dans le guide, ouvre une émission à venir : EclaTV te prévient quand elle commence.")),
            (tr("Enregistrer à chaque diffusion"),
             tr("Dans le guide, une émission peut être enregistrée chaque fois qu'elle passe sur la chaîne.")),
            (tr("Noms plus propres"),
             tr("Réglages › Chaînes › Nettoyer les noms. Et un clic droit permet de renommer une chaîne ou une catégorie.")),
        ),
        "1.0.1": (
            (tr("Audio et sous-titres"),
             tr("Trouve les langues cachées dans toutes les versions d'un film ou d'un épisode, et lance la bonne. C'est sur sa fiche.")),
            (tr("Avance rapide"),
             tr("Un appui sur la flèche : 10 secondes. Deux appuis : 30 secondes. Ça se change dans les Réglages.")),
            (tr("Barre de lecture"),
             tr("Un clic n'importe où sur la barre y va tout droit. Pareil pour le volume.")),
            (tr("Ranger à la souris"),
             tr("Garde le clic appuyé sur une chaîne ou une catégorie, et pose-la où tu veux.")),
            (tr("Ordre des pays"),
             tr("Choisis le 1er pays, puis le 2e, le 3e… C'est dans « Catégories affichées ».")),
            (tr("Combats en PPV"),
             tr("L'onglet Sport reconnaît les combats dans le nom des chaînes, comme « UFC Fight Night », et réunit les chaînes PPV.")),
            (tr("Voix claires"),
             tr("Le bouton change de couleur et affiche le niveau quand c'est activé.")),
        ),
    }


def since(seen: str) -> dict:
    """Ce qui est arrivé après la version « seen » ; sans elle, seulement la version installée."""
    if not seen:
        return {VERSION: news()[VERSION]} if VERSION in news() else {}
    return {v: lines for v, lines in news().items() if numbers(seen) < numbers(v) <= numbers(VERSION)}


class News(QDialog):
    def __init__(self, parent, found: dict):
        super().__init__(parent)
        self.setWindowTitle(tr("Nouveautés"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        inside = QWidget()
        rows = QVBoxLayout(inside)
        rows.setContentsMargins(0, 0, 8, 0)
        rows.setSpacing(8)
        count = 0
        for version, lines in found.items():
            if len(found) > 1:
                rows.addWidget(QLabel(tr("Version {0}").format(version.removesuffix(".0")), objectName="soft"))
            for title, words in lines:
                card = QFrame(objectName="account")
                box = QVBoxLayout(card)
                box.setContentsMargins(16, 11, 16, 12)
                box.setSpacing(3)
                name = QLabel(title)
                name.setStyleSheet("font-weight: 700; font-size: 15px;")
                box.addWidget(name)
                box.addWidget(QLabel(words, objectName="soft", wordWrap=True))
                rows.addWidget(card)
                count += 1
        rows.addStretch()
        area = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inside)
        area.viewport().setAutoFillBackground(False)
        inside.setAutoFillBackground(False)
        ok = QPushButton(tr("C'est compris"), objectName="main", default=True)
        ok.clicked.connect(self.accept)
        end = QHBoxLayout()
        end.addStretch()
        end.addWidget(ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(14)
        layout.addWidget(QLabel(tr("Quoi de neuf dans {0} {1}").format(APP_NAME, VERSION.removesuffix(".0")), objectName="logo"))
        layout.addWidget(area, 1)
        layout.addLayout(end)
        self.resize(600, min(170 + 78 * count, 660))
