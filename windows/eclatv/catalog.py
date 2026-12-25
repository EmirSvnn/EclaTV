"""Films et séries d'une source."""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import astuple, dataclass, field
from functools import lru_cache
from urllib.parse import quote, urlsplit

from eclatv import jellyfin, sources, stalker
from eclatv.models import Source, fold, plain

YEAR = re.compile(r"[\(\[ ]((?:19|20)\d\d)[\)\]]?\s*$")
EPISODE = re.compile(r"^(.*?)[\s._-]*\bS(\d{1,2})[\s._-]*E(\d{1,4})\b[\s._:-]*(.*)$", re.I)
EPISODE_X = re.compile(r"^(.*?)[\s._-]+(\d{1,2})x(\d{1,3})\b[\s._:-]*(.*)$", re.I)
TAGS = re.compile(r"\b(4k|uhd|fhd|hd|sd|hdr\d*|hevc|h\.?26[45]|x26[45]|multi|vff?|vfq|vostfr|vost|"
                  r"truefrench|french|1080p|720p|2160p|web-?dl|webrip|bluray|dolby|atmos|cam|ts)\b", re.I)


@dataclass(slots=True)
class Title:
    id: str
    kind: str                 # "film" ou "serie"
    name: str
    group: str = "Sans catégorie"
    poster: str = ""
    year: int = 0
    rating: float = 0.0       # note donnée par la source, sur 10
    added: int = 0
    url: str = ""             # films seulement
    tmdb: int = 0


@dataclass(slots=True)
class Episode:
    id: str
    season: int
    number: int
    name: str
    url: str
    plot: str = ""
    seconds: int = 0


@dataclass(slots=True)
class Details:
    """Ce que la source dit d'un titre."""
    plot: str = ""
    genres: str = ""
    cast: str = ""
    director: str = ""
    trailer: str = ""         # identifiant YouTube
    seconds: int = 0
    tmdb: int = 0
    year: int = 0
    poster: str = ""
    backdrop: str = ""
    episodes: list[Episode] = field(default_factory=list)


def split_year(name: str) -> tuple[str, int]:
    match = YEAR.search(name)
    if match and name[:match.start()].strip(" -"):
        return name[:match.start()].strip(" -"), int(match.group(1))
    return name.strip(), 0


TOKENS = {"FR": "fr", "VF": "fr", "VFF": "fr", "VFQ": "fr", "TRUEFRENCH": "fr", "FRENCH": "fr", "EN": "en", "ENG": "en", "UK": "en", "US": "en",
          "TR": "tr", "TUR": "tr", "DE": "de", "GER": "de", "ES": "es", "SPA": "es", "LAT": "es", "IT": "it", "ITA": "it", "PT": "pt", "POR": "pt", "BR": "pt",
          "AR": "ar", "ARA": "ar", "NL": "nl", "PL": "pl", "RU": "ru", "RO": "ro", "GR": "el", "AL": "sq", "SE": "sv", "NO": "no", "DK": "da", "FI": "fi",
          "IN": "hi", "JP": "ja", "KR": "ko", "MULTI": "multi", "VOSTFR": "vost", "VOST": "vost", "SUB": "vost"}
LOOKS = r"4K|UHD|2160P|3840P|FHD|1080P|HD|720P|SD|HDR10\+?|HDR|DV|SDR|HEVC|X265|H265"
PREFIX = re.compile(rf"^\s*(?:(?:{'|'.join(TOKENS)}|{LOOKS})(?:[-+ /.]+(?=[A-Z0-9])|(?=\s*[-:|]))){{1,5}}\s*[-:|]\s+")
SURE = re.compile(r"\b(TRUEFRENCH|FRENCH|VOSTFR|VOST|MULTI|VFF|VFQ|VF)\b", re.I)


