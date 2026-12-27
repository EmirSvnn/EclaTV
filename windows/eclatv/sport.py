"""Rencontres sportives reconnues dans le guide TV, avec toutes les chaînes qui les diffusent."""
from __future__ import annotations

import re
import sqlite3
import time
from bisect import bisect_left
from collections import Counter
from functools import lru_cache
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from eclatv.i18n import tr
from eclatv.epg import DAY, Programme
from eclatv.models import Channel, fold
from eclatv.models import plain as plain_letters

# Du plus précis au plus large : « football américain » avant « football ».
SPORTS = (
    ("combat", tr("Boxe, MMA et combat"), r"mma|ufc(?: ?\d+)?|ksw|bellator|pfl|oktagon|cage warriors|arts martiaux|free ?fight|"
     r"boxe|boxing|boks|boxen|boxeo|pugilato|kick ?-?boxing|muay ?-?thai|glory kick\w*|catch|wwe|aew|wrestling|"
     r"judo|karate|lutte|gures|sports? de combat"),
    ("basket", tr("Basket"), r"basket(?: ?-?ball)?|basketbol|baloncesto|w?nba|euroleague|euroligue|eurocup|betclic elite|ncaa"),
    ("rugby", tr("Rugby"), r"rugby|top ?14|pro ?d2|six nations|tournoi des (?:6|six) nations"),
    ("hand", tr("Handball"), r"hand ?-?ball|hentbol|balonmano|starligue"),
    ("volley", tr("Volley"), r"volley(?: ?-?ball)?|voleybol"),
    ("hockey", tr("Hockey"), r"hockey|nhl|eishockey"),
    ("us", tr("Foot US et baseball"), r"nfl|football americain|american football|super ?bowl|mlb|baseball"),
    ("tennis", tr("Tennis et padel"), r"tennis|tenis|atp|wta|roland[- ]garros|wimbledon|padel"),
    ("moteur", tr("Sports mécaniques"), r"formule ?[1-4e]|formula ?[1-4e]|f1|moto ?gp|moto ?[23]|superbike|motocross|"
     r"rallye|wrc|nascar|indycar|24 heures du mans|grand prix d\w*"),
    ("velo", tr("Cyclisme"), r"cyclisme|cycling|ciclismo|bisiklet|tour de france|giro|vuelta"),
    ("autre", tr("Autres sports"), r"golf|pga|biathlon|ski(?: alpin| de fond)?|snowboard|patinage|athletisme|athletics|natation|"
     r"snooker|darts|flechettes|cricket|badminton|equitation|escrime|gymnastique|surf|triathlon|petanque"),
    ("foot", tr("Football"), r"foot(?: ?-?ball)?|soccer|futbol|futebol|fussball|calcio|ligue ?[12]\+?|premier league|"
     r"la ?liga|bundesliga|serie a|champions league|ligue des champions|sampiyonlar ligi|europa league|ligue europa|"
     r"conference league|ligue conference|coupe de france|coupe du monde|world cup|dunya kupasi|super ?lig|eredivisie|"
     r"primeira liga|liga portugal|pro league|euro ?20\d\d|copa \w+|fa cup|carabao cup|league cup|championship|mls|uefa|"
     r"fifa|can ?20\d\d|coupe d'afrique|afcon|supercoupe|super cup|1\. lig"),
)
NAMES = {key: name for key, name, _ in SPORTS}
KINDS = [(key, re.compile(rf"(?<!\w)(?:{words})(?!\w)")) for key, _, words in SPORTS]
ANY = re.compile("|".join(rf"(?<!\w)(?:{words})(?!\w)" for _, _, words in SPORTS))
LOOSE = re.compile(ANY.pattern, re.I)          # sur le texte d'origine, majuscules comprises
CHANNEL = re.compile(r"sport|bein|dazn|espn|ligue ?1|rmc|foot|futbol|ufc|fight|golf|equipe|tivibu|eleven|setanta|(?<!\w)ppv|"
                     r"(?<!\w)nba|(?<!\w)f1|(?<!\w)wwe|combat")
