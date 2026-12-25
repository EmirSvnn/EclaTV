"""Mouvements : défilement doux et petites fenêtres posées sur la vidéo."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from eclatv import theme

CALM = False              # « Réduire les animations »


def slide(bar, place: int, time: int = 260) -> None:
    """Amène une barre de défilement à sa place, en douceur."""
    place = max(bar.minimum(), min(bar.maximum(), int(place)))
    move = getattr(bar, "_move", None)
    if CALM or not bar.isVisibleTo(bar.window()) and not bar.window().isVisible():
        if move:
            move.stop()
        return bar.setValue(place)
    if move is None:
        move = bar._move = QPropertyAnimation(bar, b"value", bar)
        move.setEasingCurve(QEasingCurve.Type.OutCubic)
    move.stop()
    move.setDuration(time)
    move.setStartValue(bar.value())
    move.setEndValue(place)
    bar._goal = place
    move.start()


class Smooth(QObject):
    """La molette fait glisser la page au lieu de sauter. Un pavé tactile, déjà précis, n'est pas touché."""

    def __init__(self, area):
        super().__init__(area)
        self.area = area
        area.viewport().installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.Wheel or CALM or not event.pixelDelta().isNull() \
                or event.modifiers() & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier):
            return False
        turn, bar = event.angleDelta().y(), self.area.verticalScrollBar()
        if not turn or abs(turn) % 120 or bar.maximum() <= bar.minimum():
            return False
        move = getattr(bar, "_move", None)
        start = bar._goal if move and move.state() == QPropertyAnimation.State.Running else bar.value()
        slide(bar, start - turn * 1.25, 220)
        return True


class Bubble(QWidget):
    """Petite fenêtre sans cadre : la vidéo de VLC recouvrirait un simple élément posé dessus."""

    def __init__(self, window, corner="bas"):
        flags = Qt.WindowType
        super().__init__(window, flags.Tool | flags.FramelessWindowHint | flags.WindowDoesNotAcceptFocus | flags.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.corner = corner
        self.gone = QTimer(self, singleShot=True)
        self.gone.timeout.connect(self.hide)

    def settle(self, place, seconds=0):
        self.adjustSize()
        x = place.width() - self.width() - 24
        y = place.height() - self.height() - 28 if self.corner == "bas" else 18
        self.move(place.mapToGlobal(QPoint(x, y)))
        self.show()
        if seconds:
            self.gone.start(int(seconds * 1000))


class SkipBubble(Bubble):
    def __init__(self, window, text, action):
        super().__init__(window)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.button = QPushButton(text, objectName="main")
        self.button.clicked.connect(action)
        layout.addWidget(self.button)


class NumberBubble(Bubble):
    """Le numéro que l'on tape, et la chaîne qu'il désigne."""

    def __init__(self, window):
        super().__init__(window, "haut")
        box = QWidget(objectName="bubble")
        box.setStyleSheet(f"#bubble {{ background: {theme.PANEL}; border: 1px solid {theme.LINE}; border-radius: 14px; }}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(22, 12, 22, 14)
        self.number = QLabel(objectName="logo", textFormat=Qt.TextFormat.PlainText)
        self.name = QLabel(objectName="soft", textFormat=Qt.TextFormat.PlainText)
        self.name.setMinimumWidth(150)
        layout.addWidget(self.number)
        layout.addWidget(self.name)


class MatchBubble(Bubble):
    """« Dans 10 min : Lyon – Lens »"""

    def __init__(self, window, watch, close):
        super().__init__(window, "haut")
        box = QWidget(objectName="bubble")
        box.setStyleSheet(f"#bubble {{ background: {theme.PANEL}; border: 1px solid {theme.LINE}; border-left: 5px solid {theme.CORAL};"
                          " border-radius: 12px; }")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(18, 14, 16, 14)
        plain = Qt.TextFormat.PlainText
        self.when, self.name, self.where = QLabel(objectName="soft", textFormat=plain), QLabel(objectName="title", textFormat=plain), QLabel(textFormat=plain)
        for label in (self.when, self.name, self.where):
            layout.addWidget(label)
        row = QHBoxLayout()
        self.watch, self.close_button = QPushButton(objectName="main"), QPushButton()
        self.watch.clicked.connect(watch)
        self.close_button.clicked.connect(close)
        row.addWidget(self.watch)
        row.addWidget(self.close_button)
        row.addStretch()
        layout.addLayout(row)
