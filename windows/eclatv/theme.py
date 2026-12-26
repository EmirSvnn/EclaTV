"""Ambiances, polices, style et icônes de EclaTV."""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFontDatabase, QGuiApplication, QIcon, QPainter, QPen, QPixmap, QPolygonF

# fond haut, fond bas, lueur, panneau, relief, trait, texte, texte doux, accent, texte sur accent, en direct
LOOKS = {
    "eclat": ("Éclat", "#12060f", "#33102a", "#b02a68", "#1d0c19", "#301628", "#4d2a42",
              "#fff3f8", "#c4a3b5", "#ff5c9a", "#2b0217", "#5c1f42"),
    "horizon": ("Horizon", "#07131a", "#0d2a2f", "#1f6f68", "#0d1f26", "#15303a", "#24464f",
                "#f0f5f0", "#96b0b1", "#d9ef6c", "#142005", "#1b4a45"),
    "minuit": ("Minuit", "#070b1c", "#10204a", "#2f63c9", "#0e1733", "#18254b", "#2b3c6c",
               "#eef2ff", "#9aa8d0", "#8fc4ff", "#04142e", "#1d3f7d"),
    "prune": ("Prune", "#150a1c", "#361a3d", "#a23b72", "#20122a", "#321d3f", "#4d3059",
              "#fbf1f7", "#bfa3c0", "#ff9fbe", "#33071b", "#5e2750"),
    "graphite": ("Graphite", "#0b0c0e", "#1a1c20", "#4c5058", "#15171a", "#212429", "#363a41",
                 "#f4f4f2", "#a3a7ad", "#f2f0e8", "#17181a", "#3a3e45"),
    "noir": ("Noir pur", "#000000", "#000000", "#3a3a3c", "#111112", "#1f1f21", "#3a3a3d",
             "#ffffff", "#a6a6ab", "#ffffff", "#101011", "#242426"),
    "ardoise": ("Ardoise", "#0c1014", "#18202a", "#46586c", "#141b22", "#1f2a35", "#354352",
                "#eef3f7", "#9dadbb", "#cfe0ee", "#10202e", "#2b3a49"),
    "nuit": ("Nuit", "#070a12", "#0f1626", "#33466e", "#0f1521", "#1a2234", "#2f3b55",
             "#eef2fa", "#98a4bd", "#b9cdf2", "#0a1730", "#222f4c"),
    "sable": ("Sable", "#110f0c", "#201c17", "#6a5d4b", "#1a1713", "#29241d", "#443c31",
              "#f7f2e9", "#b3a896", "#ead9b8", "#241c0f", "#443a2c"),
    "sapin": ("Sapin", "#080e0b", "#13201a", "#3f6151", "#101814", "#1b2721", "#314339",
              "#eef5f0", "#9cb1a5", "#c3e3cf", "#0c2417", "#27402f"),
}
CORAL = "#ff7a66"
DISPLAY, BODY = "EclaTV Titre", "EclaTV Texte"      # Bricolage Grotesque et Figtree, réunies par langue


def fonts() -> None:
    """Charge les polices livrées avec EclaTV (licence libre OFL)."""
    for file in sorted((Path(__file__).parent / "polices").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(file))


POSTER = 162             # largeur d'une affiche
SOLID = False            # fonds unis, sans lueur ni image d'ambiance


def use(look: str) -> None:
    """Choisit l'ambiance. À appeler avant de charger les autres écrans."""
    global INK, DEEP, GLOW, PANEL, RAISED, LINE, TEXT, SOFT, MINT, ON, LIVE, STYLE
    (_, INK, DEEP, GLOW, PANEL, RAISED, LINE, TEXT, SOFT, MINT, ON, LIVE) = LOOKS.get(look, LOOKS["eclat"])
    STYLE = _style()