PAIRED = {"foot", "basket", "rugby", "hand", "volley", "hockey", "us"}      # sans deux équipes, pas de match
NOT_LIVE = re.compile(r"magazine|(?<!\w)(?:resumes?|highlights?|best of|(?:avant|apres|pre|post)[- ]?match|pregame|debrief|"
                      r"documentaire|documentary|podcast|journal|news|haberleri|ozetleri|top buts|goals|preview|review|classics?|"
                      r"retro|les buts|tous les buts|talk ?show|l'avant|l'apres|countdown|weigh[- ]in|pesee|embedded|"
                      r"conference de presse|press conference|hors[- ]serie|emission)(?!\w)")
AGAIN = re.compile(r"(?<!\w)(?:rediff\w*|rerun|replay|differe|tekrar|wiederholung|wdh|repeticion)(?!\w)|\(r\)")
DIRECT = re.compile(r"(?<!\w)(?:en direct|direct|live|canli|en vivo|en directo|diretta)(?!\w)")
CLOCK = re.compile(r"\b\d{1,2}\s?[:hH]\s?\d{2}\b|\b\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?\b")
NIGHT = re.compile(r"(?<!\w)(?:ufc|ksw|bellator|oktagon|pfl|wrestlemania) ?\d+(?!\w)")
STRONG = re.compile(r"\s+(?:vs?\.?|versus|contre|@)\s+", re.I)
WEAK = re.compile(r"\s+[-–—x]\s+|\s*/\s*|\s*–\s*")
# Ce qui entoure un nom d'équipe sans en faire partie
LABEL = re.compile(r"^(?:journee|jour|day|matchday|week|semaine|round|groupe|group|finale?s?|demi|quart|huitiemes?|8emes?|saison|"
                   r"season|partie|part|episode|ep|match|multiplex|main card|prelims?|early|undercard|stage|etape|manche|"
                   r"qualifications?|qualif|essais|course|hafta|spieltag|j\d+|s\d+|e\d+|\d+\w{0,3})(?!\w)")
NOISE = {"fc", "ac", "as", "sc", "cf", "afc", "fk", "sk", "sv", "bk", "cd", "ca", "us", "ud", "rc", "ogc", "aj", "ssc", "club",
         "olympique", "stade", "de", "du", "la", "le", "les", "the", "of", "and", "et", "1", "04", "05", "09", "vfb", "vfl",
         "tsg", "calcio", "hotspur"}
VARIANT = {"feminines", "feminin", "feminine", "femmes", "women", "womens", "w", "ladies", "kadin", "frauen", "f", "u17", "u18", "u19", "u20",
           "u21", "u23", "ii", "b", "reserve", "espoirs", "jeunes"}
ALIASES = {
    "psg": "paris", "paris sg": "paris", "paris-sg": "paris", "paris saint germain": "paris", "paris saint-germain": "paris",
    "om": "marseille", "ol": "lyon", "lyonnais": "lyon", "losc": "lille", "asse": "saint etienne", "asm": "monaco",
    "st etienne": "saint etienne", "saint-etienne": "saint etienne", "ogcn": "nice", "rcl": "lens", "rcsa": "strasbourg",
    "paris fc": "parisfc", "paris football club": "parisfc", "rennais": "rennes", "stade rennais": "rennes", "wolves": "wolverhampton",
    "wolverhampton wanderers": "wolverhampton", "internazionale milano": "inter", "cologne": "koln", "leverkusen": "bayer leverkusen",
    "atleti": "atletico madrid", "bilbao": "athletic bilbao", "athletic": "athletic bilbao", "athletic club": "athletic bilbao",
    "sporting cp": "sporting", "sporting portugal": "sporting", "sporting clube portugal": "sporting",
    "man utd": "manchester united", "man united": "manchester united", "man city": "manchester city", "spurs": "tottenham",
    "barca": "barcelona", "barcelone": "barcelona", "fcb": "barcelona", "atletico": "atletico madrid",
    "atl madrid": "atletico madrid", "seville": "sevilla", "valence": "valencia",
    "juve": "juventus", "inter milan": "inter", "internazionale": "inter", "ac milan": "milan", "milan ac": "milan", "naples": "napoli",
    "as rome": "roma", "rome": "roma", "bayern munich": "bayern", "bayern munchen": "bayern", "fc bayern": "bayern",
    "bvb": "dortmund", "borussia dortmund": "dortmund", "gala": "galatasaray", "gs": "galatasaray", "fb": "fenerbahce",
    "bjk": "besiktas", "allemagne": "germany", "almanya": "germany", "deutschland": "germany", "angleterre": "england",
    "ingiltere": "england", "espagne": "spain", "ispanya": "spain", "italie": "italy", "italya": "italy",
    "turquie": "turkey", "turkiye": "turkey", "pays-bas": "netherlands", "hollanda": "netherlands", "belgique": "belgium",
    "belcika": "belgium", "fransa": "france", "bresil": "brazil", "brezilya": "brazil", "argentine": "argentina", "arjantin": "argentina",
    "portekiz": "portugal", "maroc": "morocco", "fas": "morocco", "algerie": "algeria", "cezayir": "algeria", "tunisie": "tunisia",
    "etats-unis": "usa", "croatie": "croatia", "suisse": "switzerland", "ecosse": "scotland", "pays de galles": "wales",
    "irlande": "ireland", "japon": "japan", "mexique": "mexico"}


