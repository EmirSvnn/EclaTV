"""Ce que la souris déplace : barre de lecture, catégories et chaînes."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRect, Qt, QTimer
from PySide6.QtGui import QCursor, QDrag
from PySide6.QtWidgets import QAbstractItemView, QFrame, QSlider, QStyle

from eclatv.theme import MINT

HANDLE = 15             # largeur du petit rond, comme dans theme.py
EDGE = 34


class ClickSlider(QSlider):
    """Un clic va tout droit à l'endroit visé, et on peut tirer de là sans relâcher."""

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _value(self, event):
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), round(event.position().x() - HANDLE / 2), self.width() - HANDLE)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return event.ignore()
        self.setSliderDown(True)
        self.setSliderPosition(self._value(event))

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self.setSliderPosition(self._value(event))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self.setSliderPosition(self._value(event))
            self.setSliderDown(False)


class Mover(QObject):
    """Glisser une ligne à sa nouvelle place, en restant appuyé.

    « movable(ligne) » dit si la ligne peut partir, et sert aussi de limite : on ne la pose que parmi ses semblables.
    « moved(de, vers) » reçoit la ligne et la place voulue, comptée avant le départ."""

    def __init__(self, view, movable, moved):
        super().__init__(view)
        self.view, self.movable, self.moved = view, movable, moved
        view.setDragEnabled(True)
        view.setAcceptDrops(True)
        view.setDropIndicatorShown(False)
        self.line = QFrame(view.viewport())
        self.line.setStyleSheet(f"background: {MINT}; border: none; border-radius: 1px;")
        self.line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.line.hide()
        self.timer = QTimer(self, interval=60)
        self.timer.timeout.connect(self._scroll)
        view.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        view.setDefaultDropAction(Qt.DropAction.CopyAction)      # Qt ne touche pas à la liste : c'est nous qui la rangeons
        view.startDrag = self.start
        view.viewport().installEventFilter(self)
        self.row = -1

    def start(self, _actions):
        index = self.view.currentIndex()
        if not index.isValid() or not self.movable(index.row()):
            return
        self.row = index.row()
        box: QRect = self.view.visualRect(index)
        drag = QDrag(self.view)
        drag.setMimeData(self.view.model().mimeData([index]))
        window = self.view.window()                 # avec son fond, sinon la ligne serait blanche
        drag.setPixmap(window.grab(QRect(self.view.viewport().mapTo(window, box.topLeft()), box.size())))
        drag.setHotSpot(self.view.viewport().mapFromGlobal(self.view.cursor().pos()) - box.topLeft())
        self.timer.start()
        drag.exec(Qt.DropAction.CopyAction)
        self.timer.stop()
        self.line.hide()
        self.view.setState(QAbstractItemView.State.NoState)
        self.row = -1

    def place(self, point) -> int:
        """La place visée par la souris, ou -1."""
        index = self.view.indexAt(point)
        if not index.isValid():
            last = self.view.model().rowCount() - 1
            return last + 1 if last >= 0 and self.movable(last) and point.y() > self.view.visualRect(self.view.model().index(last, 0)).bottom() else -1
        to = index.row() + (point.y() > self.view.visualRect(index).center().y())
        return to if self.movable(index.row()) else to if index.row() + 1 == to and to < self.view.model().rowCount() and self.movable(to) else -1

    def drop(self, point) -> None:
        row, to = self.row, self.place(point)
        if row >= 0 and to >= 0 and to not in (row, row + 1):
            QTimer.singleShot(0, lambda: self.moved(row, to))

    def _show(self, to) -> None:
        """Le trait clair, là où la ligne se posera."""
        model, bar = self.view.model(), self.view.viewport().width()
        after = to == model.rowCount()
        box = self.view.visualRect(model.index(to - after, 0))
        self.line.setGeometry(8, max(0, (box.bottom() if after else box.top()) - 1), bar - 16, 3)
        self.line.show()
        self.line.raise_()

    def _scroll(self) -> None:
        """Près du haut ou du bas, la liste défile."""
        point, height = self.view.viewport().mapFromGlobal(QCursor.pos()), self.view.viewport().height()
        way = -1 if point.y() < EDGE else 1 if point.y() > height - EDGE else 0
        if way and self.row >= 0:
            scroll = self.view.verticalScrollBar()
            scroll.setValue(scroll.value() + way * max(1, scroll.singleStep() // 2))

    def eventFilter(self, _watched, event):
        kind = event.type()
        if kind == QEvent.Type.DragLeave:
            self.line.hide()
        elif kind in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            if event.source() is not self.view or self.row < 0:
                event.ignore()
                return True
            point = event.position().toPoint()
            if kind == QEvent.Type.Drop:
                self.line.hide()
                self.drop(point)
            elif (to := self.place(point)) >= 0:
                self._show(to)
            else:
                self.line.hide()
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return True
        return False
