"""Lecture des sources : listes M3U et serveurs Xtream."""
from __future__ import annotations

import calendar
import gzip
import hashlib
import io
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from functools import lru_cache
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from eclatv.i18n import tr
from eclatv import USER_AGENT
from eclatv.models import Channel, Source

MAX_BYTES = 300 * 1024 * 1024
TIMEOUT = 30
# Une liste venue d'Internet ne doit pas pouvoir faire ouvrir un fichier local.
STREAM_SCHEMES = {"http", "https", "rtsp", "rtmp", "rtmps", "rtp", "udp", "mms"}
ATTRIBUTE = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')


class SourceError(Exception):
    """Erreur à montrer telle quelle. Ne contient jamais d'identifiant."""

    def __init__(self, text: str, code: int = 0):
        super().__init__(text)
        self.code = code          # code HTTP, s'il y en a un


class BadCertificate(SourceError):
    pass


# --- Réseau ---------------------------------------------------------------

@lru_cache(2)
def _context(allow_bad_certificate: bool) -> ssl.SSLContext:
    context = ssl.create_default_context()
    if allow_bad_certificate:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


def _unzip(data: bytes) -> bytes:
    if data[:2] != b"\x1f\x8b":
        return data
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as packed:
            out = packed.read(MAX_BYTES + 1)
    except (OSError, EOFError, zlib.error) as error:
        raise SourceError(tr("La réponse compressée du serveur est abîmée.")) from error
    if len(out) > MAX_BYTES:
        raise SourceError(tr("La liste est trop grosse (plus de 300 Mo)."))
    return out


def explain(error: Exception, host: str) -> SourceError:
    """Traduit une erreur réseau en message clair, sans adresse ni identifiant."""
    if isinstance(error, SourceError):
        return error
    if isinstance(error, urllib.error.HTTPError):
        if error.code in (401, 403):
            return SourceError(tr("Le serveur refuse l'accès (code {0}). Vérifie tes identifiants.").format(error.code), error.code)
        return SourceError(tr("Le serveur a répondu par une erreur (code {0}).").format(error.code), error.code)
    reason = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(reason, ssl.SSLCertVerificationError):
        return BadCertificate(tr("Le certificat de sécurité de {0} n'est pas valide.").format(host))
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return SourceError(tr("Le serveur met trop de temps à répondre."))
    if isinstance(reason, socket.gaierror):
        return SourceError(tr("Serveur introuvable : {0}.").format(host))
    if isinstance(error, urllib.error.URLError):
        return SourceError(tr("Connexion impossible à {0}.").format(host))
    # http.client peut citer l'adresse complète, donc le mot de passe : on ne la montre pas.
    return SourceError(tr("La connexion a été interrompue, ou l'adresse est mal écrite."))