@dataclass
class Event:
    sport: str
    title: str
    sides: tuple = ()             # deux noms, ou rien pour une soirée ou une course
    competition: str = ""
    start: int = 0                # 0 : seule une chaîne dédiée l'annonce, sans horaire
    stop: int = 0
    shows: list = field(default_factory=list)      # (chaîne, émission ou None, en direct annoncé)
    again: bool = False           # sans doute une rediffusion
    day: int = 0                  # jour écrit dans le nom de la chaîne
    said: str = ""                # date et heure telles que le nom les donne, sans fuseau connu
    general: bool = False         # les chaînes PPV dont le nom ne dit pas ce qui passe

    def live(self, now: float) -> bool:
        return bool(self.start) and self.start <= now < self.stop


def kind(text: str) -> str:
    return next((key for key, words in KINDS if words.search(text)), "")


@lru_cache(20000)
def tokens(side: str) -> frozenset:
    name = re.sub(r"\s+", " ", re.sub(r"[^\w' -]", " ", fold(side))).strip()
    name = ALIASES.get(name, name)
    words = [w for w in re.split(r"[\s\-']+", name) if w]
    useful = [w for w in words if w not in NOISE and not (len(w) == 1 and w not in VARIANT)]
    useful = [w for w in useful if not w.isdigit()] or useful       # « Rennes 1901 », « Brest 29 »
    joined = " ".join(w for w in useful if w not in VARIANT)
    useful = ALIASES.get(joined, joined).split() + [w for w in useful if w in VARIANT]
    return frozenset(useful or words)


def same_side(a: frozenset, b: frozenset) -> bool:
    return bool(a and b) and a & VARIANT == b & VARIANT and (a <= b or b <= a)


def same_sides(a, b) -> bool:
    return len(a) == len(b) == 2 and (same_side(a[0], b[0]) and same_side(a[1], b[1])
                                      or same_side(a[0], b[1]) and same_side(a[1], b[0]))


def _side(text: str) -> str:
    text = re.sub(r"^\W*(?:en direct|direct|live|canl[ıi]|en vivo)\b\W*", "", text.strip(" -–—.*'\"“”«»"), flags=re.I)
    return re.sub(r"\W*(?:en direct|direct|live|canl[ıi]|rediffusion|main card|prelims?)$", "", text, flags=re.I).strip(" -–—.*'\"«»")


def _good(side: str) -> bool:
    plain = fold(side)
    return 2 <= len(plain) <= 40 and len(plain.split()) <= 5 and any(c.isalpha() for c in plain) \
        and not LABEL.match(plain) and not ANY.fullmatch(plain) and not NOT_LIVE.search(plain) \
        and not (ANY.search(plain) and not tokens(ANY.sub(" ", plain)) - {""})


