"""« Composer » : l'image d'une version, le son d'une autre, les sous-titres d'une troisième."""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from eclatv import align, catalog, formats, i18n, mix, sources
from eclatv.i18n import tr
from eclatv.player import Blend
from eclatv.tracks_view import code

QUALITIES = ("4K", "FHD", "1080", "HD", "720")


def rank(title) -> tuple:
    """La plus belle image d'abord."""
    quality = catalog.marks(title.name, title.group)[1].upper()
    place = next((i for i, q in enumerate(QUALITIES) if q in quality), 2)
    return (place, "HDR" not in quality and "DV" not in quality)


def reason(kind: str) -> str:
    return {"vitesse": tr("Ces deux versions ne tournent pas à la même vitesse : le son se décalerait. Choisis une autre version."),
            "montage": tr("Ces deux versions n'ont pas le même montage : des scènes sont en plus ou en moins. Choisis une autre version."),
            "muet": tr("Une des versions ne répond pas. Réessaie, ou choisis-en une autre.")}.get(
                kind, tr("Le calage automatique n'a pas marché. Tu peux lancer quand même, puis régler le décalage dans le lecteur."))


class _Signals(QObject):
    step = Signal(int, int)


class ComposeDialog(QDialog):
    def __init__(self, tracks):
        super().__init__(tracks)
        self.tracks, self.window = tracks, tracks.window
        self.found, self.stopped, self.busy, self.plan, self.shifts = list(tracks.found), False, False, None, {}
        self.setWindowTitle(tr("Composer"))
        self.setMinimumWidth(620)
        head = QLabel(tr("Composer"), objectName="logo")
        note = QLabel(tr("Prends l'image d'une version, le son d'une autre, et les sous-titres d'une troisième. EclaTV les cale tout seul."), objectName="soft", wordWrap=True)
        self.image, self.sound, self.text = QComboBox(), QComboBox(), QComboBox()
        for one in sorted(self.found, key=lambda o: rank(o.title)):
            self.image.addItem(self.label(one), one)
        self.text.addItem(tr("Aucun"), None)
        for kind, box in (("sounds", self.sound), ("texts", self.text)):
            rows = [(self.spoken(one, kind, c), one, i) for one in self.found for i, c in enumerate(getattr(one, kind))]
            seen = set()
            for c, one, i in sorted(rows, key=lambda r: (r[0] != i18n.language, not r[0], r[0])):
                if (c, id(one)) not in seen:
                    seen.add((c, id(one)))
                    box.addItem(f"{formats.language_names([c])[0]}   –   {self.label(one)}", (one, c, i))
        form = QFormLayout()
        form.setSpacing(12)
        for name, box in ((tr("Image"), self.image), (tr("Audio"), self.sound), (tr("Sous-titres"), self.text)):
            box.setAccessibleName(name)
            box.currentIndexChanged.connect(self._changed)
            form.addRow(name, box)
        self.words = QLabel("", objectName="soft", wordWrap=True)
        self.bar = QProgressBar(textVisible=False, visible=False)
        self.bar.setFixedHeight(4)
        self.go = QPushButton(tr("Caler et lancer"), objectName="main")
        self.go.clicked.connect(self._start)
        self.anyway = QPushButton(tr("Lancer quand même"), autoDefault=False, visible=False)
        self.anyway.clicked.connect(lambda: self._launch(self.shifts))
        close = QPushButton(tr("Fermer"), autoDefault=False)
        close.clicked.connect(self.reject)
        ends = QHBoxLayout()
        ends.addWidget(self.go)
        ends.addWidget(self.anyway)
        ends.addStretch()
        ends.addWidget(close)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(14)
        layout.addWidget(head)
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addWidget(self.words)
        layout.addWidget(self.bar)
        layout.addLayout(ends)
        self.signals = _Signals()
        self.signals.step.connect(self._step)
        self._changed()

    @staticmethod
    def spoken(one, kind, raw) -> str:
        """Beaucoup de fichiers ne disent pas leur langue : le nom de la version la donne, s'il n'y a qu'un son."""
        said = code(raw)
        if said or kind != "sounds" or len(one.sounds) > 1:
            return said
        named = catalog.marks(one.title.name, one.title.group)[0]
        return named if named in formats.LANGUAGES else ""

    def label(self, one) -> str:
        """« Français  4K HDR », avec un numéro si deux versions portent le même nom."""
        name = self.tracks.version_name(one.title)
        same = [o for o in self.found if self.tracks.version_name(o.title) == name]
        return name if len(same) < 2 else f"{name}  ({next(i for i, o in enumerate(same) if o is one) + 1})"

    # --- Ce qui est choisi ---
    def files(self) -> list:
        """Les fichiers à lire ensemble : l'image d'abord."""
        image, sound, text = self.image.currentData(), self.sound.currentData(), self.text.currentData()
        return list({id(o): o for o in (image, sound and sound[0], text and text[0]) if o}.values())

    def lacking(self) -> tuple[int, int] | None:
        """(connexions qu'il faut, connexions permises) s'il en manque."""
        need: dict[str, int] = {}
        for one in self.files():
            source = mix.of(one.title.id) or self.tracks.source.id
            need[source] = need.get(source, 0) + 1
        for source, count in need.items():
            limit = self.window.transfers.limit(source) - len(self.window.transfers.recording_now(source))
            if count > limit:
                return count, max(0, limit)
        return None

    def _changed(self):
        self.anyway.hide()
        self.plan = None
        count, short = len(self.files()), self.lacking()
        self.go.setEnabled(bool(self.sound.count()))
        self.go.setText(tr("Essayer quand même") if short else tr("Caler et lancer") if count > 1 else tr("Lancer"))
        self.words.setText(
            tr("Il faut {0} connexions en même temps, et ton abonnement en permet {1}. Si tu sais qu'il en accepte plus, essaie quand même.").format(*short) if short
            else tr("Cette version a déjà tout : rien à caler.") if count < 2
            else tr("{0} vidéos seront lues en même temps : il faut une bonne connexion Internet.").format(count))

    # --- Le calage, hors de l'interface ---
    def _start(self):
        files = self.files()
        if len(files) < 2:
            return self._launch({})
        self.busy = True
        for part in (self.image, self.sound, self.text, self.go, self.anyway):
            part.setEnabled(False)
        self.anyway.hide()
        self.words.setText(tr("Calage en cours. Ça peut prendre une ou deux minutes, une seule fois pour ces versions."))
        self.bar.show()
        self.bar.setRange(0, 0)
        self.window._stop_probe()
        self.window._run(f"calage {time.monotonic()}", lambda: self._work(files), self._done)

    def pair(self, base, other) -> str:
        return "|".join(mix.real(self.tracks.key(o)) for o in (base, other))

    def _work(self, files):
        halted = lambda: self.stopped
        address = [sources.plain((o.episode or o.title).url) for o in files]
        seen = []
        for a in address:
            seen.append(align.look(a, (), halted))
            time.sleep(.3)
        self.plan = [(len(sounds), len(texts)) for _, sounds, texts in seen]
        shifts, trouble = {}, ""
        for i, other in enumerate(files[1:], 1):
            kept = self.window.store.aligned.get(self.pair(files[0], other))
            if kept is not None:
                shifts[i] = kept
                continue
            try:
                shifts[i] = round(1000 * align.offset(address[0], address[i], lambda at, count: self.signals.step.emit(at, count), halted, (), seen[0][0], seen[i][0]))
            except align.Unmatched as error:
                trouble = str(error)
        return shifts, trouble

    def _step(self, at, count):
        self.bar.setRange(0, count + 1)
        self.bar.setValue(at + 1)

    def _done(self, result, error):
        if self.stopped:
            return
        self.busy = False
        self.bar.hide()
        for part in (self.image, self.sound, self.text, self.go):
            part.setEnabled(True)
        if error:
            return self.words.setText(str(error))
        shifts, trouble = result
        self.shifts = shifts
        files = self.files()
        for i, shift in shifts.items():
            self.window.store.aligned[self.pair(files[0], files[i])] = shift
        self.window.save()
        if trouble:
            self.words.setText(reason(trouble))
            self.anyway.setEnabled(True)
            return self.anyway.setVisible(trouble == "introuvable")
        self._launch(shifts)

    # --- Lecture ---
    def _launch(self, shifts):
        files, (base, name) = self.files(), (self.image.currentData(), self.tracks.name)
        at = self.window.store.resume_at(self.tracks.key(self.tracks.found[0].__class__(self.tracks.title, self.tracks.episode)))
        sound, text = self.sound.currentData(), self.text.currentData()
        plan = self.plan or [(len(o.sounds), len(o.texts)) for o in files]
        blend, pairs = Blend([(o.episode or o.title).url for o in files[1:]]), {}
        for kind, part, column in (("audio", sound, 0), ("sous-titres", text, 1)):
            if not part:
                continue
            i = next(k for k, o in enumerate(files) if o is part[0])
            place = sum(row[column] for row in plan[:i]) + part[2]
            setattr(blend, "text" if column else "sound", (place, part[1]))
            blend.shifts[kind] = -shifts.get(i, 0)
            if i:
                pairs[kind] = self.pair(base, part[0])
        self.stopped = True
        self.accept()
        self.tracks.accept()
        self.window.play_blend(base, blend, pairs, name, at)

    def done(self, result):
        self.stopped = True
        super().done(result)
