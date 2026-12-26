"""Écrans Films et Séries : mur d'affiches et fiche."""
from __future__ import annotations

import re
import time
from collections import OrderedDict

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFrame, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QListView, QMenu, QPushButton, QScrollArea, QStackedWidget, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget)

from eclatv.i18n import colon, comma, tr
from eclatv import formats, motion, theme
from eclatv.catalog import Episode, Title, clean, marks
from eclatv.discover import Rows
from eclatv.models import fold
from eclatv.scenery import paint_scene
from eclatv.theme import LINE, MINT, ON, RAISED, SOFT, TEXT

ROLE = Qt.ItemDataRole.UserRole
PLAIN = Qt.TextFormat.PlainText
CARD_W, CARD_H = theme.POSTER, theme.POSTER * 3 // 2


def length(seconds: float) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02}" if minutes >= 60 else f"{minutes} min"


TAG = re.compile(r"^\s*[|\[(]?\s*([A-Z]{2,5}(?:[- ](?:FHD|UHD|HD|4K))?)\s*[|\])]|^([A-Z]{2,3})\s+-\s")


def language_tag(name: str) -> str:
    """« |FR| Mon film » → « FR » : gardé sous l'affiche, retiré du titre."""
    match = TAG.match(name)
    return (match.group(1) or match.group(2)) if match else ""


def short(quality: str) -> str:
    """« 4K Dolby Vision » → « 4K DV »"""
    return quality.replace("Dolby Vision", "DV")


def round_picture(p: QPainter, box: QRect, pixmap, radius: int = 8) -> None:
    """Remplit « box » avec l'image, coupée au besoin, coins arrondis."""
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    p.save()
    p.setClipPath(path)
    size = pixmap.size()
    scale = max(box.width() / size.width(), box.height() / size.height())
    w, h = int(box.width() / scale), int(box.height() / scale)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawPixmap(box, pixmap, QRect((size.width() - w) // 2, (size.height() - h) // 2, w, h))
    p.restore()


_drawn: OrderedDict = OrderedDict()


def draw_poster(p: QPainter, box: QRect, pixmap, radius: int) -> None:
    """Comme round_picture, mais l'image déjà réduite et arrondie est gardée : le défilement ne la refait plus."""
    ratio = p.device().devicePixelRatioF()
    key = pixmap.cacheKey(), box.width(), box.height(), radius, ratio
    ready = _drawn.get(key)
    if ready is None:
        ready = QPixmap(box.size() * ratio)
        ready.setDevicePixelRatio(ratio)
        ready.fill(Qt.GlobalColor.transparent)
        q = QPainter(ready)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        round_picture(q, QRect(0, 0, box.width(), box.height()), pixmap, radius)
        q.end()
        _drawn[key] = ready
        if len(_drawn) > 260:
            _drawn.popitem(last=False)
    else:
        _drawn.move_to_end(key)
    p.drawPixmap(box.topLeft(), ready)


class ListModel(QAbstractListModel):
    def __init__(self, label, parent=None):
        super().__init__(parent)
        self.rows, self.label = [], label

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid():
            if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
                return self.label(self.rows[index.row()])
            if role == Qt.ItemDataRole.ToolTipRole and isinstance(self.rows[index.row()], Title):
                return self.rows[index.row()].name
            if role == ROLE:
                return self.rows[index.row()]
        return None

    def show(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()


class PosterDelegate(QStyledItemDelegate):
    def __init__(self, page, wall=False):
        super().__init__(page)
        self.page, self.wall = page, wall

    def sizeHint(self, option, index):
        return QSize(CARD_W + 18, CARD_H + 58)

    def quality(self, title):
        """Dans une catégorie de la source, chaque version a sa case ; ailleurs, une case les réunit toutes."""
        known, view = self.page.window.shelves.get(title.kind), self.page.view
        alone = self.wall and (view == self.page.ALL or not view.startswith("\0"))
        return marks(title.name, title.group)[1] if alone or not known else known[1].quality(title)

    def paint(self, p, option, index):
        title: Title = index.data(ROLE)
        box = QRect(option.rect.left() + 9, option.rect.top() + 6, CARD_W, CARD_H)
        active = option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        if option.state & QStyle.StateFlag.State_MouseOver:
            box.adjust(-3, -4, 3, 4)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        address = self.page.window.poster_of(title)
        picture = self.page.posters.get(address) if address else None
        if picture:
            draw_poster(p, box, picture, 16)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(RAISED))
            p.drawRoundedRect(box, 16, 16)
            p.setPen(QColor(SOFT))
            p.drawText(box.adjusted(12, 12, -12, -12),
                       Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, clean(title.name)[0])
        quality = short(self.quality(title)) if self.page.window.store.settings["badges"] else ""
        if fresh := self.page.window.new_episodes(title):
            text = tr("{0} nouveaux").format(fresh) if fresh > 1 else tr("Nouveau")
            badge = QRect(box.left() + 10, box.top() + 10, p.fontMetrics().horizontalAdvance(text) + 18, 24)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ff7a66"))
            p.drawRoundedRect(badge, 9, 9)
            p.setPen(QColor("#2b0a05"))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)
        done, seen = self.page.state(title)
        if seen:
            badge = QRect(box.right() - 45, box.top() + 10, 36, 24)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(MINT))
            p.drawRoundedRect(badge, 9, 9)
            p.setPen(QColor(ON))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, tr("Vu"))
        elif done:
            line = QRect(box.left() + 8, box.bottom() - 12, CARD_W - 16, 4)
            p.fillRect(line, QColor(LINE))
            line.setWidth(int(line.width() * done))
            p.fillRect(line, QColor(MINT))
        if active:
            p.setPen(QPen(QColor(MINT), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, 16, 16)
        box = QRect(option.rect.left() + 9, option.rect.top() + 6, CARD_W, CARD_H)
        p.setPen(QColor(TEXT))
        p.drawText(QRect(box.left(), box.bottom() + 9, CARD_W, 20), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(clean(title.name)[0], Qt.TextElideMode.ElideRight, CARD_W))
        # Sous l'affiche, jamais dessus : note, année, puis qualité à droite.
        left, room = box.left(), CARD_W
        if quality:
            width = p.fontMetrics().horizontalAdvance(quality)
            p.setPen(QColor("#ffb357"))
            p.drawText(QRect(box.left() + CARD_W - width, box.bottom() + 29, width, 18), Qt.AlignmentFlag.AlignVCenter, quality)
            room -= width + 8
        if title.rating and self.page.window.store.settings["ratings"]:
            note = f"★ {title.rating:.1f}".replace(".", comma())
            p.setPen(QColor("#ffcf5c"))
            p.drawText(QRect(left, box.bottom() + 29, 60, 18), Qt.AlignmentFlag.AlignVCenter, note)
            width = p.fontMetrics().horizontalAdvance(note) + 9
            left, room = left + width, room - width
        p.setPen(QColor(SOFT))
        p.drawText(QRect(left, box.bottom() + 29, max(0, room), 18), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText("  ·  ".join(
                       str(x) for x in (title.year, language_tag(title.name)) if x) or title.group,
                                              Qt.TextElideMode.ElideRight, max(0, room)))
        p.restore()


class TopDelegate(PosterDelegate):
    """Le Top 10 : un grand chiffre, puis l'affiche."""
    ROOM = 66

    def sizeHint(self, option, index):
        return super().sizeHint(option, index) + QSize(self.ROOM, 0)

    def paint(self, p, option, index):
        number = str(index.row() + 1)
        font = QFont(theme.DISPLAY)
        font.setPixelSize(150 if len(number) == 1 else 112)
        font.setWeight(QFont.Weight.Bold)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 90)
        path = QPainterPath()
        path.addText(option.rect.left() + 4, option.rect.top() + CARD_H, font, number)
        active = option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(MINT if active else SOFT), 2))
        p.setBrush(QColor(theme.INK))
        p.drawPath(path)
        p.restore()
        moved = QStyleOptionViewItem(option)
        moved.rect = option.rect.adjusted(self.ROOM, 0, 0, 0)
        super().paint(p, moved, index)


