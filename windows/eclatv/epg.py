"""Guide des programmes : lecture des fichiers XMLTV et base locale."""
from __future__ import annotations

import calendar
import gzip
import json
import re
import sqlite3
import tempfile
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree

from eclatv.i18n import tr
from eclatv import i18n, mix, sources
from eclatv.models import Channel, Source, fold

DAY = 86400
KEEP_PAST, KEEP_FUTURE = 14 * DAY, 8 * DAY
MAX_UNPACKED = 3 * 1024 ** 3


@dataclass(slots=True, frozen=True)
class Programme:
    start: int
    stop: int
    title: str
    text: str = ""


def parse_time(value: str) -> int:
    """« 20261224213000 +0100 » → secondes depuis 1970."""
    digits, _, zone = value.strip().partition(" ")
    digits = digits.ljust(14, "0")
    moment = calendar.timegm((int(digits[:4]), int(digits[4:6]), int(digits[6:8]),
                              int(digits[8:10]), int(digits[10:12]), int(digits[12:14])))
    zone = zone.strip()
    if len(zone) == 5 and zone[0] in "+-" and zone[1:].isdigit():
        shift = int(zone[1:3]) * 3600 + int(zone[3:5]) * 60
        moment -= shift if zone[0] == "+" else -shift
    return moment


class _Limited:
    """Arrête un fichier compressé piégé, minuscule sur le réseau et immense une fois ouvert."""

    def __init__(self, file):
        self.file, self.left = file, MAX_UNPACKED

    def read(self, size=65536):
        data = self.file.read(size)
        self.left -= len(data)
        if self.left < 0:
            raise sources.SourceError(tr("Le guide est trop gros."))
        return data


PORTAL = "portail"               # le guide d'un portail Stalker se demande autrement
# Les guides publics changent parfois d'adresse : on en essaie plusieurs, et un absent ne gêne pas.
BACKUP = ("https://epgshare01.online/epgshare01/epg_ripper_{share}.xml.gz", "https://epg.pw/xmltv/epg_{code}.xml.gz",
          "https://iptv-epg.org/files/epg-{low}.xml")
SHARES = {"GB": "UK1", "US": "US2", "CA": "CA2"}
BY_LANGUAGE = {"fr": "FR", "en": "GB", "tr": "TR"}
PREFIX = re.compile(r"^\s*(?:[|\[(]\s*)?[A-Z]{2,3}\s*[|\])]?\s*[:|\-•▎┃ ]\s*(?=\S)")


def backup_country(choice: str) -> str:
    return BY_LANGUAGE.get(i18n.language, "") if choice == "auto" else choice


def backup_addresses(country: str) -> list[str]:
    return [a.format(share=SHARES.get(country, f"{country}1"), code=country, low=country.lower()) for a in BACKUP]


def simple(name: str) -> str:
    """« FR| TF1 FHD » et « TF1.fr » donnent tous deux « tf1 »."""
    from eclatv.qualities import base_name
    found = PREFIX.match(name)
    if found and not found.group().strip()[-1:].isalpha():       # « TV Breizh » n'est pas un préfixe de pays
        name = name[found.end():]
    name = re.sub(r"\.[a-z]{2}$", "", name.strip())
    return re.sub(r"[^a-z0-9+]", "", fold(base_name(name)))


def guide_addresses(source: Source) -> list[str]:
    if source.guide_url:
        return [source.guide_url]
    if source.kind == "stalker":
        return [PORTAL]
    if source.kind == "jellyfin":
        return []
    if source.kind == "xtream":
        query = urlencode({"username": source.username, "password": source.password})
        return [f"{source.url}/xmltv.php?{query}"]
    return [a.strip() for a in source.guide_auto.split(",") if a.strip()][:4]


