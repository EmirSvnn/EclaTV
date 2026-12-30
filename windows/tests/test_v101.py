"""Version 1.0.1 : combats PPV, flèches, barre de lecture, ordre des pays et rangement à la souris."""
import json
import time
from types import SimpleNamespace


from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from eclatv import share, sport
from eclatv.models import Channel
from test_v1 import box, meet, window      # noqa: F401  (window est une fixture)

NOW = time.mktime((2026, 12, 26, 0, 10, 0, 0, 0, -1))


def named(monkeypatch, *names):
    monkeypatch.setattr(sport.time, "time", lambda: NOW)
    return sport.find([], {}, [Channel(str(i), n, "u", g) for i, (n, g) in enumerate(names)])


def test_fights_without_a_guide(monkeypatch):
    found = named(monkeypatch, ("doumbe vs jake paul", "FR| PPV"), ("FR: DOUMBE VS JAKE PAUL HD", "US| PPV EVENTS"),
                  ("PPV 5: UFC Fight Night", "US| PPV"), ("PPV 6: Lakers vs Celtics", "US| PPV"), ("UFC PPV 1", "US| PPV"),
                  ("PPV 7: NO EVENT STREAMING NOW", "US| PPV"), ("24/7 Batman vs Superman", "FR| CINEMA"), ("France 2", "FR| TNT"))
    assert [(e.sport, e.title, len(e.shows), e.general) for e in found] == [
        ("combat", "Doumbe – Jake Paul", 2, False), ("combat", "UFC Fight Night", 1, False), ("basket", "Lakers – Celtics", 1, False), ("combat", "Chaînes PPV", 2, True)]


def test_time_in_a_name_is_only_sure_with_its_zone(monkeypatch):
    zone, said, old = (named(monkeypatch, (n, "PPV")) for n in (
        "PPV 3 Fury vs Usyk Dec 26 @ 9:00 PM UK", "PPV 3 Fury vs Usyk 26/12 21:00", "PPV 3 Fury vs Usyk 23/12 21:00"))
    assert zone[0].start and time.gmtime(zone[0].start)[:5] == (2026, 12, 26, 21, 0) and not zone[0].said
    assert not said[0].start and said[0].said == "26/12 21:00" and said[0].day
    assert not old


def click(slider, x, kind=QEvent.Type.MouseButtonPress):
    point = QPointF(x, slider.height() / 2)
    button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
    held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
    event = QMouseEvent(kind, point, slider.mapToGlobal(point), button, held, Qt.KeyboardModifier.NoModifier)
    {QEvent.Type.MouseButtonPress: slider.mousePressEvent, QEvent.Type.MouseMove: slider.mouseMoveEvent, QEvent.Type.MouseButtonRelease: slider.mouseReleaseEvent}[kind](event)


def test_click_in_the_middle_of_the_bar(window, monkeypatch):
    places = []
    monkeypatch.setattr(window, "_seek", places.append)
    window.seek.resize(615, 20)
    window.seek.setRange(0, 6000)
    click(window.seek, 307.5)
    assert window.seek.isSliderDown() and not places
    click(window.seek, 307.5, QEvent.Type.MouseButtonRelease)
    assert places and abs(places[0] - 3000) <= 10
    click(window.seek, 100)
    click(window.seek, 457.5, QEvent.Type.MouseMove)
    click(window.seek, 457.5, QEvent.Type.MouseButtonRelease)
    assert abs(places[1] - 4500) <= 10


def test_one_press_and_two(window, monkeypatch):
    places, clock = [], [100.0]
    monkeypatch.setattr(window, "_seek", places.append)
    monkeypatch.setattr("eclatv.app.time", SimpleNamespace(**{**vars(time), "monotonic": lambda: clock[0]}))
    window.film = SimpleNamespace(place=1000.0, over=True)
    window._tap(1)
    window._land()
    clock[0] += .3
    window._tap(1)
    window._land()
    clock[0] += .3
    window._tap(1)
    window._land()
    clock[0] += 5
    window._tap(-1)
    window._land()
    window.film = None
    assert places == [1010, 1030, 1060, 990]


def test_voice_button_says_its_level(window):
    window.set_voices(2)
    assert window.voice_button.isChecked() and "Fort" in window.voice_button.text()
    window.set_voices(0)
    assert not window.voice_button.isChecked() and window.voice_button.text() == "Voix claires"