@lru_cache(60000)
def marks(name: str, group: str = "") -> tuple[str, str]:
    """« 4K-FR-HDR - Mon film » → (« fr », « 4K HDR »), d'après ce qu'annonce la source."""
    name, group = plain(name), plain(group)
    head = PREFIX.match(name)
    head = head.group() if head else "".join(re.findall(r"^\s*(?:[|\[(][^|\])]{1,16}[|\])]\s*)+", name))
    ends = " ".join(re.findall(r"[|\[(]([^|\])]{1,16})[|\])]", name))
    words = re.split(r"[^A-Z0-9]+", f"{head} {ends}")
    found = next((TOKENS[w] for w in words if w in TOKENS), "")
    if not found and (sure := SURE.search(name)):
        found = TOKENS[sure.group().upper()]
    if not found:
        found = next((TOKENS[w] for w in re.split(r"[^A-Z0-9]+", group)[:3] if w in TOKENS), "")
        words_of = fold(group)
        found = found or next((code for words, code in (("vost", "vost"), ("multi", "multi"), ("franc", "fr"), ("french", "fr"), ("english", "en"),
                                                        ("anglais", "en"), ("turk", "tr"), ("turc", "tr")) if words in words_of), "")
    whole = f"{name} {group}"
    sharp = bool(re.search(r"\b(4K|UHD|2160P?|3840P?)\b", whole, re.I))
    light = "Dolby Vision" if re.search(r"\bDOLBY ?VISION\b|\bDV\b", whole) else "HDR" if re.search(r"\bHDR(?:10)?\b", whole) else ""
    return found, " ".join(t for t in ("4K" if sharp else "", light) if t)