def _style() -> str:
    images = (Path(__file__).parent / "images").as_posix()
    return f"""
* {{ font-family: "{BODY}", "Segoe UI", "Noto Sans", sans-serif; font-size: 14px; color: {TEXT}; }}
QMainWindow {{ background: {INK}; }}
QDialog, QMessageBox {{ background: {PANEL}; }}
QToolTip {{ background: {RAISED}; border: 1px solid {LINE}; padding: 5px 8px; }}
#side, #list, #vod, #sheet, #status, #stage {{ background: transparent; }}
#brand {{ font-family: "{DISPLAY}"; font-size: 24px; font-weight: 700; }}
#heading {{ font-family: "{DISPLAY}"; font-size: 20px; font-weight: 700; }}
#title {{ font-family: "{DISPLAY}"; font-size: 18px; font-weight: 700; }}
#logo {{ font-family: "{DISPLAY}"; font-size: 34px; font-weight: 700; }}
#logosmall {{ font-family: "{DISPLAY}"; font-size: 15px; font-weight: 700; }}
#huge {{ font-family: "{DISPLAY}"; font-size: 42px; font-weight: 700; }}
#imdb {{ background: {MINT}; color: {ON}; font-weight: 600; border-radius: 9px; padding: 6px 12px; }}
#format {{ background: rgba(255,255,255,26); border-radius: 8px; padding: 3px 10px; font-weight: 600; }}
#note {{ background: rgba(255,255,255,26); border-radius: 9px; padding: 6px 12px; }}
QScrollArea {{ background: transparent; border: 0; }}
#tile {{ background: {PANEL}; border: 2px solid transparent; }}
#tile[active="true"] {{ border-color: {MINT}; }}
#row {{ background: rgba(255,255,255,14); border-radius: 16px; }}
QProgressBar {{ background: {LINE}; border: 0; border-radius: 2px; }}
QProgressBar::chunk {{ background: {MINT}; border-radius: 2px; }}
QDateTimeEdit {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 11px; padding: 8px 12px; }}
#soft {{ color: {SOFT}; font-size: 13px; }}
#error {{ color: #ffb4a8; }}
#bar {{ background: {PANEL}; }}
#video {{ background: black; }}
QListView, QListWidget {{ background: transparent; border: 0; outline: 0; }}
QListWidget::item {{ padding: 9px 12px; border-radius: 11px; color: {SOFT}; }}
QListWidget::item:disabled {{ color: {MINT}; background: transparent; }}
QListWidget::item:hover:enabled {{ background: rgba(255,255,255,14); color: {TEXT}; }}
QListWidget::item:selected {{ background: rgba(255,255,255,24); color: {TEXT}; font-weight: 600; }}
QLineEdit {{ background: rgba(255,255,255,16); border: 1px solid transparent; border-radius: 13px;
  padding: 11px 14px; selection-background-color: {MINT}; selection-color: {ON}; }}
QLineEdit:hover {{ background: rgba(255,255,255,22); }}
QLineEdit:focus {{ border-color: {MINT}; }}
QDialog QLineEdit {{ background: {RAISED}; }}
QPushButton, QToolButton {{ background: rgba(255,255,255,20); border: 1px solid transparent;
  border-radius: 12px; padding: 9px 15px; font-weight: 600; }}
QPushButton:hover, QToolButton:hover {{ background: rgba(255,255,255,36); }}
QPushButton:pressed, QToolButton:pressed {{ background: rgba(255,255,255,14); }}
QPushButton:focus, QToolButton:focus {{ border-color: {MINT}; }}
QPushButton:disabled {{ color: {SOFT}; background: rgba(255,255,255,8); }}
QPushButton:checked {{ color: {ON}; background: {MINT}; }}
QPushButton:checked:hover {{ background: {TEXT}; }}
QPushButton#main {{ background: {MINT}; color: {ON}; padding: 11px 22px; }}
QPushButton#main:hover {{ background: {TEXT}; }}
QPushButton#main:focus {{ border-color: {TEXT}; }}
QPushButton#main:disabled {{ background: {LINE}; color: {SOFT}; }}
QToolButton#flat {{ background: transparent; padding: 8px; }}
QToolButton#flat:hover {{ background: rgba(255,255,255,24); }}
QToolButton#flat:focus {{ border-color: {MINT}; }}
QToolButton#bigplay {{ background: {MINT}; border-radius: 23px; padding: 0; }}
QToolButton#bigplay:hover {{ background: {TEXT}; }}
#pill {{ background: rgba(255,255,255,20); border: 1px solid rgba(255,255,255,30); border-radius: 24px; }}
QToolButton#tab {{ background: transparent; color: {TEXT}; padding: 7px 17px; border-radius: 18px; font-size: 15px; font-weight: 600; }}
QToolButton#tab:hover {{ background: rgba(255,255,255,26); }}
QToolButton#tab:checked {{ background: rgba(255,255,255,46); }}
QToolButton#tab:focus {{ border-color: {MINT}; }}
QToolButton::menu-indicator {{ image: none; }}
QMenu {{ background: {RAISED}; border: 1px solid {LINE}; padding: 6px; }}
QMenu::item {{ padding: 9px 26px; border-radius: 8px; }}
QMenu::item:selected {{ background: {LINE}; }}
QMenu::item:disabled {{ color: {SOFT}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 6px; }}
QCheckBox {{ spacing: 10px; padding: 4px 0; }}
QCheckBox::indicator, QListWidget::indicator {{ width: 18px; height: 18px; border: 1px solid {SOFT}; border-radius: 6px;
  background: {RAISED}; }}
QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background: {MINT}; border-color: {MINT}; image: url("{images}/coche.png"); }}
QCheckBox:focus {{ color: {MINT}; }}
QCheckBox[found="true"] {{ color: {MINT}; }}
QComboBox[found="true"], QLineEdit[found="true"], QPushButton[found="true"] {{ border: 1px solid {MINT}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {SOFT}; }}
QComboBox {{ background: rgba(255,255,255,20); border: 1px solid transparent; border-radius: 12px;
  padding: 9px 14px; }}
QDialog QComboBox {{ background: {RAISED}; }}
QComboBox:hover {{ background: rgba(255,255,255,30); }}
QComboBox:focus {{ border-color: {MINT}; }}
QComboBox::drop-down {{ border: 0; width: 30px; }}
QComboBox::down-arrow {{ image: url("{images}/fleche.png"); width: 15px; height: 15px; }}
QComboBox QAbstractItemView {{ background: {RAISED}; border: 1px solid {LINE};
  selection-background-color: {LINE}; }}
QTabWidget::pane {{ border: 0; }}
QTabBar::tab {{ padding: 10px 14px; color: {SOFT}; font-weight: 600; border-bottom: 3px solid transparent; }}
QTabBar::tab:selected {{ color: {TEXT}; border-color: {MINT}; }}
QSplitter::handle {{ background: transparent; width: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 9px; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,40); border-radius: 4px; min-height: 40px; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; }}
QScrollBar::handle:horizontal {{ background: rgba(255,255,255,40); border-radius: 4px; min-width: 40px; }}
QScrollBar::handle:hover {{ background: rgba(255,255,255,80); }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QAbstractScrollArea::corner {{ background: transparent; border: 0; }}
QSlider::groove:horizontal {{ height: 5px; background: rgba(255,255,255,40); border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {MINT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {TEXT}; width: 15px; margin: -5px 0; border-radius: 7px; }}
"""