class CoverDelegate(QStyledItemDelegate):
    def __init__(self, dialog, posters):
        super().__init__(dialog)
        self.posters = posters

    def sizeHint(self, option, index):
        return QSize(150, 222)

    def paint(self, p, option, index):
        address, label = index.data(ROLE)
        box = option.rect.adjusted(6, 6, -6, -6)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        picture = self.posters.get(address) if address else None
        if picture:
            draw_poster(p, box, picture, 12)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(RAISED))
            p.drawRoundedRect(box, 12, 12)
        if label:
            strip = QRect(box.left(), box.bottom() - 27, box.width(), 28)
            p.fillRect(strip, QColor(0, 0, 0, 185))
            p.setPen(QColor("#ffffff"))
            p.drawText(strip, Qt.AlignmentFlag.AlignCenter, label)
        if option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver):
            p.setPen(QPen(QColor(MINT), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, 12, 12)
        p.restore()


class CoverDialog(QDialog):
    """Choisir une autre affiche parmi celles de TMDB."""

    def __init__(self, parent, posters, own, addresses):
        super().__init__(parent)
        self.setWindowTitle(tr("Choisir l'affiche"))
        self.resize(820, 560)
        self.chosen = None
        layout = QVBoxLayout(self)
        view = QListView(mouseTracking=True, uniformItemSizes=True)
        view.setViewMode(QListView.ViewMode.IconMode)
        view.setMovement(QListView.Movement.Static)
        view.setResizeMode(QListView.ResizeMode.Adjust)
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        model = ListModel(lambda row: row[1] or tr("Affiche"), self)
        view.setModel(model)
        view.setItemDelegate(CoverDelegate(self, posters))
        model.show([(own, tr("Celle d'origine"))] + [(a, "") for a in addresses])
        for signal in (view.clicked, view.activated):
            signal.connect(self._pick)
        posters.ready.connect(view.viewport().update)
        motion.Smooth(view)
        layout.addWidget(view)

    def _pick(self, index):
        self.chosen = "" if index.row() == 0 else index.data(ROLE)[0]
        self.accept()


class EpisodeDelegate(QStyledItemDelegate):
    def __init__(self, sheet):
        super().__init__(sheet)
        self.sheet = sheet

    def sizeHint(self, option, index):
        return QSize(300, 74)

    def paint(self, p, option, index):
        episode: Episode = index.data(ROLE)
        box = option.rect.adjusted(0, 3, -6, -3)
        active = option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        saved = self.sheet.page.window.store.progress.get(self.sheet.episode_key(episode), {})
        seen = saved.get("seen")
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(MINT)) if option.state & QStyle.StateFlag.State_Selected
                 and option.state & QStyle.StateFlag.State_HasFocus else Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 34 if active else 15))
        p.drawRoundedRect(box, 14, 14)
        p.setPen(QColor(MINT if seen else SOFT))
        p.drawText(QRect(box.left(), box.top(), 54, box.height()), Qt.AlignmentFlag.AlignCenter,
                   tr("Vu") if seen else str(episode.number))
        name, plot = self.sheet.episode_text(episode)
        width = box.width() - 250
        p.setPen(QColor(TEXT))
        p.drawText(QRect(box.left() + 56, box.top() + 10, width, 22), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, width))
        p.setPen(QColor(SOFT))
        p.drawText(QRect(box.left() + 56, box.top() + 34, width, 20), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(plot.replace("\n", " "), Qt.TextElideMode.ElideRight, width))
        item = self.sheet.page.window.transfers.find(self.sheet.episode_key(episode))
        if item or episode.seconds or saved.get("d"):
            p.setPen(QColor(MINT if item else SOFT))
            p.drawText(QRect(box.right() - 180, box.top(), 168, box.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       self.sheet.download_label(item) if item else length(episode.seconds or saved["d"]))
        if saved.get("p") and saved.get("d") and not seen:
            line = QRect(box.left() + 56, box.bottom() - 8, width, 3)
            p.fillRect(line, QColor(LINE))
            line.setWidth(int(width * min(1, saved["p"] / saved["d"])))
            p.fillRect(line, QColor(MINT))
        p.restore()


class Cast(QWidget):
    """Rangée d'acteurs."""

    def __init__(self, page):
        super().__init__()
        self.page, self.people = page, []
        self.setFixedHeight(172)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.over = -1

    def show_people(self, people):
        self.people = people
        self.setVisible(bool(people))
        self.setAccessibleName(tr("Acteurs : ") + ", ".join(p[0] for p in people))
        self.update()

    def _at(self, place):
        i = int(place.x()) // 104
        return i if 0 <= i < self._shown() and place.x() % 104 < 96 and self.people[i][3] else -1

    def _shown(self):
        return min(len(self.people), max(0, (self.width() + 12) // 104))

    def _point(self, i):
        if i != self.over:
            self.over = i
            self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
            self.setToolTip(tr("Voir ses films et séries") if i >= 0 else "")
            self.update()

    def mouseMoveEvent(self, event):
        self._point(self._at(event.position()))

    def leaveEvent(self, event):
        self._point(-1)

    def mouseReleaseEvent(self, event):
        i = self._at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and i >= 0:
            self.page.open_person(self.people[i])

    def focusInEvent(self, event):
        if event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason) and self.people:
            self._point(0)
        super().focusInEvent(event)

    def keyPressEvent(self, event):
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step:
            self._point(max(0, min(self._shown() - 1, self.over + step)))
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and 0 <= self.over < len(self.people) and self.people[self.over][3]:
            self.page.open_person(self.people[self.over])
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, (name, role, photo, _) in enumerate(self.people):
            x = i * 104
            if x + 92 > self.width():
                break
            box = QRect(x, 0, 92, 124)
            picture = self.page.faces.get(photo) if photo else None
            if picture:
                round_picture(p, box, picture)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(RAISED))
                p.drawRoundedRect(box, 8, 8)
                p.setPen(QColor(SOFT))
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, name[:1])
            if i == self.over:
                p.setPen(QPen(QColor(MINT), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 8, 8)
            for text, color, y in ((name, TEXT, 128), (role, SOFT, 147)):
                p.setPen(QColor(color))
                p.drawText(QRect(x, y, 96, 20), Qt.AlignmentFlag.AlignVCenter,
                           p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 96))


