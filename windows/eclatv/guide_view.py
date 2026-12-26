"""Grille du guide : une ligne par chaîne, le temps de gauche à droite."""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from PySide6.QtCore import QEvent, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractScrollArea, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QToolTip, QVBoxLayout, QWidget)

from eclatv.i18n import tr
from eclatv import replay
from eclatv.theme import CORAL, LINE, LIVE, MINT, SOFT, TEXT

DAYS = (tr("lundi"), tr("mardi"), tr("mercredi"), tr("jeudi"), tr("vendredi"), tr("samedi"), tr("dimanche"))
LEFT, TOP, ROW, MINUTE = 190, 30, 56, 5      # largeurs et hauteurs, en pixels


def clock(moment: float) -> str:
    return f"{datetime.fromtimestamp(moment):%H:%M}"


def day_name(day: datetime) -> str:
    gap = (day.date() - datetime.now().date()).days
    known = {-1: tr("Hier"), 0: tr("Aujourd'hui"), 1: tr("Demain")}
    return known.get(gap) or f"{DAYS[day.weekday()].capitalize()} {day:%d/%m}"


class Grid(QAbstractScrollArea):
    chosen = Signal(object, object)      # chaîne, émission

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.rows, self.cache = [], {}
        self.row, self.moment = 0, time.time()
        self.day = self._midnight(datetime.now())
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(tr("Guide des programmes"))
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)

    @staticmethod
    def _midnight(moment):
        return moment.replace(hour=0, minute=0, second=0, microsecond=0)

    @property
    def begin(self):
        return self.day.timestamp()

    @property
    def end(self):       # jusqu'à 4 h du matin : la soirée ne s'arrête pas à minuit
        return (self.day + timedelta(days=1, hours=4)).timestamp()

    def show_rows(self, rows):
        self.rows, self.cache = rows, {}
        self.row = min(self.row, max(0, len(rows) - 1))
        self._ranges()
        self.viewport().update()

    def refresh(self):
        self.cache = {}
        self.viewport().update()

    def go_day(self, step):
        shift = self.moment - self.begin
        self.day += timedelta(days=step)
        self.moment = self.begin + shift
        self.refresh()

    def go_now(self):
        self.day, self.moment = self._midnight(datetime.now()), time.time()
        self.refresh()
        self._ranges()
        self.horizontalScrollBar().setValue(int((time.time() - self.begin) / 60 * MINUTE) - 150)

    def go_evening(self):
        """Ce soir, à partir de 20 h 45."""
        self.day = self._midnight(datetime.now())
        self.moment = self.begin + 20.75 * 3600
        self.refresh()
        self._ranges()
        self.horizontalScrollBar().setValue(int(20.5 * 60 * MINUTE))

    def show_channel(self, channel):
        if channel in self.rows:
            self.row = self.rows.index(channel)
            self._ranges()
            self.verticalScrollBar().setValue(max(0, self.row - 1) * ROW)

    def _ranges(self):
        width, height = self.viewport().width() - LEFT, self.viewport().height() - TOP
        for bar, total, page, step in (
                (self.horizontalScrollBar(), int((self.end - self.begin) / 60 * MINUTE), width, 30 * MINUTE),
                (self.verticalScrollBar(), len(self.rows) * ROW, height, ROW)):
            bar.setRange(0, max(0, total - page))
            bar.setPageStep(max(1, page))
            bar.setSingleStep(step)

    def resizeEvent(self, event):
        self._ranges()

    def programmes(self, row):
        if row not in self.cache:
            ident = self.window.guide.ident(self.rows[row])
            shift = self.window.guide_shift
            self.cache[row] = self.window.shifted(
                self.window.guide.between(ident, self.begin - shift, self.end - shift))
        return self.cache[row]

    def _box(self, row, programme):
        x = LEFT - self.horizontalScrollBar().value()
        y = TOP + row * ROW - self.verticalScrollBar().value()
        start = max(programme.start, self.begin)
        stop = min(programme.stop, self.end)
        left = x + int((start - self.begin) / 60 * MINUTE)
        right = x + int((stop - self.begin) / 60 * MINUTE)
        return QRect(left + 1, y + 2, max(3, right - left - 2), ROW - 4)

    def _selected(self):
        if not self.rows:
            return None
        return next((p for p in self.programmes(self.row) if p.start <= self.moment < p.stop), None)

    def paintEvent(self, event):
        p = QPainter(self.viewport())
        width, height = self.viewport().width(), self.viewport().height()
        scroll_x, scroll_y = self.horizontalScrollBar().value(), self.verticalScrollBar().value()
        now = time.time()
        font = QFont(self.font())
        font.setPixelSize(13)
        first = scroll_y // ROW
        last = min(len(self.rows), (scroll_y + height - TOP) // ROW + 1)
        selected = self._selected()
        p.setClipRect(LEFT, TOP, width - LEFT, height - TOP)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for row in range(first, last):
            channel = self.rows[row]
            shown = self.programmes(row)
            for programme in shown:
                box = self._box(row, programme)
                if box.right() < LEFT or box.left() > width:
                    continue
                live = programme.start <= now < programme.stop
                past = programme.stop <= now
                again = past and replay.available(channel, programme.start, now)
                chosen = row == self.row and programme is selected
                p.setPen(QPen(QColor(MINT), 2) if chosen and self.hasFocus() else Qt.PenStyle.NoPen)
                p.setBrush(QColor(LIVE) if live else QColor(255, 255, 255, 20 if not past or again else 8))
                p.drawRoundedRect(box, 11, 11)
                if self.window.recording_of(channel, programme):
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(CORAL))
                    p.drawEllipse(box.right() - 15, box.top() + 7, 8, 8)
                if programme.start > now and self.window.reminder_of(channel, programme):
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(MINT))
                    p.drawEllipse(box.right() - 15, box.bottom() - 15, 8, 8)
                inside = QRect(max(box.left(), LEFT) + 8, box.top() + 7, 0, 20)
                inside.setRight(box.right() - 6)
                if inside.width() < 14:
                    continue
                p.setFont(font)
                p.setPen(QColor(TEXT if not past or again else SOFT))
                p.drawText(inside, Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(
                    programme.title, Qt.TextElideMode.ElideRight, inside.width()))
                p.setPen(QColor(SOFT))
                hours = f"{clock(programme.start)} – {clock(programme.stop)}" + (tr("  ·  Replay") if again else "")
                p.drawText(inside.translated(0, 20), Qt.AlignmentFlag.AlignVCenter,
                           p.fontMetrics().elidedText(hours, Qt.TextElideMode.ElideRight, inside.width()))
            if not shown:
                p.setFont(font)
                p.setPen(QColor(SOFT))
                p.drawText(QRect(LEFT + 12, TOP + row * ROW - scroll_y, 300, ROW),
                           Qt.AlignmentFlag.AlignVCenter, tr("Pas de programme pour cette chaîne"))
        if self.begin <= now < self.end:
            x = LEFT + int((now - self.begin) / 60 * MINUTE) - scroll_x
            p.setPen(QPen(QColor(CORAL), 2))
            p.drawLine(x, TOP, x, height)
        # Heures
        p.setClipRect(LEFT, 0, width - LEFT, TOP)
        p.setFont(font)
        half = 0
        while self.begin + half * 1800 < self.end:
            x = LEFT + half * 30 * MINUTE - scroll_x
            if -80 < x < width:
                p.setPen(QColor(LINE))
                p.drawLine(x, 20, x, TOP)
                p.setPen(QColor(SOFT))
                p.drawText(QRect(x + 6, 0, 80, TOP), Qt.AlignmentFlag.AlignVCenter,
                           clock(self.begin + half * 1800))
            half += 1
        # Chaînes
        p.setClipRect(0, TOP, LEFT, height)
        for row in range(first, last):
            channel = self.rows[row]
            y = TOP + row * ROW - scroll_y
            playing = self.window.is_playing(channel)
            p.setPen(QColor(MINT if playing else TEXT))
            p.drawText(QRect(12, y, LEFT - 20, ROW), Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(channel.name, Qt.TextElideMode.ElideRight, LEFT - 24))
            p.setPen(QColor(LINE))
            p.drawLine(0, y + ROW - 1, LEFT, y + ROW - 1)

    def _at(self, place):
        if place.y() < TOP or not self.rows:
            return None, None
        row = (place.y() - TOP + self.verticalScrollBar().value()) // ROW
        if row >= len(self.rows):
            return None, None
        if place.x() < LEFT:
            return row, None
        moment = self.begin + (place.x() - LEFT + self.horizontalScrollBar().value()) / MINUTE * 60
        return row, next((p for p in self.programmes(row) if p.start <= moment < p.stop), None)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        row, programme = self._at(event.position().toPoint())
        if row is None:
            return
        self.row = row
        if programme:
            self.moment = max(programme.start, self.begin)
            self.chosen.emit(self.rows[row], programme)
        elif event.position().x() < LEFT:
            self.window.open_channel(self.rows[row])
        self.viewport().update()

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.ToolTip:
            _, programme = self._at(event.pos())
            if programme:
                QToolTip.showText(event.globalPos(), f"{programme.title}\n{clock(programme.start)} – "
                                  f"{clock(programme.stop)}", self)
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier or event.angleDelta().x():
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - (event.angleDelta().x() or event.angleDelta().y()))
        else:
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() - event.angleDelta().y())

    def keyPressEvent(self, event):
        key, current = event.key(), self._selected()
        if not self.rows:
            return super().keyPressEvent(event)
        if key == Qt.Key.Key_Down:
            self.row = min(len(self.rows) - 1, self.row + 1)
        elif key == Qt.Key.Key_Up:
            self.row = max(0, self.row - 1)
        elif key == Qt.Key.Key_Right:
            self.moment = min(current.stop if current else self.moment + 1800, self.end - 1)
        elif key == Qt.Key.Key_Left:
            self.moment = max((current.start if current else self.moment - 1800) - 60, self.begin)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if current:
                self.chosen.emit(self.rows[self.row], current)
            else:
                self.window.open_channel(self.rows[self.row])
            return
        else:
            return super().keyPressEvent(event)
        y, bar = self.row * ROW, self.verticalScrollBar()
        page = self.viewport().height() - TOP
        bar.setValue(min(max(bar.value(), y + ROW - page), y))
        x, bar = int((self.moment - self.begin) / 60 * MINUTE), self.horizontalScrollBar()
        page = self.viewport().width() - LEFT
        if not bar.value() <= x < bar.value() + page - 100:
            bar.setValue(x - 100)
        self.viewport().update()


