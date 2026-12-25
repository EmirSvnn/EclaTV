"""Fenêtres de la sauvegarde et de la liaison avec les télés."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from eclatv import share
from eclatv.i18n import tr

PLAIN = Qt.TextFormat.PlainText
SHORTEST = 8


def note(text, name="soft"):
    return QLabel(text, objectName=name, wordWrap=True, textFormat=PLAIN)


class LinkDialog(QDialog):
    """Choisir la télé qui affiche un code, puis le taper."""
    OTHER = "autre"

    def __init__(self, parent, window):
        super().__init__(parent)
        self.window = window
        self.setWindowTitle(tr("Relier à une télé"))
        self.setMinimumWidth(480)
        self.where = QComboBox(accessibleName=tr("Télé"))
        self.address = QLineEdit(placeholderText="192.168.1.30")
        self.code = QLineEdit(placeholderText="ABCD 2345", maxLength=12)
        self.code.setAccessibleName(tr("Code affiché sur la télé"))
        self.message = note("", "error")
        self.again = QPushButton(tr("Chercher encore"), autoDefault=False)
        self.again.clicked.connect(self.look)
        self.ok = QPushButton(tr("Relier"), objectName="main", default=True)
        self.ok.clicked.connect(self._link)
        cancel = QPushButton(tr("Annuler"), autoDefault=False)
        cancel.clicked.connect(self.reject)
        self.where.currentIndexChanged.connect(lambda: self.address.setVisible(self.where.currentData() == self.OTHER))
        row = QHBoxLayout()
        row.addWidget(self.where, 1)
        row.addWidget(self.again)
        ends = QHBoxLayout()
        ends.addStretch()
        ends.addWidget(cancel)
        ends.addWidget(self.ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        layout.addWidget(note(tr("1. Sur la télé, ouvre EclaTV, puis Réglages › Sauvegarde et synchro › « Relier un PC ou une autre télé ».\n"
                                 "2. Choisis cette télé ici et tape le code qu'elle affiche.")))
        layout.addLayout(row)
        layout.addWidget(self.address)
        layout.addWidget(self.code)
        layout.addWidget(self.message)
        layout.addLayout(ends)
        self.message.hide()
        self.look()

    def look(self):
        self.where.clear()
        self.where.addItem(tr("Recherche…"), "")
        self.again.setEnabled(False)
        self.window._run(f"télés {id(self)} {time.monotonic()}", share.search, self._found)

    def _found(self, cards, _error):
        if not self.isVisible() and self.result():
            return
        self.where.clear()
        for card in sorted(cards or [], key=lambda c: not c.get("sel")):
            self.where.addItem(str(card.get("nom") or "EclaTV") + ("" if card.get("sel") else "  ·  " + tr("pas de code affiché")), card["ip"])
        if not cards:
            self.where.addItem(tr("Aucune télé trouvée"), "")
        self.where.addItem(tr("Taper son adresse…"), self.OTHER)
        self.again.setEnabled(True)

    def _tell(self, text):
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _link(self):
        address = self.address.text().strip() if self.where.currentData() == self.OTHER else self.where.currentData()
        code = self.code.text().strip()
        if not address:
            return self._tell(tr("Choisis d'abord une télé."))
        if len(code.replace(" ", "")) != 8:
            return self._tell(tr("Le code fait 8 caractères."))
        me = self.window.share.me

        def done(found, error):
            self.ok.setEnabled(True)
            if error:
                return self._tell(str(error))
            self.window.share.peers[found[0]] = found[1]
            self.window.share.save()
            self.accept()
        self._tell("")
        self.ok.setEnabled(False)
        self.window._run(f"relier {time.monotonic()}", lambda: share.pair(me, address, code), done)


class PasswordDialog(QDialog):
    def __init__(self, parent, title, text, new):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        self.new = new
        self.first, self.second = (QLineEdit(echoMode=QLineEdit.EchoMode.Password, placeholderText=t) for t in (tr("Mot de passe"), tr("Encore une fois")))
        self.second.setVisible(new)
        self.message = note("", "error")
        self.message.hide()
        ok, cancel = QPushButton("OK", objectName="main", default=True), QPushButton(tr("Annuler"), autoDefault=False)
        ok.clicked.connect(self._check)
        cancel.clicked.connect(self.reject)
        ends = QHBoxLayout()
        ends.addStretch()
        ends.addWidget(cancel)
        ends.addWidget(ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        for part in (note(text), self.first, self.second, self.message):
            layout.addWidget(part)
        layout.addLayout(ends)

    def _check(self):
        text = ""
        if self.new and len(self.first.text().strip()) < SHORTEST:
            text = tr("Il faut au moins 8 caractères.")
        elif self.new and self.first.text() != self.second.text():
            text = tr("Les deux mots de passe sont différents.")
        elif not self.first.text().strip():
            text = tr("Tape le mot de passe.")
        self.message.setText(text)
        self.message.setVisible(bool(text))
        if not text:
            self.accept()

    @property
    def password(self):
        return self.first.text().strip()


class SharePage(QWidget):
    """Le contenu de Réglages › Sauvegarde et synchro."""

    def __init__(self, dialog, window):
        super().__init__()
        self.dialog, self.window = dialog, window
        self.list = QVBoxLayout()
        self.list.setSpacing(8)
        self.state = note("")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(QLabel(tr("Synchronisation avec la télé"), objectName="title"))
        layout.addWidget(note(tr("Reprises, favoris, « Ma liste » et catégories restent les mêmes sur le PC et la télé, quand les deux sont allumés avec EclaTV ouvert. "
                                 "Tout passe par ta box : aucun compte, rien ne sort de chez toi. Il faut la même source et le même nom de profil des deux côtés.")))
        layout.addLayout(self.list)
        link = QPushButton(tr("Relier à une télé…"), autoDefault=False)
        link.clicked.connect(self._link)
        layout.addWidget(link, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.state)
        layout.addSpacing(10)
        layout.addWidget(QLabel(tr("Sauvegarde"), objectName="title"))
        layout.addWidget(note(tr("Un fichier protégé par mot de passe : sources, profils, favoris, reprises et réglages. Il se relit sur un PC ou sur une télé. "
                                 "Sans le mot de passe, il est illisible, même pour toi.")))
        row = QHBoxLayout()
        row.setSpacing(8)
        for text, action in ((tr("Enregistrer une sauvegarde…"), self._backup), (tr("Reprendre une sauvegarde…"), self._restore)):
            button = QPushButton(text, autoDefault=False)
            button.clicked.connect(lambda _=False, a=action: a())
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        self.refresh()

    def refresh(self):
        while self.list.count():
            self.list.takeAt(0).widget().deleteLater()
        for ident, peer in self.window.share.peers.items():
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            line.addWidget(QLabel(peer.get("nom") or "EclaTV", textFormat=PLAIN))
            when = peer.get("quand")
            line.addWidget(QLabel(tr("à jour le {0}").format(time.strftime("%d/%m, %H:%M", time.localtime(when / 1000))) if when else tr("pas encore synchronisée"), objectName="soft"), 1)
            for text, action in ((tr("Synchroniser maintenant"), self._sync), (tr("Ne plus relier"), lambda i=ident: self._forget(i))):
                button = QPushButton(text, autoDefault=False)
                button.clicked.connect(lambda _=False, a=action: a())
                line.addWidget(button)
            self.list.addWidget(row)

    def _link(self):
        if LinkDialog(self.dialog, self.window).exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self._sync()

    def _sync(self):
        self.state.setText(tr("Synchronisation…"))

        def said(text):
            if self.dialog.alive:
                self.state.setText(text)
                self.refresh()
        self.window.sync(said)

    def _forget(self, ident):
        self.window.share.peers.pop(ident, None)
        self.window.share.save()
        self.refresh()

    def _backup(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Enregistrer une sauvegarde"), str(Path.home() / "Documents" / "EclaTV-sauvegarde.eclatv"), tr("Sauvegarde EclaTV (*.eclatv)"))
        if not path:
            return
        ask = PasswordDialog(self.dialog, tr("Protéger la sauvegarde"), tr("Choisis un mot de passe d'au moins 8 caractères. Note-le : il ne peut pas être retrouvé."), True)
        if ask.exec() != QDialog.DialogCode.Accepted:
            return
        text, password = self.window.share.backup(), ask.password

        def done(_result, error):
            if self.dialog.alive:
                self.state.setText(str(error) if error else tr("Sauvegarde enregistrée : {0}").format(path))

        def work():
            data = share.to_file(password, text)
            try:
                Path(path).write_bytes(data)
            except OSError:
                raise share.sources.SourceError(tr("Ce fichier ne peut pas être écrit ici.")) from None
        self.window._run("sauvegarde", work, done)

    def _restore(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Reprendre une sauvegarde"), str(Path.home()), tr("Sauvegarde EclaTV (*.eclatv);;Tous les fichiers (*)"))
        if path:
            restore(self.dialog, self.window, path, self._restored)

    def _restored(self):
        self.dialog.reject()


def restore(parent, window, path, after):
    ask = PasswordDialog(parent, tr("Reprendre une sauvegarde"), tr("Mot de passe de la sauvegarde :"), False)
    if ask.exec() != QDialog.DialogCode.Accepted:
        return
    password = ask.password

    def work():
        try:
            if Path(path).stat().st_size > 32 * 1024 * 1024:
                raise share.sources.SourceError(tr("Ce fichier n'est pas une sauvegarde EclaTV."))
            text = share.from_file(password, Path(path).read_bytes())
        except OSError:
            raise share.sources.SourceError(tr("Ce fichier ne peut pas être lu.")) from None
        share.read_backup(text)
        return text

    def done(text, error):
        if error:
            return QMessageBox.warning(parent, tr("Reprendre une sauvegarde"), str(error))
        data = share.read_backup(text)
        words = tr("Sauvegarde du {0}. Tes sources, profils, favoris et reprises s'ajoutent à ceux d'ici.").format(
            time.strftime("%d/%m/%Y, %H:%M", time.localtime(data.get("quand", 0) / 1000)))
        if data.get("genre") == "pc":
            words += " " + tr("Les réglages sont remplacés.")
        box = QMessageBox(QMessageBox.Icon.Question, tr("Reprendre cette sauvegarde ?"), words, parent=parent)
        yes = box.addButton(tr("Reprendre la sauvegarde"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("Annuler"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            window.share.restore(text)
            after()
            window.restored()
    window._run("reprise de sauvegarde", work, done)
