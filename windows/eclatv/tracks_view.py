"""« Audio et sous-titres » : les langues cachées dans toutes les versions d'un film ou d'un épisode.

Chaque version est ouverte juste le temps d'en lire le début, une par une : l'abonnement n'a souvent qu'une connexion.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from PySide6.QtCore import QLocale, QObject, Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QProgressBar, QPushButton, QVBoxLayout

from eclatv import catalog, formats, i18n, mix, sources
from eclatv.i18n import tr
from eclatv.models import Source

PLAIN = Qt.TextFormat.PlainText


@dataclass
class Found:
    """Une version, et ce qu'elle contient."""
    title: catalog.Title
    episode: catalog.Episode | None = None
    episodes: list = field(default_factory=list)
    sounds: list = field(default_factory=list)
    texts: list = field(default_factory=list)


def code(raw: str) -> str:
    """« fre », « fra », « fr-FR » → « fr ». Vide : langue inconnue."""
    raw = str(raw or "").lower().split("-")[0]
    return "" if raw in ("und", "mis", "mul", "zxx") else formats.SHORT.get(raw, raw)


def wide(short: str) -> str:
    """Toutes les écritures d'une langue, pour VLC : « tr,tur »."""
    return ",".join([short] + [k for k, v in formats.SHORT.items() if v == short])


def text_place(seen, languages: str) -> tuple[int, tuple]:
    """Où sont ces sous-titres dans le fichier (-1 : pas encore lu), et comment VLC peut les nommer."""
    short = languages.split(",")[0]
    place = next((i for i, c in enumerate(seen[2] if seen else ()) if code(c) == short), -1)
    locale = QLocale(short)
    return place, tuple(dict.fromkeys(n.lower() for n in (formats.language_names([short])[0], QLocale.languageToString(locale.language()), locale.nativeLanguageName()) if n))


def group(found: list, kind: str) -> list[tuple[str, str, list]]:
    """(code, nom, versions) : la langue de l'appli d'abord, puis les plus fréquentes."""
    table: dict[str, list] = {}
    for one in found:
        for c in dict.fromkeys(map(code, getattr(one, kind))):
            table.setdefault(c, []).append(one)
    names = {c: formats.language_names([c])[0] for c in table}
    return [(c, names[c], table[c]) for c in sorted(table, key=lambda c: (not c, c != i18n.language, -len(table[c]), names[c]))]


class _Signals(QObject):
    step = Signal(int, int, str)
    one = Signal(object)


