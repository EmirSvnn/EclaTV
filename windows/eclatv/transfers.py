"""Enregistrements et téléchargements, chacun dans son propre fil."""
from __future__ import annotations

import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from urllib.parse import urlsplit

from eclatv.i18n import tr
from eclatv import mix, sources

WAITING, SCHEDULED, ACTIVE, PAUSED, DONE, FAILED = (
    "attente", "prevu", "actif", "pause", "fini", "echec")
ENDINGS = {".mp4", ".mkv", ".avi", ".ts", ".mov", ".m4v", ".webm", ".mpg", ".mpeg"}
MIN_FREE = 500 * 1024 * 1024
BLOCK = 1 << 16
RESERVED = {"con", "prn", "aux", "nul", *(f"{n}{i}" for n in ("com", "lpt") for i in range(1, 10))}


@dataclass
class Item:
    kind: str                      # "enregistrement" ou "telechargement"
    title: str
    detail: str
    url: str
    path: str                      # fichier final
    source_id: str = ""
    ref: str = ""                  # ce que c'est : film, épisode, ou chaîne et heure
    channel: str = ""              # enregistrement : identifiant de la chaîne
    state: str = WAITING
    start: float = 0.0             # enregistrement : début et fin voulus
    stop: float = 0.0
    first: float = 0.0             # heures de l'émission, sans les marges
    last: float = 0.0
    done: int = 0                  # octets
    total: int = 0
    group: str = ""                # catégorie, pour le code parental
    cuts: int = 0                  # coupures pendant l'enregistrement
    error: str = ""
    late: bool = False             # commencé en retard, ou fini trop tôt
    agent: str = ""
    referrer: str = ""
    allow_bad: bool = False
    created: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def __post_init__(self):
        self.speed = 0.0
        self.order = ""            # ce qu'on demande au fil : "", "pause" ou "arret"

    def to_dict(self):
        return asdict(self)

    @property
    def part(self) -> Path:
        # Un enregistrement s'écrit sous son vrai nom : Windows refuse de renommer un fichier
        # que l'on est en train de regarder.
        return Path(self.path) if self.recording else Path(self.path + ".part")

    @property
    def recording(self) -> bool:
        return self.kind == "enregistrement"

    @property
    def file(self) -> Path:
        return Path(self.path)


class NoRoom(sources.SourceError):
    """Disque plein : inutile de réessayer."""


class Stop(Exception):
    """Arrêt demandé, ce n'est pas une erreur."""


