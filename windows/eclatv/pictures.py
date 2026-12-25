"""Images venues d'Internet : téléchargées, réduites hors de l'affichage, et gardées sur le disque."""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from eclatv.sources import USER_AGENT

FOLDER: Path | None = None        # donné au démarrage ; None : rien sur le disque
ROOM = 300_000_000                # place gardée au plus
TMDB = re.compile(r"^(https?://(?:image\.tmdb\.org|www\.themoviedb\.org)/t/p/)[^/]+/")
_workers = None


def workers() -> QThreadPool:
    """À part des autres tâches : une fiche demandée n'attend pas cinquante affiches."""
    global _workers
    if _workers is None:
        _workers = QThreadPool()
        _workers.setMaxThreadCount(max(2, min(4, (os.cpu_count() or 2) - 1)))
    return _workers


def light(url: str, width: int) -> str:
    """L'image TMDB à la taille utile : souvent dix fois moins lourde que celle de la source."""
    size = next((s for s in (185, 342, 500, 780) if s >= width), 1280)
    return TMDB.sub(rf"\g<1>w{size}/", url)


def _drop(file: Path) -> None:
    try:
        file.unlink(missing_ok=True)
    except OSError:                     # occupé un instant, par l'antivirus par exemple : la prochaine fois
        pass


def clear() -> None:
    for file in list(FOLDER.glob("*")) if FOLDER and FOLDER.exists() else ():
        _drop(file)


def tidy() -> None:
    """Efface les images les plus anciennes quand il y en a trop."""
    if not FOLDER or not FOLDER.exists():
        return
    files = sorted(((s.st_mtime, s.st_size, f) for f in FOLDER.glob("*") if (s := f.stat())), key=lambda x: x[0])
    total = sum(size for _, size, _ in files)
    for _, size, file in files:
        if total <= ROOM * .8:
            break
        total -= size
        _drop(file)


class _Read(QRunnable):
    """Lit une image du disque ou de la réponse, la réduit, et la range."""

    def __init__(self, owner, url, data=None):
        super().__init__()
        self.setAutoDelete(False)
        owner.jobs[url] = self          # Python doit garder la tâche jusqu'à sa réponse
        self.owner, self.url, self.data = owner, url, data
        self.size, self.path = owner.size, owner.path(url)

    def run(self):
        image, fresh = QImage(), self.data is not None
        try:
            if fresh:
                image = QImage.fromData(self.data)
            elif self.path:
                image = QImage.fromData(self.path.read_bytes())
                if not image.isNull():
                    os.utime(self.path)
            if not image.isNull() and (fresh or image.width() > self.size.width()):
                if image.width() > self.size.width() or image.height() > self.size.height():
                    image = image.scaled(self.size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                if fresh and self.path:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    kept = QBuffer()                 # écrit d'un coup par Python : Windows ne garde rien d'ouvert
                    kept.open(QIODevice.OpenModeFlag.WriteOnly)
                    image.save(kept, "PNG" if image.hasAlphaChannel() else "JPG", -1 if image.hasAlphaChannel() else 88)
                    self.path.write_bytes(kept.data().data())
        except OSError:                 # disque plein ou dossier interdit : l'image reste en mémoire
            pass
        try:
            self.owner.read.emit(self.url, image, fresh)
        except RuntimeError:            # la fenêtre vient d'être fermée
            pass


class Pictures(QObject):
    ready = Signal()
    read = Signal(str, QImage, bool)
    AT_ONCE, MAX = 8, 6_000_000

    def __init__(self, parent=None, size=(80, 80), keep=1500, ratio=2):
        super().__init__(parent)
        self.size, self.keep, self.ratio = QSize(*size), keep, ratio
        self.net = QNetworkAccessManager(self)
        self.images: dict[str, QPixmap | None] = {}
        self.waiting: list[str] = []
        self.active: set[str] = set()
        self.jobs: dict[str, _Read] = {}
        self.read.connect(self._read)
        self.told = QTimer(self, singleShot=True, interval=30)      # dix images arrivées ensemble : un seul dessin
        self.told.timeout.connect(self.ready)

    def path(self, url: str) -> Path | None:
        name = hashlib.sha1(f"{self.size.width()} {url}".encode()).hexdigest()[:24]
        return FOLDER / name if FOLDER else None

    def failed(self, url: str) -> bool:
        return url in self.images and self.images[url] is None

    def get(self, url: str) -> QPixmap | None:
        if not url.startswith(("http://", "https://")):
            return None
        if url in self.images:
            return self.images[url]
        if url not in self.active:
            if url in self.waiting:
                self.waiting.remove(url)
            self.waiting.append(url)          # le dernier demandé est à l'écran : il passe d'abord
            del self.waiting[:-60]
            self._next()
        return None

    def _next(self):
        while self.waiting and len(self.active) < self.AT_ONCE:
            url = self.waiting.pop()
            self.active.add(url)
            path = self.path(url)
            if path and path.exists():
                workers().start(_Read(self, url))
            else:
                self._ask(url)

    def _ask(self, url):
        request = QNetworkRequest(QUrl(light(url, self.size.width())))
        request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, USER_AGENT)
        request.setTransferTimeout(10_000)
        reply = self.net.get(request)
        reply.downloadProgress.connect(lambda got, _total, r=reply: r.abort() if got > self.MAX else None)
        reply.finished.connect(lambda r=reply, u=url: self._finish(r, u))

    def _finish(self, reply, url):
        good = reply.error() == QNetworkReply.NetworkError.NoError
        data = reply.readAll() if good else None
        reply.deleteLater()
        if good:
            workers().start(_Read(self, url, data))
        else:
            self._keep(url, None)

    def _read(self, url, image, fresh):
        self.jobs.pop(url, None)
        if image.isNull() and not fresh:      # fichier abîmé : on redemande
            path = self.path(url)
            if path:
                _drop(path)
            return self._ask(url)
        pixmap = None
        if not image.isNull():
            pixmap = QPixmap.fromImage(image)
            pixmap.setDevicePixelRatio(self.ratio)
        self._keep(url, pixmap)

    def _keep(self, url, pixmap):
        self.active.discard(url)
        self.images[url] = pixmap
        if len(self.images) > self.keep:
            del self.images[next(iter(self.images))]
        if not self.told.isActive():
            self.told.start()
        self._next()
