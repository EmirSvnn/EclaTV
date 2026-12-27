"""Les qualités d'une même chaîne : les reconnaître, les réunir, et demander laquelle lancer."""
from __future__ import annotations

import re
from functools import lru_cache

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QPushButton, QVBoxLayout

from eclatv import mix
from eclatv.i18n import tr
from eclatv.models import Channel, fold, plain

QUALITY = re.compile(r"\b(8k|4k|uhd|ultra ?hd|full ?hd|fhd|hd|sd|(?:4320|3840|2160|1080|720|576|480)[pi]?|hevc|h\.? ?26[45]|"
                     r"x26[45]|avc|raw|\d\d ?fps|hdr(?:10)?\+?|dolby(?: ?(?:vision|audio|atmos))?|lq|hq)(?!\w)", re.I)
SEPARATOR = re.compile(r"^\s*[^\w\s]{2,}.*[^\w\s]{2,}\s*$")
QUALITIES = ("SD", "HD", tr("Full HD"), "4K")
EXTRAS = ((r"8k|4320p?", "8K"), (r"hdr(?:10)?\+?|dolby ?vision", "HDR"), (r"\d\d ?fps", tr("fluide")),
          (r"hevc|h\.? ?265|x265", "HEVC"), (r"raw", "RAW"))


@lru_cache(60000)
def quality(name: str) -> int:
    text = plain(name).lower()
    if re.search(r"\b(8k|4k|uhd|ultra ?hd|(?:4320|3840|2160)p?)\b", text):
        return 3
    if re.search(r"\b(fhd|full ?hd|1080[pi]?)\b", text):
        return 2
    if re.search(r"\b(sd|(?:576|480)[pi]?|lq)\b", text):
        return 0
    return 1


@lru_cache(60000)
def base_name(name: str) -> str:
    text = re.sub(r"[(\[]\s*[)\]]", " ", QUALITY.sub(" ", plain(name)))
    return re.sub(r"\s+", " ", text).strip(" -|._:") or name


def raw(channel: Channel) -> str:
    """Le nom donné par la source, même si l'utilisateur a renommé la chaîne."""
    return channel.source_name or channel.name


def label(channel: Channel) -> str:
    text = plain(raw(channel)).lower()
    extras = [name for words, name in EXTRAS if re.search(rf"\b(?:{words})(?!\w)", text)]
    known = QUALITY.search(plain(raw(channel)))
    return "  ·  ".join([QUALITIES[quality(raw(channel))] if known else tr("Qualité normale"), *extras])


def labels(versions: list[Channel]) -> list[str]:
    """Un texte différent pour chaque qualité proposée."""
    texts = [label(v) for v in versions]
    full = [t if texts.count(t) == 1 else f"{t}  ·  {raw(v)}" for t, v in zip(texts, versions)]
    return [t if full.count(t) == 1 else f"{t}  ·  n° {full[:i].count(t) + 1}" for i, t in enumerate(full)]


def families(channels: list[Channel]) -> list[list[Channel]]:
    """« Une HD » et « Une FHD » ensemble, même si la source les range dans « France HD » et « France FHD »."""
    found: dict[tuple, list] = {}
    for channel in channels:
        found.setdefault((fold(base_name(channel.group)), fold(base_name(raw(channel)))), []).append(channel)
    return list(found.values())


def choose(family: list[Channel], wanted: int) -> Channel:
    """La plus proche de la qualité voulue ; à égalité, la moins lourde."""
    return min(family, key=lambda c: (abs(quality(raw(c)) - wanted), quality(raw(c))))


class QualityDialog(QDialog):
    """« Quelle qualité ? », à l'ouverture d'une chaîne."""

    def __init__(self, parent, name, versions, advised):
        super().__init__(parent)
        self.setWindowTitle(tr("Choisir la qualité"))
        self.setMinimumWidth(400)
        self.chosen = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(10)
        layout.addWidget(QLabel(name, objectName="heading", wordWrap=True, textFormat=Qt.TextFormat.PlainText))
        layout.addWidget(QLabel(tr("Quelle qualité veux-tu regarder ?"), objectName="soft"))
        layout.addSpacing(4)
        self.buttons = []
        for version, text in zip(versions, labels(versions)):
            if version is advised:
                text += tr("   (ta préférence)")
            if len({mix.of(v.id) for v in versions}) > 1:
                text += "  ·  " + (mix.find(mix.of(version.id)) or parent.source_of(version)).name
            button = QPushButton(text.replace("&", "&&"), toolTip=raw(version), autoDefault=True)
            button.setMinimumHeight(46)
            button.clicked.connect(lambda _=False, v=version: self._choose(v))
            button.installEventFilter(self)
            layout.addWidget(button)
            self.buttons.append(button)
            if version is advised:
                button.setObjectName("main")
                button.setDefault(True)
                button.setFocus()
        self.keep = QCheckBox(tr("Toujours cette qualité pour cette chaîne"))
        layout.addSpacing(4)
        layout.addWidget(self.keep)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = 1 if event.key() == Qt.Key.Key_Down else -1
            self.buttons[(self.buttons.index(watched) + step) % len(self.buttons)].setFocus()
            return True
        return super().eventFilter(watched, event)

    def _choose(self, version):
        self.chosen = version
        self.accept()
