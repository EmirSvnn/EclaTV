"""Thèmes, sagas et logos de secours : ce que TMDB et iptv-org savent, réduit à ce que contient l'abonnement."""
from __future__ import annotations

import json
import re
import time
from functools import lru_cache
from pathlib import Path

from eclatv import i18n
from eclatv.discover import Library
from eclatv.meta import IMAGES
from eclatv.models import fold, plain

IMAGES_FOLDER = Path(__file__).parent / "images"


@lru_cache(1)
def data() -> dict:
    return json.loads((IMAGES_FOLDER / "themes.json").read_text(encoding="utf-8"))


def themes(kind: str, now: float | None = None) -> list[dict]:
    """Les films de Noël ne sont proposés que de la mi-novembre au 6 janvier."""
    day = time.localtime(now)
    winter = day.tm_mon == 12 or (day.tm_mon == 11 and day.tm_mday > 14) or (day.tm_mon == 1 and day.tm_mday < 7)
    return [t for t in data()[kind] if winter or not t.get("hiver")]


def _words(meta, key, words) -> str:
    found = []
    for word in words:
        rows = meta._tmdb("/search/keyword", key, 90, query=word).get("results") or []
        found += [str(r["id"]) for r in rows if str(r.get("name")).lower() == word]
    return "|".join(found)


def theme_titles(library: Library, meta, kind: str, key: str, name: str) -> list:
    theme = next(t for t in data()[kind] if t["id"] == name)
    if "prix" in theme:
        dated = "release_date" if kind == "film" else "first_air_date"
        return library.matched([{"id": i, "title": title, dated: str(year)} for i, year, title in data()["prix"][theme["prix"]]])
    query, path = dict(theme.get("q", {})), f"/discover/{'movie' if kind == 'film' else 'tv'}"
    if "mots" in theme:
        query["with_keywords"] = _words(meta, key, theme["mots"])
        if not query["with_keywords"]:
            return []
    languages = theme.get("langues")
    if not languages:
        return library.matched(meta.ranking(path, key, 6, 14, **query))
    rows = [r for code in languages for r in meta.ranking(path, key, 3 if len(languages) > 1 else 8, 14,
                                                          with_original_language=code, **query)]
    if len(languages) > 1:
        rows.sort(key=lambda r: -float(r.get("vote_average") or 0))
    return library.matched(rows)


def daily(library: Library, meta, kind: str, key: str, many: int = 3) -> list[tuple]:
    """Quelques thèmes qui changent chaque jour. Un thème presque vide laisse sa place au suivant."""
    known = themes(kind)
    first = [t for t in known if t.get("hiver")]
    rest = [t for t in known if not t.get("hiver")]
    start = int(time.time() // 86400) * 3 % len(rest)
    chosen = []
    for theme in (first + rest[start:] + rest[:start])[:many + 5]:
        if len(chosen) >= many:
            break
        titles = theme_titles(library, meta, kind, key, theme["id"])
        if len(titles) >= 6:
            chosen.append((f"t:{theme['id']}", theme["nom"], titles[:40]))
    return chosen


SAGA = re.compile(r"\s*[-–(]?\s*\b(?:la collection|saga|collection|koleksiyonu|\[seri\]|serisi)\b\)?\s*$", re.I)


def saga_name(name: str) -> str:
    return SAGA.sub("", name or "").strip() or name or ""


def saga(library: Library, meta, key: str, number: int):
    """(numéro, nom, films présents, affiche)"""
    answer = meta._tmdb(f"/collection/{number}", key, 30)
    parts = sorted((p for p in answer.get("parts") or [] if isinstance(p, dict)), key=lambda p: str(p.get("release_date") or "9"))
    poster = f"{IMAGES}/w342{answer['poster_path']}" if answer.get("poster_path") else ""
    return number, saga_name(answer.get("name") or ""), library.matched(parts), poster


def sagas(library: Library, meta, key: str) -> list[tuple]:
    found = (saga(library, meta, key, number) for number in data()["sagas"])
    return [s for s in found if len(s[2]) > 1]


# --- Logos des chaînes, quand la source n'en donne pas ---
COUNTRY = {"fr": "fr", "vf": "fr", "be": "be", "ch": "ch", "ca": "ca", "tr": "tr", "tur": "tr", "de": "de", "ger": "de", "uk": "uk", "gb": "uk",
           "en": "uk", "us": "us", "usa": "us", "es": "es", "it": "it", "pt": "pt", "nl": "nl", "ma": "ma", "dz": "dz", "tn": "tn", "ar": "qa",
           "pl": "pl", "ro": "ro", "az": "az"}
HEAD = re.compile(r"^\s*[|\[(]?\s*([A-Za-z]{2,3})\s*[|\])\-:]\s*(.+)$")
USELESS = re.compile(r"\b(4k|uhd|fhd|full hd|hd|sd|hevc|tv channel|raw|backup|h265)\b")


@lru_cache(1)
def _logos() -> dict:
    try:
        return json.loads((IMAGES_FOLDER / "logos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@lru_cache(20000)
def spare_logo(name: str, group: str = "") -> str:
    """« FR| TF1 FHD » → l'adresse du logo de TF1, d'après la base publique iptv-org."""
    name = plain(name)
    head = HEAD.match(name)
    country = COUNTRY.get(head.group(1).lower(), "") if head else ""
    if country:
        name = head.group(2)
    if not country:
        first = re.search(r"[A-Za-z]{2,}", group)
        folded = fold(group)
        country = COUNTRY.get(first.group().lower(), "") if first else ""
        country = country or ("fr" if "franc" in folded else "tr" if "turk" in folded or "turq" in folded else "")
    key = re.sub(r"[^a-z0-9+]", "", USELESS.sub(" ", fold(name).replace("&", " and ")))
    if len(key) < 2:
        return ""
    places = [country] + (["qa"] if country in ("fr", "tr") else []) if country else \
        [{"fr": "fr", "tr": "tr"}.get(i18n.language, "uk")] + (["fr", "tr", "uk", "us", "be", "ch", "ca", "qa"] if len(key) > 4 else [])
    for place in places:
        for label in (key, key + "france", key + "turkiye"):
            if address := _logos().get(place, {}).get(label):
                return "https://i.imgur.com/" + address[1:] if address.startswith("~") else address
    return ""
