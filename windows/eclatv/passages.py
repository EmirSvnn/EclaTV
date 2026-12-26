"""Intro, résumé, générique et annonce de la suite, d'après TheIntroDB : une base gratuite remplie par ses utilisateurs.

Seuls le numéro du titre, la saison, l'épisode et la durée sont envoyés."""
from __future__ import annotations

import time
from dataclasses import dataclass
from urllib.parse import urlencode

from eclatv import USER_AGENT, sources

ADDRESS = "https://api.theintrodb.org/v4/media"
WHO = {"Accept": "application/json", "User-Agent": f"{USER_AGENT} (+https://github.com/EmirSvnn/EclaTV)"}
RULE = {"intro": "intro_mode", "recap": "intro_mode", "credits": "credits_mode", "preview": "credits_mode"}
_wait_until = 0.0            # la limite du jour est atteinte, ou le service refuse : on n'insiste pas


@dataclass(frozen=True)
class Passage:
    kind: str                # « intro », « recap », « credits » ou « preview »
    start: float
    stop: float


def read(answer, length: float) -> list[Passage]:
    """Le générique d'une autre version du film tomberait au mauvais endroit : on ne le garde pas."""
    answer = answer if isinstance(answer, dict) else {}
    other = answer.get("group_duration_ms") and length and abs(answer["group_duration_ms"] / 1000 - length) > 300
    found = []
    for kind in ("recap", "intro", "credits", "preview"):
        for row in answer.get(kind) if isinstance(answer.get(kind), list) else []:
            late = kind in ("credits", "preview")
            try:
                start = float(row.get("start_ms") or 0) / 1000
                stop = float(row["end_ms"]) / 1000 if row.get("end_ms") else length if late else 0
            except (AttributeError, TypeError, ValueError):
                continue
            if late and (other or not start) or stop - start < 5 or length and start > length - 5:
                continue
            found.append(Passage(kind, start, min(stop, length) if length else stop))
    return found


def ask(meta, tmdb: int, tvdb: int, season: int, episode: int, length: float) -> list[Passage]:
    global _wait_until
    if not (tmdb or tvdb) or time.monotonic() < _wait_until:
        return []
    query = {"tvdb_id": tvdb} if tvdb else {"tmdb_id": tmdb}
    if season:
        query |= {"season": season, "episode": episode}
    if 300 < length < 21600:
        query["duration_ms"] = round(length) * 1000
    query["details"] = "true"

    def load():
        try:
            return meta._json(f"{ADDRESS}?{urlencode(query)}", WHO)
        except sources.SourceError as error:
            if error.code in (400, 404):
                return {}                  # titre inconnu : c'est une réponse
            raise
    try:
        return read(meta._cached(f"passages {urlencode(sorted(query.items()))}", 4, load), length)
    except sources.SourceError as error:
        if error.code in (403, 429):
            _wait_until = time.monotonic() + 6 * 3600
        return []