class GuidePanel(QWidget):
    def __init__(self, window):
        super().__init__(objectName="list")
        self.window = window
        self.grid = Grid(window)
        self.day = QLabel(objectName="title")
        self.day.setMinimumWidth(130)
        self.day.setAlignment(Qt.AlignmentFlag.AlignCenter)
        before = QPushButton("‹", toolTip=tr("Jour précédent"))
        after = QPushButton("›", toolTip=tr("Jour suivant"))
        now = QPushButton(tr("Maintenant"))
        evening = QPushButton(tr("Ce soir"))
        evening.clicked.connect(self.go_evening)
        self.search = QLineEdit(placeholderText=tr("Rechercher une chaîne"), clearButtonEnabled=True)
        self.search.setMaximumWidth(260)
        close = QPushButton(tr("Fermer le guide"))
        before.setAccessibleName(tr("Jour précédent"))
        after.setAccessibleName(tr("Jour suivant"))
        before.clicked.connect(lambda: self._go(-1))
        after.clicked.connect(lambda: self._go(1))
        now.clicked.connect(self.go_now)
        close.clicked.connect(window.toggle_guide)
        top = QHBoxLayout()
        top.setContentsMargins(12, 10, 12, 10)
        top.setSpacing(8)
        for widget in (before, self.day, after, now, evening, self.search):
            top.addWidget(widget)
        top.addStretch()
        top.addWidget(close)
        self.note = QLabel(objectName="soft", wordWrap=True)
        self.note.setContentsMargins(14, 0, 14, 8)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(top)
        layout.addWidget(self.note)
        layout.addWidget(self.grid, 1)

    def _go(self, step):
        limit = (self.grid.day.date() - datetime.now().date()).days + step
        if -14 <= limit <= 7:
            self.grid.go_day(step)
            self.day.setText(day_name(self.grid.day))

    def go_now(self):
        self.grid.go_now()
        self.day.setText(day_name(self.grid.day))

    def go_evening(self):
        self.grid.go_evening()
        self.day.setText(day_name(self.grid.day))

    def tell(self, text):
        self.note.setText(text)
        self.note.setVisible(bool(text))


