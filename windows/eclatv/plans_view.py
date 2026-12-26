"""Ce qui est noté pour plus tard : les rappels, et les émissions enregistrées à chaque diffusion."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

from eclatv.i18n import tr


class Plans(QDialog):
    def __init__(self, parent, window):
        super().__init__(parent)
        from eclatv.guide_view import clock, day_name
        self.window, self.store = window, window.store
        self.setWindowTitle(tr("Rappels et enregistrements réguliers"))
        self.resize(560, 460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        names = {c.id: c.name for c in window.channels}
        self.lists = {}
        for kind, title, rows, empty in (
                ("reminders", tr("Mes rappels"), self.store.reminders, tr("Aucun rappel. Ouvre une émission à venir dans le guide, puis « Me prévenir ».")),
                ("rules", tr("Enregistrées à chaque diffusion"), self.store.rules, tr("Aucune. Ouvre une émission dans le guide, puis « Enregistrer à chaque diffusion »."))):
            layout.addWidget(QLabel(title, objectName="title"))
            box = self.lists[kind] = QListWidget(accessibleName=title)
            for row in rows:
                start = row.get("start")
                item = QListWidgetItem("  ·  ".join(t for t in (
                    row["title"], names.get(window.alias.get(row["id"], row["id"]), ""),
                    f"{day_name(datetime.fromtimestamp(start))} {clock(start)}" if start else "") if t))
                item.setData(Qt.ItemDataRole.UserRole, row)
                box.addItem(item)
            layout.addWidget(box, 1) if rows else layout.addWidget(QLabel(empty, objectName="soft", wordWrap=True))
        remove, close = QPushButton(tr("Retirer"), autoDefault=False), QPushButton(tr("Fermer"), autoDefault=False)
        remove.clicked.connect(self._remove)
        close.clicked.connect(self.accept)
        ends = QHBoxLayout()
        ends.addWidget(remove)
        ends.addStretch()
        ends.addWidget(close)
        layout.addLayout(ends)

    def _remove(self):
        for kind, box in self.lists.items():
            for item in box.selectedItems():
                row = item.data(Qt.ItemDataRole.UserRole)
                if kind == "rules":
                    self.window.drop_rule(row)
                else:
                    self.store.reminders = [r for r in self.store.reminders if r != row]
                box.takeItem(box.row(item))
        self.store.save_library()