def versus(text: str) -> tuple:
    """« Ligue 1 : PSG - OM » → (« PSG », « OM »)."""
    text = re.sub(r"\bvs?\.\s", "vs ", CLOCK.sub(" ", text), flags=re.I)
    segments = [s for s in re.split(r"[:|•\n(){}\[\],;]|\.\s", text) if s.strip()]
    for pattern in (STRONG, WEAK):
        for segment in segments:
            parts = [_side(p) for p in pattern.split(segment)]
            if len(parts) > 2:                   # « Ligue 1 - PSG - OM », « PSG - OM - 15e journée »
                parts = [p for p in parts if _good(p) and not ANY.search(fold(p))]
            elif len(parts) == 2 and pattern is WEAK and any(ANY.match(fold(p)) for p in parts):
                continue
            elif len(parts) == 2 and pattern is STRONG:       # « Ligue 1 PSG vs OM », « Premier League - Arsenal v Chelsea »
                parts = [_side(WEAK.split(parts[0])[-1]), _side(WEAK.split(parts[1])[0])]
                parts = [_side(LOOSE.sub(" ", p)) if LOOSE.match(p) else p for p in parts]
            if len(parts) == 2 and all(_good(p) for p in parts) and tokens(parts[0]) != tokens(parts[1]):
                return tuple(parts)
    for segment in segments:                     # « PSG-OM », seulement si les deux noms sont connus
        parts = segment.strip().split("-")
        if len(parts) == 2 and all(fold(p.strip()) in ALIASES or fold(p.strip()) in ALIASES.values() for p in parts):
            return tuple(p.strip() for p in parts)
    return ()


def competition(title: str, sides: tuple) -> str:
    """Ce que le titre dit d'autre que les équipes."""
    for part in re.split(r"[:|•\n()\[\]]|\.\s|\s[-–—]\s", CLOCK.sub(" ", title)):
        part = _side(part)
        if part and ANY.search(fold(part)) and not any(s and s in part for s in sides) and len(part) < 60:
            key = fold(part)
            if key not in ("football", "foot", "soccer", "futbol", "basket", "basketball", "rugby", "tennis", "sport", "handball",
                           "boxe", "mma", "volley", "hockey", "volleyball"):
                return part
    return ""


def _event_name(title: str) -> str:
    title = _side(re.sub(r"\s+", " ", AGAIN.sub(" ", CLOCK.sub(" ", title))))
    return title[:90]


def _words(title: str) -> frozenset:
    return frozenset(w for w in re.findall(r"\w+", DIRECT.sub(" ", fold(title))) if len(w) > 1 or w.isdigit())


def _same_name(a: frozenset, b: frozenset) -> bool:
    numbers = lambda words: {w for w in words if w.isdigit()}
    if numbers(a) != numbers(b) and numbers(a) and numbers(b):
        return False
    return len(a & b) >= .6 * min(len(a), len(b)) and bool(a & b)


def read(path, source_id: str, begin: float, end: float):
    """Émissions du guide entre deux moments. Connexion à part : appelé hors de l'interface."""
    db = sqlite3.connect(path, timeout=10)
    try:
        yield from db.execute("SELECT epg, start, stop, title, substr(text,1,500) FROM programmes "
                              "WHERE source=? AND start>? AND start<?", (source_id, int(begin), int(end)))
    finally:
        db.close()


@lru_cache(60000)
def _hints(text: str) -> bool:
    """Ce texte parle-t-il de sport ? Les mêmes titres reviennent souvent dans un guide."""
    return bool(ANY.search(fold(text)))


