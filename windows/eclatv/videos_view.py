"""Écran « Mes vidéos » : enregistrements et téléchargements."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtWidgets import (QDateTimeEdit, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout,
                               QWidget)

from eclatv.i18n import comma, tr
from eclatv import transfers as T
from eclatv.guide_view import clock, day_name

PLAIN = Qt.TextFormat.PlainText


def weight(size: float) -> str:
    if size >= 1e9:
        return f"{size / 1e9:.1f} Go".replace(".", comma())
    return f"{size / 1e6:.0f} Mo" if size >= 1e6 else f"{size / 1e3:.0f} Ko"


def when(item) -> str:
    return f"{day_name(datetime.fromtimestamp(item.start))}, {clock(item.start)} – {clock(item.stop)}"


def describe(item) -> str:
    now = time.time()
    if item.state == T.SCHEDULED:
        return tr("Prévu : {0}").format(when(item))
    if item.state == T.ACTIVE and item.recording:
        return tr("Enregistrement en cours jusqu'à {0}  ·  {1}").format(clock(item.stop), weight(item.done))
    if item.state == T.ACTIVE:
        text = weight(item.done) + (tr(" sur {0}").format(weight(item.total)) if item.total else "")
        if item.speed > 0:
            text += f"  ·  {weight(item.speed)}/s"
            if item.total:
                left = (item.total - item.done) / item.speed / 60
                text += tr("  ·  reste {0:.0f} min").format(left) if left < 60 else tr("  ·  reste {0:.1f} h").format(left / 60).replace(".", comma())
        return text
    if item.state == T.WAITING:
        return tr("En attente") + (tr("  ·  {0} déjà pris").format(weight(item.done)) if item.done else "")
    if item.state == T.PAUSED:
        return tr("En pause  ·  {0}").format(weight(item.done)) + (tr(" sur {0}").format(weight(item.total)) if item.total else "")
    if item.state == T.FAILED:
        return tr("Échec : {0}").format(item.error)
    text = weight(item.done)
    if item.recording:
        text = f"{day_name(datetime.fromtimestamp(item.start))} à {clock(item.start)}  ·  {text}"
        if item.late:
            text += tr("  ·  incomplet")
        elif item.cuts:
            text += tr("  ·  {0} coupure{1}").format(item.cuts, 's' if item.cuts > 1 else '')
    return text + (f"  ·  {item.error}" if item.error else "") if now else text


class Row(QFrame):
    def __init__(self, page, item):
        super().__init__(objectName="row")
        self.page, self.item, self.asked = page, item, 0.0
        title = QLabel(item.title, textFormat=PLAIN, wordWrap=True)
        detail = QLabel(item.detail, objectName="soft", textFormat=PLAIN)
        detail.setVisible(bool(item.detail))
        self.text = QLabel(objectName="soft", textFormat=PLAIN, wordWrap=True)
        self.bar = QProgressBar(textVisible=False, maximum=1000)
        self.bar.setFixedHeight(5)
        column = QVBoxLayout()
        column.setSpacing(3)
        for widget in (title, detail, self.text, self.bar):
            column.addWidget(widget)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 12, 12)
        layout.setSpacing(8)
        layout.addLayout(column, 1)
        self.play = self._button(tr("Regarder"), lambda: page.window.play_video(item))
        self.hold = self._button(tr("Pause"), self._hold)
        self.stop = self._button(tr("Arrêter"), lambda: page.engine.halt(item))
        self.delete = self._button(tr("Supprimer"), self._delete)
        for button in (self.play, self.hold, self.stop, self.delete):
            layout.addWidget(button)
        self.refresh()

    def _button(self, text, action):
        button = QPushButton(text)
        button.clicked.connect(action)
        return button

    def refresh(self):
        item, state = self.item, self.item.state
        self.text.setText(describe(item))
        running = state == T.ACTIVE
        self.play.setVisible(state == T.DONE or (running and item.recording and item.done > 2_000_000))
        self.play.setText(tr("Regarder") if state == T.DONE else tr("Regarder depuis le début"))
        self.hold.setVisible(not item.recording and state in (T.ACTIVE, T.WAITING, T.PAUSED, T.FAILED))
        self.hold.setText({T.PAUSED: tr("Reprendre"), T.FAILED: tr("Réessayer")}.get(state, tr("Pause")))
        self.stop.setVisible(running and item.recording)
        if time.time() - self.asked > 5:
            self.delete.setText(tr("Annuler") if state == T.SCHEDULED else tr("Supprimer"))
        share = item.done / item.total if item.total else 0
        if item.recording and running:
            share = (time.time() - item.start) / max(1, item.stop - item.start)
        self.bar.setVisible((running or state == T.PAUSED) and bool(share))
        self.bar.setValue(int(1000 * min(1, max(0, share))))

    def _hold(self):
        engine = self.page.engine
        engine.resume(self.item) if self.item.state in (T.PAUSED, T.FAILED) else engine.pause(self.item)
        self.refresh()

    def _delete(self):
        # Le deuxième clic confirme. Un enregistrement seulement prévu s'annule tout de suite.
        if self.item.state != T.SCHEDULED and time.time() - self.asked > 5:
            self.asked = time.time()
            self.delete.setText(tr("Confirmer ?"))
            return
        self.page.window.remove_video(self.item)


class VideosPage(QWidget):
    ALL, RUNNING, PLANNED, RECORDED, LOADED = "tout", "encours", "prevus", "enregistres", "telecharges"

    def __init__(self, window):
        super().__init__(objectName="vod")
        self.window, self.engine = window, window.transfers
        self.view, self.shown = self.ALL, None
        self.rows: list[Row] = []
        self.space = QLabel(objectName="soft", textFormat=PLAIN)
        folder = QPushButton(tr("Ouvrir le dossier"))
        folder.clicked.connect(window.open_video_folder)
        plan = QPushButton(tr("Programmer"))
        plan.clicked.connect(lambda: window.plan_recording())
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.space, 1)
        top.addWidget(plan)
        top.addWidget(folder)
        self.body = QWidget(objectName="sheet")
        self.column = QVBoxLayout(self.body)
        self.column.setContentsMargins(0, 0, 8, 0)
        self.column.setSpacing(8)
        self.column.addStretch()
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(self.body)
        self.empty = QLabel(objectName="soft", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.pages = QStackedWidget()
        self.pages.addWidget(area)
        self.pages.addWidget(self.empty)
        self.note = QLabel(tr("Un enregistrement prévu a besoin que EclaTV soit ouvert. EclaTV empêche la mise en "
                           "veille du PC pendant les 4 heures qui le précèdent."), objectName="soft", wordWrap=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 20, 16)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.note)

    def counts(self):
        return {view: sum(self._fits(i, view) for i in self.window.visible_videos())
                for view in (self.ALL, self.RUNNING, self.PLANNED, self.RECORDED, self.LOADED)}

    def _fits(self, item, view):
        return {self.ALL: True, self.RUNNING: item.state in (T.ACTIVE, T.WAITING, T.PAUSED),
                self.PLANNED: item.state == T.SCHEDULED,
                self.RECORDED: item.recording and item.state in (T.DONE, T.FAILED),
                self.LOADED: not item.recording and item.state in (T.DONE, T.FAILED)}[view]

    def refresh(self):
        """Refait la liste si elle a changé, sinon met seulement les textes à jour."""
        items = [i for i in self.window.visible_videos() if self._fits(i, self.view)]
        rank = {T.ACTIVE: 0, T.WAITING: 1, T.PAUSED: 1, T.SCHEDULED: 2}
        items.sort(key=lambda i: (rank.get(i.state, 3), i.start if i.state == T.SCHEDULED else -i.created))
        shown = [i.id for i in items]
        if shown != self.shown:
            self.shown = shown
            for row in self.rows:
                self.column.removeWidget(row)
                row.deleteLater()
            self.rows = [Row(self, i) for i in items]
            for place, row in enumerate(self.rows):
                self.column.insertWidget(place, row)
        else:
            for row in self.rows:
                row.refresh()
        self.space.setText(self.window.free_space())
        self.note.setVisible(any(i.state == T.SCHEDULED for i in items))
        self.empty.setText({
            self.RUNNING: tr("Rien en cours."),
            self.PLANNED: tr("Aucun enregistrement prévu. Dans le Guide TV, clique sur une émission à venir."),
        }.get(self.view, tr("Pas encore de vidéo. Enregistre une émission depuis le lecteur ou le Guide TV, "
                         "ou télécharge un film depuis sa fiche.")))
        self.pages.setCurrentIndex(0 if items else 1)


class PlanDialog(QDialog):
    """Programmer à la main, pour les chaînes sans guide."""

    def __init__(self, parent, channel, channels):
        super().__init__(parent)
        from PySide6.QtWidgets import QComboBox, QCompleter
        self.setWindowTitle(tr("Programmer un enregistrement"))
        self.setMinimumWidth(440)
        self.channels = channels
        self.box = QComboBox(editable=True, insertPolicy=QComboBox.InsertPolicy.NoInsert, maxVisibleItems=15)
        self.box.addItems([c.name for c in channels])
        self.box.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.box.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        if channel in channels:
            self.box.setCurrentIndex(channels.index(channel))
        begin = QDateTime.currentDateTime()
        begin = begin.addSecs(60 * (5 - begin.time().minute() % 5) - begin.time().second())
        self.start, self.stop = QDateTimeEdit(begin), QDateTimeEdit(begin.addSecs(3600))
        for field in (self.start, self.stop):
            field.setDisplayFormat("dd/MM/yyyy  HH:mm")
            field.setCalendarPopup(True)
        self.start.dateTimeChanged.connect(self._keep_length)
        self.length = 3600
        self.stop.dateTimeChanged.connect(self._new_length)
        self.message = QLabel(objectName="error", wordWrap=True)
        self.message.hide()
        form = QFormLayout()
        form.setSpacing(12)
        form.addRow(tr("Chaîne"), self.box)
        form.addRow(tr("Début"), self.start)
        form.addRow(tr("Fin"), self.stop)
        ok = QPushButton(tr("Programmer"), objectName="main", default=True)
        cancel = QPushButton(tr("Annuler"), autoDefault=False)
        ok.clicked.connect(self._check)
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addLayout(form)
        layout.addWidget(self.message)
        layout.addLayout(buttons)

    def _keep_length(self, start):
        self.stop.setDateTime(start.addSecs(self.length))

    def _new_length(self, stop):
        self.length = max(60, self.start.dateTime().secsTo(stop))

    def _check(self):
        place = self.box.findText(self.box.currentText(), Qt.MatchFlag.MatchFixedString)
        start, stop = self.start.dateTime().toSecsSinceEpoch(), self.stop.dateTime().toSecsSinceEpoch()
        if self.box.currentText() == self.box.itemText(self.box.currentIndex()):
            place = self.box.currentIndex()
        text = tr("Choisis une chaîne de la liste.") if place < 0 else \
            tr("La fin doit être après le début.") if stop <= start else \
            tr("Cette plage est déjà passée.") if stop <= time.time() else \
            tr("Un enregistrement ne peut pas dépasser 12 heures.") if stop - start > 43200 else ""
        if text:
            self.message.setText(text)
            self.message.show()
            return
        self.result_value = self.channels[place], start, stop
        self.accept()
