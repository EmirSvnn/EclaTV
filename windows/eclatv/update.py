"""Mises à jour : lit la dernière version publiée sur GitHub, la télécharge, la vérifie et l'installe."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from eclatv import APP_NAME, REPOSITORY, VERSION, sources
from eclatv.i18n import tr

LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
FILES = f"https://github.com/{REPOSITORY}/releases/download/"
SETUP = "EclaTV-Setup.exe"
MOST = 600 * 1024 * 1024


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    url: str
    size: int
    sha256: str


def numbers(version: str) -> tuple[int, ...]:
    """« v1.10.2 » → (1, 10, 2)"""
    return tuple(int(n) for n in re.findall(r"\d+", version)[:4])


def read(answer, current: str = VERSION) -> Release | None:
    """La version proposée si elle est plus récente et complète, sinon rien."""
    if not isinstance(answer, dict) or answer.get("draft") or answer.get("prerelease"):
        return None
    tag = str(answer.get("tag_name") or "")
    if not re.fullmatch(r"v?\d+(\.\d+){1,3}", tag) or numbers(tag) <= numbers(current):
        return None
    for file in answer.get("assets") or []:
        url, digest = str(file.get("browser_download_url") or ""), str(file.get("digest") or "")
        # Sans empreinte, le fichier ne peut pas être vérifié : il n'est pas proposé.
        if file.get("name") == SETUP and url.startswith(FILES) and re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            return Release(tag.lstrip("v"), str(answer.get("body") or "").strip()[:4000], url, int(file.get("size") or 0), digest[7:])
    return None


def look() -> Release | None:
    try:
        with sources.connect(LATEST, headers={"Accept": "application/vnd.github+json"}) as response:
            return read(json.loads(response.read(2 << 20)))
    except sources.SourceError as error:
        if error.code == 404:         # rien de publié pour l'instant
            return None
        raise
    except ValueError:
        raise sources.SourceError(tr("GitHub a donné une réponse illisible.")) from None


def fetch(release: Release, progress=lambda part: None, stopped=lambda: False) -> Path:
    """Télécharge l'installeur et contrôle son empreinte avant de le rendre."""
    folder = Path(tempfile.mkdtemp(prefix="EclaTV-maj-"))
    path, print_, done = folder / SETUP, hashlib.sha256(), 0
    with sources.connect(release.url) as response, path.open("wb") as file:
        while block := response.read(1 << 18):
            done += len(block)
            if stopped() or done > MOST:
                break
            print_.update(block)
            file.write(block)
            progress(done / release.size if release.size else 0)
    if stopped() or print_.hexdigest() != release.sha256:
        path.unlink(missing_ok=True)
        raise sources.SourceError("" if stopped() else tr("Le téléchargement est abîmé. Réessaie."))
    return path


def install(path: Path) -> None:
    """L'installeur attend la fermeture d'EclaTV, remplace les fichiers, puis le relance."""
    subprocess.Popen([str(path), "/S", "/RELANCE"], close_fds=True, cwd=str(path.parent),
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def possible() -> bool:
    return sys.platform == "win32"


class _Signals(QObject):
    moved = Signal(int)


class UpdateDialog(QDialog):
    """« later », « skip » ou le chemin de l'installeur prêt à lancer."""

    def __init__(self, window, release: Release):
        super().__init__(window)
        self.window, self.release, self.answer, self.stopped = window, release, "later", False
        self.setWindowTitle(tr("Mise à jour"))
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(12)
        layout.addWidget(QLabel(tr("{0} {1} est disponible").format(APP_NAME, release.version), objectName="logo"))
        layout.addWidget(QLabel(tr("Tu as la version {0}. Tes sources et tes réglages sont gardés.").format(VERSION), objectName="soft", wordWrap=True))
        if release.notes:
            notes = QLabel(re.sub(r"[#*`]+", "", release.notes)[:900], wordWrap=True, textFormat=Qt.TextFormat.PlainText)
            layout.addWidget(notes)
        self.bar = QProgressBar(textVisible=False)
        self.bar.hide()
        self.words = QLabel(objectName="soft", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.words.hide()
        layout.addWidget(self.bar)
        layout.addWidget(self.words)
        self.skip = QPushButton(tr("Ignorer cette version"), autoDefault=False)
        self.later = QPushButton(tr("Plus tard"), autoDefault=False)
        self.go = QPushButton(tr("Installer"), objectName="main", default=True)
        self.skip.clicked.connect(self._skip)
        self.later.clicked.connect(self.reject)
        self.go.clicked.connect(self._start)
        row = QHBoxLayout()
        row.addWidget(self.skip)
        row.addStretch()
        row.addWidget(self.later)
        row.addWidget(self.go)
        layout.addLayout(row)
        self.signals = _Signals()
        self.signals.moved.connect(self.bar.setValue)

    def _skip(self):
        self.answer = "skip"
        self.reject()

    def _start(self):
        self.go.setEnabled(False)
        self.skip.hide()
        self.bar.show()
        self.words.setText(tr("Téléchargement…"))
        self.words.show()
        told = self.signals.moved
        self.window._run("mise à jour téléchargée", lambda: fetch(self.release, lambda p: told.emit(int(p * 100)), lambda: self.stopped), self._done)

    def _done(self, path, error):
        if self.stopped:
            return
        if error:
            self.words.setText(str(error))
            self.go.setText(tr("Réessayer"))
            self.go.setEnabled(True)
            return
        self.answer = path
        self.accept()

    def done(self, result):
        self.stopped = not isinstance(self.answer, Path)
        super().done(result)
