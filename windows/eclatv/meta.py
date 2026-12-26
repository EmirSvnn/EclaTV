"""Fiches TMDB et notes IMDb (par OMDb), avec les clés personnelles de l'utilisateur."""
from __future__ import annotations

import difflib
import io
import json
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

from eclatv import i18n
from eclatv.i18n import tr
from eclatv import sources
from eclatv.models import fold

TMDB, OMDB = "https://api.themoviedb.org/3", "https://www.omdbapi.com/"
IMAGES = "https://image.tmdb.org/t/p"
DAY = 86400


@dataclass(slots=True)
class Info:
    tmdb: int = 0
    imdb: str = ""
    tvdb: int = 0             # ce que TheIntroDB préfère, pour les séries
    title: str = ""
    year: int = 0
    plot: str = ""
    genres: str = ""
    director: str = ""
    poster: str = ""
    trailer: str = ""
    backdrop: str = ""        # grande image de fond
    logo: str = ""            # titre dessiné, sur fond transparent
    posters: list = field(default_factory=list)   # autres affiches possibles
    saga: int = 0             # numéro de la saga chez TMDB
    age: str = ""             # âge conseillé, dans le pays de la langue choisie
    minutes: int = 0
    tmdb_note: float = 0.0
    imdb_note: str = ""
    imdb_votes: str = ""
    tomatoes: str = ""
    cast: list = field(default_factory=list)      # (nom, rôle, photo, numéro TMDB)
    problems: list = field(default_factory=list)  # messages à montrer


def _age(data: dict) -> str:
    """« 12 » → « -12 », « U » → « Tous publics »"""
    country = {"fr": "FR", "en": "US", "tr": "TR"}.get(i18n.language)
    rows = (data.get("release_dates") or data.get("content_ratings") or {}).get("results") or []
    row = next((r for r in rows if r.get("iso_3166_1") == country), {})
    age = str(row.get("rating") or next((d["certification"] for d in row.get("release_dates") or [] if d.get("certification")), ""))
    return tr("Tous publics") if age in ("U", "TP") else f"-{age}" if age.isdigit() else age


@dataclass(slots=True)
class Person:
    name: str
    born: str = ""
    died: str = ""
    place: str = ""
    text: str = ""
    photo: str = ""
    roles: list = field(default_factory=list)     # (« film » ou « serie », fiche courte de TMDB)


def score(result: dict, name: str, year: int) -> float:
    """0 si ce résultat n'est sans doute pas le bon : mieux vaut aucune note qu'une fausse."""
    wanted = fold(name)
    labels = {fold(str(result.get(k) or "")) for k in ("title", "name", "original_title", "original_name")}
    labels.discard("")
    ratio = max((difflib.SequenceMatcher(None, wanted, label).ratio() for label in labels), default=0)
    date = str(result.get("release_date") or result.get("first_air_date") or "")[:4]
    gap = abs(int(date) - year) if year and date.isdigit() else None
    if ratio < (0.6 if gap is not None and gap <= 1 else 0.88) or (gap is not None and gap > 2):
        return 0
    return ratio * 3 + (0 if gap is None else 2 - gap)