def safe_name(text: str, limit: int = 110) -> str:
    """Un nom que Windows accepte, sans chemin caché dedans."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")[:limit].strip(" .")
    if not text or text.split(".")[0].lower() in RESERVED:
        text = tr("Vidéo {0}").format(text).strip()
    return text


def ending(url: str) -> str:
    """L'extension vient d'Internet : seules celles des vidéos sont admises."""
    found = os.path.splitext(urlsplit(url).path)[1].lower()
    return found if found in ENDINGS else ".ts" if found == ".m3u8" else ".mp4"


def quote_vlc(path: str) -> str:
    return "'" + re.sub(r"(['\"\\])", r"\\\1", path) + "'"


class Transfers:
    def __init__(self, store, folder):
        """« folder » est une fonction : le dossier peut changer dans les Réglages."""
        self.store, self.folder = store, folder
        self.lock = threading.RLock()
        self.threads: dict[str, threading.Thread] = {}
        self.changed = True
        self.watched: dict[str, int] = {}   # source → flux ouverts par le lecteur
        self.closing = False
        names = {f.name for f in fields(Item)}
        self.items: list[Item] = []
        for row in store.load_transfers():
            try:
                self.items.append(Item(**{k: v for k, v in row.items() if k in names}))
            except (TypeError, AttributeError):
                continue
        now = time.time()
        for item in self.items:
            if item.state == ACTIVE:        # EclaTV s'était fermé pendant ce temps
                if not item.recording:
                    item.state = WAITING
                elif now < item.stop:
                    item.state, item.late = SCHEDULED, True
                    item.cuts += 1
                else:
                    item.late = True
                    self._close_recording(item)

    # --- Fichiers ---
    def place(self, name: str, suffix: str, inside: str = "") -> str:
        """Chemin libre dans le dossier des vidéos."""
        folder = self.folder()
        if inside:
            folder = folder / safe_name(inside, 80)
        taken = {i.path.casefold() for i in self.items}
        base, number = safe_name(name), 1
        while True:
            path = folder / f"{base}{f' ({number})' if number > 1 else ''}{suffix}"
            if str(path).casefold() not in taken and not path.exists():
                return str(path)
            number += 1

    def _prepare(self, item):
        folder = Path(item.path).parent
        if not folder.exists():
            root = self.folder()
            if not (root.exists() or root.parent.exists() or Path.home() in root.parents):
                raise sources.SourceError(tr("Dossier introuvable : {0}. Son disque est-il débranché ?").format(root))
            folder.mkdir(parents=True, exist_ok=True)
        self._space(folder)

    @staticmethod
    def _space(folder):
        if shutil.disk_usage(folder).free < MIN_FREE:
            raise NoRoom(tr("Il n'y a plus assez de place sur le disque."))

    # --- Liste ---
    def save(self):
        with self.lock:
            rows = [i.to_dict() for i in self.items]
            try:
                self.store.save_transfers(rows)
            except OSError:
                pass

    def _set(self, item, state, error=""):
        item.state, item.error = state, error
        self.changed = True
        self.save()

    def add(self, item: Item) -> Item:
        with self.lock:
            self.items.insert(0, item)
        self._set(item, item.state)
        return item

    def find(self, ref: str) -> Item | None:
        ref = mix.real(ref)
        return next((i for i in self.items if i.ref == ref and i.state != FAILED), None)

    def get(self, ident: str) -> Item | None:
        return next((i for i in self.items if i.id == ident), None)

    def limit(self, source_id: str) -> int:
        source = self.store.source(source_id)
        return (source.allowed or max(0, source.max_connections) or 99) if source else 99

    def conflict(self, source_id: str, start: float, stop: float) -> Item | None:
        """Un enregistrement qui prend déjà la dernière connexion à ce moment-là."""
        same = [i for i in self.items if i.recording and i.source_id == source_id
                and i.state in (SCHEDULED, ACTIVE) and i.start < stop and i.stop > start]
        return same[0] if len(same) >= self.limit(source_id) else None

    def fit(self, source_id: str, start: float, stop: float, first: float, last: float) -> tuple[float, float]:
        """Rogne les marges de deux émissions qui se suivent, si l'abonnement n'a pas assez de connexions."""
        for other in list(self.items):
            if not self.conflict(source_id, start, stop):
                break
            if not (other.recording and other.source_id == source_id and other.first
                    and other.state in (SCHEDULED, ACTIVE)):
                continue
            if other.last <= first < other.stop:
                other.stop = start = first
            elif last <= other.first and other.start < stop:
                other.start = stop = other.first if other.state == SCHEDULED else other.start
        self.save()
        return start, stop

    def recording_now(self, source_id: str = "") -> list[Item]:
        return [i for i in self.items if i.recording and i.state == ACTIVE
                and (not source_id or i.source_id == source_id)]

    def blocked(self, item: Item) -> bool:
        """Un téléchargement laisse sa place à ce que l'on regarde ou enregistre."""
        others = sum(i.state == ACTIVE and not i.recording and i.source_id == item.source_id and i is not item
                     and i.created < item.created for i in self.items)
        used = others + len(self.recording_now(item.source_id)) + self.watched.get(item.source_id, 0)
        return used >= self.limit(item.source_id)

    # --- Commandes ---
    def pause(self, item):
        if item.state == ACTIVE:
            item.order = "pause"
        elif item.state == WAITING:
            self._set(item, PAUSED)

    def resume(self, item):
        if item.state in (PAUSED, FAILED) and not item.recording:
            item.order = ""
            self._set(item, WAITING)

    def halt(self, item):
        """Arrête un enregistrement en gardant ce qui est déjà pris."""
        if item.state == ACTIVE:
            item.late = item.late or time.time() < item.stop - 60
            item.order = "arret"

    def remove(self, item, files=True) -> bool:
        item.order = "arret"
        thread = self.threads.get(item.id)
        if thread:
            thread.join(6)
        if files:
            for path in (item.part, Path(item.path), Path(item.path + ".morceau")):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    item.order = ""
                    return False            # ouvert ailleurs, dans un lecteur par exemple
            folder = Path(item.path).parent
            if folder != self.folder():
                try:
                    folder.rmdir()          # le dossier d'une série, s'il est maintenant vide
                except OSError:
                    pass
        with self.lock:
            if item in self.items:
                self.items.remove(item)
        self.changed = True
        self.save()
        return True

    def tick(self, now: float | None = None) -> list[Item]:
        """À appeler souvent. Lance ce qui doit l'être ; renvoie les enregistrements lancés."""
        now, started = now or time.time(), []
        if self.closing:
            return started
        for item in list(self.items):
            if item.state == SCHEDULED:
                if now >= item.stop:
                    if item.part.exists():
                        self._close_recording(item)
                    else:
                        self._set(item, FAILED, tr("EclaTV était fermé, ou l'ordinateur en veille, à cette heure."))
                elif now >= item.start and item.id not in self.threads:
                    if now > item.start + 90:
                        item.late = True
                    self._launch(item, self._record)
                    started.append(item)
        for _ in range(self.store.settings["parallel"]):
            if sum(i.state == ACTIVE and not i.recording for i in self.items) >= self.store.settings["parallel"]:
                break
            waiting = [i for i in reversed(self.items) if i.state == WAITING and i.id not in self.threads]
            free = next((i for i in waiting if not self.blocked(i)), None)
            if free:
                self._launch(free, self._download)
        return started

    def _launch(self, item, work):
        item.order = ""
        self._set(item, ACTIVE)
        thread = threading.Thread(target=self._guard, args=(item, work), daemon=True, name=f"video-{item.id}")
        self.threads[item.id] = thread
        thread.start()

    def _guard(self, item, work):
        try:
            work(item)
        except Stop:
            pass
        except sources.SourceError as error:
            self._broken(item, str(error))
        except OSError as error:
            full = getattr(error, "errno", None) == 28 or getattr(error, "winerror", None) in (39, 112)
            self._broken(item, tr("Il n'y a plus assez de place sur le disque.") if full else
                         tr("Le fichier ne peut pas être écrit. Le dossier est-il accessible ?"))
        except Exception as error:
            self._broken(item, tr("Erreur imprévue ({0}).").format(type(error).__name__))
        finally:
            item.speed = 0.0
            self.threads.pop(item.id, None)
            self.changed = True

    def _broken(self, item, text):
        if item.recording and item.part.exists() and item.part.stat().st_size > 1_000_000:
            item.late = True
            self._close_recording(item, text)
        else:
            self._set(item, FAILED, text)

    def close(self):
        """EclaTV se ferme : tout pourra reprendre au prochain démarrage."""
        self.closing = True
        for thread in list(self.threads.values()):
            thread.join(4)
        self.save()

    # --- Travail ---
    def _check(self, item):
        if self.closing:
            raise Stop
        if item.order == "pause":
            self._set(item, PAUSED)
            raise Stop

    def _wait(self, item, seconds):
        end = time.time() + seconds
        while time.time() < end and not item.order and not self.closing:
            time.sleep(0.2)

    def _headers(self, item):
        headers = {}
        if item.agent:
            headers["User-Agent"] = item.agent
        if item.referrer:
            headers["Referer"] = item.referrer
        return headers

    @staticmethod
    def _look(block: bytes) -> str:
        """Reconnaît une liste HLS, ou une page d'erreur envoyée à la place d'une vidéo."""
        head = block[:200].lstrip(b"\xef\xbb\xbf \r\n\t")
        if head.startswith(b"#EXTM3U"):
            return "hls"
        if head[:1] in (b"<", b"{") or not block:
            raise sources.SourceError(tr("Le serveur n'a pas envoyé de vidéo."))
        return "video"

    def _count(self, item, size, clock):
        """Vitesse moyenne sur quelques secondes, et contrôle de la place libre."""
        now = time.time()
        if now - clock[0] >= 2:
            item.speed = (size - clock[1]) / (now - clock[0])
            clock[:] = [now, size]
            self._space(Path(item.path).parent)

    # Enregistrement
    def _record(self, item):
        self._prepare(item)
        hls = urlsplit(item.url).scheme not in ("http", "https", "stalker") or urlsplit(item.url).path.endswith(".m3u8")
        item.done = item.part.stat().st_size if item.part.exists() else 0
        last_data, problem = time.time(), ""
        while time.time() < item.stop and not item.order:
            self._check(item)
            before = item.done
            try:
                if hls:
                    self._vlc_copy(item, item.stop)
                else:
                    hls = self._record_direct(item)
            except sources.SourceError as error:
                if isinstance(error, NoRoom):
                    raise
                problem = str(error)
            if item.done > before:
                last_data = time.time()
            if time.time() >= item.stop or item.order or self.closing:
                break
            if time.time() - last_data > 180:
                raise sources.SourceError(problem or tr("La chaîne ne répond plus."))
            if item.done > before:
                item.cuts += 1
            self._wait(item, 3)
        self._check(item)
        if not item.done:
            raise sources.SourceError(problem or tr("Rien n'a été reçu."))
        self._close_recording(item)

    def _record_direct(self, item) -> bool:
        """Copie le flux tel quel. Renvoie True si c'est en fait une liste HLS."""
        clock = [time.time(), item.done]
        try:
            with sources.connect(sources.plain(item.url), item.allow_bad, self._headers(item)) as response:
                first = response.read(BLOCK)
                if self._look(first) == "hls":
                    return True
                with open(item.part, "ab") as file:
                    block = first
                    while block:
                        file.write(block)
                        item.done += len(block)
                        self._count(item, item.done, clock)
                        if time.time() >= item.stop or item.order or self.closing:
                            break
                        block = response.read(BLOCK)
        except OSError as error:
            if getattr(error, "errno", None) == 28 or isinstance(error, PermissionError):
                raise
            raise sources.explain(error, urlsplit(item.url).hostname or "") from None
        return False

    def _close_recording(self, item, note=""):
        if item.part.exists():
            item.done = item.total = item.part.stat().st_size
            self._set(item, DONE, note)
        else:
            self._set(item, FAILED, note or tr("L'enregistrement a été interrompu avant de commencer."))

    # HLS, RTSP… : VLC reçoit le flux et l'écrit dans un morceau, ajouté ensuite au fichier.
    def _vlc_copy(self, item, until=None):
        from eclatv.player import vlc
        if vlc is None:
            raise sources.SourceError(tr("VLC est nécessaire pour ce type de flux."))
        piece = Path(item.path + ".morceau")
        piece.unlink(missing_ok=True)
        instance = vlc.Instance("--quiet", "--no-sout-all")
        player = instance.media_player_new()
        options = [f":sout=#std{{access=file,mux=ts,dst={quote_vlc(str(piece))}}}", ":network-caching=3000"]
        if item.agent:
            options.append(f":http-user-agent={item.agent}")
        if item.referrer:
            options.append(f":http-referrer={item.referrer}")
        base, clock, moved, ended = item.done, [time.time(), item.done], time.time(), False
        try:
            player.set_media(instance.media_new(sources.plain(item.url), *options))
            player.play()
            while True:
                time.sleep(0.5)
                size = piece.stat().st_size if piece.exists() else 0
                if base + size > item.done:
                    moved = time.time()
                item.done = base + size
                self._count(item, item.done, clock)
                state = player.get_state()
                ended = state == vlc.State.Ended
                if ended or state == vlc.State.Error or time.time() - moved > 30:
                    break
                if (until and time.time() >= until) or item.order or self.closing:
                    break
        finally:
            player.stop()
            player.release()
            instance.release()
            if piece.exists():
                with open(item.part, "ab") as file, open(piece, "rb") as new:
                    shutil.copyfileobj(new, file, 1 << 20)
                piece.unlink()
            item.done = item.part.stat().st_size if item.part.exists() else 0
        if item.done == base:
            raise sources.SourceError(tr("Ce flux ne se lit pas."))
        return ended

    # Téléchargement
    def _download(self, item):
        self._prepare(item)
        failures = 0
        while True:
            self._check(item)
            if item.order == "arret":
                raise Stop
            if self.blocked(item):          # la lecture ou un enregistrement a besoin de la place
                self._set(item, WAITING)
                raise Stop
            before = item.part.stat().st_size if item.part.exists() else 0
            try:
                if self._download_once(item):
                    os.replace(item.part, item.path)
                    item.done = item.total = Path(item.path).stat().st_size
                    self._set(item, DONE)
                    return
                failures = 0 if item.done > before else failures + 1
                problem = tr("Le serveur a coupé avant la fin.")
            except sources.SourceError as error:
                if "place" in str(error) or error.code in (404, 410):
                    raise
                failures, problem = failures + 1, str(error)
            if failures > 4:
                raise sources.SourceError(problem)
            if not item.order and not self.blocked(item):
                self._wait(item, 2 + 3 * failures)

    def _download_once(self, item) -> bool:
        size = item.part.stat().st_size if item.part.exists() else 0
        if item.total and size >= item.total:
            return True
        headers = self._headers(item)
        if size and item.total:             # sans taille connue, le serveur ne sait pas reprendre
            headers["Range"] = f"bytes={size}-"
        try:
            with sources.connect(sources.plain(item.url), item.allow_bad, headers) as response:
                span = re.match(r"bytes (\d+)-\d+/(\d+)", response.headers.get("Content-Range") or "")
                if response.status == 206 and span and int(span.group(1)) == size:
                    item.total = int(span.group(2))
                else:
                    size = 0
                    known = response.headers.get("Content-Length") or ""
                    item.total = int(known) if known.isdigit() else 0
                item.done, clock = size, [time.time(), size]
                block = response.read(BLOCK)
                if not size and self._look(block) == "hls":
                    item.total = 0
                    item.part.unlink(missing_ok=True)
                    item.done = 0
                    return self._vlc_copy(item)
                with open(item.part, "r+b" if size else "wb") as file:
                    file.seek(size)
                    while block:
                        file.write(block)
                        item.done += len(block)
                        self._count(item, item.done, clock)
                        if item.order or self.closing or self.blocked(item):
                            return False
                        limit = self.store.settings["speed_limit"] * 1e6
                        if limit:           # la limite se partage entre les téléchargements
                            active = sum(i.state == ACTIVE and not i.recording for i in self.items)
                            time.sleep(len(block) * max(1, active) / limit)
                        block = response.read(1 << 18)
        except OSError as error:
            if getattr(error, "errno", None) == 28 or isinstance(error, PermissionError):
                raise
            raise sources.explain(error, urlsplit(item.url).hostname or "") from None
        return item.done >= item.total if item.total else True
