"""Profils et code parental : les fenêtres."""
from __future__ import annotations

from PySide6.QtCore import QRegularExpression, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap, QRegularExpressionValidator
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from eclatv.i18n import tr
from eclatv import APP_NAME, theme
from eclatv.store import COLORS, Profile

PLAIN = Qt.TextFormat.PlainText


def badge(profile: Profile, size: int) -> QIcon:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2, 2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(profile.color))
    p.drawRoundedRect(0, 0, size, size, size / 4, size / 4)
    font = QFont()
    font.setPixelSize(size // 2)
    font.setWeight(QFont.Weight.Bold)
    p.setFont(font)
    p.setPen(QColor("#10141a"))
    p.drawText(0, 0, size, size, Qt.AlignmentFlag.AlignCenter, profile.name[:1].upper())
    p.end()
    return QIcon(pixmap)


class CodeDialog(QDialog):
    """Demande le code. Avec « new », fait choisir un nouveau code, tapé deux fois."""

    def __init__(self, parent, store, text="", new=False):
        super().__init__(parent)
        self.store, self.new, self.first, self.value = store, new, "", ""
        self.setWindowTitle(tr("Code parental"))
        self.setMinimumWidth(340)
        self.label = QLabel(text or (tr("Choisis quatre chiffres.") if new else tr("Tape le code parental.")),
                            wordWrap=True, textFormat=PLAIN)
        self.field = QLineEdit(echoMode=QLineEdit.EchoMode.Password, maxLength=4,
                               alignment=Qt.AlignmentFlag.AlignCenter, accessibleName=tr("Code parental"))
        self.field.setValidator(QRegularExpressionValidator(QRegularExpression("[0-9]{0,4}")))
        self.field.setStyleSheet("font-size: 26px; padding: 10px;")
        self.field.textEdited.connect(self._typed)
        self.message = QLabel(objectName="error", wordWrap=True)
        cancel = QPushButton(tr("Annuler"), autoDefault=False)
        cancel.clicked.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        for widget in (self.label, self.field, self.message):
            layout.addWidget(widget)
        layout.addWidget(cancel, 0, Qt.AlignmentFlag.AlignRight)

    def _typed(self, text):
        if len(text) < 4:
            return
        self.field.clear()
        if not self.new:
            if self.store.check_code(text):
                self.accept()
            else:
                wait = self.store.wait_left()
                self.message.setText(tr("Trop d'essais. Attends {0} secondes.").format(wait) if wait
                                     else tr("Ce n'est pas le bon code."))
        elif not self.first:
            self.first = text
            self.label.setText(tr("Tape-le une seconde fois."))
            self.message.clear()
        elif self.first == text:
            self.value = text
            self.accept()
        else:
            self.first = ""
            self.label.setText(tr("Choisis quatre chiffres."))
            self.message.setText(tr("Les deux codes sont différents. Recommence."))


def ask_code(parent, store, text="") -> bool:
    return CodeDialog(parent, store, text).exec() == QDialog.DialogCode.Accepted


def new_code(parent, store) -> bool:
    dialog = CodeDialog(parent, store, new=True)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return False
    store.set_code(dialog.value)
    return True


class Chooser(QDialog):
    """« Qui regarde ? »"""

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store, self.chosen = store, None
        self.setWindowTitle(APP_NAME)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(44, 34, 44, 38)
        layout.setSpacing(26)
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addStretch()
        head.addWidget(QLabel(pixmap=theme.mark(44)))
        head.addWidget(QLabel(theme.wordmark(), objectName="logo"))
        head.addStretch()
        layout.addLayout(head)
        layout.addWidget(QLabel(tr("Qui regarde ?"), objectName="huge", alignment=Qt.AlignmentFlag.AlignCenter))
        row = QHBoxLayout()
        row.setSpacing(16)
        for profile in store.profiles:
            button = QToolButton(objectName="flat", icon=badge(profile, 96),
                                 text=profile.name.replace("&", "&&")
                                 + (tr("\nCode") if profile.locked else tr("\nEnfant") if profile.child else "\n"))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIconSize(QSize(96, 96))
            button.clicked.connect(lambda _=False, p=profile: self._choose(p))
            row.addWidget(button)
            if profile is store.profile:
                button.setFocus()
        layout.addLayout(row)

    def _choose(self, profile):
        if profile.locked and not ask_code(self, self.store, tr("Code pour ouvrir « {0} ».").format(profile.name)):
            return
        self.chosen = profile
        self.accept()


def choose_at_start(store) -> bool:
    """Au démarrage. False : l'utilisateur a fermé la fenêtre, EclaTV ne s'ouvre pas."""
    if len(store.profiles) < 2 or not store.settings["ask_profile"]:
        return not store.profile.locked or ask_code(None, store, tr("Code pour ouvrir « {0} ».").format(store.profile.name))
    dialog = Chooser(store)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return False
    store.switch(dialog.chosen)
    return True


class Manage(QDialog):
    """Ajouter, renommer, régler et supprimer les profils. Chaque geste s'applique tout de suite."""

    def __init__(self, parent, store):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle(tr("Profils"))
        self.setMinimumWidth(620)
        self.column = QVBoxLayout()
        self.column.setSpacing(8)
        self.name = QLineEdit(placeholderText=tr("Nom du nouveau profil"), maxLength=24)
        self.name.returnPressed.connect(self._add)
        add = QPushButton(tr("Ajouter"), autoDefault=False)
        add.clicked.connect(self._add)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.name, 1)
        row.addWidget(add)
        close = QPushButton(tr("Fermer"), autoDefault=False)
        close.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addLayout(self.column)
        layout.addLayout(row)
        layout.addWidget(QLabel(tr("Chaque profil a ses favoris, ses reprises et sa liste. Un profil enfant ne voit pas "
                                "les catégories verrouillées et demande le code pour en sortir ou pour changer "
                                "un réglage."), objectName="soft", wordWrap=True))
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self._fill()

    def _fill(self):
        while self.column.count():
            self.column.takeAt(0).widget().deleteLater()
        for profile in self.store.profiles:
            line = QWidget(objectName="row")
            line.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            row = QHBoxLayout(line)
            row.setContentsMargins(10, 8, 10, 8)
            row.setSpacing(10)
            color = QToolButton(objectName="flat", icon=badge(profile, 32), toolTip=tr("Changer la couleur"))
            color.setIconSize(QSize(32, 32))
            color.clicked.connect(lambda _=False, p=profile: self._color(p))
            name = QLineEdit(profile.name, maxLength=24)
            name.editingFinished.connect(lambda p=profile, f=name: self._rename(p, f))
            child = QCheckBox(tr("Enfant"), checked=profile.child)
            child.clicked.connect(lambda on, p=profile: self._flag(p, "child", on))
            locked = QCheckBox(tr("Code à l'ouverture"), checked=profile.locked)
            locked.clicked.connect(lambda on, p=profile: self._flag(p, "locked", on))
            delete = QPushButton(tr("Supprimer"), autoDefault=False)
            delete.setEnabled(profile is not self.store.profile and profile.id != "principal")
            delete.clicked.connect(lambda _=False, p=profile: self._delete(p))
            row.addWidget(color)
            row.addWidget(name, 1)
            for widget in (child, locked, delete):
                row.addWidget(widget)
            self.column.addWidget(line)

    def _add(self):
        name = self.name.text().strip()
        if name:
            self.store.add_profile(name)
            self.name.clear()
            self._fill()

    def _color(self, profile):
        place = COLORS.index(profile.color) if profile.color in COLORS else -1
        profile.color = COLORS[(place + 1) % len(COLORS)]
        self.store.save()
        self._fill()

    def _rename(self, profile, field):
        profile.name = field.text().strip() or profile.name
        field.setText(profile.name)
        self.store.save()

    def _flag(self, profile, name, on):
        if on and not self.store.code and not new_code(self, self.store):
            on = False
        adults = [p for p in self.store.profiles if not p.child and p is not profile]
        if on and name == "child" and not adults:
            QMessageBox.information(self, tr("Profils"), tr("Garde au moins un profil qui n'est pas un profil enfant."))
            on = False
        setattr(profile, name, on)
        self.store.save()
        self._fill()

    def _delete(self, profile):
        box = QMessageBox(QMessageBox.Icon.Question, tr("Supprimer le profil"),
                          tr("Supprimer « {0} », avec ses favoris et ses reprises ?").format(profile.name), parent=self)
        yes = box.addButton(tr("Supprimer"), QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton(tr("Annuler"), QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is yes:
            self.store.remove_profile(profile)
            self._fill()
