"""Pause et retour en arrière dans le direct.

EclaTV reçoit la chaîne, la garde sur le disque et la redonne à VLC par une adresse de ce PC (127.0.0.1).
L'abonnement ne voit donc qu'une seule connexion, même quand on regarde avec du retard.
"""
from __future__ import annotations

import http.server
import os
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
from bisect import bisect_right
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from eclatv import APP_NAME, sources

PIECE = 16 * 1024 * 1024       # taille d'un morceau sur le disque
MOST = 8 * 1024 ** 3           # jamais plus de 8 Go
SPARE = 3 * 1024 ** 3          # place toujours laissée libre
BLOCK = 64 * 1024
LATE = 6                       # en dessous, on considère que l'on est au direct


def buffer_folder() -> Path:
    base = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else None
    return (Path(base) / APP_NAME if base else Path(tempfile.gettempdir()) / f"{APP_NAME}-{os.getuid()}") / "direct"


class Tape:
    """Une chaîne en cours de réception, en morceaux de fichiers dont les plus anciens sont effacés."""

    def __init__(self, folder: Path, address, headers: dict, allow_bad: bool, seconds: int):
        self.folder, self.address, self.headers, self.allow_bad = folder, address, headers, allow_bad
        self.seconds = seconds
        self.changed = threading.Condition()
        self.first = self.size = 0             # premier octet encore gardé, et nombre d'octets reçus
        self.marks: list[tuple[float, int]] = []      # (heure, octet reçu à cette heure)
        self.closed = self.ended = False
        self.response = None
        self.file = None
        self.name = secrets.token_hex(4)
        self.thread = None

    # --- Réception ---
    def begin(self) -> bool:
        """Ouvre la chaîne. False si ce n'est pas un flux que l'on peut garder tel quel."""
        self.response = sources.connect(self.address(), self.allow_bad, self.headers)
        first = self.response.read(BLOCK)
        # Un flux TS commence chaque paquet de 188 octets par la lettre G.
        start = next((i for i in range(188) if first[i:i + 1] == b"G" and first[i + 188:i + 189] == b"G"
                      and first[i + 376:i + 377] == b"G"), -1)
        if start < 0 or self.closed:
            self.response.close()
            return False
        self.folder.mkdir(parents=True, exist_ok=True)
        self._write(first[start:])
        self.thread = threading.Thread(target=self._receive, daemon=True, name="direct")
        self.thread.start()
        return True

    def _receive(self):
        silent = time.monotonic()
        try:
            while not self.closed:
                try:
                    if self.response is None:
                        self.response = sources.connect(self.address(), self.allow_bad, self.headers)
                    block = self.response.read1(BLOCK)
                except Exception:
                    block = b""
                if self.closed:
                    break
                if block:
                    self._write(block)
                    silent = time.monotonic()
                    continue
                if self.response is not None:
                    self.response.close()
                    self.response = None
                if time.monotonic() - silent > 40:
                    break
                time.sleep(1)
        except OSError:            # disque plein ou retiré
            pass
        with self.changed:
            self.ended = True
            self.changed.notify_all()
        if self.response is not None:
            self.response.close()
        if self.closed:
            self._erase()          # si la fermeture n'a pas pu attendre

    def _path(self, number: int) -> Path:
        return self.folder / f"{self.name}-{number}.ts"

    def _write(self, block: bytes):
        while block:
            room = PIECE - self.size % PIECE
            part, block = block[:room], block[room:]
            if self.size % PIECE == 0:
                if self.file:
                    self.file.close()
                self._forget()
                self.file = open(self._path(self.size // PIECE), "wb", buffering=0)
            self.file.write(part)
            now = time.time()
            with self.changed:
                self.size += len(part)
                if not self.marks or now - self.marks[-1][0] >= 0.5:
                    self.marks.append((now, self.size - len(part)))
                self.changed.notify_all()

    def _forget(self):
        """Efface les morceaux trop anciens."""
        limit = min(MOST, max(4 * PIECE, shutil.disk_usage(self.folder).free - SPARE + self.size - self.first))
        oldest = self.at(time.time() - self.seconds)
        keep = max(oldest, self.size - limit) // PIECE
        for number in range(self.first // PIECE, keep):
            try:
                self._path(number).unlink(missing_ok=True)
            except OSError:        # Windows : ce morceau est encore lu, il partira la prochaine fois
                return
            with self.changed:
                self.first = (number + 1) * PIECE
                while len(self.marks) > 1 and self.marks[1][1] <= self.first:
                    self.marks.pop(0)

    # --- Heures et octets ---
    def at(self, moment: float) -> int:
        """L'octet reçu à cette heure."""
        with self.changed:
            place = bisect_right(self.marks, (moment, 1 << 62)) - 1
            return max(self.first, self.marks[max(0, place)][1]) if self.marks else 0

    def begun(self) -> float:
        with self.changed:
            return self.marks[0][0] if self.marks else time.time()

    def latest(self) -> float:
        with self.changed:
            return self.marks[-1][0] if self.marks else time.time()

    # --- Lecture ---
    def read(self, place: int, wait: float = 20) -> tuple[int, bytes]:
        """(nouvelle place, octets). Attend la suite ; rien ne vient : le flux est fini."""
        end = time.monotonic() + wait
        while True:
            with self.changed:
                while place >= self.size and not self.ended and not self.closed:
                    if not self.changed.wait(min(1, max(0, end - time.monotonic()))) and time.monotonic() >= end:
                        return place, b""
                if self.closed or place >= self.size:
                    return place, b""
                if place < self.first:         # effacé pendant une très longue pause : on reprend au plus ancien
                    place = self.first
                size = min(BLOCK * 4, self.size - place, PIECE - place % PIECE)
            try:
                with open(self._path(place // PIECE), "rb") as file:
                    file.seek(place % PIECE)
                    block = file.read(size)
            except FileNotFoundError:      # effacé entre-temps : on passe au morceau suivant
                place = (place // PIECE + 1) * PIECE
                continue
            if block:
                return place + len(block), block

    def close(self):
        with self.changed:
            self.closed = True
            self.changed.notify_all()
        try:                       # réveille la réception, qui attend peut-être la suite du flux
            self.response.fp.raw._sock.shutdown(socket.SHUT_RDWR)
        except (AttributeError, OSError):
            pass
        if self.thread:
            self.thread.join(3)    # la connexion doit être rendue avant d'ouvrir la chaîne suivante
        self._erase()

    def _erase(self):
        if self.file:
            self.file.close()
        for path in self.folder.glob(f"{self.name}-*.ts"):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


class Relay:
    """Le petit serveur local. Il n'écoute que ce PC, et chaque chaîne a une adresse impossible à deviner."""

    def __init__(self, folder: Path | None = None):
        self.folder = folder or buffer_folder()
        self.seconds = 0               # 0 : fonction coupée
        self.allow_bad = False
        self.tape: Tape | None = None
        self.server = None
        self.path = ""
        self.base = 0.0                # heure du direct au début de la lecture en cours
        self.want = 0.0                # heure demandée pour la prochaine ouverture, 0 pour le direct
        self.source = ""
        self.sweep()

    def sweep(self):
        """Restes d'une fermeture brutale."""
        if self.folder.is_dir():
            for path in self.folder.glob("*.ts"):
                try:
                    path.unlink()
                except OSError:
                    pass

    def _serve(self):
        relay = self

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                tape, parts = relay.tape, urlsplit(self.path)
                if not tape or parts.path != relay.path:
                    return self.send_error(404)
                self.connection.settimeout(None)
                self.send_response(200)
                self.send_header("Content-Type", "video/mp2t")
                self.send_header("Connection", "close")
                self.end_headers()
                place = int(parse_qs(parts.query).get("place", ["0"])[0])
                try:
                    while relay.tape is tape:
                        place, block = tape.read(place)
                        if not block:
                            break
                        self.wfile.write(block)
                except OSError:
                    pass
                self.close_connection = True

            def log_message(self, *_):
                pass

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *_):
                pass
        self.server = Server(("127.0.0.1", 0), Answer)
        threading.Thread(target=self.server.serve_forever, daemon=True, name="relais").start()

    def open(self, channel, find) -> str:
        """L'adresse à donner à VLC : celle de ce relais, ou la vraie si la chaîne ne peut pas être gardée."""
        want, self.want = self.want, 0.0
        tape = self.tape
        if tape and self.source == channel.url and want and not tape.closed:
            place = tape.at(want)
            self.base = max(want, tape.begun())
        else:
            self.close()
            address = find(channel.url)
            if not self.seconds or urlsplit(address).scheme not in ("http", "https") \
                    or urlsplit(address).path.lower().endswith((".m3u8", ".mpd", ".m3u")):
                return address
            headers = {k: v for k, v in (("User-Agent", channel.user_agent), ("Referer", channel.referrer)) if v}
            tried = [address]          # l'adresse d'un portail ne sert qu'une fois : la suivante sera redemandée
            tape = Tape(self.folder, lambda: tried.pop() if tried else find(channel.url), headers, self.allow_bad, self.seconds)
            try:
                if not tape.begin():
                    return find(channel.url)
            except (sources.SourceError, OSError):
                tape.closed = True
                tape._erase()
                return find(channel.url)
            if not self.server:
                self._serve()
            self.path = f"/{secrets.token_urlsafe(12)}"
            self.tape, self.source, place = tape, channel.url, 0
            self.base = time.time()
        return f"http://127.0.0.1:{self.server.server_port}{self.path}?place={place}"

    def span(self) -> tuple[float, float] | None:
        """(heure la plus ancienne, direct), si la chaîne en cours est gardée."""
        tape = self.tape
        return (tape.begun(), tape.latest()) if tape and not tape.closed else None

    def close(self):
        tape, self.tape, self.source = self.tape, None, ""
        if tape:
            tape.close()

    def shut(self):
        self.close()
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
