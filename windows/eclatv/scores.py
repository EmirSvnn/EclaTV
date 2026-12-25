"""Calendrier, scores et classements du football, par football-data.org. Süper Lig : calendrier d'openfootball."""
from __future__ import annotations

import io
import re
import threading
import time
from calendar import monthrange, timegm
from collections import deque
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from eclatv import sources
from eclatv.i18n import tr
from eclatv.sport import Event, same_sides, tokens

API = "https://api.football-data.org/v4"
PER_MINUTE = 9                 # le service en accepte 10
# Les douze compétitions de l'offre gratuite : code, nom, pays
COMPETITIONS = (("FL1", "Ligue 1", "France"), ("PL", "Premier League", "Angleterre"), ("PD", "La Liga", "Espagne"),
                ("SA", "Serie A", "Italie"), ("BL1", "Bundesliga", "Allemagne"), ("CL", "Ligue des champions", "Europe"),
                ("PPL", "Liga Portugal", "Portugal"), ("DED", "Eredivisie", "Pays-Bas"), ("ELC", "Championship", "Angleterre"),
                ("BSA", "Brasileirão", "Brésil"), ("WC", "Coupe du monde", "Monde"), ("EC", "Euro", "Europe"))
# Championnats dont aucun service gratuit ne donne les scores à jour : le calendrier seul, du domaine public.
PLAIN = "TR1"
PLAIN_NAME = "Süper Lig"
PLAIN_FILE = "https://raw.githubusercontent.com/openfootball/europe/master/turkey/{0}-{1:02}_tr1.txt"
TURKEY = timezone(timedelta(hours=3))
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
# Nom dans le fichier (sans les sponsors) → nom affiché, autre nom courant
CLUBS = {"Kasimpasa": ("Kasımpaşa", ""), "Kasımpaşa SK": ("Kasımpaşa", ""), "Gençlerbirligi": ("Gençlerbirliği", ""), "Çorum": ("Çorum FK", "Çorumspor"),
         "Amed": ("Amedspor", "Amed SK"), "İstanbul Başakşehir": ("Başakşehir", "İstanbul Başakşehir"), "Çaykur Rizespor": ("Rizespor", "Çaykur Rizespor"),
         "Atiker Konyaspor": ("Konyaspor", ""), "Aytemiz Alanyaspor": ("Alanyaspor", ""), "BB Erzurumspor": ("Erzurumspor", ""), "Gaziantep FK": ("Gaziantep FK", "Gaziantep")}
STATES = {"IN_PLAY": "direct", "PAUSED": "pause", "FINISHED": "fini", "AWARDED": "fini", "POSTPONED": "reporte",
          "SUSPENDED": "reporte", "CANCELLED": "reporte", "CANCELED": "reporte"}


@dataclass(slots=True, frozen=True)
class Team:
    name: str
    full: str = ""
    crest: str = ""

    def marks(self) -> tuple:
        return tokens(self.name), tokens(self.full or self.name)


@dataclass(slots=True, frozen=True)
class Fixture:
    id: int
    start: int
    home: Team
    away: Team
    code: str
    competition: str
    emblem: str = ""
    state: str = "avenir"      # avenir, direct, pause, fini ou reporte
    score: tuple = ()          # (domicile, extérieur)
    detail: str = ""           # « 15e journée », tirs au but
    plain: bool = False        # calendrier seul : jamais de score
    tbd: bool = False          # jour et heure pas encore fixés

    @property
    def live(self) -> bool:
        return self.state in ("direct", "pause")

    def is_event(self, event: Event) -> bool:
        """Est-ce la rencontre trouvée dans le guide ?"""
        if event.sport != "foot" or not event.sides or event.start and abs(event.start - self.start) > (4 * 86400 if self.plain else 3 * 3600):
            return False
        pair = tuple(map(tokens, event.sides))
        return any(same_sides(pair, (h, a)) for h in self.home.marks() for a in self.away.marks())


def followed(teams: list[dict], sport: str, names) -> bool:
    """Une des équipes suivies joue-t-elle ? « Inter » ne doit pas suivre « Inter Miami »."""
    for team in teams:
        if team.get("sport") in ("", None, sport):
            own = {tokens(team["name"]), tokens(team.get("full") or team["name"])}
            if any(tokens(n) in own for n in names if n):
                return True
    return False


