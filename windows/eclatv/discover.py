"""Ce que montre l'accueil des films et des séries : tendances, mieux notés, année, genres."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from eclatv import i18n, sources
from eclatv.i18n import tr
from eclatv.catalog import Title, clean, marks
from eclatv.models import fold

# numéro du genre chez TMDB, nom, mots qui le trahissent dans une catégorie de l'abonnement
GENRES = {
    "film": (
        (28, tr("Action"), r"action"), (12, tr("Aventure"), r"aventures?|adventures?"),
        (16, tr("Animation"), r"animations?|animes?|mangas?|dessins? animes?|cartoons?"),
        (35, tr("Comédie"), r"comedies?|comedy|humou?r"), (80, tr("Crime"), r"crimes?|policiers?|gangsters?"),
        (99, tr("Documentaire"), r"documentaires?|documentar(?:y|ies)|docus?"), (18, tr("Drame"), r"drames?|dramas?"),
        (10751, tr("Famille"), r"famil(?:le|ial|iaux|y)|enfants?|kids"), (14, tr("Fantastique"), r"fantasti(?:que|c)|fantasy"),
        (36, tr("Histoire"), r"histoire|historiques?|history"), (27, tr("Horreur"), r"horreurs?|horror|epouvante"),
        (10402, tr("Musique"), r"musiques?|musicals?|music|concerts?"), (9648, tr("Mystère"), r"mysteres?|mystery"),
        (10749, tr("Romance"), r"romances?|romantiques?|romance"),
        (878, tr("Science-fiction"), r"science[- ]?fiction|sci[- ]?fi|sf"),
        (53, tr("Thriller"), r"thrillers?|suspense"), (10752, tr("Guerre"), r"guerres?|war"), (37, tr("Western"), r"westerns?")),
    "serie": (
        (10759, tr("Action et aventure"), r"action|aventures?|adventures?"),
        (16, tr("Animation"), r"animations?|animes?|mangas?|dessins? animes?|cartoons?"),
        (35, tr("Comédie"), r"comedies?|comedy|humou?r|sitcoms?"), (80, tr("Crime"), r"crimes?|policiers?|polar"),
        (99, tr("Documentaire"), r"documentaires?|documentar(?:y|ies)|docus?"), (18, tr("Drame"), r"drames?|dramas?"),
        (10751, tr("Famille"), r"famil(?:le|ial|iaux|y)"), (10762, tr("Enfants"), r"enfants?|kids|jeunesse"),
        (9648, tr("Mystère"), r"mysteres?|mystery|thrillers?"),
        (10765, tr("Science-fiction et fantastique"), r"science[- ]?fiction|sci[- ]?fi|sf|fantasti(?:que|c)|fantasy"),
        (10768, tr("Guerre et politique"), r"guerres?|war|politiques?"), (37, tr("Western"), r"westerns?"),
        (10764, tr("Téléréalité"), r"tele[- ]?realite|reality|emissions?"))}
OWN = {"fr": r"^\W*(?:FR|VF|VFF)\b|\b(?:VF|VFF|TRUEFRENCH|FRENCH)\b", "en": r"^\W*(?:EN|ENG|UK|US)\b|\bENGLISH\b",
       "tr": r"^\W*(?:TR|TUR)\b|\b(?:TURK|TÜRK|TURKCE|TÜRKÇE|DUBLAJ)\b"}         # versions dans la langue choisie
OWN = {name: re.compile(words, re.I) for name, words in OWN.items()}
MOST = 120                # titres par rangée


@dataclass
class Rows:
    """Des listes de titres présents dans l'abonnement."""
    trending: list = field(default_factory=list)
    best: list = field(default_factory=list)
    year: list = field(default_factory=list)
    fresh: list = field(default_factory=list)
    genres: dict = field(default_factory=dict)        # numéro du genre → titres
    online: bool = False                              # avec TMDB
    daily: list = field(default_factory=list)         # thèmes du jour : (numéro, nom, titres)
    sagas: list | None = None                         # (numéro, nom, titres, affiche) ; None : pas encore cherchées


def same(name: str) -> str:
    """« Avatar Aang : le dernier… » et « Avatar Aang, le dernier… » sont le même titre."""
    folded = fold(name)
    return " ".join(re.findall(r"\w+", folded)) or folded


