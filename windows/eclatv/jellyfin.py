"""Jellyfin : les films et séries que l'utilisateur range lui-même sur son PC ou son serveur."""
from __future__ import annotations

import json
import re
import socket
import threading
import time
from urllib.parse import quote, urlencode, urlsplit

from eclatv import VERSION, sources
from eclatv.i18n import tr
from eclatv.models import Channel, Source

SCHEME, PORT, CALL = "jellyfin", 8096, 7359
PAGE = 500                    # titres par demande
SKIPPED = {"boxsets", "playlists", "music", "livetv", "books", "photos"}
_servers: dict[str, "Server"] = {}
_lock = threading.Lock()


def normalize(address: str) -> str:
    """« 192.168.1.20 » → « http://192.168.1.20:8096 »"""
    typed = address.strip()
    typed = re.sub(r"/web(/.*)?$", "", typed.partition("#")[0].rstrip("/"))      # adresse copiée du navigateur
    address = sources.normalize_server(typed)
    parts = urlsplit(address)
    return f"{address}:{PORT}" if parts.scheme == "http" and not parts.port and not parts.path else address


def link(source_id: str, item: str, container: str = "") -> str:
    """Adresse interne : la clé de connexion n'est ajoutée qu'au moment de lire."""
    ending = re.sub(r"\W", "", (container or "").split(",")[0]).lower() or "mkv"
    return f"{SCHEME}://{source_id}/{quote(str(item), safe='')}.{ending}"