def test_countries_in_order(window):
    from eclatv.categories_view import Categories, Order
    window.show_mode("tv")
    dialog = Categories(window, window)
    order = Order(dialog, {"FR": ["a", "b"], "TR": ["c"], "DE": ["d"]}, [])
    for name in ("DE", "TR"):
        item = next(i for i in map(order.list.item, range(3)) if i.data(Qt.ItemDataRole.UserRole)[0] == name)
        item.setCheckState(Qt.CheckState.Checked)
    assert order.codes() == ["DE", "TR"] and order.list.item(0).text().startswith("1.  ") and order.list.item(2).data(Qt.ItemDataRole.UserRole)[0] == "FR"
    dialog.put_first("TR", "FR")
    assert [n[:2] for n in dialog.groups.names()] == ["TR"] * 3 + ["FR"] * 3


def test_move_lines_with_the_mouse(window):
    role = Qt.ItemDataRole.UserRole
    window.show_mode("tv")
    groups = lambda: [window.categories.item(i).data(role) for i in range(3, window.categories.count())]
    assert not window._own_category(0) and window._own_category(3)
    before = groups()
    window._move_category(5, 3)
    assert groups() == [before[2], before[0], before[1], *before[3:]]
    window._move_category(3, window.categories.count())
    assert groups() == [before[0], before[1], *before[3:], before[2]]
    window.pick_category("FR | 1")
    ids = lambda: [c.id for c in window.model.rows]
    assert ids() == ["1", "7"]
    window._move_channel(1, 0)
    assert ids() == ["7", "1"] and [c.id for c in window.channels if c.group == "FR | 1"] == ["7", "1"]
    window.view = window.ALL
    assert not window._sortable()


def test_channel_order_reaches_the_other_device(tmp_path):
    store, _, a = box(tmp_path / "a")
    other, _, b = box(tmp_path / "b", name="Salon")
    store.set_order("c:FR | Sport", ["12", "7"])
    meet(a, b)
    assert other.lines("FR | Sport") == ["12", "7"]
    assert json.loads(a.packet())["etat"][share.source_key(store.sources[0])]["principal"]["o"]["c:FR | Sport"][1] == ["tv:12", "tv:7"]


def test_news_once_after_an_update(window):
    from eclatv import VERSION, news
    assert not news.since(VERSION) and list(news.since("1.0.0")) == ["1.0.9", "1.0.8", "1.0.7", "1.0.6", "1.0.5", "1.0.4", "1.0.3", "1.0.2", "1.0.1"] and list(news.since(""))
    window.show()
    window._show_news()
    boxes = lambda: [d for d in window.findChildren(news.News) if d.isVisible()]
    assert window.store.settings["seen"] == VERSION and len(boxes()) == 1
    boxes()[0].close()
    window._show_news()
    assert not boxes()
    window.store.settings["seen"], window.store.sources = "", []        # première installation
    window._show_news()
    assert not boxes() and window.store.settings["seen"] == VERSION


def test_arrows_only_with_a_bar(window):
    on = lambda: [s.isEnabled() for s in window.arrow_shortcuts]
    window.timeline.hide()
    window._arrows()
    assert on() == [False, False]
    window.show()
    window.stage.show()
    window.timeline.show()
    window._arrows()
    assert on() == [window.timeline.isVisibleTo(window)] * 2 == [True, True]
    window._arrows(window.search)
    assert on() == [False, False]


def test_hidden_tracks(window):
    from eclatv.store import Store
    from eclatv.tracks_view import Found, code, group, wide
    a, b = Found(None, sounds=["fre", "eng"], texts=[""]), Found(None, sounds=["fra"], texts=["tur", "tr-TR", "und"])
    assert [(c, len(v)) for c, _, v in group([a, b], "sounds")] == [("fr", 2), ("en", 1)]
    assert [(c, len(v)) for c, _, v in group([a, b], "texts")] == [("tr", 1), ("", 2)]
    assert code("deu") == code("ger") == "de" and wide("tr") == "tr,tur"
    from eclatv.tracks_view import text_place
    place, names = text_place([5, ["fre"], ["fre", "tur"]], "tr,tur")
    assert place == 1 and "turkish" in names and "turc" in names and text_place(None, "tr,tur")[0] == -1
    window.store.tracks["s:film:1"] = [5, ["fre"], ["tur"]]
    window.store.save()
    assert Store(window.store.folder).tracks == {"s:film:1": [5, ["fre"], ["tur"]]}
