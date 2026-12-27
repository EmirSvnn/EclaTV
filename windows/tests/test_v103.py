"""Version suivante : le foot d'abord, puis les combats, puis les autres sports."""
import time

from eclatv import sport
from eclatv.models import Channel
from eclatv.sport_view import SportPage


def test_sport_order():
    now = int(time.time())
    event = lambda kind, name, again=False: sport.Event(kind, name, tuple(name.split(" – ")), "", now - 600, now + 6000, again=again)
    page = SportPage.__new__(SportPage)
    page.events = [event("hockey", "A – B"), event("combat", "C – D"), event("foot", "E – F", True), event("foot", "G – H")]
    shown = []

    class Fake:
        def __getattr__(self, name):
            return lambda *a, **k: Fake()
    for name in ("tools", "pages", "fix", "wall", "count", "empty"):
        setattr(page, name, Fake())
    page.search = type("S", (), {"text": lambda s: ""})()
    page.again = type("A", (), {"isChecked": lambda s: True})()
    page.window = type("W", (), {"store": type("T", (), {"teams": []})()})()
    page.model = type("M", (), {"rows": [], "show": lambda s, rows: shown.extend(rows)})()
    page.calendar = page.tables = page.asking = None
    page.view = SportPage.LIVE
    SportPage.refresh(page)
    assert [e.title for e in shown] == ["G – H", "E – F", "C – D", "A – B"]
    views = [r[1] for r in SportPage.entries(page)]
    assert views.index(page.TOMORROW) < views.index("foot") < views.index("combat") < views.index("hockey") < views.index(page.TEAMS)


def test_cricket_is_not_football():
    now = int(time.time())
    rows = [("a", now, now + 9000, "Test Cricket: South Africa v England", "Football"),
            ("b", now, now + 9000, "South Africa v England", "World Cup football")]
    own = {k: [Channel(k, f"SPORT {k}", "u")] for k in "ab"}
    found = sport.find(rows, own, [])
    assert {e.sport for e in found if "Cricket" in e.competition} == {"autre"}
