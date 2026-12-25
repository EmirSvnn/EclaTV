"""Portails Stalker (Ministra) : l'abonnement est lié à une adresse MAC au lieu d'un mot de passe."""
from __future__ import annotations

import hashlib
import io
import json
import re
import threading
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlencode, urlsplit

from eclatv import sources
from eclatv.i18n import tr
from eclatv.models import Channel, Source

SCHEME = "stalker"
BOX = "Mozilla/5.0 (QtEmbedded; U; Linux; C) AppleWebKit/533.3 (KHTML, like Gecko) MAG200 stbapp ver: 2 rev: 250 Safari/533.3"
PATHS = ("/portal.php", "/server/load.php", "/stalker_portal/server/load.php", "/c/portal.php")
MAC = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
MOST_PAGES = 160              # une page contient environ 14 titres
LASTS = 20 * 60               # secondes avant de redemander une session
_sessions: dict[str, "Portal"] = {}
_lock = threading.Lock()


def clean_mac(text: str) -> str:
    digits = re.sub(r"[^0-9A-Fa-f]", "", text).upper()
    return ":".join(digits[i:i + 2] for i in range(0, 12, 2)) if len(digits) == 12 else ""


def link(source_id: str, kind: str, cmd: str, series: str = "") -> str:
    """Adresse interne : la vraie n'est donnée par le portail qu'au moment de lire, et ne sert qu'une fois."""
    return f"{SCHEME}://{source_id}/{kind}/{urlsafe_b64encode(cmd.encode()).decode()}/{quote(str(series), safe='')}"


def _text(value) -> str:
    return "" if value is None or isinstance(value, (dict, list)) else str(value).strip()