@lru_cache(60000)
def clean(name: str) -> tuple[str, int]:
    """« |FR| Mon film (2024) 4K » → (« Mon film », 2024), pour chercher la fiche."""
    text = re.sub(r"^\s*(?:[|\[(][^|\])]{1,12}[|\])]\s*)+", "", plain(name))
    text = PREFIX.sub("", text)
    text = re.sub(r"^\s*[A-Z0-9]{2,5}\s*(?:[-:|]|▎|★)\s+", "", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    found = re.search(r"\(((?:19|20)\d\d)\)", text)
    year = int(found.group(1)) if found else 0
    if found:
        text = text[:found.start()] or text[found.end():]
    without = re.sub(r"\s+", " ", TAGS.sub(" ", text)).strip(" -|._:()")
    text = without or text.strip()
    if not year:
        text, year = split_year(text)
    return text or name.strip(), year


def _int(value) -> int:
    return int(sources._number(value))


def _year(value) -> int:
    match = re.search(r"(?:19|20)\d\d", str(value or ""))
    return int(match.group()) if match else 0


def _text(value) -> str:
    return "" if value is None or isinstance(value, (list, dict)) else str(value).strip()


def _youtube(value) -> str:
    match = re.search(r"(?:v=|youtu\.be/|embed/|^)([\w-]{11})(?:$|[&?#])", _text(value))
    return match.group(1) if match else ""


# --- Listes ---------------------------------------------------------------

def load(source: Source) -> list[Title]:
    if source.kind == "stalker":
        return _stalker(source)
    if source.kind == "jellyfin":
        return _jellyfin(source)
    return _xtream(source) if source.kind == "xtream" else group_m3u(_m3u_entries(source))[0]


def _jellyfin(source: Source) -> list[Title]:
    own, titles = jellyfin.server(source), []
    for row in own.titles():
        ident, name, year = str(row["Id"]), _text(row.get("Name")) or "Sans titre", _int(row.get("ProductionYear"))
        if (row.get("Width") or 0) > 3000 or (row.get("Height") or 0) > 1600:
            name += " 4K"
        titles.append(Title(ident, row["kind"], name, row["group"], own.picture(row), year or clean(name)[1],
                            min(10.0, max(0.0, sources._number(row.get("CommunityRating")))), jellyfin.date(row.get("DateCreated")),
                            "" if row["kind"] == "serie" else jellyfin.link(source.id, ident, _text(row.get("Container"))),
                            _int((row.get("ProviderIds") or {}).get("Tmdb"))))
    return titles


def _jellyfin_details(source: Source, title: Title) -> Details:
    own = jellyfin.server(source)
    row = own.item(title.id)
    people = [p for p in row.get("People") or [] if isinstance(p, dict)]
    names = lambda kind: ", ".join(_text(p.get("Name")) for p in people if p.get("Type") == kind)
    result = Details(plot=_text(row.get("Overview")), genres=", ".join(map(_text, row.get("Genres") or [])), cast=names("Actor"),
                     director=names("Director"), seconds=jellyfin._seconds(row.get("RunTimeTicks")), year=_int(row.get("ProductionYear")),
                     tmdb=_int((row.get("ProviderIds") or {}).get("Tmdb")), poster=own.picture(row, width=500), backdrop=own.picture(row, "Backdrop", 1280))
    if title.kind == "serie":
        for place, e in enumerate(own.episodes(title.id), 1):
            result.episodes.append(Episode(str(e["Id"]), _int(e.get("ParentIndexNumber")), _int(e.get("IndexNumber")) or place, _text(e.get("Name")),
                                           jellyfin.link(source.id, str(e["Id"]), _text(e.get("Container"))), _text(e.get("Overview")),
                                           jellyfin._seconds(e.get("RunTimeTicks"))))
        result.episodes.sort(key=lambda e: (e.season or 999, e.number))
    return result


def _stalker(source: Source) -> list[Title]:
    titles = []
    for row in stalker.portal(source).titles():
        name, ident = _text(row.get("name")) or "Sans titre", _text(row["id"])
        # Une série rangée avec les films garde la marque « v » : ses saisons se demandent autrement.
        inside = row["kind"] == "film" and str(row.get("is_series")) == "1"
        serie = inside or row["kind"] == "serie"
        poster = _text(row.get("screenshot_uri"))
        root = urlsplit(source.url)
        if poster.startswith("/"):
            poster = f"{root.scheme}://{root.netloc}{poster}"
        titles.append(Title(
            f"v{ident}" if inside else ident, "serie" if serie else "film", name, row["group"] or "Sans catégorie", poster,
            _year(row.get("year")) or clean(name)[1], min(10.0, max(0.0, sources._number(row.get("rating_imdb") or 0))),
            _added(row.get("added")), "" if serie else stalker.link(source.id, "vod", _text(row.get("cmd"))),
            _int(row.get("tmdb_id") or row.get("tmdb"))))
    return titles


def _added(value) -> int:
    try:
        return int(time.mktime(time.strptime(_text(value)[:19], "%Y-%m-%d %H:%M:%S")))
    except (ValueError, OverflowError):
        return _int(value)


def _stalker_details(source: Source, title: Title) -> Details:
    if title.kind == "film":
        return Details()
    inside = title.id.startswith("v")
    rows = stalker.portal(source).seasons(title.id.lstrip("v"), "vod" if inside else "series")
    result = Details(plot=_text(rows[0].get("description")) if rows else "", cast=_text(rows[0].get("actors")) if rows else "",
                     director=_text(rows[0].get("director")) if rows else "")
    for place, row in enumerate(rows, 1):
        found = re.search(r"\d+", _text(row.get("name")))
        season = int(found.group()) if found else place
        for number in row.get("series") or []:
            result.episodes.append(Episode(f"{title.id}-{season}-{number}", season, _int(number), "",
                                           stalker.link(source.id, "vod", _text(row.get("cmd")), number)))
    result.episodes.sort(key=lambda e: (e.season or 999, e.number))
    return result


def _xtream(source: Source) -> list[Title]:
    titles: list[Title] = []
    root = sources.normalize_server(source.url)
    login = f"{quote(source.username, safe='')}/{quote(source.password, safe='')}"
    for kind, categories, action, ident in (
            ("film", "get_vod_categories", "get_vod_streams", "stream_id"),
            ("serie", "get_series_categories", "get_series", "series_id")):
        found = sources._xtream_call(source, categories)
        names = {str(c.get("category_id")): _text(c.get("category_name")) or "Sans catégorie"
                 for c in found if isinstance(c, dict)} if isinstance(found, list) else {}
        items = sources._xtream_call(source, action)
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict) or not item.get(ident):
                continue
            number = quote(str(item[ident]), safe="")
            name = _text(item.get("name")) or _text(item.get("title")) or "Sans titre"
            ending = re.sub(r"\W", "", _text(item.get("container_extension"))) or "mp4"
            titles.append(Title(
                number, kind, name, names.get(str(item.get("category_id")), "Sans catégorie"),
                _text(item.get("stream_icon") or item.get("cover")),
                _year(item.get("year") or item.get("releaseDate") or item.get("release_date"))
                or clean(name)[1],
                min(10.0, max(0.0, sources._number(item.get("rating")))),
                _int(item.get("added") or item.get("last_modified")),
                f"{root}/movie/{login}/{number}.{ending}" if kind == "film" else "",
                _int(item.get("tmdb") or item.get("tmdb_id"))))
    return titles


def _m3u_entries(source: Source) -> list[tuple[str, str, str, str]]:
    vod: list = []
    sources.parse_m3u(sources.read_list(source), vod)
    return vod