class Picture(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page, self.address, self.spare = page, "", ""
        self.setFixedSize(230, 345)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        picture = self.page.posters.get(self.address) if self.address else None
        if not picture and self.spare:
            picture = self.page.posters.get(self.spare)
        if picture:
            round_picture(p, self.rect(), picture, 18)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(RAISED))
            p.drawRoundedRect(self.rect(), 18, 18)


def version_name(title: Title) -> str:
    """« Français  4K HDR »"""
    language, quality = marks(title.name, title.group)
    name = {"multi": tr("Multi-langues"), "vost": tr("Sous-titré")}.get(language) or formats.LANGUAGES.get(language) or tr("Standard")
    return f"{name}   {quality}" if quality else name


class SheetBody(QWidget):
    """Le fond de la fiche prend l'image du titre, ou les couleurs de son affiche."""

    def __init__(self, sheet):
        super().__init__(objectName="sheet")
        self.sheet = sheet

    def paintEvent(self, event):
        address, spare = self.sheet.scene_address(), self.sheet.picture
        scene = self.sheet.page.window.scenes.get(address) if address else None
        poster = next((q for a in (spare.address, spare.spare) if a and (q := self.sheet.page.posters.get(a))), None)
        paint_scene(QPainter(self), QRect(0, 0, self.width(), min(620, self.height())), scene, poster)