def find(rows, channels: dict[str, list[Channel]], lines: list[Channel], shift: int = 0) -> list[Event]:
    """« channels » : identifiant du guide → chaînes visibles. « lines » : toutes les chaînes visibles."""
    sporty = {epg for epg, own in channels.items()
              if any(CHANNEL.search(fold(f"{c.name} {c.group}")) for c in own)}
    found, others = [], []                       # reconnus ; et le reste, où les deux noms peuvent se cacher
    for epg, start, stop, title, text in rows:
        if epg not in channels:
            continue
        if epg not in sporty and not _hints(title) and not _hints(text[:160]):
            continue
        head = fold(f"{title}\n{text[:160]}")
        plain = fold(title)
        if NOT_LIVE.search(plain) or stop - start < 1500 or stop - start > 9 * 3600:
            continue
        show = (epg, start + shift, stop + shift, title, text)
        sport = kind(plain) or kind(head) or next((k for c in channels[epg] if (k := kind(fold(c.name)))), "")
        first = text.split("\n", 1)[0][:140]
        sides = versus(title) or versus(first)
        if not sport and sides and epg in sporty and (STRONG.search(title) or STRONG.search(first)):
            sport = "autre"
        if sport and (sides or sport not in PAIRED or "multiplex" in plain):
            if not sides and not (kind(plain) or epg in sporty):
                continue
            found.append((show, sport, sides))
        else:
            others.append((show, head + fold(text[160:])))
    events: list[list] = []                     # (événement, équipes, mots, émissions)
    found.sort(key=lambda f: f[0][1])
    index: dict[str, list] = {}
    for show, sport, sides in found:
        _, start, stop, title, text = show
        pair, words = tuple(map(tokens, sides)), _words(_event_name(title))
        night = NIGHT.search(fold(title))
        clues = {w for side in pair for w in side} or set(words)
        if night:
            clues.add(night.group())
        near = {}
        for clue in clues:                       # seules les rencontres qui partagent un mot sont comparées
            if own := index.get(clue):
                if len(own) > 20:                # celles qui sont finies ne peuvent plus rien recevoir
                    own[:] = [e for e in own if e[0].stop - 600 > start]
                near.update((id(e), e) for e in own)
        for entry in near.values():
            event, own_pair, own_words, shows = entry
            if start >= event.stop - 600 or stop <= event.start + 600:
                continue
            own_night = night and NIGHT.search(fold(shows[0][3]))
            if own_night and night.group() == own_night.group():
                shows.append(show)               # « UFC 312 » et « UFC 312 : Dupont vs Martin »
                if sides and not own_pair:
                    event.sides, event.title, entry[1] = sides, " – ".join(sides), pair
                    event.competition = competition(title, sides) or event.competition
                break
            if (sport == event.sport or "autre" in (sport, event.sport)) \
                    and (same_sides(pair, own_pair) if pair or own_pair else _same_name(words, own_words)):
                shows.append(show)
                if event.sport == "autre":
                    event.sport = sport
                if not event.competition:
                    event.competition = competition(f"{title}\n{text[:140]}", sides)
                break
        else:
            name = " – ".join(sides) if sides else _event_name(title)
            entry = [Event(sport, name, sides, competition(f"{title}\n{text[:140]}", sides), start, stop),
                           pair, words, [show]]
            events.append(entry)
            for clue in clues:
                index.setdefault(clue, []).append(entry)
    _add_quiet_shows(events, others)
    result, past, recent = [], [], {}
    for event, pair, words, shows in events:
        starts = Counter(s[1] for s in shows)
        event.start = max(starts, key=lambda s: (starts[s], -s))
        event.stop = max(s[2] for s in shows if s[1] <= event.start + 5400)
        marked = [bool(AGAIN.search(fold(f"{s[3]}\n{s[4][:200]}"))) for s in shows]
        clues = {w for side in pair for w in side} or set(words)
        earlier = any(o.sport == event.sport and 0 < event.start - o.start < 30 * 3600 and event.start >= o.stop - 600
                      and (same_sides(pair, p) if pair else not p and _same_name(words, w)) for clue in clues
                      for o, p, w in recent.get(clue, ()))
        if event.sport == "foot" and (said := kind(fold(event.competition))):
            event.sport = said                   # « South Africa – England », mais « Test Cricket »
        event.again = all(marked) or earlier
        seen = set()
        for show, repeated in zip(shows, marked):
            for channel in channels[show[0]]:
                if channel.id not in seen:
                    seen.add(channel.id)
                    direct = bool(DIRECT.search(fold(f"{show[3]}\n{show[4][:200]}"))) and not repeated
                    event.shows.append((channel, Programme(show[1], show[2], show[3], show[4]), direct))
        past.append((event, pair, words))
        for clue in clues:
            recent.setdefault(clue, []).append(past[-1])
        result.append(event)
    return _dedicated(result, past, lines)


