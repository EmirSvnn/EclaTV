"""Multi-écran : 2 à 4 chaînes en même temps, le son d'une seule."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from eclatv import mix
from eclatv.i18n import tr
from eclatv.player import Player

PLAIN = Qt.TextFormat.PlainText
MOST = 4


class Tile(QFrame):
    def __init__(self, page, video):
        super().__init__(objectName="tile")
        self.page, self.video = page, video
        self.channel, self.source_id = None, ""
        self.name = QLabel(textFormat=PLAIN)
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.sound = QPushButton(tr("Son"))
        self.sound.clicked.connect(lambda: page.listen(self))
        alone = self.alone = QPushButton(tr("Seule"), toolTip=tr("Garder seulement cette chaîne"))
        alone.clicked.connect(lambda: page.alone.emit(self.source_id, self.channel))
        close = QPushButton("×", toolTip=tr("Retirer cette chaîne"))
        close.setAccessibleName(tr("Retirer cette chaîne"))
        close.clicked.connect(lambda: page.remove(self))
        top = QHBoxLayout()
        top.setContentsMargins(8, 4, 4, 4)
        top.setSpacing(4)
        top.addWidget(self.name, 1)
        for button in (self.sound, alone, close):
            button.setStyleSheet("padding: 3px 9px;")
            top.addWidget(button)
        self.status = QLabel(objectName="soft", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.screen = QStackedWidget()
        self.screen.addWidget(self.status)
        self.screen.addWidget(video)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(0)
        layout.addLayout(top)
        layout.addWidget(self.screen, 1)
        video.double.connect(lambda: page.listen(self))
        self.player = Player(self, page.settings, silent=True)
        self.player.attach(int(video.winId()))
        self.player.state.connect(self._state)

    def resizeEvent(self, event):
        self.alone.setVisible(self.width() > 330)      # laisse la place au nom

    def _state(self, state):
        if state in ("lecture", "pause"):
            self.screen.setCurrentWidget(self.video)
            return
        self.status.setText({"ouverture": tr("Ouverture…"), "reconnexion": tr("Reconnexion…"),
                             "erreur": tr("Cette chaîne ne répond pas.")}.get(state, ""))
        self.screen.setCurrentWidget(self.status)

    def show_channel(self, source_id, channel):
        self.source_id, self.channel = source_id, channel
        self.name.setText(channel.name)
        self.player.play(channel)

    def mark(self, active):
        self.sound.setText(tr("Son actif") if active else tr("Son"))
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)


class MultiPage(QWidget):
    changed = Signal()
    alone = Signal(str, object)
    emptied = Signal()

    def __init__(self, settings, make_video):
        super().__init__(objectName="vod")
        self.settings, self.make_video = settings, make_video
        self.tiles: list[Tile] = []          # créées une fois, puis réutilisées
        self.active: Tile | None = None
        self.volume, self.muted, self.on = 80, False, False
        self.layout_box = QComboBox(accessibleName=tr("Disposition"))
        self.layout_box.addItems([tr("Côte à côte"), tr("Une grande")])
        self.layout_box.currentIndexChanged.connect(self.arrange)
        self.count = QLabel(objectName="soft")
        leave = QPushButton(tr("Quitter le multi-écran"))
        leave.clicked.connect(self.emptied)
        self.top = QWidget()
        row = QHBoxLayout(self.top)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)
        row.addWidget(self.count, 1)
        row.addWidget(self.layout_box)
        row.addWidget(leave)
        self.grid_box = QWidget()
        self.grid = QGridLayout(self.grid_box)
        self.grid.setContentsMargins(4, 0, 4, 4)
        self.grid.setSpacing(4)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.top)
        layout.addWidget(self.grid_box, 1)

    @property
    def used(self):
        return [t for t in self.tiles if t.channel]

    def streams(self) -> dict[str, int]:
        found: dict[str, int] = {}
        for tile in self.used:
            source = mix.of(tile.channel.id) or tile.source_id
            found[source] = found.get(source, 0) + 1
        return found

    def tune(self, tune):
        """Applique une fonction de réglage à chaque lecteur."""
        self.tuner = tune
        for tile in self.tiles:
            tune(tile.player)

    def add(self, source_id, channel):
        """Ajoute la chaîne, ou remplace celle dont on entend le son si tout est pris."""
        same = next((t for t in self.used if (t.source_id, t.channel.id) == (source_id, channel.id)), None)
        if same:
            return self.listen(same)
        tile = next((t for t in self.tiles if not t.channel), None)
        if not tile and len(self.tiles) < MOST:
            tile = Tile(self, self.make_video())
            self.tuner(tile.player)
            self.tiles.append(tile)
        tile = tile or self.active
        self.on = True
        tile.show_channel(source_id, channel)
        if not self.active:
            self.active = tile
        self.arrange()
        self.listen(self.active)

    def replace(self, source_id, channel):
        if self.active:
            self.active.show_channel(source_id, channel)
            self.listen(self.active)

    def remove(self, tile):
        tile.player.stop()
        tile.channel = None
        if tile is self.active:
            self.active = self.used[0] if self.used else None
        self.arrange()
        if self.active:
            self.listen(self.active)
        else:
            self.emptied.emit()

    def clear(self):
        self.on, self.active = False, None
        for tile in self.used:
            tile.player.stop()
            tile.channel = None

    def listen(self, tile):
        self.active = tile
        for other in self.tiles:
            other.player.set_silent(other is not tile)
            other.mark(other is tile)
        self.set_volume(self.volume)
        self.set_muted(self.muted)
        if self.layout_box.currentIndex() == 1:
            self.arrange()
        self.changed.emit()

    def set_volume(self, volume):
        self.volume = volume
        if self.active:
            self.active.player.set_volume(volume)

    def set_muted(self, muted):
        self.muted = muted
        if self.active:
            self.active.player.set_muted(muted)

    def arrange(self):
        while self.grid.count():
            self.grid.takeAt(0)
        for i in range(MOST):
            self.grid.setColumnStretch(i, 0)
            self.grid.setRowStretch(i, 0)
        used = self.used
        for tile in self.tiles:
            tile.setVisible(bool(tile.channel))
        count = len(used)
        if self.layout_box.currentIndex() == 1 and count > 1 and self.active:
            small = [t for t in used if t is not self.active]
            self.grid.addWidget(self.active, 0, 0, len(small), 1)
            for i, tile in enumerate(small):
                self.grid.addWidget(tile, i, 1)
                self.grid.setRowStretch(i, 1)
            self.grid.setColumnStretch(0, 5)
            self.grid.setColumnStretch(1, 2)
        else:
            for i, tile in enumerate(used):
                self.grid.addWidget(tile, i // 2, i % 2, 1, 2 if count == 3 and i == 2 else 1)
                self.grid.setRowStretch(i // 2, 1)
                self.grid.setColumnStretch(i % 2, 1)
        self.count.setText(tr("Clique une chaîne de la liste pour l'ajouter.") if count < MOST
                           else tr("4 chaînes, c'est le maximum. Une chaîne cliquée remplace celle du son."))
        self.changed.emit()

    def close_players(self):
        self.clear()
        for tile in self.tiles:
            tile.player.close()