class Portal:
    def __init__(self, source: Source):
        self.source, self.token, self.at = source, "", 0.0
        self.lock = threading.RLock()
        self.address = source.url if source.url.endswith(".php") else ""

    # --- Session ---
    def _headers(self) -> dict:
        headers = {"User-Agent": BOX, "X-User-Agent": "Model: MAG250; Link: WiFi", "Accept": "*/*",
                   "Cookie": f"mac={quote(self.source.username)}; stb_lang=en; timezone=Europe%2FParis"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _get(self, address: str, **query):
        sink = io.BytesIO()
        sources.download(f"{address}?{urlencode({**query, 'JsHttpRequest': '1-xml'})}", sink,
                         self.source.allow_bad_certificate, self._headers())
        try:
            answer = json.loads(sources._decode(sources._unzip(sink.getvalue())))
        except ValueError:
            return None
        return answer.get("js") if isinstance(answer, dict) else None

    def open(self) -> None:
        with self.lock:
            if self.token and time.time() - self.at < LASTS:
                return
            self.token = ""
            root = urlsplit(self.source.url)
            base = f"{root.scheme}://{root.netloc}"
            tries = [self.address] if self.address else [base + p for p in PATHS]
            problem = None
            for address in tries:
                try:
                    answer = self._get(address, type="stb", action="handshake", token="")
                except sources.BadCertificate:
                    raise
                except sources.SourceError as error:
                    problem = problem or error
                    if not error.code:            # serveur injoignable : inutile d'essayer les autres chemins
                        raise
                    continue
                if isinstance(answer, dict) and answer.get("token"):
                    self.address, self.token, self.at = address, str(answer["token"]), time.time()
                    break
            else:
                raise problem or sources.SourceError(tr("Ce serveur ne répond pas comme un portail Stalker."))
            mac = self.source.username
            serial = hashlib.md5(mac.encode()).hexdigest().upper()[:13]
            device = hashlib.sha256(mac.encode()).hexdigest().upper()
            self.profile = self._get(self.address, type="stb", action="get_profile", hd=1, num_banks=2, stb_type="MAG250",
                                     sn=serial, device_id=device, device_id2=device, auth_second_step=1) or {}
            if isinstance(self.profile, dict) and (str(self.profile.get("status", "0")) == "2" or self.profile.get("block_msg")):
                self.token = ""
                raise sources.SourceError(tr("Le portail refuse cette adresse MAC."))

    def ask(self, **query):
        self.open()
        answer = self._get(self.address, **query)
        if answer is None or answer is False:     # session expirée : une nouvelle, une seule fois
            with self.lock:
                self.at = 0.0
            self.open()
            answer = self._get(self.address, **query)
        return answer

    # --- Contenu ---
    def channels(self) -> list[Channel]:
        genres = self.ask(type="itv", action="get_genres")
        names = {_text(g.get("id")): _text(g.get("title")) for g in genres or [] if isinstance(g, dict)}
        answer = self.ask(type="itv", action="get_all_channels")
        rows = answer.get("data") if isinstance(answer, dict) else answer
        if not isinstance(rows, list):
            raise sources.SourceError(tr("Le portail n'a pas renvoyé la liste des chaînes."))
        found, root = [], urlsplit(self.source.url)
        for row in rows:
            if not isinstance(row, dict) or not (cmd := _text(row.get("cmd"))) or not row.get("id"):
                continue
            logo = _text(row.get("logo"))
            if logo and "://" not in logo:
                logo = f"{root.scheme}://{root.netloc}/stalker_portal/misc/logos/320/{logo}"
            ident = _text(row["id"])
            found.append(Channel(ident, _text(row.get("name")) or tr("Chaîne sans nom"), link(self.source.id, "itv", cmd),
                                 names.get(_text(row.get("tv_genre_id"))) or tr("Sans catégorie"), logo,
                                 f"stalker-{ident}", number=int(sources._number(row.get("number")))))
        return found

    def account(self) -> None:
        answer = self.ask(type="account_info", action="get_main_info")
        text = _text(answer.get("phone") or answer.get("end_date")) if isinstance(answer, dict) else ""
        for form in ("%B %d, %Y, %I:%M %p", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y"):
            try:
                self.source.expires_at = time.mktime(time.strptime(text, form))
                return
            except (ValueError, OverflowError):
                continue

    def guide(self, hours: int = 72) -> dict[str, list[tuple[int, int, str, str]]]:
        """Identifiant de guide → (début, fin, titre, résumé)."""
        answer = self.ask(type="itv", action="get_epg_info", period=hours)
        rows = answer.get("data") if isinstance(answer, dict) else None
        found = {}
        for ident, programmes in (rows.items() if isinstance(rows, dict) else ()):
            own = [(int(sources._number(p.get("start_timestamp"))), int(sources._number(p.get("stop_timestamp"))),
                    _text(p.get("name")), _text(p.get("descr"))) for p in programmes or [] if isinstance(p, dict)]
            found[f"stalker-{ident}"] = [p for p in own if p[1] > p[0] > 0]
        return found

    def titles(self) -> list[dict]:
        """Films et séries, les plus récents d'abord. Le portail les donne page par page : il faut s'arrêter un jour."""
        rows = []
        for kind, name in (("film", "vod"), ("serie", "series")):
            groups = self.ask(type=name, action="get_categories")
            names = {_text(g.get("id")): _text(g.get("title")) for g in groups or [] if isinstance(g, dict)}

            def page(number, name=name):
                answer = self.ask(type=name, action="get_ordered_list", category="*", genre="*", sortby="added", p=number)
                return answer if isinstance(answer, dict) else {}
            first = page(1)
            size = int(sources._number(first.get("max_page_items"))) or 14
            pages = min(MOST_PAGES, -(-int(sources._number(first.get("total_items"))) // size))
            with ThreadPoolExecutor(3) as pool:
                answers = [first, *pool.map(page, range(2, pages + 1))]
            for answer in answers:
                rows += [{**r, "kind": kind, "group": names.get(_text(r.get("category_id")), "")}
                         for r in answer.get("data") or [] if isinstance(r, dict) and r.get("id")]
        return rows

    def seasons(self, title_id: str, kind: str = "series") -> list[dict]:
        answer = self.ask(type=kind, action="get_ordered_list", movie_id=title_id, season_id=0, episode_id=0, p=1)
        return [r for r in (answer.get("data") if isinstance(answer, dict) else None) or [] if isinstance(r, dict)]

    def resolve(self, kind: str, cmd: str, series: str) -> str:
        """L'adresse à lire, valable quelques instants."""
        answer = self.ask(type=kind, action="create_link", cmd=cmd, series=series, forced_storage="undefined", disable_ad=0, download=0)
        found = _text(answer.get("cmd")) if isinstance(answer, dict) else ""
        found = found.split()[-1] if found else ""
        if "://" not in found or "/localhost/" in found:      # certains portails donnent déjà la vraie adresse
            found = cmd.split()[-1] if cmd else ""
        if not found.startswith(("http://", "https://", "rtmp://", "rtsp://", "udp://", "rtp://")) or "/localhost/" in found:
            raise sources.SourceError(tr("Le portail n'a pas donné d'adresse pour cette vidéo."))
        return found


def portal(source: Source) -> Portal:
    with _lock:
        known = _sessions.get(source.id)
        if not known or (known.source.url, known.source.username) != (source.url, source.username):
            known = _sessions[source.id] = Portal(source)
        return known


def load(source: Source) -> list[Channel]:
    source.username = clean_mac(source.username)
    if not MAC.match(source.username):
        raise sources.SourceError(tr("L'adresse MAC doit ressembler à 00:1A:79:12:34:56."))
    source.url = source.url.strip().rstrip("/")
    if "://" not in source.url:
        source.url = f"http://{source.url}"
    if source.url.endswith("/c"):
        source.url = source.url[:-2]
    if not urlsplit(source.url).hostname:
        raise sources.SourceError(tr("L'adresse du serveur est mal écrite."))
    with _lock:
        _sessions.pop(source.id, None)
    own = portal(source)
    channels = own.channels()
    try:
        own.account()
    except sources.SourceError:
        pass
    source.max_connections = 1            # une adresse MAC vaut un seul appareil
    return channels


def resolver(find):
    """« find » donne la source d'après son numéro. Le résultat change une adresse interne en vraie adresse."""
    def resolve(url: str) -> str:
        if url.startswith("jellyfin://"):
            from eclatv import jellyfin
            return jellyfin.resolve(find, url)
        if not url.startswith(f"{SCHEME}://"):
            return url
        parts = urlsplit(url)
        # urlsplit met l'hôte en minuscules : les numéros de source le sont déjà.
        source = find(parts.netloc)
        pieces = parts.path.split("/")
        if not source or len(pieces) < 4:
            raise sources.SourceError(tr("Cette source n'existe plus."))
        return portal(source).resolve(pieces[1], urlsafe_b64decode(pieces[2]).decode(), pieces[3])
    return resolve