class Sheet(QScrollArea):
    """Fiche d'un film ou d'une série."""

    def __init__(self, page):
        super().__init__(widgetResizable=True)
        self.page = page
        self.title: Title | None = None
        self.details = self.info = None
        self.seasons: dict[int, dict] = {}
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.picture = Picture(page)
        body = self.body = SheetBody(self)
        self.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(36, 22, 36, 30)
        layout.setSpacing(18)
        back = QPushButton(tr("‹  Retour"))
        back.clicked.connect(page.close_sheet)
        layout.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        top = QHBoxLayout()
        top.setSpacing(34)
        top.addWidget(self.picture, 0, Qt.AlignmentFlag.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(12)
        self.name = QLabel(objectName="huge", wordWrap=True, textFormat=PLAIN)
        self.facts = QLabel(objectName="soft", wordWrap=True, textFormat=PLAIN)
        notes = QHBoxLayout()
        notes.setSpacing(8)
        self.notes = [QLabel(objectName=n, textFormat=PLAIN) for n in ("imdb", "note", "note", "note")]
        for label in self.notes:
            notes.addWidget(label)
        notes.addStretch()
        self.play = QPushButton(objectName="main")
        self.play.clicked.connect(lambda: self._play(False))
        self.restart = QPushButton(tr("Depuis le début"))
        self.restart.clicked.connect(lambda: self._play(True))
        self.trailer = QPushButton(tr("Bande-annonce"), toolTip=tr("S'ouvre sur YouTube, dans ton navigateur"))
        self.trailer.clicked.connect(self._trailer)
        self.load = QPushButton(tr("Télécharger"))
        self.load.clicked.connect(self._download)
        self.mine = QPushButton(checkable=True)
        self.mine.clicked.connect(self._mine)
        self.saga = QPushButton(tr("La saga"))
        self.saga.clicked.connect(self._saga_menu)
        self.saga.hide()
        self.films: tuple = ()
        self.cover = QPushButton(tr("Choisir l'affiche"))
        self.cover.clicked.connect(self._cover)
        self.seen = QPushButton(checkable=True)
        self.seen.clicked.connect(self._seen)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        for button in (self.play, self.restart, self.trailer, self.load, self.mine, self.saga, self.seen):
            buttons.addWidget(button)
        buttons.addStretch()
        self.plot = QLabel(wordWrap=True, textFormat=PLAIN)
        self.plot.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.people = QLabel(objectName="soft", wordWrap=True, textFormat=PLAIN)
        self.languages = QLabel(wordWrap=True, textFormat=PLAIN)      # ce que contient vraiment le fichier
        self.languages.hide()
        self.versions = QScrollArea(widgetResizable=True)
        self.versions.setFrameShape(QFrame.Shape.NoFrame)
        self.versions.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.versions.setFixedHeight(58)
        self.versions.viewport().setAutoFillBackground(False)
        self.versions.hide()
        self.same: list[Title] = []
        self.every: list[Title] = []             # toutes les versions, même celles qui ne tiennent pas à l'écran
        self.hidden_tracks = QPushButton(tr("Chercher audio et sous-titres"), toolTip=tr("Regarde les langues cachées dans toutes les versions de ce titre"))
        self.hidden_tracks.clicked.connect(lambda: self._tracks())
        self.format = None
        self.help = QLabel(objectName="soft", wordWrap=True, textFormat=PLAIN)
        self.keys = QPushButton(tr("Ajouter mes clés"))
        self.keys.clicked.connect(lambda: page.window.open_settings(tr("Films et séries")))
        self.fix = QPushButton(tr("Corriger le titre"))
        self.fix.clicked.connect(self._fix)
        side.addWidget(self.name)
        side.addWidget(self.facts)
        side.addLayout(notes)
        side.addWidget(self.languages)
        side.addLayout(buttons)
        side.addWidget(self.versions)
        side.addWidget(self.hidden_tracks, 0, Qt.AlignmentFlag.AlignLeft)
        side.addWidget(self.plot)
        side.addWidget(self.people)
        side.addWidget(self.help)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.keys)
        row.addWidget(self.fix)
        row.addWidget(self.cover)
        row.addStretch()
        side.addLayout(row)
        side.addStretch()
        top.addLayout(side, 1)
        layout.addLayout(top)
        self.cast = Cast(page)
        layout.addWidget(self.cast)
        self.season = QComboBox(accessibleName=tr("Saison"))
        self.season.setMinimumWidth(190)
        self.season.currentIndexChanged.connect(self._season_changed)
        self.season_seen = QPushButton(tr("Marquer la saison comme vue"))
        self.season_seen.clicked.connect(self._mark_season)
        self.season_row = QWidget()
        row = QHBoxLayout(self.season_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.season)
        row.addWidget(self.season_seen)
        self.season_load = QPushButton(tr("Télécharger la saison"))
        self.season_load.clicked.connect(self._download_season)
        row.addWidget(self.season_load)
        row.addStretch()
        layout.addWidget(self.season_row)
        self.model = ListModel(lambda e: self.episode_text(e)[0], self)
        self.list = QListView(mouseTracking=True)
        self.list.setModel(self.model)
        self.list.setItemDelegate(EpisodeDelegate(self))
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.activated.connect(lambda i: self._play_episode(i.data(ROLE)))
        self.list.clicked.connect(lambda i: self._play_episode(i.data(ROLE)))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._episode_menu)
        layout.addWidget(self.list)
        from eclatv.home_view import Shelf          # home_view a lui-même besoin de ce fichier
        self.close_titles = Shelf(tr("Titres similaires"), PosterDelegate(page), CARD_H + 66, lambda t: clean(t.name)[0], page.open)
        self.close_titles.fill([])
        layout.addWidget(self.close_titles)
        layout.addStretch()

    def show_close(self, titles):
        self.close_titles.strip.horizontalScrollBar().setValue(0)
        self.close_titles.fill(titles)

    # --- Contenu ---
    def open(self, title: Title):
        self.title, self.details, self.info, self.seasons = title, None, None, {}
        self.show_format(None)
        self.every = []
        self.show_versions([])
        self.show_close([])
        self.films = ()
        self.saga.hide()
        self.model.show([])
        self.season.blockSignals(True)
        self.season.clear()
        self.season.blockSignals(False)
        self.verticalScrollBar().setValue(0)
        self.refresh()
        self.play.setFocus()

    def fill(self, details=None, info=None):
        first = details is not None and self.details is None
        self.details = details or self.details
        if info and info.saga and not (self.info and self.info.saga == info.saga):
            self.page.window.ask_saga(self.title, info.saga)
        self.info = info or self.info
        if first and self.title.kind == "serie":
            self._fill_seasons()
            self.page.window.know_episodes(self.title, self.episodes)
        self.refresh()

    def show_versions(self, titles):
        """Le même film dans d'autres langues ou qualités, tel que la source les range."""
        self.same = titles
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 4, 0, 4)
        line.setSpacing(8)
        line.addWidget(QLabel(tr("Version"), objectName="soft"))
        texts = [version_name(t) for t in titles]
        for title, text in zip(titles, texts):
            twin = texts[:titles.index(title)].count(text)
            button = QPushButton(text + (f"  {twin + 1}" if twin else ""), checkable=True, checked=title is self.title, toolTip=f"{title.name}\n{title.group}")
            button.clicked.connect(lambda _=False, t=title: self.page.open(t))
            line.addWidget(button)
        line.addStretch()
        self.versions.setWidget(row)
        row.setAutoFillBackground(False)
        self.versions.setVisible(len(titles) > 1)

    def show_saga(self, found):
        self.films = found
        self.saga.setVisible(len(found[2]) > 1)

    def _saga_menu(self):
        menu = QMenu(self)
        menu.addSection(self.films[1])
        for title in self.films[2]:
            name, year = clean(title.name)
            menu.addAction(f"{name}  ({title.year or year})" if title.year or year else name, lambda t=title: self.page.open(t))
        menu.exec(self.saga.mapToGlobal(self.saga.rect().bottomLeft()))

    def _cover(self):
        own = self.title.poster or (self.info and self.info.poster) or ""
        dialog = CoverDialog(self, self.page.posters, own, self.info.posters)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.chosen is not None:
            covers = self.page.window.store.covers
            covers.pop(self.key(), None)
            if dialog.chosen:
                covers[self.key()] = dialog.chosen
            self.page.window.save()
            self.refresh()

    def show_format(self, found):
        """Langues, taille et format lus dans la vidéo. None : on ne sait pas."""
        self.format = found
        parts = []
        if found and formats.language_names(found.sounds) not in ([], [tr("Non précisée")]):
            parts.append(tr("Audio : {0}").format("  ·  ".join(formats.language_names(found.sounds))))
        if found and formats.language_names(found.texts) not in ([], [tr("Non précisée")]):
            parts.append(tr("Sous-titres : {0}").format("  ·  ".join(formats.language_names(found.texts))))
        sharp = [t for t in ("4K" if found and (found.width > 3000 or found.height > 1600) else "", found.hdr if found else "",
                             "Dolby Atmos" if found and found.atmos else "") if t]
        if found and found.size > 5e7:
            sharp.append(tr("{0} Go").format(f"{found.size / 1e9:.2f}".replace(".", comma())))
        if sharp:
            parts.append("  ·  ".join(sharp))
        self.languages.setText("\n".join(parts))
        self.languages.setVisible(bool(parts))

    def scene_address(self):
        return (self.info and self.info.backdrop) or (self.details and self.details.backdrop) or ""

    def key(self):
        return self.page.key(self.title)

    def episode_key(self, episode):
        return f"{self.page.window.loaded_source}:ep:{episode.id}"

    @property
    def episodes(self):
        return self.details.episodes if self.details else []

    def next_up(self):
        """L'épisode à lancer : celui commencé en dernier, ou le suivant."""
        store = self.page.window.store
        if not self.episodes:
            return None
        dated = [(store.progress[k]["t"], i) for i, e in enumerate(self.episodes)
                 if (k := self.episode_key(e)) in store.progress and not store.progress[k].get("hide")]
        if not dated:
            return self.episodes[0]
        last = max(dated)[1]
        if store.seen(self.episode_key(self.episodes[last])):
            order = self.episodes[last + 1:] + self.episodes[:last]
            return next((e for e in order if not store.seen(self.episode_key(e))), self.episodes[0])
        return self.episodes[last]

    def refresh(self):
        title, d, info, store = self.title, self.details, self.info, self.page.window.store
        if not title:
            return
        film = title.kind == "film"
        self.name.setText(info.title if info and info.title else clean(title.name)[0])
        year = (info and info.year) or (d and d.year) or title.year
        seconds = (info and info.minutes * 60) or (d and d.seconds) or 0
        genres = (info and info.genres) or (d and d.genres) or ""
        count = len({e.season for e in self.episodes if e.season})
        self.facts.setText("  ·  ".join(str(x) for x in (
            year, length(seconds) if film and seconds else "",
            tr("Fin à {0}").format(time.strftime("%H:%M", time.localtime(time.time() + seconds))) if film and seconds else "",
            tr("{0} saison{1}").format(count, 's' if count > 1 else '') if count else "", genres, title.group) if x))
        number = lambda v: f"{v:.1f}".replace(".", comma())
        texts = ["", "", "", ""]
        if info and info.imdb_note:
            votes = info.imdb_votes.replace(",", " ")
            texts[0] = f"IMDb  {info.imdb_note.replace('.', comma())}/10" + (tr("  ·  {0} votes").format(votes) if votes else "")
        if info and info.tomatoes:
            texts[1] = tr("Rotten Tomatoes  {0}").format(info.tomatoes.replace('%', ' %'))
        if info and info.tmdb_note:
            texts[2] = f"TMDB  {number(info.tmdb_note)}/10"
        if title.rating and not (info and info.tmdb_note):
            texts[3] = tr("Note de la source  {0}/10").format(number(title.rating))
        for label, text in zip(self.notes, texts):
            label.setText(text)
            label.setVisible(bool(text))
        self.plot.setText((info and info.plot) or (d and d.plot) or
                          ("" if d is None else tr("Pas de résumé pour ce titre.")))
        director = (info and info.director) or (d and d.director) or ""
        cast = "" if info and info.cast else (d and d.cast) or ""
        self.people.setText("\n".join(t for t in (
            f"{tr('Réalisation') if film else tr('Création')}{colon()}{director}" if director else "",
            tr("Avec : {0}").format(cast) if cast else "") if t))
        self.people.setVisible(bool(self.people.text()))
        self.cast.show_people(info.cast if info else [])
        own = title.poster or (d and d.poster)
        self.picture.address = own if store.settings["poster_from"] == "source" and own else \
            (info and info.poster) or (d and d.poster) or title.poster
        self.picture.address = store.covers.get(self.key()) or self.picture.address
        self.cover.setVisible(bool(info and len(info.posters) > 1))
        self.picture.spare = title.poster
        self.picture.update()
        self.body.update()
        self._refresh_help()
        self.trailer.setVisible(bool((info and info.trailer) or (d and d.trailer)))
        mine = self.key() in store.my_list
        self.mine.setChecked(mine)
        self.mine.setText(tr("Dans ma liste") if mine else tr("Ajouter à ma liste"))
        self.seen.setVisible(film)
        if film:
            seen, at = store.seen(self.key()), store.resume_at(self.key())
            self.seen.setChecked(seen)
            self.seen.setText(tr("Vu") if seen else tr("Marquer comme vu"))
            self.play.setText(tr("Reprendre à {0}").format(length(at)) if at else tr("Revoir") if seen else tr("Lecture"))
            self.restart.setVisible(bool(at))
            self.play.setEnabled(True)
        else:
            episode = self.next_up()
            at = store.resume_at(self.episode_key(episode)) if episode else 0
            self.play.setEnabled(bool(episode))
            self.play.setText((tr("{0} S{1}:É{2}").format(tr('Reprendre') if at else tr('Lecture'), episode.season, episode.number))
                              if episode else tr("Chargement…") if d is None else tr("Aucun épisode"))
            self.restart.setVisible(bool(at))
        self.hidden_tracks.setEnabled(film or bool(self.episodes))
        self.load.setVisible(film)
        self.refresh_downloads()
        self.season_row.setVisible(not film and bool(self.episodes))
        self.list.setVisible(not film and bool(self.episodes))
        self.list.viewport().update()
        self._season_label()

    def refresh_downloads(self):
        """État du téléchargement, sur le bouton et dans la liste des épisodes."""
        if not self.title:
            return
        if self.title.kind == "film":
            item = self.page.window.transfers.find(self.key())
            self.load.setEnabled(not item)
            self.load.setText(self.download_label(item) if item else tr("Télécharger"))
        else:
            window = self.page.window
            missing = [e for e in self.model.rows if not window.transfers.find(self.episode_key(e))]
            self.season_load.setEnabled(bool(missing))
            self.season_load.setText(tr("Télécharger la saison") if missing else tr("Saison dans Mes vidéos"))
            self.list.viewport().update()

    @staticmethod
    def download_label(item):
        if item.state == "fini":
            return tr("Téléchargé")
        if item.state == "actif":
            return tr("Téléchargement {0} %").format(100 * item.done // item.total) if item.total else tr("Téléchargement…")
        return tr("En pause") if item.state == "pause" else tr("En attente")

    def _download(self):
        self.page.window.download_title(self.title, None, self.name.text())
        self.refresh()

    def _download_season(self):
        window = self.page.window
        for episode in self.model.rows:
            if not window.transfers.find(self.episode_key(episode)):
                window.download_title(self.title, episode, self.name.text(), quiet=True)
        self.refresh()

    def _refresh_help(self):
        info = self.info
        text = ""
        tmdb = self.page.window.store.tmdb_key
        missing = not tmdb or not self.page.window.store.omdb_key
        if missing:
            text = (tr("Pour les notes IMDb, ajoute ta clé OMDb dans les Réglages.") if tmdb
                    else tr("Pour les notes IMDb, les acteurs et les affiches, ajoute tes clés TMDB et OMDb."))
        elif info and info.problems:
            text = "\n".join(info.problems)
        elif info is None:
            text = tr("Recherche de la fiche…")
        elif not info.tmdb:
            text = tr("Aucune fiche sûre trouvée à ce titre.")
        elif not info.imdb_note:
            text = tr("Pas de note IMDb connue pour ce titre.")
        self.help.setText(text)
        self.help.setVisible(bool(text))
        self.keys.setVisible(missing)
        self.fix.setVisible(bool(tmdb) and info is not None)

    # --- Épisodes ---
    def _fill_seasons(self):
        self.season.blockSignals(True)
        for number in dict.fromkeys(e.season for e in self.episodes):
            self.season.addItem(tr("Saison {0}").format(number) if number else tr("Épisodes spéciaux"), number)
        episode = self.next_up()
        if episode:
            self.season.setCurrentIndex(self.season.findData(episode.season))
        self.season.blockSignals(False)
        self._season_changed()

    def _season_changed(self):
        number = self.season.currentData()
        rows = [e for e in self.episodes if e.season == number]
        self.model.show(rows)
        self.list.setFixedHeight(len(rows) * 74 + 6)
        self._season_label()
        if rows and self.info and self.info.tmdb and number not in self.seasons:
            self.page.ask_season(self.title, self.info.tmdb, number)

    def fill_season(self, number, texts):
        self.seasons[number] = texts
        self.list.viewport().update()

    def episode_text(self, episode):
        name, plot = self.seasons.get(episode.season, {}).get(episode.number, ("", ""))
        name, plot = name or episode.name, episode.plot or plot
        store = self.page.window.store
        if store.settings["no_spoil"] and not store.seen(self.episode_key(episode)):
            return tr("Épisode {0}").format(episode.number), tr("Titre et résumé cachés jusqu'à ce que tu l'aies vu.")
        return name or tr("Épisode {0}").format(episode.number), plot

    def _season_label(self):
        store = self.page.window.store
        self.all_seen = bool(self.model.rows) and all(
            store.seen(self.episode_key(e)) for e in self.model.rows)
        self.season_seen.setText(tr("Marquer la saison comme non vue") if self.all_seen
                                 else tr("Marquer la saison comme vue"))

    def _set_seen(self, episodes, seen):
        store = self.page.window.store
        for episode in episodes:
            if seen:
                store.mark(self.episode_key(episode), 0, episode.seconds, True, self.key())
            else:
                store.unmark(self.episode_key(episode), self.key())
        self.page.window.save_library()
        self.refresh()

    def _mark_season(self):
        self._set_seen(self.model.rows, not self.all_seen)

    def _episode_menu(self, place):
        index = self.list.indexAt(place)
        if index.isValid():
            episode = index.data(ROLE)
            seen = self.page.window.store.seen(self.episode_key(episode))
            menu = QMenu(self)
            menu.addAction(tr("Lecture"), lambda: self._play_episode(episode))
            menu.addAction(tr("Depuis le début"), lambda: self._play_episode(episode, True))
            if not self.page.window.transfers.find(self.episode_key(episode)):
                menu.addAction(tr("Télécharger"), lambda: self.page.window.download_title(
                    self.title, episode, self.name.text()))
            menu.addAction(tr("Chercher audio et sous-titres"), lambda: self._tracks(episode))
            menu.addAction(tr("Ouvrir dans un autre lecteur"), lambda: self.page.window.open_outside(
                episode.url, episode.name))
            menu.addAction(tr("Marquer comme non vu") if seen else tr("Marquer comme vu"),
                           lambda: self._set_seen([episode], not seen))
            menu.exec(self.list.viewport().mapToGlobal(place))

    # --- Actions ---
    def _tracks(self, episode=None):
        from eclatv.tracks_view import TracksDialog
        episode = episode or (self.next_up() if self.title.kind == "serie" else None)
        if self.title.kind == "film" or episode:
            TracksDialog(self.page.window, self.title, episode, self.episodes, self.name.text(), self.every).exec()

    def _play(self, restart):
        if self.title.kind == "film":
            self.page.window.play_film(self.title, None, [], self.name.text(), restart)
        elif episode := self.next_up():
            self._play_episode(episode, restart)

    def _play_episode(self, episode, restart=False):
        self.page.window.play_film(self.title, episode, self.episodes, self.name.text(), restart)

    def _trailer(self):
        video = (self.info and self.info.trailer) or (self.details and self.details.trailer)
        if video:
            QDesktopServices.openUrl(QUrl(f"https://www.youtube.com/watch?v={video}"))

    def _mine(self):
        mine = self.page.window.store.my_list
        mine.remove(self.key()) if self.key() in mine else mine.insert(0, self.key())
        self.page.window.save_library()
        self.refresh()

    def _seen(self):
        store = self.page.window.store
        if store.seen(self.key()):
            store.unmark(self.key())
        else:
            store.mark(self.key(), 0, 0, True)
        self.page.window.save_library()
        self.refresh()

    def _fix(self):
        store = self.page.window.store
        name, year = clean(self.title.name)
        current = store.fixes.get(self.key()) or (f"{name} ({year})" if year else name)
        text, ok = QInputDialog.getText(self, tr("Corriger le titre"), tr("Vrai titre, avec l'année si tu la "
                                        "connais :\npar exemple « Mon film (2024) »"), text=current)
        if ok and text.strip():
            store.fixes[self.key()] = text.strip()
            self.page.window.save()
            self.info = None
            self.refresh()
            self.page.ask_info(self.title)


class PersonPage(QWidget):
    """Un acteur, et ce que l'abonnement propose avec lui."""

    def __init__(self, page):
        super().__init__(objectName="vod")
        self.page, self.who = page, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 22, 24, 10)
        layout.setSpacing(14)
        back = QPushButton(tr("‹  Retour"))
        back.clicked.connect(page.leave_person)
        layout.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        top = QHBoxLayout()
        top.setSpacing(24)
        self.photo = QWidget()
        self.photo.setFixedSize(120, 162)
        self.photo.paintEvent = self._paint_photo
        top.addWidget(self.photo, 0, Qt.AlignmentFlag.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(8)
        self.name = QLabel(objectName="huge", textFormat=PLAIN)
        self.facts = QLabel(objectName="soft", textFormat=PLAIN)
        self.text = QLabel(wordWrap=True, textFormat=PLAIN)
        self.text.setMaximumHeight(96)
        self.text.setAlignment(Qt.AlignmentFlag.AlignTop)
        for widget in (self.name, self.facts, self.text):
            side.addWidget(widget)
        side.addStretch()
        top.addLayout(side, 1)
        layout.addLayout(top)
        self.count = QLabel(objectName="soft", wordWrap=True, textFormat=PLAIN)
        layout.addWidget(self.count)
        self.model = ListModel(lambda t: t.name, self)
        self.wall = QListView(uniformItemSizes=True, mouseTracking=True)
        self.wall.setViewMode(QListView.ViewMode.IconMode)
        self.wall.setMovement(QListView.Movement.Static)
        self.wall.setResizeMode(QListView.ResizeMode.Adjust)
        self.wall.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.wall.setModel(self.model)
        self.wall.setItemDelegate(PosterDelegate(page))
        self.wall.clicked.connect(lambda i: page.window.open_title(i.data(ROLE)))
        self.wall.activated.connect(lambda i: page.window.open_title(i.data(ROLE)))
        layout.addWidget(self.wall, 1)

    def _paint_photo(self, _event):
        p = QPainter(self.photo)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        address = self.who[2] if self.who else ""
        picture = self.page.faces.get(address) if address else None
        if picture:
            return round_picture(p, self.photo.rect(), picture, 10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(RAISED))
        p.drawRoundedRect(self.photo.rect(), 10, 10)

    def open(self, who):
        self.who = who
        self.name.setText(who[0])
        self.facts.clear()
        self.text.clear()
        self.model.show([])
        self.count.setText(tr("Recherche dans ton abonnement…"))
        self.photo.update()

    def fill(self, person, titles, error=None):
        if error:
            return self.count.setText(str(error))
        dates = [d[:4] for d in (person.born, person.died) if d]
        self.facts.setText("  ·  ".join(t for t in (" – ".join(dates), person.place) if t))
        self.text.setText(person.text if len(person.text) < 420 else person.text[:420].rsplit(" ", 1)[0] + "…")
        self.text.setVisible(bool(person.text))
        self.model.show(titles)
        many = "s" if len(titles) > 1 else ""
        self.count.setText(tr("{0} titre{1} dans ton abonnement").format(len(titles), many) if titles else
                           tr("Aucun autre titre avec cette personne dans ton abonnement."))


class VodPage(QWidget):
    """« window » fournit les données, les tâches de fond et la lecture."""
    ALL, MINE, RESUME, NEW = "\0tout", "\0liste", "\0reprendre", "\0nouveau"
    HOME, TRENDS, BEST, YEAR, GENRES = "\0accueil", "\0tendances", "\0mieux", "\0annee", "\0genres"
    ORDERS = ((tr("Ordre de la source"), None), (tr("Ajoutés récemment"), lambda t: -t.added),
              (tr("Mieux notés"), lambda t: -t.rating), (tr("Plus récents"), lambda t: -t.year),
              (tr("De A à Z"), lambda t: fold(t.name)))
    THEMES, SAGAS = "\0themes", "\0sagas"
    GRIDS = (GENRES, THEMES, SAGAS)
    opened = Signal()

    def __init__(self, window, posters, faces):
        super().__init__(objectName="vod")
        self.window, self.posters, self.faces = window, posters, faces
        self.kind, self.view, self.titles = "film", self.HOME, []
        self.rows, self.genre = Rows(), None      # genre ouvert : (numéro, nom, titres)
        self.places: dict[str, tuple[float, bool]] = {}
        top = QHBoxLayout()
        top.setContentsMargins(18, 22, 24, 10)
        top.setSpacing(8)
        self.search = QLineEdit(clearButtonEnabled=True)
        self.search.setMaximumWidth(380)
        self.search.textChanged.connect(lambda: window.vod_search_timer.start())
        self.order = QComboBox(accessibleName=tr("Trier"))
        for label, _ in self.ORDERS:
            self.order.addItem(label)
        self.order.currentIndexChanged.connect(self.refresh)
        self.count = QLabel(objectName="soft")
        self.back = QPushButton(tr("‹  Retour"))
        self.back.clicked.connect(self.leave_genre)
        self.back.hide()
        top.addWidget(self.back)
        top.addWidget(self.search, 1)
        top.addWidget(self.order)
        top.addWidget(self.count)
        top.addStretch()
        self.model = ListModel(lambda t: t.name, self)
        self.wall = QListView(uniformItemSizes=True, mouseTracking=True)
        self.wall.setViewMode(QListView.ViewMode.IconMode)
        self.wall.setMovement(QListView.Movement.Static)
        self.wall.setResizeMode(QListView.ResizeMode.Adjust)
        self.wall.setLayoutMode(QListView.LayoutMode.Batched)
        self.wall.setBatchSize(400)
        self.wall.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.wall.setModel(self.model)
        self.wall.setItemDelegate(PosterDelegate(self, wall=True))
        motion.Smooth(self.wall)
        self.wall.clicked.connect(lambda i: self.open(i.data(ROLE)))
        self.wall.activated.connect(lambda i: self.open(i.data(ROLE)))
        self.empty = QLabel(objectName="soft", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.wall)
        self.pages.addWidget(self.empty)
        from eclatv.home_view import Hero, follow
        from eclatv.showcase import GenreGrid, Showcase
        self.hero = Hero(self, compact=True)      # ce que l'on sait de l'affiche survolée
        follow(self.wall, self.hero.point)
        self.showcase, self.grid = Showcase(self), GenreGrid(self)
        self.pages.addWidget(self.showcase)
        self.pages.addWidget(self.grid)
        browse = QWidget()
        column = QVBoxLayout(browse)
        column.setContentsMargins(0, 0, 0, 0)
        column.addLayout(top)
        column.addWidget(self.hero)
        column.addWidget(self.pages, 1)
        self.sheet = Sheet(self)
        self.stack = QStackedWidget()
        self.stack.addWidget(browse)
        self.stack.addWidget(self.sheet)
        self.person = PersonPage(self)
        self.stack.addWidget(self.person)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        posters.ready.connect(self._repaint)
        faces.ready.connect(self.sheet.cast.update)
        faces.ready.connect(self.person.photo.update)
        posters.ready.connect(self.person.wall.viewport().update)
        window.scenes.ready.connect(self.sheet.body.update)
        window.scenes.ready.connect(self.hero.update)
        window.signs.ready.connect(self.hero.refresh)

    def _repaint(self):
        self.wall.viewport().update()
        self.grid.viewport().update()
        self.sheet.picture.update()
        self.sheet.body.update()

    def key(self, title):
        return f"{self.window.loaded_source}:{title.kind}:{title.id}"

    def state(self, title):
        return self.places.get(self.key(title), (0, False))

    def compute_places(self):
        """Avancement affiché sur les affiches des films."""
        self.places = {}
        for key, saved in self.window.store.progress.items():
            if ":film:" in key:
                self.places[key] = (min(1, saved["p"] / saved["d"]) if saved["d"] else 0, saved["seen"])

    # --- Mur ---
    def show_kind(self, kind, titles, prepare=None):
        if kind != self.kind:
            self.view, self.genre = self.HOME, None
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        self.kind, self.titles = kind, titles
        self.search.setPlaceholderText(tr("Rechercher un film") if kind == "film" else tr("Rechercher une série"))
        self.keys = None                          # préparé à la première recherche
        self.stack.setCurrentIndex(0)
        if prepare:
            prepare()
        self.refresh()

    def show_rows(self, rows):
        """Les rangées de l'accueil viennent d'être calculées ou complétées."""
        self.rows = rows
        if self.view in (self.HOME, self.TRENDS, self.BEST, self.YEAR, *self.GRIDS):
            self.refresh()

    def open_genre(self, card):
        view = self.SAGAS if len(card) > 3 else self.THEMES if isinstance(card[0], str) else self.GENRES
        self.window.pick_category(view)
        self.genre = card
        self.refresh()
        if view != self.SAGAS:
            self.window.ask_genre(card[0])

    def fill_genre(self, number, titles):
        if self.genre and self.genre[0] == number:
            own = {t.id for t in titles}
            self.genre = (number, self.genre[1], titles + [t for t in self.genre[2] if t.id not in own])
            if self.view in self.GRIDS:
                self.refresh()

    def leave_genre(self):
        self.genre = None
        self.refresh()

    def unseen(self, rows):
        if self.window.store.settings["hide_seen"]:
            return [t for t in rows if not self.state(t)[1]]
        return rows

    def resumed(self):
        known = self.window.known_titles()
        return [t for t in self.resumed_among(known) if t.kind == self.kind and self.window.allowed(t.kind, t.group)]

    def resumed_among(self, known):
        """Titres commencés, du plus récent au plus ancien."""
        latest: dict[str, tuple] = {}
        for key, saved in self.window.store.progress.items():
            owner = saved.get("s") or key
            if saved.get("hide") and owner != key:
                continue                             # un épisode remis « non vu » ne dit rien de la série
            latest[owner] = max(latest.get(owner, (0, False, False)), (saved["t"], bool(saved.get("hide")), bool(saved["seen"])))
        found = [(at, k) for k, (at, hidden, seen) in latest.items()
                 if not hidden and k in known and (known[k].kind == "serie" or not seen)]
        return [known[k] for _, k in sorted(found, reverse=True)]

    def refresh(self):
        self.compute_places()
        words = fold(self.search.text()).split()
        page = self.showcase if self.view == self.HOME else self.grid if self.view in self.GRIDS else None
        if self.genre and self.view in self.GRIDS:
            page = None
        self.back.setVisible(self.view in self.GRIDS and bool(self.genre) and not words)
        plain = page is None or bool(words) or not self.titles
        self.order.setVisible(plain)
        self.count.setVisible(plain)
        if not plain:
            if page is self.showcase:
                page.refresh()
            else:
                from eclatv.showcase import grid_cards
                cards = grid_cards(self)
                page.model().show(cards or [])
                if not cards:
                    self.empty.setText(tr("Recherche des sagas dans ta source…") if self.rows.sagas is None and self.window.store.tmdb_key
                                       else tr("Rien à montrer ici pour l'instant."))
                    page = self.empty
            self.hero.hide()
            self.pages.setCurrentWidget(page)
            return
        if self.view == self.MINE:
            known = self.window.known_titles()
            rows = [t for k in self.window.store.my_list if (t := known.get(k)) and t.kind == self.kind and self.window.allowed(t.kind, t.group)]
        elif self.view == self.RESUME:
            rows = self.resumed()
        elif self.view == self.NEW:
            rows = sorted((t for t in self.titles if t.added), key=lambda t: -t.added)[:200]
        elif self.view in (self.TRENDS, self.BEST, self.YEAR):
            rows = {self.TRENDS: self.rows.trending, self.BEST: self.rows.best, self.YEAR: self.rows.year}[self.view]
        elif self.view in self.GRIDS and self.genre and not words:
            rows = self.genre[2]
        elif self.view in (self.ALL, self.HOME, *self.GRIDS):
            rows = self.titles
        else:
            rows = [t for t in self.titles if t.group == self.view]
        if words:
            if self.keys is None:
                self.keys = {t.id: fold(f"{t.name} {t.group}") for t in self.titles}
            rows = [t for t in rows if all(w in self.keys[t.id] for w in words)]
        if self.window.store.settings["hide_seen"] and self.view not in (self.MINE, self.RESUME):
            rows = self.unseen(rows)
        order = self.ORDERS[self.order.currentIndex()][1]
        if order:
            rows = sorted(rows, key=order)
        self.model.show(rows)
        self.wall.scrollToTop()
        many = "s" if len(rows) > 1 else ""
        self.count.setText(tr("{0} film{1}").format(len(rows), many) if self.kind == "film" else tr("{0} série{1}").format(len(rows), many))
        self.hero.setVisible(bool(rows))
        if rows:
            self.pages.setCurrentWidget(self.wall)
            if self.hero.over not in rows[:3000]:
                self.hero.point(rows[0])
            return
        if words:
            text = tr("Rien à ce nom dans cette catégorie.")
        elif self.view == self.MINE:
            text = tr("Ta liste est vide. Ajoute un titre depuis sa fiche.")
        elif self.view == self.RESUME:
            text = tr("Ce que tu commences à regarder s'affichera ici.")
        elif self.titles:
            text = tr("Rien à montrer ici pour l'instant.")
        else:
            text = self.window.vod_message()
        self.empty.setText(text)
        self.pages.setCurrentWidget(self.empty)

    # --- Fiche ---
    def open(self, title):
        self.sheet.open(title)
        self.stack.setCurrentIndex(1)
        self.window.ask_details(title)

    def open_person(self, who):
        self.person.open(who)
        self.stack.setCurrentIndex(2)
        self.window.ask_person(who)

    def leave_person(self):
        self.stack.setCurrentIndex(1)
        self.sheet.play.setFocus()

    def close_sheet(self):
        row = self.wall.currentIndex()
        place = self.wall.verticalScrollBar().value()
        self.compute_places()
        self.stack.setCurrentIndex(0)
        if self.view in (self.MINE, self.RESUME, self.HOME):
            self.refresh()
        else:
            self.wall.setCurrentIndex(row)
            self.wall.verticalScrollBar().setValue(place)
        self.wall.setFocus()

    def ask_info(self, title):
        self.window.ask_info(title, self.sheet.details)

    def ask_season(self, title, tmdb, number):
        self.window.ask_season(title, tmdb, number)
