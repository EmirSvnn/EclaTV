"""Fenêtres des sous-titres : recherche en ligne, puis calage sur une phrase entendue."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout)

from eclatv import i18n, subtitles
from eclatv.i18n import comma, tr
from eclatv.models import fold

LANGUAGES = ((tr("Français"), "fr"), (tr("Anglais"), "en"), (tr("Turc"), "tr"), (tr("Arabe"), "ar"), (tr("Espagnol"), "es"),
             (tr("Allemand"), "de"), (tr("Italien"), "it"), (tr("Portugais"), "pt-pt,pt-br"))
ROLE = Qt.ItemDataRole.UserRole


class SearchDialog(QDialog):
    def __init__(self, window, film):
        super().__init__(window)
        self.window, self.film, self.path = window, film, ""
        self.asked = 0
        self.setWindowTitle(tr("Sous-titres en ligne"))
        self.resize(640, 480)
        self.language = QComboBox(accessibleName=tr("Langue"))
        for name, code in LANGUAGES:
            self.language.addItem(name, code)
        wanted = window.store.settings["subtitle_language"].split(",")[-1] or i18n.language
        self.language.setCurrentIndex(max(0, next((i for i, (_, c) in enumerate(LANGUAGES) if c[:2] == wanted), 0)))
        self.language.currentIndexChanged.connect(self.look)
        self.list = QListWidget()
        self.list.itemActivated.connect(lambda _: self._take())
        self.list.currentRowChanged.connect(lambda row: self.take.setEnabled(row >= 0))
        self.note = QLabel(objectName="soft", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.take = QPushButton(tr("Utiliser"), objectName="main", enabled=False)
        self.take.clicked.connect(self._take)
        cancel = QPushButton(tr("Annuler"), autoDefault=False)
        cancel.clicked.connect(self.reject)
        top = QHBoxLayout()
        top.addWidget(QLabel(film.name + (f"  ·  {film.label}" if film.label else ""), wordWrap=True,
                             textFormat=Qt.TextFormat.PlainText), 1)
        top.addWidget(self.language)
        buttons = QHBoxLayout()
        buttons.addWidget(self.note, 1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.take)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        self.look()

    def look(self):
        self.asked += 1
        turn, film, key = self.asked, self.film, self.window.store.subtitles_key
        episode, language = film.episode, self.language.currentData()
        self.list.clear()
        self.note.setText(tr("Recherche…"))

        def done(found, error):
            if turn != self.asked or not self.isVisible():
                return
            self.note.setText(str(error) if error else "" if found else tr("Aucun sous-titre dans cette langue."))
            for one in found or []:
                more = [tr("{0} téléchargements").format(f"{one.downloads:,}".replace(",", " "))]
                more += [tr("pour malentendants")] * one.deaf + [tr("auteur vérifié")] * one.trusted
                item = QListWidgetItem(f"{one.name}\n{'  ·  '.join(more)}")
                item.setData(ROLE, one)
                self.list.addItem(item)
            self.list.setCurrentRow(0 if found else -1)
        self.window._run(f"sous-titres {turn} {id(self)}", lambda: subtitles.search(
            key, language, film.search_name, film.year, film.tmdb,
            episode.season if episode else 0, episode.number if episode else 0), done)

    def _take(self):
        item = self.list.currentItem()
        if not item or not self.take.isEnabled():
            return
        found, key, folder = item.data(ROLE), self.window.store.subtitles_key, self.window.store.folder / "sous-titres"
        self.take.setEnabled(False)
        self.note.setText(tr("Téléchargement…"))

        def done(path, error):
            if not self.isVisible():
                return
            if error:
                self.take.setEnabled(True)
                return self.note.setText(str(error))
            self.path = str(path)
            self.accept()
        self.window._run(f"sous-titre {found.file}", lambda: subtitles.fetch(key, found, folder), done)


class SyncDialog(QDialog):
    """Reste ouverte à côté de la vidéo : un clic sur la phrase que l'on entend cale tout le fichier."""

    def __init__(self, window, path: str):
        super().__init__(window)
        self.window, self.key = window, window.film.key
        self.setWindowTitle(tr("Caler les sous-titres"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(460, 560)
        self.lines = subtitles.read(path, window.store.settings["subtitle_language"].split(",")[-1])
        help_text = QLabel(tr("Clique sur une phrase au moment où tu l'entends."), wordWrap=True)
        self.search = QLineEdit(placeholderText=tr("Chercher une phrase"), clearButtonEnabled=True)
        self.search.textChanged.connect(self._filter)
        self.list = QListWidget(wordWrap=True)
        for line in self.lines:
            minutes = int(line.start) // 60
            item = QListWidgetItem(f"{minutes // 60}:{minutes % 60:02}:{int(line.start) % 60:02}   {line.text}")
            item.setData(ROLE, line)
            self.list.addItem(item)
        self.list.itemClicked.connect(self._said)
        self.state = QLabel(objectName="soft")
        row = QHBoxLayout()
        row.addWidget(self.state, 1)
        for step in (-250, 250):
            button = QPushButton(f"{step / 1000:+g} s".replace(".", comma()), autoDefault=False)
            button.setToolTip(tr("Sous-titres plus tôt") if step < 0 else tr("Sous-titres plus tard"))
            button.clicked.connect(lambda _=False, s=step: self._shift(self.offset + s))
            row.addWidget(button)
        zero = QPushButton(tr("Remettre à zéro"), autoDefault=False)
        zero.clicked.connect(lambda: self._shift(0))
        row.addWidget(zero)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        for widget in (help_text, self.search, self.list):
            layout.addWidget(widget)
        layout.addLayout(row)
        self._tell()
        self.follow = QTimer(self, interval=1000)
        self.follow.timeout.connect(self._follow)
        self.follow.start()
        self._follow(True)
        room = window.geometry()       # à droite, pour laisser voir l'image et les sous-titres
        self.move(max(room.left(), room.right() - self.width() - 24), max(room.top(), room.bottom() - self.height() - 150))

    @property
    def offset(self):
        return self.window.subtitles.get(self.key, ("", 0))[1]

    def _shift(self, milliseconds):
        self.window.shift_subtitles(milliseconds)
        self._tell()

    def _tell(self):
        self.state.setText(tr("Décalage : {0} s").format(f"{self.offset / 1000:+.2f}".replace(".", comma())))

    def _said(self, item):
        self._shift(round((self.window.player.position() - item.data(ROLE).start) * 1000))

    def _filter(self, text):
        words = fold(text).split()
        for i, line in enumerate(self.lines):
            said = fold(line.text) if words else ""
            self.list.item(i).setHidden(not all(w in said for w in words))

    def _follow(self, now=False):
        """Garde la liste autour de ce qui se dit, sauf si la souris est dedans."""
        if not self.window.film or self.window.film.key != self.key:
            return self.close()
        if not self.lines or self.search.text() or (self.list.underMouse() and not now):
            return
        place = self.window.player.position() - self.offset / 1000
        row = next((i for i, line in enumerate(self.lines) if line.stop >= place), len(self.lines) - 1)
        self.list.setCurrentRow(row)
        self.list.scrollToItem(self.list.item(row), QListWidget.ScrollHint.PositionAtCenter)