def group_m3u(entries) -> tuple[list[Title], dict[str, list[Episode]]]:
    """Range les vidéos d'une liste M3U : les SxxExx d'un même nom forment une série."""
    titles: dict[str, Title] = {}
    episodes: dict[str, list[Episode]] = {}
    for name, url, group, logo in entries:
        match = EPISODE.match(name) or EPISODE_X.match(name)
        if match and match.group(1).strip():
            show = match.group(1).strip(" -|._:")
            ident = hashlib.sha1(f"serie\0{fold(show)}".encode()).hexdigest()[:16]
            titles.setdefault(ident, Title(ident, "serie", show, group, logo, clean(show)[1]))
            season, number = int(match.group(2)), int(match.group(3))
            episodes.setdefault(ident, []).append(Episode(
                f"{ident}-{season}-{number}", season, number, match.group(4).strip(" -()"), url))
        else:
            ident = hashlib.sha1(f"film\0{name}\0{group}".encode()).hexdigest()[:16]
            titles.setdefault(ident, Title(ident, "film", name, group, logo, clean(name)[1], url=url))
    for found in episodes.values():
        unique = {e.id: e for e in reversed(found)}
        found[:] = sorted(unique.values(), key=lambda e: (e.season or 999, e.number))
    return list(titles.values()), episodes


# --- Fiche ----------------------------------------------------------------

def details(source: Source, title: Title) -> Details:
    if source.kind == "stalker":
        return _stalker_details(source, title)
    if source.kind == "jellyfin":
        return _jellyfin_details(source, title)
    if source.kind != "xtream":
        if title.kind == "film":
            return Details()
        return Details(episodes=group_m3u(_m3u_entries(source))[1].get(title.id, []))
    film = title.kind == "film"
    answer = sources._xtream_call(source, "get_vod_info" if film else "get_series_info",
                                  {"vod_id" if film else "series_id": title.id})
    answer = answer if isinstance(answer, dict) else {}
    info = answer.get("info") if isinstance(answer.get("info"), dict) else {}
    result = Details(
        plot=_text(info.get("plot") or info.get("description")), genres=_text(info.get("genre")),
        cast=_text(info.get("cast") or info.get("actors")), director=_text(info.get("director")),
        trailer=_youtube(info.get("youtube_trailer")), seconds=_int(info.get("duration_secs")),
        tmdb=_int(info.get("tmdb_id") or info.get("tmdb")),
        year=_year(info.get("releasedate") or info.get("releaseDate") or info.get("release_date")),
        poster=_text(info.get("movie_image") or info.get("cover_big") or info.get("cover")))
    scenes = info.get("backdrop_path")
    result.backdrop = _text(scenes[0] if isinstance(scenes, list) and scenes else scenes)
    if not film:
        result.episodes = _episodes(source, answer.get("episodes"))
    return result


def _episodes(source: Source, seasons) -> list[Episode]:
    groups = seasons.items() if isinstance(seasons, dict) else \
        enumerate(seasons, 1) if isinstance(seasons, list) else ()
    root = sources.normalize_server(source.url)
    login = f"{quote(source.username, safe='')}/{quote(source.password, safe='')}"
    result = []
    for season, items in groups:
        for place, item in enumerate(items if isinstance(items, list) else [], 1):
            if not isinstance(item, dict) or not item.get("id"):
                continue
            info = item.get("info") if isinstance(item.get("info"), dict) else {}
            number = quote(str(item["id"]), safe="")
            ending = re.sub(r"\W", "", _text(item.get("container_extension"))) or "mp4"
            name = _text(item.get("title"))
            match = EPISODE.match(name)
            if match:                       # « Ma série - S01E02 - Le titre » → « Le titre »
                name = match.group(4).strip(" -")
            result.append(Episode(
                number, _int(item.get("season") if item.get("season") is not None else season),
                _int(item.get("episode_num")) or place, name,
                f"{root}/series/{login}/{number}.{ending}",
                _text(info.get("plot")), _int(info.get("duration_secs"))))
    return sorted(result, key=lambda e: (e.season or 999, e.number))    # spéciaux à la fin


def pack(titles: list[Title]) -> list[list]:
    return [list(astuple(t)) for t in titles]


def unpack(rows) -> list[Title]:
    return [Title(*row) for row in rows]


def allowed(url: str) -> bool:
    return urlsplit(url).scheme.lower() in (*sources.STREAM_SCHEMES, stalker.SCHEME, jellyfin.SCHEME)