def _seconds(ticks) -> int:
    return int(sources._number(ticks) // 10_000_000)


def date(value) -> int:
    try:
        return int(time.mktime(time.strptime(str(value or "")[:19], "%Y-%m-%dT%H:%M:%S")))
    except (ValueError, OverflowError):
        return 0


class Server:
    def __init__(self, source: Source):
        self.source, self.token, self.user = source, "", ""
        self.lock = threading.RLock()

    def _call(self, path: str, body: dict | None = None, **query):
        parts = ['Client="EclaTV"', 'Device="PC"', f'DeviceId="eclatv-{self.source.id}"', f'Version="{VERSION}"']
        if self.token:
            parts.append(f'Token="{self.token}"')
        headers = {"Authorization": "MediaBrowser " + ", ".join(parts), "Accept": "application/json", "Accept-Encoding": "gzip"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        address = f"{self.source.url}{path}" + (f"?{urlencode(query)}" if query else "")
        with sources.connect(address, self.source.allow_bad_certificate, headers, json.dumps(body).encode() if body is not None else None) as answer:
            try:
                data = answer.read(sources.MAX_BYTES)
            except Exception as error:
                raise sources.explain(error, urlsplit(address).hostname or "") from None
        try:
            return json.loads(sources._decode(sources._unzip(data)))
        except ValueError:
            raise sources.SourceError(tr("Ce serveur ne répond pas comme un serveur Jellyfin.")) from None

    def open(self) -> None:
        with self.lock:
            if self.token:
                return
            try:
                answer = self._call("/Users/AuthenticateByName", {"Username": self.source.username, "Pw": self.source.password})
            except sources.BadCertificate:
                raise
            except sources.SourceError as error:
                if error.code in (400, 401, 403):
                    raise sources.SourceError(tr("Jellyfin refuse cet identifiant ou ce mot de passe."), error.code) from None
                if error.code in (404, 405):
                    raise sources.SourceError(tr("Ce serveur ne répond pas comme un serveur Jellyfin."), error.code) from None
                raise
            user = answer.get("User") if isinstance(answer, dict) else None
            if not isinstance(user, dict) or not answer.get("AccessToken"):
                raise sources.SourceError(tr("Ce serveur ne répond pas comme un serveur Jellyfin."))
            self.token, self.user = str(answer["AccessToken"]), str(user.get("Id") or "")

    def ask(self, path: str, **query):
        self.open()
        used = self.token
        try:
            return self._call(path, **{"userId": self.user, **query})
        except sources.SourceError as error:
            if error.code != 401:
                raise
        with self.lock:                     # l'accès a été retiré dans Jellyfin : une nouvelle connexion, une seule fois
            if self.token == used:
                self.token = ""
        self.open()
        return self._call(path, **{"userId": self.user, **query})

    def libraries(self) -> list[dict]:
        rows = self.ask("/UserViews").get("Items") or []
        return [r for r in rows if isinstance(r, dict) and r.get("Id") and str(r.get("CollectionType") or "").lower() not in SKIPPED]

    def items(self, library: str, kinds: str):
        start = 0
        while True:
            answer = self.ask("/Items", parentId=library, recursive="true", includeItemTypes=kinds, startIndex=start, limit=PAGE,
                              fields="ProviderIds,DateCreated,Width,Height", sortBy="SortName", enableTotalRecordCount="true")
            rows = [r for r in answer.get("Items") or [] if isinstance(r, dict) and r.get("Id")]
            yield from rows
            start += PAGE
            if not rows or start >= int(answer.get("TotalRecordCount") or 0):
                return

    def titles(self) -> list[dict]:
        found, seen = [], set()
        for library in self.libraries():
            for kind, kinds in (("film", "Movie,Video,MusicVideo"), ("serie", "Series")):
                for row in self.items(str(library["Id"]), kinds):
                    if row["Id"] not in seen:         # un même film peut être dans deux bibliothèques
                        seen.add(row["Id"])
                        found.append({**row, "kind": kind, "group": str(library.get("Name") or "Jellyfin")})
        return found

    def picture(self, row: dict, kind: str = "Primary", width: int = 342) -> str:
        tag = (row.get("ImageTags") or {}).get(kind) if kind != "Backdrop" else next(iter(row.get("BackdropImageTags") or []), "")
        return f"{self.source.url}/Items/{quote(str(row['Id']))}/Images/{kind}?maxWidth={width}&quality=90&tag={quote(str(tag))}" if tag else ""

    def item(self, ident: str) -> dict:
        return self.ask(f"/Items/{quote(ident)}")

    def episodes(self, ident: str) -> list[dict]:
        rows = self.ask(f"/Shows/{quote(ident)}/Episodes", fields="Overview").get("Items") or []
        return [r for r in rows if isinstance(r, dict) and r.get("Id") and r.get("LocationType") != "Virtual"]     # « Virtual » : annoncé, pas possédé

    def resolve(self, name: str) -> str:
        self.open()
        ident, _, ending = name.rpartition(".")
        return f"{self.source.url}/Videos/{ident}/stream.{ending}?{urlencode({'static': 'true', 'ApiKey': self.token})}"


def server(source: Source) -> Server:
    with _lock:
        known = _servers.get(source.id)
        mark = lambda s: (s.url, s.username, s.password)
        if not known or mark(known.source) != mark(source):
            known = _servers[source.id] = Server(source)
        return known


def load(source: Source) -> tuple[list[Channel], int]:
    source.url, source.username = normalize(source.url), source.username.strip()
    with _lock:
        _servers.pop(source.id, None)
    own = server(source)
    many = sum(int(own.ask("/Items", parentId=str(l["Id"]), recursive="true", includeItemTypes="Movie,Video,MusicVideo,Series", limit=1,
                           enableTotalRecordCount="true").get("TotalRecordCount") or 0) for l in own.libraries())
    if not many:
        raise sources.SourceError(tr("Jellyfin répond, mais il ne contient encore aucune vidéo. Ajoute une médiathèque dans Jellyfin, puis recommence."))
    source.max_connections = 0              # chez soi, pas de limite
    return [], many


def resolve(find, url: str) -> str:
    parts = urlsplit(url)
    source = find(parts.netloc)
    if not source:
        raise sources.SourceError(tr("Cette source n'existe plus."))
    return server(source).resolve(parts.path.strip("/"))


def discover(wait: float = 1.6) -> list[tuple[str, str]]:
    """Les serveurs Jellyfin de la maison : (nom, adresse). C'est la question prévue par Jellyfin lui-même."""
    found: dict[str, str] = {}
    own = ""
    try:                                    # d'abord sur ce PC : son adresse ne changera pas
        with socket.create_connection(("127.0.0.1", PORT), .3):
            pass
        data = json.loads(sources.fetch(f"http://127.0.0.1:{PORT}/System/Info/Public"))
        own = str(data.get("Id") or "")
        if own:
            found[f"http://127.0.0.1:{PORT}"] = str(data.get("ServerName") or "Jellyfin")
    except (OSError, ValueError, AttributeError, sources.SourceError):
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as call:
            call.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            call.sendto(b"who is JellyfinServer?", ("255.255.255.255", CALL))
            end = time.monotonic() + wait
            while (left := end - time.monotonic()) > 0 and len(found) < 8:
                call.settimeout(left)
                answer = json.loads(call.recv(4096))
                address = str(answer.get("Address") or "")
                if address.startswith(("http://", "https://")) and str(answer.get("Id") or "?") != own:
                    found.setdefault(address.rstrip("/"), str(answer.get("Name") or "Jellyfin"))
    except (OSError, ValueError, AttributeError):
        pass
    return [(name, address) for address, name in found.items()]