def _add_quiet_shows(events, others) -> None:
    """« Soirée Ligue 1 », dont seul le résumé cite les deux équipes, rejoint le match."""
    others.sort(key=lambda o: o[0][1])
    starts = [show[1] for show, _ in others]
    for event, pair, _, shows in events:
        if len(pair) != 2:
            continue
        keys = [max(side - VARIANT or side, key=len) for side in pair]
        if min(map(len, keys)) < 4:
            continue
        patterns = [re.compile(rf"(?<!\w){re.escape(k)}(?!\w)") for k in keys]
        for show, text in others[bisect_left(starts, event.start - 4 * 3600):bisect_left(starts, event.start + 5400)]:
            if show[2] > event.start + 1800 and all(p.search(text) for p in patterns):
                shows.append(show)


# --- Chaînes ouvertes pour une soirée : « PPV 4 | UFC 312 », « doumbe vs jake paul » ---
# La télé fait la même chose dans assets/sport.js.
PAID = re.compile(r"(?<!\w)(?:ppv ?#?\d*|pay[- ]?per[- ]?view)(?!\w)")
SPECIAL = re.compile(r"(?<!\w)(?:events?|evenements?|etkinlik(?:ler)?|special)(?!\w)")
NOTHING = re.compile(r"no (?:event|stream|game|match|signal)|off ?air|offline|aucun|pas d'evenement|coming soon|(?<!\w)tb[ad](?!\w)|to be announced|not started|stand ?by")
SHOWN = re.compile(r"(?<!\w)(?:fight night|royal rumble|summer ?slam|wrestlemania|survivor series|money in the bank|elimination chamber|backlash|"
                   r"clash (?:at|in|of) \w+|night of champions|bad blood|crown jewel|power slap|bkfc|misfits|rizin|one championship|"
                   r"premier boxing|top rank|contender series|hexagone|glory \d+|cage warriors)(?!\w)")
GENERAL = set("ppv ufc wwe aew mma boxing boxe boks box fight fights combat catch wrestling dazn espn event events evenement evenements live direct main "
              "hd fhd uhd sd 4k 8k hevc raw vip h265 h264 fps channel chaine tv sport sports pay per view network plus pass feed backup multi card the "
              "fr us uk en usa eng tr de es it pt nl ca be ar only official stream on all special vs".split())
QUALITY = re.compile(r"\b(?:4k|8k|uhd|fhd|hd|sd|hevc|raw|vip|h\.?26[45]|\d{2} ?fps|1080[pi]?|720p|3840p|2160p)\b", re.I)
COUNTRY = re.compile(r"^\W*[A-Z]{2,3}\s*[|:\-–]\s*")
COUNTER = re.compile(r"\b(?:ppv|pay[- ]?per[- ]?view|(?:live |special )?events?|channel|ch)\b\s*#?\d*\b", re.I)
LEAGUES = {
    "basket": "hawks celtics nets hornets bulls cavaliers mavericks nuggets pistons warriors rockets pacers clippers lakers grizzlies heat bucks timberwolves "
              "pelicans knicks thunder magic 76ers sixers suns blazers kings spurs raptors jazz wizards",
    "us": "cardinals falcons ravens bills panthers bears bengals browns cowboys broncos lions packers texans colts jaguars chiefs raiders chargers rams dolphins "
          "vikings patriots saints giants jets eagles steelers 49ers seahawks buccaneers titans commanders yankees sox mets dodgers cubs astros braves phillies "
          "padres mariners rangers orioles rays twins guardians tigers royals angels athletics brewers pirates reds rockies diamondbacks nationals marlins",
    "hockey": "bruins sabres flames hurricanes blackhawks avalanche stars oilers panthers kings wild canadiens predators devils islanders rangers senators flyers "
              "penguins sharks kraken blues lightning leafs canucks knights capitals jets ducks wings"}
LEAGUES = {name: set(words.split()) for name, words in LEAGUES.items()}
NATIONS = set("germany england spain italy turkey netherlands belgium france brazil argentina portugal morocco algeria tunisia usa croatia switzerland scotland "
              "wales ireland japan mexico".split())
