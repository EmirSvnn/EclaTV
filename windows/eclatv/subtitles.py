"""Sous-titres en ligne (OpenSubtitles) et calage sur une phrase."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from eclatv import VERSION, sources
from eclatv.i18n import colon, tr

API = "https://api.opensubtitles.com/api/v1"
MOST = 4 * 1024 * 1024
TIME = re.compile(r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{1,3})")
OLD = {"tr": "cp1254", "ar": "cp1256"}          # anciens fichiers qui ne sont pas en UTF-8


@dataclass(slots=True, frozen=True)
class Found:
    file: int
    language: str
    name: str
    downloads: int
    deaf: bool            # pour sourds et malentendants : les bruits sont décrits
    trusted: bool


@dataclass(slots=True, frozen=True)
class Line:
    start: float
    stop: float
    text: str


def _ask(path: str, key: str, body: dict | None = None):
    headers = {"Api-Key": key, "User-Agent": f"EclaTV v{VERSION}", "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    try:
        with sources.connect(f"{API}{path}", headers=headers, data=data) as response:
            return json.loads(response.read(MOST))
    except sources.SourceError as error:
        if error.code in (401, 403):
            raise sources.SourceError(tr("OpenSubtitles refuse ta clé. Vérifie-la dans Réglages › Sous-titres.")) from None
        if error.code in (406, 429):
            raise sources.SourceError(tr("La limite de téléchargements d'OpenSubtitles est atteinte. Réessaie plus tard.")) from None
        raise sources.SourceError(f"OpenSubtitles{colon()}{error}") from None
    except (ValueError, OSError):
        raise sources.SourceError(tr("OpenSubtitles a envoyé une réponse illisible.")) from None


def search(key: str, languages: str, name: str, year: int = 0, tmdb: int = 0,
           season: int = 0, number: int = 0) -> list[Found]:
    query = {"languages": languages, "order_by": "download_count", "order_direction": "desc"}
    if number:
        query |= {"season_number": season, "episode_number": number}
    if tmdb:
        query["parent_tmdb_id" if number else "tmdb_id"] = tmdb
    else:
        query["query"] = name.lower()
        if year and not number:
            query["year"] = year
    answer = _ask(f"/subtitles?{urlencode(sorted(query.items()))}", key)      # le service veut l'ordre alphabétique
    found = []
    for row in answer.get("data") or [] if isinstance(answer, dict) else ():
        facts = row.get("attributes") or {}
        for file in (facts.get("files") or [])[:1]:
            if file.get("file_id"):
                found.append(Found(int(file["file_id"]), str(facts.get("language") or ""),
                                   str(facts.get("release") or file.get("file_name") or name).strip(),
                                   int(facts.get("download_count") or 0), bool(facts.get("hearing_impaired")),
                                   bool(facts.get("from_trusted"))))
    return found


def decode(data: bytes, language: str = "") -> str:
    for code in ("utf-8-sig", OLD.get(language[:2], "cp1252")):
        try:
            return data.decode(code)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def fetch(key: str, found: Found, folder: Path) -> Path:
    """Télécharge un sous-titre, une seule fois : le service les compte."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{hashlib.sha1(str(found.file).encode()).hexdigest()[:16]}.srt"
    if path.exists():
        return path
    answer = _ask("/download", key, {"file_id": found.file, "sub_format": "srt"})
    link = answer.get("link") if isinstance(answer, dict) else ""
    if not link:
        raise sources.SourceError(tr("OpenSubtitles n'a pas donné ce fichier."))
    text = decode(sources.fetch(link)[:MOST], found.language)
    if not parse(text):
        raise sources.SourceError(tr("Ce fichier de sous-titres est illisible."))
    path.write_text(text, encoding="utf-8-sig")
    return path


def parse(text: str) -> list[Line]:
    """Lit un fichier .srt ou .vtt."""
    lines, current, words = [], None, []

    def keep():
        said = re.sub(r"<[^>]*>|\{[^}]*\}", "", " ".join(words)).strip()
        if current and said:
            lines.append(Line(*current, said))
    for row in [*text.splitlines(), ""]:
        if match := TIME.search(row):
            keep()
            h, m, s, ms, h2, m2, s2, ms2 = (int(g or 0) for g in match.groups())
            scale = 10 ** -len(match.group(4)), 10 ** -len(match.group(8))
            current, words = (h * 3600 + m * 60 + s + ms * scale[0], h2 * 3600 + m2 * 60 + s2 + ms2 * scale[1]), []
        elif not row.strip():
            keep()
            current, words = None, []
        elif current:
            words.append(row.strip())
    keep()
    return lines


def shifted(path: str, seconds: float, folder: Path, language: str = "") -> Path | None:
    """Une copie décalée du fichier. VLC sait décaler lui-même, mais fige l'image dès que l'écart est grand."""
    stamp = lambda t: f"{int(t) // 3600:02}:{int(t) // 60 % 60:02}:{int(t) % 60:02},{int(t * 1000 + .5) % 1000:03}"
    lines = [(line.start + seconds, line.stop + seconds, line.text) for line in read(path, language)]
    if not lines:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"cale-{hashlib.sha1(f'{path}{seconds:.3f}'.encode()).hexdigest()[:16]}.srt"
    kept = [line for line in lines if line[1] > 0]
    copy.write_text("\n".join(f"{i}\n{stamp(max(0, a))} --> {stamp(b)}\n{text}\n" for i, (a, b, text) in enumerate(kept, 1)),
                    encoding="utf-8-sig")
    return copy


def read(path: str, language: str = "") -> list[Line]:
    try:
        return parse(decode(Path(path).read_bytes()[:MOST], language))
    except OSError:
        return []