use("eclat")


def icon(name: str, color: str = "") -> QIcon:
    """Petites icônes dessinées ici : aucun fichier d'image à fournir."""
    if name == "app":
        return QIcon(str(Path(__file__).parent / "images" / "eclatv.ico"))
    color = color or TEXT
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2, 2)
    pen = QPen(QColor(color), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
               Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    lines = lambda *pts: p.drawPolyline(QPolygonF([QPointF(*q) for q in pts]))
    if name == "play":
        p.setBrush(QColor(color))
        p.drawPolygon(QPolygonF([QPointF(*q) for q in ((8, 5), (19, 12), (8, 19))]))
    elif name == "pause":
        lines((8, 6), (8, 18)); lines((16, 6), (16, 18))
    elif name == "stop":
        p.setBrush(QColor(color)); p.drawRoundedRect(7, 7, 10, 10, 1, 1)
    elif name in ("sound", "mute"):
        lines((4, 10), (7, 10), (12, 6), (12, 18), (7, 14), (4, 14), (4, 10))
        if name == "sound":
            p.drawArc(12, 8, 6, 8, -70 * 16, 140 * 16)
        else:
            lines((16, 10), (20, 14)); lines((20, 10), (16, 14))
    elif name == "full":
        for corner in (((4, 9), (4, 4), (9, 4)), ((15, 4), (20, 4), (20, 9)),
                       ((20, 15), (20, 20), (15, 20)), ((9, 20), (4, 20), (4, 15))):
            lines(*corner)
    elif name == "tracks":
        p.drawRoundedRect(3, 5, 18, 14, 2, 2); lines((7, 12), (11, 12)); lines((14, 12), (17, 12))
        lines((7, 15), (14, 15))
    elif name in ("star", "star-on"):
        points = [QPointF(0, 0) for _ in range(10)]
        for i in range(10):
            radius = 9 if i % 2 == 0 else 4
            angle = math.radians(36 * i - 90)
            points[i].setX(12 + radius * math.cos(angle)); points[i].setY(12.5 + radius * math.sin(angle))
        if name == "star-on":
            p.setBrush(QColor(color))
        p.drawPolygon(QPolygonF(points))
    elif name in ("left", "right"):
        lines(*(((15, 6), (9, 12), (15, 18)) if name == "left" else ((9, 6), (15, 12), (9, 18))))
    elif name in ("up", "down"):
        lines(*(((6, 15), (12, 9), (18, 15)) if name == "up" else ((6, 9), (12, 15), (18, 9))))
    elif name in ("record", "record-on"):
        p.drawEllipse(4, 4, 16, 16)
        p.setBrush(QColor(CORAL) if name == "record-on" else QColor(color))
        p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(8, 8, 8, 8)
    elif name == "multi":
        for x, y in ((3, 4), (13, 4), (3, 13), (13, 13)):
            p.drawRoundedRect(x, y, 8, 7, 1, 1)
    elif name == "guide":
        p.drawRoundedRect(3, 5, 18, 15, 2, 2); lines((3, 10), (21, 10)); lines((9, 10), (9, 20))
        lines((13, 15), (18, 15))
    elif name in ("back", "ahead"):
        for x in (0, 6):
            lines(*(((12 - x + 5, 6), (6 - x + 5, 12), (12 - x + 5, 18)) if name == "back"
                    else ((7 + x, 6), (13 + x, 12), (7 + x, 18))))
    elif name == "restart":
        p.drawArc(5, 5, 14, 14, 130 * 16, -290 * 16)
        lines((4, 4), (7.4, 7.4), (11.5, 6))
    elif name == "home":
        lines((4, 11), (12, 4), (20, 11)); lines((6, 10), (6, 20), (18, 20), (18, 10))
        lines((10, 20), (10, 14), (14, 14), (14, 20))
    elif name == "tv":
        p.drawRoundedRect(3, 8, 18, 12, 2, 2); lines((8, 3), (12, 8), (16, 3))
    elif name == "film":
        p.drawRoundedRect(3, 5, 18, 14, 2, 2)
        for x in (8, 16):
            lines((x, 5), (x, 19))
        for y in (10, 14):
            lines((3, y), (8, y)); lines((16, y), (21, y))
    elif name == "serie":
        p.drawRoundedRect(3, 9, 18, 11, 2, 2); lines((6, 6), (18, 6)); lines((8, 3), (16, 3))
        lines((10, 12), (15, 14.5), (10, 17), (10, 12))
    elif name == "sport":        # un ballon
        p.drawEllipse(3, 3, 18, 18)
        lines((12, 8), (16, 11), (14.5, 15.5), (9.5, 15.5), (8, 11), (12, 8))
        lines((12, 8), (12, 3)); lines((16, 11), (20.6, 9.5)); lines((14.5, 15.5), (17.3, 19.4))
        lines((9.5, 15.5), (6.7, 19.4)); lines((8, 11), (3.4, 9.5))
    elif name == "videos":
        lines((12, 4), (12, 14)); lines((8, 10), (12, 14), (16, 10))
        lines((4, 15), (4, 20), (20, 20), (20, 15))
    elif name == "settings":
        for y, x in ((6, 15), (12, 8), (18, 13)):
            lines((4, y), (x - 2, y)); lines((x + 2, y), (20, y)); p.drawEllipse(x - 2, y - 2, 4, 4)
    p.end()
    return QIcon(pixmap)


def two_tone(name: str) -> QIcon:
    """Icône de la barre de navigation : douce, ou à la couleur d'accent quand l'écran est ouvert."""
    result = QIcon()
    result.addPixmap(icon(name, SOFT).pixmap(48, 48), QIcon.Mode.Normal, QIcon.State.Off)
    result.addPixmap(icon(name, TEXT).pixmap(48, 48), QIcon.Mode.Active, QIcon.State.Off)
    result.addPixmap(icon(name, MINT).pixmap(48, 48), QIcon.Mode.Normal, QIcon.State.On)
    result.addPixmap(icon(name, MINT).pixmap(48, 48), QIcon.Mode.Active, QIcon.State.On)
    return result


def mark(size: int) -> QPixmap:
    """Le logo, net sur les écrans agrandis."""
    ratio = QGuiApplication.primaryScreen().devicePixelRatio()
    pixmap = QPixmap(str(Path(__file__).parent / "images" / "eclatv.png")).scaledToWidth(
        round(size * ratio), Qt.TransformationMode.SmoothTransformation)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def wordmark() -> str:
    """Le nom, avec « TV » dans la couleur de l'ambiance."""
    return f'Ecla<span style="color:{MINT}">TV</span>'