CLUBS = (set(ALIASES.values()) - NATIONS) | set("arsenal chelsea liverpool everton newcastle fulham brentford brighton burnley sunderland leeds villa benfica porto "
                                                "ajax feyenoord celtic lazio atalanta fiorentina torino bologna betis girona osasuna getafe auxerre angers "
                                                "toulouse nantes metz lorient trabzonspor basaksehir samsunspor konyaspor".split())
MONTHS = {"jan": 1, "fev": 2, "feb": 2, "mar": 3, "avr": 4, "apr": 4, "mai": 5, "may": 5, "jun": 6, "juin": 6, "jul": 7, "juil": 7, "aou": 8, "aug": 8,
          "sep": 9, "oct": 10, "nov": 11, "dec": 12}
ZONES = {"et": "America/New_York", "est": "America/New_York", "edt": "America/New_York", "ct": "America/Chicago", "pt": "America/Los_Angeles", "pst": "America/Los_Angeles",
         "pdt": "America/Los_Angeles", "uk": "Europe/London", "bst": "Europe/London", "gmt": "UTC", "utc": "UTC", "cet": "Europe/Paris", "cest": "Europe/Paris",
         "paris": "Europe/Paris", "trt": "Europe/Istanbul"}
HOUR = re.compile(r"(?<![\w:/.-])(\d{1,2})(?:\s?[:h]\s?(\d{2})(?::\d{2})?)?\s?(am|pm)?(?:\s?\(?(" + "|".join(ZONES) + r")\b\)?)?(?![\w:/.])")
ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
DAYS = re.compile(r"(?<![\w:/.-])(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?(?![\w/.-])")
NAMED = re.compile(r"(?<!\w)(?:(\d{1,2})(?:st|nd|rd|th|er)? (jan|fev|feb|mar|avr|apr|mai|may|juin|jun|juil|jul|aou|aug|sep|oct|nov|dec)[a-z]*|"
                   r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (\d{1,2})(?:st|nd|rd|th)?)(?!\w)")
STOP = re.compile(r"\s*\(?\b(?:stop|end|fin)\s?[:=].*$", re.I)


def _date(year, month, day):
    try:
        return datetime(year, month, day)
    except ValueError:
        return None


def when(text: str, now: float) -> tuple[int, int, str, str]:
    """Date et heure écrites dans un nom : (début sûr, jour, ce qui est annoncé, nom sans la date).
    Sans fuseau, l'heure est montrée telle quelle : la deviner ferait rater le combat."""
    text = STOP.sub("", text)
    plain, today = fold(text), datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if len(plain) != len(text):                 # une lettre qui se déplie : les places ne correspondent plus
        text = plain
    day, spans = None, []
    if m := ISO.search(plain):
        day = _date(*map(int, m.groups()))
    elif m := NAMED.search(plain):
        day = _date(today.year, MONTHS[m[2] or m[3]], int(m[1] or m[4]))
    elif m := DAYS.search(plain):
        a, b = int(m[1]), int(m[2])
        near = [d for d in (_date(y, *p) for y in (today.year, today.year - 1, today.year + 1) for p in ((b, a), (a, b))) if d]
        day = min(near, key=lambda d: abs(d - today)) if near else None
    if day and not ISO.search(plain) and today - day > timedelta(days=200):
        day = _date(day.year + 1, day.month, day.day)
    if day and not -4 <= (day - today).days <= 60:
        day = None
    if day:
        spans.append(m.span())
    start, hour = 0, ""
    for h in HOUR.finditer(plain):
        if not (h[2] or h[3]) or any(a < h.end() and h.start() < b for a, b in spans):
            continue
        number, minute = int(h[1]), int(h[2] or 0)
        if h[3]:
            number = number % 12 + (12 if h[3] == "pm" else 0)
        if number > 23 or minute > 59:
            continue
        spans.append(h.span())
        hour = f"{number:02}:{minute:02}"
        if h[4]:
            try:
                zone = ZoneInfo(ZONES[h[4]])
            except (KeyError, OSError, ValueError):
                break
            there = day or datetime.fromtimestamp(now, zone)
            start = int(datetime(there.year, there.month, there.day, number, minute, tzinfo=zone).timestamp())
        break
    for a, b in sorted(spans, reverse=True):
        text = text[:a] + " " + text[b:]
    said = " ".join(x for x in (f"{day:%d/%m}" if day else "", hour) if x) if not start else ""
    return start, int(day.timestamp()) if day else 0, said, re.sub(r"\bstart\s?[:=]", " ", text, flags=re.I)