class Meta:
    def __init__(self, path: Path):
        self.path = path
        try:
            self._prepare()
        except sqlite3.DatabaseError:
            path.unlink(missing_ok=True)
            self._prepare()

    def _prepare(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS cache(name TEXT PRIMARY KEY, at REAL, value TEXT)")
            db.execute("DELETE FROM cache WHERE at<?", (time.time() - 90 * DAY,))

    def clear(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("DELETE FROM cache")

    def _cached(self, name: str, days: float, ask):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            row = db.execute("SELECT at, value FROM cache WHERE name=?", (name,)).fetchone()
            if row and time.time() - row[0] < days * DAY:
                return json.loads(row[1])
        value = ask()
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("INSERT OR REPLACE INTO cache VALUES(?,?,?)", (name, time.time(), json.dumps(value)))
        return value

    def _json(self, url, headers=None):
        sink = io.BytesIO()
        sources.download(url, sink, headers=headers)
        try:
            return json.loads(sources._unzip(sink.getvalue()))
        except ValueError:
            raise sources.SourceError(tr("Réponse illisible du service de fiches.")) from None

    def _tmdb(self, path: str, key: str, days: float = 14, **query):
        query = {"language": i18n.CODES[i18n.language], **query}
        name = f"tmdb {path} {urlencode(sorted(query.items()))}"

        def ask():
            headers = None
            if len(key) > 60:              # jeton « lecture » de TMDB, plus long que la clé
                headers = {"Authorization": f"Bearer {key}"}
            else:
                query["api_key"] = key
            try:
                return self._json(f"{TMDB}{path}?{urlencode(query)}", headers)
            except sources.SourceError as error:
                if error.code == 401:
                    raise sources.SourceError(tr("TMDB refuse ta clé. Vérifie-la dans les Réglages.")) from None
                if error.code == 404:
                    return {}
                raise sources.SourceError(f"TMDB : {error}") from None
        return self._cached(name, days, ask)

    def _omdb(self, imdb: str, key: str):
        def ask():
            try:
                answer = self._json(f"{OMDB}?{urlencode({'i': imdb, 'apikey': key})}")
            except sources.SourceError as error:
                if error.code == 401:
                    raise sources.SourceError(tr("OMDb refuse ta clé, ou ta limite de requêtes du jour "
                                              "est atteinte.")) from None
                raise sources.SourceError(f"OMDb : {error}") from None
            return answer
        return self._cached(f"omdb {imdb}", 7, ask)

    def lookup(self, kind: str, name: str, year: int, tmdb: int, tmdb_key: str, omdb_key: str) -> Info:
        info = Info()
        if not tmdb_key:
            return info
        what = "movie" if kind == "film" else "tv"
        try:
            if not tmdb:
                found = self._tmdb(f"/search/{what}", tmdb_key, 7, query=name).get("results") or []
                best = max(found, key=lambda r: score(r, name, year), default=None)
                if not best or not score(best, name, year):
                    return info
                tmdb = int(best["id"])
            data = self._tmdb(f"/{what}/{tmdb}", tmdb_key, append_to_response="credits,videos,external_ids,images," + ("release_dates" if kind == "film" else "content_ratings"),
                              include_video_language=f"{i18n.language},en", include_image_language=f"{i18n.language},en")
        except sources.SourceError as error:
            info.problems.append(str(error))
            return info
        if not data.get("id"):
            return info
        credits = data.get("credits") or {}
        info.tmdb = tmdb
        info.imdb = data.get("imdb_id") or (data.get("external_ids") or {}).get("imdb_id") or ""
        info.tvdb = int((data.get("external_ids") or {}).get("tvdb_id") or 0)
        info.title = data.get("title") or data.get("name") or ""
        date = str(data.get("release_date") or data.get("first_air_date") or "")[:4]
        info.year = int(date) if date.isdigit() else 0
        info.plot = data.get("overview") or ""
        info.genres = ", ".join(g["name"] for g in data.get("genres") or [] if g.get("name"))
        info.minutes = int(data.get("runtime") or 0)
        info.tmdb_note = float(data.get("vote_average") or 0)
        if data.get("poster_path"):
            info.poster = f"{IMAGES}/w500{data['poster_path']}"
        if data.get("backdrop_path"):
            info.backdrop = f"{IMAGES}/w1280{data['backdrop_path']}"
        logos = [l for l in (data.get("images") or {}).get("logos") or [] if str(l.get("file_path")).endswith(".png")]
        logo = next((l for code in (i18n.language, "en") for l in logos if l.get("iso_639_1") == code), None)
        info.logo = f"{IMAGES}/w500{logo['file_path']}" if logo else ""
        info.age = _age(data)
        posters = [p for p in (data.get("images") or {}).get("posters") or [] if p.get("file_path")]
        posters.sort(key=lambda p: p.get("iso_639_1") != i18n.language)
        info.posters = [f"{IMAGES}/w342{p['file_path']}" for p in posters[:30]]
        info.saga = int((data.get("belongs_to_collection") or {}).get("id") or 0)
        makers = [c.get("name") for c in credits.get("crew") or [] if c.get("job") == "Director"] \
            or [c.get("name") for c in data.get("created_by") or []]
        info.director = ", ".join(m for m in makers[:3] if m)
        info.cast = [(c.get("name") or "", c.get("character") or "",
                      f"{IMAGES}/w185{c['profile_path']}" if c.get("profile_path") else "",
                      int(c.get("id") or 0))
                     for c in (credits.get("cast") or [])[:12]]
        videos = [v for v in (data.get("videos") or {}).get("results") or []
                  if v.get("site") == "YouTube" and v.get("type") == "Trailer"]
        videos.sort(key=lambda v: v.get("iso_639_1") != i18n.language)
        info.trailer = videos[0].get("key") or "" if videos else ""
        if info.imdb and omdb_key:
            try:
                answer = self._omdb(info.imdb, omdb_key)
                known = lambda value: value if value and value != "N/A" else ""
                info.imdb_note = known(answer.get("imdbRating"))
                info.imdb_votes = known(answer.get("imdbVotes"))
                info.tomatoes = next((r.get("Value", "") for r in answer.get("Ratings") or []
                                      if r.get("Source") == "Rotten Tomatoes"), "")
            except sources.SourceError as error:
                info.problems.append(str(error))
        return info

    def ranking(self, path: str, key: str, pages: int, days: float, **query) -> list[dict]:
        """Un classement de TMDB, réduit à ce qu'il faut pour reconnaître les titres."""
        kept = ("id", "title", "name", "original_title", "original_name", "release_date", "first_air_date",
                "vote_average")
        results = []
        for page in range(1, pages + 1):
            answer = self._tmdb(path, key, days, page=page, **query)
            found = answer.get("results") or []
            results += [{k: r.get(k) for k in kept} for r in found if isinstance(r, dict)]
            if not found or page >= int(answer.get("total_pages") or 0):
                break
        return results

    def person(self, number: int, key: str) -> Person:
        """Un acteur, et tous ses films et séries, les plus connus d'abord."""
        data = self._tmdb(f"/person/{number}", key, 14, append_to_response="combined_credits")
        born, died = str(data.get("birthday") or ""), str(data.get("deathday") or "")
        roles = {}
        for row in (data.get("combined_credits") or {}).get("cast") or []:
            kind = {"movie": "film", "tv": "serie"}.get(row.get("media_type"))
            # Les passages dans une émission (« Self ») ne sont pas des rôles.
            if kind and row.get("id") and not re.match(r"(?i)(self|himself|herself|lui-même|elle-même|kendisi)\b", row.get("character") or ""):
                roles.setdefault((kind, row["id"]), row)
        ordered = sorted(roles.items(), key=lambda r: -float(r[1].get("vote_count") or 0))
        return Person(data.get("name") or "", born, died, data.get("place_of_birth") or "", data.get("biography") or "",
                      f"{IMAGES}/w185{data['profile_path']}" if data.get("profile_path") else "",
                      [(kind, row) for (kind, _), row in ordered])

    def season(self, tmdb: int, number: int, tmdb_key: str) -> dict[int, tuple[str, str]]:
        """Titres et résumés des épisodes d'une saison."""
        data = self._tmdb(f"/tv/{tmdb}/season/{number}", tmdb_key, 3)
        return {int(e["episode_number"]): (e.get("name") or "", e.get("overview") or "")
                for e in data.get("episodes") or [] if e.get("episode_number") is not None}

    def check(self, tmdb_key: str, omdb_key: str) -> str:
        """Essaie les clés. Renvoie un texte à montrer."""
        lines = []
        if tmdb_key:
            headers = {"Authorization": f"Bearer {tmdb_key}"} if len(tmdb_key) > 60 else None
            query = "" if headers else "?" + urlencode({"api_key": tmdb_key})
            try:
                self._json(f"{TMDB}/configuration{query}", headers)
                lines.append(tr("TMDB : clé acceptée."))
            except sources.SourceError as error:
                lines.append(tr("TMDB : clé refusée.") if error.code == 401 else f"TMDB : {error}")
        if omdb_key:
            try:
                answer = self._json(f"{OMDB}?{urlencode({'i': 'tt0111161', 'apikey': omdb_key})}")
                lines.append(tr("OMDb : clé acceptée.") if answer.get("imdbRating") else tr("OMDb : clé refusée."))
            except sources.SourceError as error:
                lines.append(tr("OMDb : clé refusée, pas encore activée par l'e-mail reçu, ou limite du jour "
                             "atteinte.") if error.code == 401 else f"OMDb : {error}")
        return "\n".join(lines) or tr("Colle d'abord une clé.")