def _team(value) -> Team:
    value = value if isinstance(value, dict) else {}
    full = str(value.get("name") or "")
    return Team(str(value.get("shortName") or full or "?"), full, str(value.get("crest") or ""))


def _moment(value) -> int:
    try:
        return timegm(time.strptime(str(value)[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0


def read_matches(answer) -> list[Fixture]:
    names = {code: name for code, name, _ in COMPETITIONS}
    found = []
    for item in (answer.get("matches") if isinstance(answer, dict) else None) or []:
        if not isinstance(item, dict) or not (start := _moment(item.get("utcDate"))):
            continue
        own = item.get("competition") or {}
        score = item.get("score") or {}
        full, state = score.get("fullTime") or {}, STATES.get(item.get("status"), "avenir")
        goals = (full.get("home"), full.get("away"))
        shoot = score.get("penalties") or {}
        detail = ""
        if state == "fini" and score.get("duration") == "PENALTY_SHOOTOUT" and shoot.get("home") is not None:
            detail = tr("Tirs au but : {0} – {1}").format(shoot["home"], shoot["away"])
            if None not in goals:       # le service ajoute les tirs au but au score
                goals = goals[0] - shoot["home"], goals[1] - shoot["away"]
        elif item.get("matchday") and item.get("stage") in (None, "REGULAR_SEASON", "LEAGUE_STAGE", "GROUP_STAGE"):
            detail = tr("Journée {0}").format(item["matchday"])
        code = str(own.get("code") or "")
        found.append(Fixture(int(item.get("id") or 0), start, _team(item.get("homeTeam")), _team(item.get("awayTeam")), code,
                             tr(names[code]) if code in names else str(own.get("name") or ""), str(own.get("emblem") or ""),
                             state, goals if None not in goals and state != "avenir" else (), detail))
    return found


def read_plain(text: str) -> list[Fixture]:
    """Le format « Football.TXT » : journées, dates, puis « 20:00  Équipe  v  Équipe »."""
    found, day, year, last, round_, clock = [], None, 0, 0, "", ""
    for line in text.splitlines():
        if line.startswith("▪"):
            number = re.search(r"\d+", line)
            round_, day = number.group() if number else "", None
            continue
        if when := re.match(r"\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) ([A-Z][a-z]{2}) (\d{1,2})(?: (\d{4}))?\s*$", line):
            month = MONTHS.index(when[1]) + 1 if when[1] in MONTHS else 0
            if when[3]:
                year, last = int(when[3]) - (month < 7), 1
            if not month or not last:
                day = None
                continue
            try:
                day, clock = date(year + (month < 7), month, int(when[2])), ""
            except ValueError:
                day = None
            continue
        sides = re.match(r"\s+(?:(\d{1,2}):(\d\d)\s+)?([^\s('].*?)\s+(?:v|\d{1,2}-\d{1,2}(?:\s*\([^)]*\))?)\s+([^\s(].*?)\s*$", line)
        if not day or not sides or "'" in line:
            continue
        away = re.sub(r"\s{2,}.*$", "", sides[4])
        if sides[1]:
            clock = int(sides[1]) % 24, int(sides[2]) % 60
        hour, minute = clock or (12, 0)
        start = int(datetime(day.year, day.month, day.day, hour, minute, tzinfo=TURKEY).timestamp())
        teams = [Team(*(CLUBS.get(n) or (n, ""))) for n in (sides[3], away)]
        late = re.search(r"postponed|cancelled|canceled|abandoned", line, re.I)
        found.append(Fixture(-(year * 1000 + len(found) + 1), start, *teams, PLAIN, PLAIN_NAME, state="reporte" if late else "avenir",
                             detail=tr("Journée {0}").format(round_) if round_ else "", plain=True, tbd=not clock))
    return found


def chunks(year: int, month: int) -> list[tuple[date, date]]:
    """Le mois en quatre morceaux : le service limite la durée d'une demande."""
    last = monthrange(year, month)[1]
    return [(date(year, month, a), date(year, month, b)) for a, b in ((1, 8), (9, 16), (17, 24), (25, last))]


class Scores:
    """Utilise le cache des fiches. Tout est appelé hors de l'interface."""

    def __init__(self, meta, key):
        self.meta, self.key = meta, key          # « key » est une fonction : la clé peut changer
        self.calls: deque = deque()
        self.lock = threading.Lock()

    @property
    def full(self) -> bool:
        """La prochaine demande devra-t-elle attendre ?"""
        now = time.monotonic()
        return sum(now - c <= 61 for c in tuple(self.calls)) >= PER_MINUTE

    def _wait(self) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                while self.calls and now - self.calls[0] > 61:
                    self.calls.popleft()
                if len(self.calls) < PER_MINUTE:
                    self.calls.append(now)
                    return
                rest = 61 - (now - self.calls[0])
            time.sleep(min(rest, 2))

    def _ask(self, path: str, days: float, **query):
        name = f"foot {path} {urlencode(sorted(query.items()))}"

        def ask():
            self._wait()
            try:
                return self.meta._json(f"{API}{path}" + (f"?{urlencode(query)}" if query else ""),
                                       {"X-Auth-Token": self.key()})
            except sources.SourceError as error:
                if error.code in (400, 401, 403):
                    raise sources.SourceError(tr("football-data.org refuse la clé ou cette compétition.")) from None
                if error.code == 429:
                    raise sources.SourceError(tr("Trop de demandes à football-data.org. Réessaie dans une minute.")) from None
                if error.code == 404:
                    return {}
                raise sources.SourceError(f"football-data.org : {error}") from None
        return self.meta._cached(name, days, ask)

    def between(self, first: date, last: date, fresh: bool = False) -> list[Fixture]:
        """« fresh » : des matchs sont en cours, le score doit être récent."""
        today = date.today()
        if last < today - timedelta(days=1):
            days = 30
        elif first <= today + timedelta(days=1):
            days = (1.4 if fresh else 10) / 1440
        else:
            days = .5
        # Un jour de plus de chaque côté : le service compte en heure universelle.
        return read_matches(self._ask("/matches", days, dateFrom=(first - timedelta(days=1)).isoformat(),
                                      dateTo=(last + timedelta(days=1)).isoformat()))

    def plain(self, year: int) -> list[Fixture]:
        """Toute la saison « year/year+1 » de la Süper Lig, sans clé."""
        def ask():
            sink = io.BytesIO()
            try:
                sources.download(PLAIN_FILE.format(year, (year + 1) % 100), sink)
            except sources.SourceError as error:
                if error.code == 404:      # saison pas encore publiée
                    return ""
                raise
            return sources._unzip(sink.getvalue()).decode("utf-8", "replace")
        return read_plain(self.meta._cached(f"foot {PLAIN} {year}", .5, ask))

    def table(self, code: str) -> list[tuple[str, list[dict]]]:
        """[(nom du groupe, lignes)]"""
        answer = self._ask(f"/competitions/{code}/standings", .04)
        result = []
        for part in answer.get("standings") or []:
            if part.get("type") not in (None, "TOTAL"):
                continue
            rows = [{"place": r.get("position"), "team": _team(r.get("team")), "played": r.get("playedGames"), "won": r.get("won"),
                     "draw": r.get("draw"), "lost": r.get("lost"), "gap": r.get("goalDifference"), "points": r.get("points")}
                    for r in part.get("table") or [] if isinstance(r, dict)]
            if rows:
                group = str(part.get("group") or "").replace("GROUP_", "").replace("Group ", "")
                result.append((tr("Groupe {0}").format(group) if len(group) == 1 else group, rows))
        return result

    def scorers(self, code: str) -> list[dict]:
        answer = self._ask(f"/competitions/{code}/scorers", .15, limit=30)
        return [{"place": i, "player": str((s.get("player") or {}).get("name") or "?"), "team": _team(s.get("team")),
                 "played": s.get("playedMatches"), "goals": s.get("goals"), "assists": s.get("assists"),
                 "penalties": s.get("penalties")}
                for i, s in enumerate(answer.get("scorers") or [], 1) if isinstance(s, dict)]


def day_of(start: int) -> date:
    return datetime.fromtimestamp(start).date()


def join(fixtures: list[Fixture], events: list[Event]) -> list[tuple[Fixture | None, Event | None]]:
    """Réunit le calendrier et le guide TV : chaque rencontre n'apparaît qu'une fois."""
    left = [e for e in events if e.start and not e.again]
    rows = []
    for fixture in fixtures:
        event = next((e for e in left if fixture.is_event(e)), None)
        if event:
            left = [e for e in left if e is not event]
            if fixture.plain:              # le guide TV connaît le vrai jour et la vraie heure
                fixture = replace(fixture, start=event.start, tbd=False, state="avenir")
        rows.append((fixture, event))
    return rows + [(None, e) for e in left]