def league(sides) -> str:
    """Le sport de deux équipes connues, sinon rien : ce sont sans doute deux combattants."""
    ends = [fold(s).split()[-1] for s in sides if s.split()]
    if len(ends) == 2:
        for name, teams in LEAGUES.items():
            if ends[0] in teams and ends[1] in teams:
                return name
        names = [" ".join(sorted(tokens(s) - VARIANT)) for s in sides]
        if any(n in CLUBS for n in names) or all(n in NATIONS for n in names):
            return "foot"
    return ""


def proper(side: str) -> str:
    return side.title() if side.islower() or side.isupper() and len(side) > 4 else side


def _dedicated(events, past, lines) -> list[Event]:
    """« PPV 4 | UFC 312 », « Ligue 1+ 3 : PSG vs OM », « doumbe vs jake paul »."""
    now, extra, general = time.time(), [], Event("combat", tr("Chaînes PPV"), general=True)
    for channel in lines:
        name = plain_letters(channel.source_name or channel.name)
        plain, group = fold(name), fold(channel.group)
        named, grouped = kind(plain), kind(group)
        paid = bool(PAID.search(plain) or PAID.search(group))
        special = paid or bool(SPECIAL.search(plain) or SPECIAL.search(group))
        strong = bool(STRONG.search(name))
        if not named and not grouped and not special and not (strong and CHANNEL.search(group)):
            continue
        start, day, said, bare = when(name, now)
        if day and day < now - 2 * DAY or start and start < now - 8 * 3600:
            continue                                 # le nom n'a pas encore été changé depuis la dernière soirée
        bare = re.sub(r"\s+", " ", COUNTER.sub(" : ", QUALITY.sub(" ", COUNTRY.sub("", bare)))).strip(" :|-–•")
        sides = tuple(map(proper, versus(bare))) if strong or (named or grouped) and WEAK.search(bare) else ()
        number, title = NIGHT.search(plain), ""
        sport = named or league(sides) or grouped or ("combat" if paid else "autre" if sides else "")
        if not sides and number:
            title = number.group().upper()
        elif not sides and special and sport == "combat" and not NOTHING.search(plain):
            own = {w for w in re.findall(r"\w+", fold(bare)) if w not in GENERAL and not w.isdigit()}
            if own and named == "combat" or SHOWN.search(plain):
                title = re.sub(r"\s*[:|•]\s*", " : ", bare)[:70].strip(" :")
        if not sides and not title:
            if paid and sport == "combat":
                general.shows.append((channel, None, False))
            continue
        pair, words = tuple(map(tokens, sides)), _words(number.group() if number else bare)
        near = [e for e, p, w in past if e.stop > now and e.start < now + 2 * DAY
                and (same_sides(pair, p) if pair else words <= w or number and number.group() in fold(f"{e.competition} {e.shows and e.shows[0][1] and e.shows[0][1].title}"))]
        if not near:
            near = [e for e, p, w in extra if (same_sides(pair, p) if pair else not p and words == w or number and number.group() in fold(e.competition))]
        if near:
            event = min(near, key=lambda e: (e.again, e.start))
            if event.sport == "autre" and sport != "autre":
                event.sport = sport
            if not event.start and (start or said and not event.said):        # une autre chaîne donne l'heure, ou la donne mieux
                event.start, event.stop, event.day, event.said = start, start + 6 * 3600 if start else 0, day, said
        else:
            event = Event(sport, " – ".join(sides) if sides else title, sides, competition(bare, sides) if sides else "", start, start + 6 * 3600 if start else 0, day=day, said=said)
            extra.append((event, pair, words))
        if all(channel.id != c.id for c, _, _ in event.shows):
            event.shows.append((channel, None, False))
    return events + [e for e, _, _ in extra] + ([general] if general.shows else [])