class TracksDialog(QDialog):
    def __init__(self, window, title, episode, episodes, name, titles):
        super().__init__(window)
        from eclatv.vod_view import version_name
        self.window, self.title, self.episode, self.episodes, self.name = window, title, episode, episodes, name
        self.found: list[Found] = []
        self.stopped, self.link, self.version_name = False, None, version_name
        self.setWindowTitle(tr("Audio et sous-titres"))
        self.resize(720, 520)
        head = QLabel(name + (f"  ·  S{episode.season}:É{episode.number}" if episode else ""), objectName="logo", wordWrap=True, textFormat=PLAIN)
        self.lists, self.empty, columns = {}, {}, QHBoxLayout()
        columns.setSpacing(18)
        for kind, text in (("sounds", tr("Audio")), ("texts", tr("Sous-titres"))):
            side = QVBoxLayout()
            side.addWidget(QLabel(text))
            self.empty[kind] = QLabel("…", objectName="soft", wordWrap=True)
            side.addWidget(self.empty[kind])
            box = self.lists[kind] = QListWidget(accessibleName=text)
            box.itemClicked.connect(lambda item, k=kind: self._choose(k, item))
            box.itemActivated.connect(lambda item, k=kind: self._choose(k, item))
            side.addWidget(box, 1)
            columns.addLayout(side, 1)
        self.words = QLabel(tr("Recherche…"), objectName="soft", wordWrap=True, textFormat=PLAIN)
        self.bar = QProgressBar(textVisible=False)
        self.bar.setFixedHeight(4)
        online = QPushButton(tr("Chercher des sous-titres en ligne"), autoDefault=False)
        online.clicked.connect(self._online)
        close = QPushButton(tr("Fermer"), autoDefault=False)
        close.clicked.connect(self.reject)
        self.compose = QPushButton(tr("Composer…"), autoDefault=False, enabled=False, toolTip=tr("L'image d'une version, le son d'une autre."))
        self.compose.clicked.connect(self._compose)
        ends = QHBoxLayout()
        ends.addWidget(self.compose)
        ends.addWidget(online)
        ends.addStretch()
        ends.addWidget(close)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)
        layout.addWidget(head)
        layout.addLayout(columns, 1)
        layout.addWidget(self.words)
        layout.addWidget(self.bar)
        layout.addLayout(ends)
        self.signals = _Signals()
        self.signals.step.connect(self._step)
        self.signals.one.connect(self._one)
        source = window.store.source(window.loaded_source)
        self.source = Source(**source.to_dict())
        self.titles = [title] + [t for t in titles if t.id != title.id][:23]
        window._stop_probe()
        window._run(f"pistes {title.id} {time.monotonic()}", self._work, self._done)

    # --- Lecture, hors de l'interface ---
    def key(self, one) -> str:
        return f"{self.source.id}:ep:{one.episode.id}" if one.episode else self.window.vod.key(one.title)

    def _work(self):
        silent, busy = 0, False
        for i, title in enumerate(self.titles):
            if self.stopped:
                break
            self.signals.step.emit(i, len(self.titles), self.version_name(title))
            one = Found(title, self.episode if title is self.title else None, self.episodes if title is self.title else [])
            if self.episode and title is not self.title:
                try:
                    one.episodes = mix.details(self.source, title).episodes
                except Exception:                    # cette version ne donne pas ses épisodes
                    silent += 1
                    continue
                one.episode = next((e for e in one.episodes if (e.season, e.number) == (self.episode.season, self.episode.number)), None)
                if not one.episode:
                    continue
            kept = self.window.store.tracks.get(self.key(one))
            if kept:
                one.sounds, one.texts = kept[1], kept[2]
            elif self.window.line_busy(mix.of(title.id) or self.source.id):
                busy = True
                continue
            else:
                url = (one.episode or title).url
                try:
                    if not url.startswith(("http://", "https://", "stalker://", "jellyfin://")):
                        raise ValueError
                    seen = self.window.probes.get(url) or formats.probe(sources.plain(url), self.source.allow_bad_certificate, opened=self._opened)
                    one.sounds, one.texts = list(seen.sounds), list(seen.texts)
                except Exception:                    # adresse morte, serveur occupé…
                    pass
                self.link = None
                if not self.stopped:
                    time.sleep(.4)                   # le temps que le serveur libère la connexion
            if one.sounds or one.texts:
                self.signals.one.emit(one)
            else:
                silent += 1
        return silent, busy

    def _opened(self, response):
        self.link = response
        if self.stopped:
            raise sources.SourceError("")

    # --- Affichage ---
    def _step(self, at, count, name):
        self.bar.setRange(0, count)
        self.bar.setValue(at)
        self.words.setText(tr("Version {0} sur {1} : {2}").format(at + 1, count, name))

    def _one(self, one):
        self.found.append(one)
        self.window.store.tracks[self.key(one)] = [round(time.time()), one.sounds, one.texts]
        self._fill()

    def _fill(self, over=False):
        for kind, box in self.lists.items():
            rows, now = group(self.found, kind), box.currentItem()
            now = now and now.data(Qt.ItemDataRole.UserRole)[0]
            box.clear()
            for c, name, versions in rows:
                count = len(versions)
                item = QListWidgetItem(f"{name}  ·  " + (tr("{0} versions") if count > 1 else tr("{0} version")).format(count))
                item.setData(Qt.ItemDataRole.UserRole, (c, versions))
                box.addItem(item)
                if c == now:
                    box.setCurrentItem(item)
            self.empty[kind].setText("…" if not over else tr("Aucune langue indiquée") if kind == "sounds" else tr("Aucun sous-titre dans ces versions"))
            self.empty[kind].setVisible(not rows)
            box.setVisible(bool(rows))

    def _done(self, result, error):
        self.window.save()
        if self.stopped:
            return
        silent, busy = result or (0, False)
        self.bar.hide()
        self._fill(True)
        count = len(self.found)
        self.compose.setEnabled(count > 1)
        text = (tr("{0} versions lues") if count > 1 else tr("{0} version lue")).format(count)
        if silent:
            text += "  ·  " + (tr("{0} n'ont pas répondu") if silent > 1 else tr("{0} n'a pas répondu")).format(silent)
        if busy:
            text = tr("Ton abonnement est déjà utilisé : arrête la lecture ou l'enregistrement, puis recommence.")
        self.words.setText(str(error) if error else text)

    # --- Choix ---
    def _choose(self, kind, item):
        if self.stopped:
            return
        c, versions = item.data(Qt.ItemDataRole.UserRole)
        if len(versions) == 1:
            return self._play(versions[0], kind, c)
        menu = QMenu(self)
        for one in versions:
            text = self.version_name(one.title)
            if kind == "texts" and one.sounds:
                text += "   –   " + tr("Audio : {0}").format(", ".join(formats.language_names(one.sounds)[:4]))
            menu.addAction(text.replace("&", "&&"), lambda o=one: self._play(o, kind, c))
        box = item.listWidget()
        menu.exec(box.viewport().mapToGlobal(box.visualItemRect(item).bottomLeft()))

    def _play(self, one, kind, c):
        if self.stopped:
            return
        at = self.window.store.resume_at(self.key(Found(self.title, self.episode)))
        self.accept()
        self.window.play_tracks(one, kind, c, self.name, at)

    def _compose(self):
        from eclatv.compose_view import ComposeDialog
        ComposeDialog(self).exec()

    def _online(self):
        at = self.window.store.resume_at(self.key(Found(self.title, self.episode)))
        self.accept()
        self.window.play_tracks(Found(self.title, self.episode, self.episodes), "", "", self.name, at)

    def done(self, result):
        """La connexion est rendue tout de suite : la lecture passe avant."""
        self.stopped = True
        link, self.link = self.link, None
        if link is not None:
            try:
                link.fp.raw._sock.shutdown(2)
            except (AttributeError, OSError):
                pass
        super().done(result)