class _Names(dict):
    """Nom simplifié et année de chaque titre, calculés seulement quand on les demande."""

    def __init__(self, titles):
        super().__init__()
        self.titles = {t.id: t for t in titles}

    def __missing__(self, number):
        title = self.titles[number]
        name, year = clean(title.name)
        self[number] = found = same(name), title.year or year
        return found


class Library:
    """Retrouve dans l'abonnement un titre cité par TMDB, et ne montre qu'une version de chaque film."""

    def __init__(self, titles: list[Title]):
        self.titles, self.by_id, self.by_name, self.names = titles, {}, {}, _Names(titles)
        self.tops: dict[str, str] = {}
        self.whole = False
        for title in titles:
            if title.tmdb:              # son numéro suffit à le reconnaître
                self.by_id.setdefault(title.tmdb, []).append(title)
            elif name := self.names[title.id][0]:
                self.by_name.setdefault(name, []).append(title)

    def _name_all(self):
        """Pour les versions d'un titre sans numéro, il faut aussi le nom de tous les autres."""
        if not self.whole:
            self.whole = True
            for title in self.titles:
                if title.tmdb and (name := self.names[title.id][0]):
                    self.by_name.setdefault(name, []).append(title)

    def _choose(self, found):
        return min(found, key=lambda t: (not t.poster, not OWN[i18n.language].search(f"{t.name} {t.group}"))) if found else None

    def find(self, result: dict) -> Title | None:
        if known := self.by_id.get(result.get("id")):
            return self._choose(known)
        date = str(result.get("release_date") or result.get("first_air_date") or "")[:4]
        year = int(date) if date.isdigit() else 0
        near = lambda t: not t.tmdb and year and self.names[t.id][1] and abs(self.names[t.id][1] - year) <= 1
        undated = []
        for label in dict.fromkeys(same(str(result.get(k) or "")) for k in (
                "title", "name", "original_title", "original_name")):
            alike = self.by_name.get(label, []) if label else []
            if sure := [t for t in alike if near(t)]:
                return self._choose(sure)
            undated += [t for t in alike if not t.tmdb and not self.names[t.id][1] and len(label) > 5]
        return self._choose(undated)

    def versions(self, title: Title) -> list[Title]:
        """Toutes les versions de ce titre : la langue choisie d'abord, puis la meilleure image."""
        name, year = self.names[title.id] if title.id in self.names.titles else (same(clean(title.name)[0]), title.year)
        if not title.tmdb:
            self._name_all()
        close = lambda t: not year or not self.names[t.id][1] or abs(self.names[t.id][1] - year) <= 1
        found = {t.id: t for t in self.by_id.get(title.tmdb, []) if title.tmdb}
        labels = dict.fromkeys([name, *(self.names[i][0] for i in found)])       # la source ne donne pas le numéro TMDB partout
        for other in (t for label in labels for t in self.by_name.get(label, [])):
            if close(other) and not (title.tmdb and other.tmdb and title.tmdb != other.tmdb):
                found.setdefault(other.id, other)
        found.setdefault(title.id, title)

        def order(t):
            language, quality = marks(t.name, t.group)
            return language != i18n.language, language not in ("multi", "en"), language, "4K" not in quality, "HDR" not in quality, t.name
        return sorted(found.values(), key=order)

    def quality(self, title: Title) -> str:
        """La meilleure image parmi toutes les versions du titre : « 4K HDR »."""
        if title.id not in self.tops:
            looks = [marks(t.name, t.group)[1] for t in self.versions(title)]
            self.tops[title.id] = max(looks, key=lambda q: ("4K" in q, "HDR" in q or "Vision" in q, "Vision" in q))
        return self.tops[title.id]

    def once(self, titles, most=MOST) -> list[Title]:
        """Le même film en 4K, HD et VOST ne prend qu'une place."""
        chosen, seen = [], set()
        for title in titles:
            mark = title.tmdb or self.names[title.id]
            if mark not in seen:
                seen.add(mark)
                chosen.append(title)
                if len(chosen) >= most:
                    break
        return chosen

    def matched(self, results) -> list[Title]:
        found = []
        for result in results:
            if title := self.find(result):
                note = float(result.get("vote_average") or 0)
                if note:
                    title.rating = round(note, 1)
                found.append(title)
        return self.once(found)