def connect(url: str, allow_bad_certificate: bool = False, headers: dict[str, str] | None = None,
            data: bytes | None = None):
    """Ouvre l'adresse et renvoie la réponse, à fermer par l'appelant."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SourceError(tr("L'adresse doit commencer par http:// ou https://."))
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=_context(allow_bad_certificate)))
    try:
        return opener.open(urllib.request.Request(
            url, data, headers={"User-Agent": USER_AGENT, **(headers or {})}), timeout=TIMEOUT)
    except Exception as error:
        raise explain(error, parts.hostname) from None


def download(url: str, sink, allow_bad_certificate: bool = False,
             headers: dict[str, str] | None = None) -> None:
    """Écrit la réponse dans « sink ». Toute erreur devient un message sans identifiant."""
    size = 0
    with connect(url, allow_bad_certificate, {"Accept-Encoding": "gzip", **(headers or {})}) as response:
        try:
            while block := response.read(1 << 18):
                size += len(block)
                if size > MAX_BYTES:
                    raise SourceError(tr("Le fichier est trop gros (plus de 300 Mo)."))
                sink.write(block)
        except Exception as error:
            raise explain(error, urlsplit(url).hostname or "") from None


def fetch(url: str, allow_bad_certificate: bool = False) -> bytes:
    sink = io.BytesIO()
    download(url, sink, allow_bad_certificate)
    return _unzip(sink.getvalue())


def plain(url: str) -> str:
    """Change une adresse interne en vraie adresse. Remplacé au démarrage par stalker.resolver."""
    return url


# --- M3U ------------------------------------------------------------------

def _split_title(line: str) -> str:
    """Le titre suit la première virgule placée hors des guillemets."""
    quoted = False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == "," and not quoted:
            return line[index + 1:].strip()
    return line.rsplit(",", 1)[-1].strip() if "," in line else ""


def _is_vod(url: str) -> bool:
    path = urlsplit(url).path.lower()
    return ("/movie/" in path or "/series/" in path
            or path.endswith((".mp4", ".mkv", ".avi", ".mov")))


def m3u_header(text: str) -> dict[str, str]:
    for line in text.lstrip("\ufeff \r\n").splitlines()[:5]:
        if line.startswith("#EXTM3U"):
            return {k.lower(): v.strip() for k, v in ATTRIBUTE.findall(line)}
    return {}


def _catchup(info: dict[str, str], header: dict[str, str]) -> tuple[float, str, str]:
    """Jours, méthode et modèle d'adresse du replay, d'après les attributs M3U."""
    pick = lambda *names: next((d[n] for d in (info, header) for n in names if d.get(n)), "")
    kind = pick("catchup", "catchup-type").lower()
    days = _number(pick("catchup-days", "tvg-rec", "timeshift", "catchup-time"))
    template = pick("catchup-source")
    if not kind and not (days and template):
        return 0, "", ""
    if kind in ("0", "none", "disabled"):
        return 0, "", ""
    return min(days or 1, 30), kind or "default", template


def parse_m3u(text: str, vod: list | None = None) -> tuple[list[Channel], int]:
    """Renvoie les chaînes en direct et le nombre de films et d'épisodes.

    « vod » reçoit ces derniers, sous la forme (nom, adresse, catégorie, affiche)."""
    if "#EXTINF" not in text and not text.lstrip("\ufeff \r\n").startswith("#EXTM3U"):
        raise SourceError(tr("Ce n'est pas une liste M3U."))
    header = m3u_header(text)
    channels: list[Channel] = []
    seen: dict[str, int] = {}
    skipped = 0
    info: dict[str, str] = {}
    title = group = agent = referrer = ""
    for raw in text.splitlines():
        line = raw.strip().lstrip("\ufeff")
        if not line:
            continue
        if line.startswith("#EXTINF"):
            info = {k.lower(): v.strip() for k, v in ATTRIBUTE.findall(line)}
            title, group, agent, referrer = _split_title(line), "", "", ""
        elif line.startswith("#EXTGRP:"):
            group = line[8:].strip()
        elif line.startswith("#EXTVLCOPT:"):
            key, _, value = line[11:].partition("=")
            if key.strip() == "http-user-agent":
                agent = value.strip()
            elif key.strip() in ("http-referrer", "http-referer"):
                referrer = value.strip()
        elif not line.startswith("#"):
            url, _, extra = line.partition("|")
            for key, value in parse_qsl(extra):
                if key.lower() == "user-agent":
                    agent = value
                elif key.lower() in ("referer", "referrer"):
                    referrer = value
            if urlsplit(url).scheme.lower() in STREAM_SCHEMES:
                if _is_vod(url):
                    skipped += 1
                    if vod is not None:
                        vod.append((title or info.get("tvg-name") or tr("Sans titre"), url,
                                    info.get("group-title") or group or tr("Sans catégorie"),
                                    info.get("tvg-logo", "")))
                else:
                    name = title or info.get("tvg-name") or tr("Chaîne sans nom")
                    epg = info.get("tvg-id", "")
                    category = info.get("group-title") or group or tr("Sans catégorie")
                    # L'adresse peut changer à chaque mise à jour : on ne s'y fie pas.
                    base = hashlib.sha1(f"{name}\0{epg}\0{category}".encode()).hexdigest()[:16]
                    seen[base] = seen.get(base, 0) + 1
                    ident = base if seen[base] == 1 else f"{base}-{seen[base]}"
                    channels.append(Channel(ident, name, url, category,
                                            info.get("tvg-logo", ""), epg, agent, referrer,
                                            *_catchup(info, header), number=int(_number(info.get("tvg-chno")))))
            info, title, group, agent, referrer = {}, "", "", "", ""
    return channels, skipped


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


# --- Xtream ---------------------------------------------------------------

def normalize_server(address: str) -> str:
    address = address.strip()
    if "://" not in address:
        address = "http://" + address
    try:
        parts = urlsplit(address)
        port = parts.port
    except ValueError:
        raise SourceError(tr("L'adresse du serveur est mal écrite.")) from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SourceError(tr("L'adresse du serveur est mal écrite."))
    path = re.sub(r"/(player_api|get|xmltv)\.php$", "", parts.path).rstrip("/")
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    return f"{parts.scheme}://{host}{f':{port}' if port else ''}{path}"


def _number(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _xtream_call(source: Source, action: str = "", extra: dict | None = None):
    query = {"username": source.username, "password": source.password}
    if action:
        query["action"] = action
    query.update(extra or {})
    data = fetch(f"{source.url}/player_api.php?{urlencode(query)}", source.allow_bad_certificate)
    try:
        return json.loads(_decode(data))
    except ValueError:
        raise SourceError(tr("Ce serveur ne répond pas comme un serveur Xtream.")) from None


def load_xtream(source: Source) -> list[Channel]:
    source.url = normalize_server(source.url)
    account = _xtream_call(source)
    user = account.get("user_info") if isinstance(account, dict) else None
    if not isinstance(user, dict):
        raise SourceError(tr("Ce serveur ne répond pas comme un serveur Xtream."))
    if str(user.get("auth", "1")) == "0":
        raise SourceError(tr("Identifiant ou mot de passe refusé par le serveur."))
    status = str(user.get("status") or "Active")
    if status.lower() not in ("active", "trial"):
        labels = {"expired": tr("a expiré"), "banned": tr("est bloqué"), "disabled": tr("est désactivé")}
        raise SourceError(tr("Cet abonnement {0}.").format(labels.get(status.lower(), tr('n’est pas actif'))))
    source.expires_at = _number(user.get("exp_date"))
    source.max_connections = int(_number(user.get("max_connections")))

    server = account.get("server_info")
    if isinstance(server, dict):
        source.timezone = str(server.get("timezone") or "")
        try:       # secours si le nom du fuseau est inconnu
            local = calendar.timegm(time.strptime(str(server["time_now"]), "%Y-%m-%d %H:%M:%S"))
            source.utc_offset = max(-50400, min(50400, round(
                (local - _number(server["timestamp_now"])) / 900) * 900))
        except (KeyError, ValueError):
            pass

    categories = _xtream_call(source, "get_live_categories")
    names = {str(c.get("category_id")): str(c.get("category_name") or tr("Sans catégorie")).strip()
             for c in categories if isinstance(c, dict)} if isinstance(categories, list) else {}
    streams = _xtream_call(source, "get_live_streams")
    if not isinstance(streams, list):
        raise SourceError(tr("Le serveur n'a pas renvoyé la liste des chaînes."))
    user_part, pass_part = quote(source.username, safe=""), quote(source.password, safe="")
    channels = []
    for item in streams:
        if not isinstance(item, dict) or not item.get("stream_id"):
            continue
        ident = quote(str(item["stream_id"]), safe="")
        channels.append(Channel(
            id=ident,
            name=str(item.get("name") or tr("Chaîne sans nom")).strip(),
            url=f"{source.url}/live/{user_part}/{pass_part}/{ident}.ts",
            group=names.get(str(item.get("category_id")), tr("Sans catégorie")),
            logo=str(item.get("stream_icon") or ""),
            epg_id=str(item.get("epg_channel_id") or ""),
            archive_days=(days := min(_number(item.get("tv_archive_duration")) or 1, 30)
                          if _number(item.get("tv_archive")) else 0),
            catchup="xtream" if days else "", number=int(_number(item.get("num")))))
    return channels


# --- Entrée unique --------------------------------------------------------

def read_list(source: Source) -> str:
    if "://" in source.url:
        return _decode(fetch(source.url, source.allow_bad_certificate))
    try:
        path = Path(source.url)
        if path.stat().st_size > MAX_BYTES:
            raise SourceError(tr("La liste est trop grosse (plus de 300 Mo)."))
        return _decode(_unzip(path.read_bytes()))
    except OSError:
        raise SourceError(tr("Ce fichier ne peut pas être lu.")) from None


def load(source: Source) -> tuple[list[Channel], int]:
    skipped = 0
    if source.kind == "xtream":
        channels = load_xtream(source)
    elif source.kind == "stalker":
        from eclatv import stalker
        channels = stalker.load(source)
    elif source.kind == "jellyfin":
        from eclatv import jellyfin
        channels, skipped = jellyfin.load(source)
    else:
        text = read_list(source)
        channels, skipped = parse_m3u(text)
        header = m3u_header(text)
        source.guide_auto = header.get("url-tvg") or header.get("x-tvg-url") or ""
    if not channels and not skipped:
        raise SourceError(tr("Cette source est vide."))
    source.schema = 3
    return channels, skipped