class Guide:
    def __init__(self, path: Path):
        self.path = path
        self.db = self._open()
        self.ids: set[str] = set()
        self.names: dict[str, str] = {}
        self.source_id = ""

    def _open(self) -> sqlite3.Connection:
        try:
            return self._connect()
        except sqlite3.DatabaseError:      # base abîmée : le guide se retélécharge
            for suffix in ("", "-wal", "-shm"):
                Path(f"{self.path}{suffix}").unlink(missing_ok=True)
            return self._connect()

    def _connect(self, writing=False) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30 if writing else 2)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS channels(source TEXT, epg TEXT, name TEXT);
                CREATE TABLE IF NOT EXISTS programmes(source TEXT, epg TEXT, start INTEGER,
                    stop INTEGER, title TEXT, text TEXT);
                CREATE INDEX IF NOT EXISTS by_channel ON programmes(source, epg, start);
                CREATE INDEX IF NOT EXISTS by_time ON programmes(source, start);""")
        except sqlite3.DatabaseError:
            db.close()                     # sinon Windows refuse d'effacer le fichier
            raise
        return db

    # --- Mise à jour (dans un fil à part, avec sa propre connexion) ---
    def update(self, source: Source, channels: list[Channel], backup: str = "") -> int:
        """« backup » : pays dont les guides publics complètent les chaînes sans programme."""
        addresses = guide_addresses(source)
        if not addresses and not backup:
            raise sources.SourceError(tr("Cette source n'annonce aucun guide. Tu peux donner le lien "
                                      "d'un guide XMLTV dans les Réglages."))
        ids = {c.epg_id.lower() for c in channels if c.epg_id}
        names = {fold(c.source_name or c.name) for c in channels}
        own = lambda ident, labels, _raw: (ident, labels or {""}) if ident in ids or labels & names else None
        error = None
        db = self._connect(writing=True)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM programmes WHERE source=?", (source.id,))
                db.execute("DELETE FROM channels WHERE source=?", (source.id,))
                total = 0
                for address in addresses:
                    try:
                        total += self._portal(db, source) if address == PORTAL else \
                            self._import(db, source, address, ids, own)
                    except sources.SourceError as caught:
                        error = caught
                if backup:
                    total += self._complete(db, source, channels, backup)
                if not total:              # l'ancien guide reste : la transaction est annulée
                    raise error or sources.SourceError(
                        tr("Le guide reçu ne contient aucune de tes chaînes."))
            return total
        finally:
            db.close()

    @staticmethod
    def _portal(db, source) -> int:
        from eclatv import stalker
        rows = stalker.portal(source).guide()
        db.executemany("INSERT INTO channels VALUES(?,?,?)", [(source.id, ident, "") for ident, own in rows.items() if own])
        db.executemany("INSERT INTO programmes VALUES(?,?,?,?,?,?)",
                       [(source.id, ident, start, stop, title or tr("Sans titre"), text[:3000])
                        for ident, own in rows.items() for start, stop, title, text in own])
        return sum(len(own) for own in rows.values())

    def _complete(self, db, source, channels, country) -> int:
        """Les chaînes restées sans programme cherchent leur nom dans d'autres guides publics."""
        # Une chaîne annoncée sans aucune émission ne doit pas cacher celle d'un autre guide.
        db.execute("DELETE FROM channels WHERE source=? AND epg NOT IN (SELECT DISTINCT epg FROM programmes WHERE source=?)",
                   (source.id, source.id))
        rows = db.execute("SELECT epg, name FROM channels WHERE source=?", (source.id,)).fetchall()
        ids, names = {r[0] for r in rows}, {r[1] for r in rows if r[1]}
        missing: dict[str, set[str]] = {}          # nom simplifié → noms donnés par la source
        for channel in channels:
            name = fold(channel.source_name or channel.name)
            if channel.epg_id.lower() not in ids and name not in names and (short := simple(channel.source_name or channel.name)):
                missing.setdefault(short, set()).add(name)
        total = 0
        for number, address in enumerate(backup_addresses(country)):
            if not missing:
                break
            taken = set()

            def choose(ident, labels, raw, number=number, taken=taken):
                found = {s for s in (simple(text) for text in raw) if s in missing and s not in taken}
                if not found:
                    return None
                taken.update(found)
                return f"+{number}:{ident}", {name for s in found for name in missing[s]}
            try:
                total += self._import(db, source, address, set(), choose)
            except sources.SourceError:
                continue                           # un guide de secours absent n'est pas une panne
            kept = {r[0] for r in db.execute("SELECT DISTINCT epg FROM programmes WHERE source=? AND epg LIKE ?",
                                             (source.id, f"+{number}:%"))}
            for epg, name in db.execute("SELECT epg, name FROM channels WHERE source=? AND epg LIKE ?",
                                        (source.id, f"+{number}:%")).fetchall():
                if epg in kept:
                    for short in [s for s, own in missing.items() if name in own]:
                        del missing[short]
                else:
                    db.execute("DELETE FROM channels WHERE source=? AND epg=?", (source.id, epg))
        return total

    def _import(self, db, source, address, ids, choose) -> int:
        with tempfile.TemporaryFile() as file:
            if "://" in address:
                # L'exception de certificat ne vaut que pour le serveur de la source.
                same = urlsplit(address).hostname == urlsplit(source.url).hostname
                sources.download(address, file, source.allow_bad_certificate and same)
                file.seek(0)
                return self._parse(db, source.id, file, ids, choose)
            try:
                with open(address, "rb") as local:
                    return self._parse(db, source.id, local, ids, choose)
            except OSError:
                raise sources.SourceError(tr("Le fichier du guide ne peut pas être lu.")) from None

    def _parse(self, db, source_id, file, ids, choose) -> int:
        packed = file.read(2) == b"\x1f\x8b"
        file.seek(0)
        stream = _Limited(gzip.GzipFile(fileobj=file) if packed else file)
        now = time.time()
        oldest, latest = now - KEEP_PAST, now + KEEP_FUTURE
        wanted, rows, total = {i: i for i in ids}, [], 0

        def flush():
            # Un seul appel par paquet : ligne par ligne, l'interface et ce fil se gêneraient.
            db.execute("""INSERT INTO programmes SELECT json_extract(value,'$[0]'), json_extract(value,'$[1]'), json_extract(value,'$[2]'), json_extract(value,'$[3]'),
                          json_extract(value,'$[4]'), json_extract(value,'$[5]') FROM json_each(?)""", (json.dumps(rows),))
            rows.clear()
        try:
            events = ElementTree.iterparse(stream, events=("start", "end"))
            _, root = next(events)
            for event, node in events:
                if event == "start":
                    continue
                if node.tag == "channel":
                    ident = (node.get("id") or "").lower()
                    raw = [n.text for n in node.findall("display-name") if n.text]
                    labels = {fold(text) for text in raw}
                    if ident and (chosen := choose(ident, labels, raw)):
                        wanted[ident] = chosen[0]
                        db.executemany("INSERT INTO channels VALUES(?,?,?)",
                                       [(source_id, chosen[0], label) for label in chosen[1]])
                    root.clear()
                elif node.tag == "programme":
                    ident = (node.get("channel") or "").lower()
                    if ident in wanted:
                        try:
                            start = parse_time(node.get("start") or "")
                            stop = parse_time(node.get("stop")) if node.get("stop") else start + 3600
                        except (ValueError, IndexError):
                            start = stop = 0
                        if stop > start and stop > oldest and start < latest:
                            sub = (node.findtext("sub-title") or "").strip()
                            text = (node.findtext("desc") or "").strip()
                            rows.append((source_id, wanted[ident], start, stop,
                                         (node.findtext("title") or tr("Sans titre")).strip(),
                                         "\n".join(t for t in (sub, text) if t)[:3000]))
                            total += 1
                            if len(rows) >= 2000:
                                flush()
                    root.clear()
        except (ElementTree.ParseError, OSError, EOFError, zlib.error, StopIteration):
            if not total:
                raise sources.SourceError(tr("Le guide reçu n'est pas un fichier XMLTV lisible.")) from None
            # Guide coupé en route : ce qui a été lu reste utile.
        flush()
        return total

    # --- Lecture (fil de l'interface) ---
    def use(self, source_id: str, others=()) -> None:
        """« others » : sources mélangées. Leurs identifiants commencent par « source~ »."""
        self.source_id, self.others, self.names, self.ids = source_id, tuple(others), {}, set()
        for source in (source_id, *self.others):
            head = "" if source == source_id else source + mix.SEP
            for epg, name in self.db.execute("SELECT epg, name FROM channels WHERE source=?", (source,)):
                self.ids.add(head + epg)
                if name:
                    self.names[head + name] = head + epg

    others: tuple = ()

    def ident(self, channel: Channel) -> str:
        other = mix.of(channel.id) if self.others else ""
        head = other + mix.SEP if other else ""
        own = channel.epg_id.lower()
        return head + own if own and head + own in self.ids else self.names.get(head + fold(channel.source_name or channel.name), own and head + own)

    def on_air(self, moment: float) -> dict[str, Programme]:
        found = {}
        for source in (self.source_id, *self.others):
            head = "" if source == self.source_id else source + mix.SEP
            rows = self.db.execute(
                "SELECT epg, start, stop, title, text FROM programmes "
                "WHERE source=? AND start>? AND start<=? AND stop>? ORDER BY start",
                (source, moment - DAY, moment, moment))
            found.update((head + r[0], Programme(*r[1:])) for r in rows)
        return found

    def between(self, ident: str, start: float, stop: float) -> list[Programme]:
        if not ident:
            return []
        source = self.source_id
        if self.others and ident.partition(mix.SEP)[0] in self.others:
            source, _, ident = ident.partition(mix.SEP)
        rows = self.db.execute(
            "SELECT start, stop, title, text FROM programmes "
            "WHERE source=? AND epg=? AND start<? AND start>? AND stop>? ORDER BY start",
            (source, ident, stop, start - DAY, start))
        return [Programme(*r) for r in rows]

    def forget(self, source_id: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM programmes WHERE source=?", (source_id,))
            self.db.execute("DELETE FROM channels WHERE source=?", (source_id,))

    def close(self) -> None:
        self.db.close()