def likely(titles: list[Title], wanted: list[dict]) -> list[Title]:
    """Quand la source donne les numéros TMDB, inutile de ranger 130 000 titres pour en trouver dix."""
    if sum(1 for t in titles[:2000] if t.tmdb) < min(len(titles), 2000) * .6:
        return titles
    numbers = {r.get("id") for r in wanted}
    return [t for t in titles if t.tmdb in numbers]


def suggestions(meta, key: str, kind: str, number: int) -> list[dict]:
    """Ce que TMDB rapproche de ce titre."""
    path = f"/{'movie' if kind == 'film' else 'tv'}/{number}"
    found = meta.ranking(f"{path}/recommendations", key, 3, 14)
    return found if len(found) >= 20 else found + meta.ranking(f"{path}/similar", key, 2, 14)


def similar(library: Library, meta, key: str, title: Title, number: int) -> list[Title]:
    """Les titres proches présents dans l'abonnement ; sans fiche, les mieux notés de la même catégorie."""
    own = {t.id for t in library.versions(title)}
    found = []
    if key and number:
        try:
            found = library.matched(suggestions(meta, key, title.kind, number))
        except sources.SourceError:
            pass
    if len(found) < 6:
        near = sorted((t for t in library.titles if t.group == title.group), key=lambda t: -(t.rating if t.rating < 9.5 else 0))
        found = library.once(found + near[:40])
    return [t for t in found if t.id not in own][:30]


def for_you(library: Library, meta, key: str, kind: str, watched: list[Title], liked: list[Title]) -> list[Title]:
    """D'après ce que tu as regardé et ta liste. Le plus récent compte le plus."""
    seen = {t.id for t in watched}
    points, rows = {}, {}
    for place, title in enumerate(watched[:7] + [t for t in liked if t.id not in seen][:5]):
        name, year = clean(title.name)
        number = title.tmdb or meta.lookup(kind, name, title.year or year, 0, key, "").tmdb
        for rank, row in enumerate(suggestions(meta, key, kind, number)[:40] if number else []):
            rows[row["id"]] = row
            points[row["id"]] = points.get(row["id"], 0) + (1 - place * .05) * (1 - rank / 60)
    known = {v.id for t in watched + liked for v in library.versions(t)}
    found = library.matched(sorted(rows.values(), key=lambda r: -points[r["id"]]))
    return [t for t in found if t.id not in known][:40]


def local(library: Library, kind: str) -> Rows:
    """Avec les seules données de l'abonnement."""
    rows, titles, now = Rows(), library.titles, time.localtime().tm_year
    # Une note de 9,5 ou plus vient presque toujours d'une poignée de votes.
    rated = sorted((t for t in titles if 5 <= t.rating < 9.5), key=lambda t: (not t.poster, -t.rating, -t.year))
    rows.best = library.once(rated)
    newest = sorted(titles, key=lambda t: -t.added)
    rows.fresh = library.once(t for t in newest if t.added)
    rows.year = library.once(t for t in newest if (t.year or str(now) in t.name and library.names[t.id][1]) == now)
    groups: dict[str, list] = {}
    for title in newest:
        groups.setdefault(title.group, []).append(title)
    for number, _, words in GENRES[kind]:
        pattern = re.compile(rf"\b(?:{words})\b")
        found = [t for name, own in groups.items() if pattern.search(fold(name)) for t in own]
        if found:
            rows.genres[number] = library.once(sorted(found, key=lambda t: -t.added), 600)
    return rows


def online(library: Library, meta, kind: str, key: str) -> Rows:
    """Les classements de TMDB, réduits à ce que l'abonnement contient."""
    what, now = "movie" if kind == "film" else "tv", time.localtime().tm_year
    dated = {"primary_release_year": now} if kind == "film" else {"first_air_date_year": now}
    rows = Rows(online=True)
    rows.trending = library.matched(meta.ranking(f"/trending/{what}/week", key, 5, .5))
    rows.best = library.matched(meta.ranking(f"/{what}/top_rated", key, 12, 7))
    rows.year = library.matched(meta.ranking(f"/discover/{what}", key, 6, 1, sort_by="popularity.desc", **dated))
    return rows


def genre(library: Library, meta, kind: str, key: str, number: int) -> list[Title]:
    what = "movie" if kind == "film" else "tv"
    return library.matched(meta.ranking(f"/discover/{what}", key, 12, 3, sort_by="popularity.desc",
                                        with_genres=number))