class ProgrammeCard(QDialog):
    """Détail d'une émission. « action » vaut "direct", "replay", "enregistrer", "annuler", "copier", "rappel" ou "regle"."""

    def __init__(self, parent, channel, programme, planned=None, copied=False, reminded=False, ruled=False):
        super().__init__(parent)
        self.action = ""
        self.setWindowTitle(channel.name)
        self.setMinimumWidth(460)
        self.setMaximumWidth(620)
        now = time.time()
        plain = Qt.TextFormat.PlainText
        title = QLabel(programme.title, objectName="brand", wordWrap=True, textFormat=plain)
        minutes = round((programme.stop - programme.start) / 60)
        when = QLabel(f"{day_name(datetime.fromtimestamp(programme.start))}, {clock(programme.start)}"
                      f" – {clock(programme.stop)}  ·  {minutes} min  ·  {channel.name}",
                      objectName="soft", wordWrap=True, textFormat=plain)
        text = programme.text if len(programme.text) < 900 else programme.text[:900].rsplit(" ", 1)[0] + "…"
        body = QLabel(text or tr("Pas de résumé dans le guide."), wordWrap=True, textFormat=plain)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        for widget in (title, when, body):
            layout.addWidget(widget)
        later = QHBoxLayout()
        later.setSpacing(8)
        if programme.stop > now:
            for label, action in (*([(tr("Ne plus me prévenir") if reminded else tr("Me prévenir"), "rappel")] if programme.start > now else []),
                                  (tr("Ne plus enregistrer à chaque fois") if ruled else tr("Enregistrer à chaque diffusion"), "regle")):
                button = QPushButton(label, autoDefault=False)
                button.clicked.connect(lambda _=False, a=action: self._choose(a))
                later.addWidget(button)
            later.addStretch()
            layout.addLayout(later)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch()
        close = QPushButton(tr("Fermer"), autoDefault=False)
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        live = programme.start <= now < programme.stop
        again = replay.available(channel, programme.start, now)

        def offer(label, action, main):
            button = QPushButton(label, objectName="main" if main else "")
            button.setDefault(main)
            button.clicked.connect(lambda: self._choose(action))
            buttons.addWidget(button)
        if programme.stop > now:
            if planned:
                offer(tr("Arrêter l'enregistrement") if live else tr("Annuler l'enregistrement"), "annuler", False)
            else:
                offer(tr("Enregistrer"), "enregistrer", False)
        elif again and not copied:
            offer(tr("Télécharger"), "copier", False)
        if live and again:
            offer(tr("Revoir depuis le début"), "replay", False)
        if live:
            offer(tr("Regarder en direct"), "direct", True)
        elif again:
            offer(tr("Revoir"), "replay", True)
        else:
            reason = tr("Cette émission n'a pas encore commencé.") if programme.start > now \
                else tr("Pas de replay pour cette émission.")
            layout.addWidget(QLabel(reason, objectName="soft"))
            offer(tr("Regarder la chaîne"), "direct", False)
        layout.addLayout(buttons)

    def _choose(self, action):
        self.action = action
        self.accept()
