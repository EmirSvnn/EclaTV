"""Version 1.0.2 : TheIntroDB, rappels, enregistrements réguliers, noms propres."""
import time
from types import SimpleNamespace

from PySide6.QtCore import Qt

from eclatv import catalog, passages
from eclatv.epg import Programme
from eclatv.names import clean_channel, clean_group
from eclatv.passages import Passage, read
from eclatv.sources import SourceError
from eclatv.store import Store
from test_v1 import window      # noqa: F401


def test_clean_names():
    for dirty, clean in {"|FR| ★ TF1 HD ★": "TF1 HD", "FR: M6": "M6", "TR - TRT 1": "TRT 1", "BEIN SPORTS 1": "BEIN SPORTS 1", "TF1": "TF1",
                         "ON TV: 5": "ON TV: 5", "UK | BBC ᴴᴰ": "BBC HD", "★★": "★★"}.items():
        assert clean_channel(dirty) == clean
    assert clean_group("|FR| SPORT ✪") == "FR · SPORT" and clean_group("Films") == "Films"


def test_read_passages():
    answer = {"intro": [{"start_ms": None, "end_ms": 60000}, {"start_ms": 1, "end_ms": 2000}], "credits": [{"start_ms": 2500000, "end_ms": None}], "group_duration_ms": 2600000}
    assert read(answer, 2600) == [Passage("intro", 0, 60), Passage("credits", 2500, 2600)]
    assert [p.kind for p in read(answer, 4000)] == ["intro"]          # une autre version
    assert read({}, 100) == read([], 100) == read({"intro": "?"}, 0) == []


def test_ask_passages(tmp_path, monkeypatch):
    asked = []

    class Fake:
        def _cached(self, name, days, load):
            return load()

        def _json(self, url, headers=None):
            asked.append(url)
            raise SourceError("non", code)
    for code, again in ((404, True), (429, False)):
        assert passages.ask(Fake(), 5, 0, 1, 2, 2600) == []
        before = len(asked)
        passages.ask(Fake(), 5, 0, 1, 2, 2600)
        assert (len(asked) > before) is again
    monkeypatch.setattr(passages, "_wait_until", 0.0)
    assert "tmdb_id=5&season=1&episode=2&duration_ms=2600000" in asked[0]


def film(window, passages_, place, mode="auto", last=False):
    e = [catalog.Episode(str(i), f"E{i}", 1, i, f"http://x/{i}") for i in (1, 2)]
    window.store.settings["intro_mode"] = mode
    window.last_state = "lecture"
    window.film = SimpleNamespace(place=place, length=2600.0, passages=passages_, skipped=set(), episode=e[1 if last else 0], episodes=e, key="k", intro=None, intro_done=False,
                                  source_id="s", title=SimpleNamespace(id="t"), following=lambda: None if last else e[1])
    return window.film


def test_intro_is_skipped_once(window, monkeypatch):
    places = []
    monkeypatch.setattr(window, "_seek", places.append)
    one = film(window, [Passage("intro", 10, 70)], 12.0)
    window._watch_intro(one)
    window._watch_intro(one)
    assert places == [70]                                           # y revenir exprès ne la passe pas de nouveau
    assert window.skip_bubble.button.text() == "Passer l'intro"
    film(window, [Passage("intro", 10, 70)], 12.0, "bouton")
    window._watch_intro(window.film)
    assert places == [70]
    window.skip_intro()
    assert places == [70, 70]
    window.film = None


def test_credits(window, monkeypatch):
    steps, places = [], []
    monkeypatch.setattr(window, "_seek", places.append)
    monkeypatch.setattr(window, "_episode_step", steps.append)
    monkeypatch.setattr(window, "_save_film", lambda finished=False: steps.append(finished))
    one = film(window, [Passage("credits", 2500, 2600)], 2510.0)
    assert window._passage(one)[1] == "Épisode suivant"
    window.skip_intro()
    assert steps == [True, 1]
    assert window._passage(film(window, [Passage("credits", 2500, 2600)], 2510.0, last=True)) is None
    assert window._passage(film(window, [Passage("credits", 2300, 2400)], 2310.0))[1] == "Passer le générique"
    window.film = None


def shows(window, monkeypatch, *rows):
    monkeypatch.setattr(window.guide, "between", lambda ident, a, b: [p for p in rows if p.stop > a and p.start < b])


def test_reminder(window, monkeypatch):
    now = int(time.time())
    channel, soon = window.channels[0], Programme(now + 100, now + 4000, "Match", "")
    window.toggle_reminder(channel, soon)
    assert window.reminder_of(channel, soon) and Store(window.store.folder).reminders[0]["title"] == "Match"
    window._look_reminders()
    assert not window.store.reminders and window.match.shows[0][0].id == channel.id and window.match_bubble.name.text() == "Match"
    window.match_bubble.hide()
    late = Programme(now + 3600, now + 4000, "Tard", "")
    window.toggle_reminder(channel, late)
    window._look_reminders()
    assert window.reminder_of(channel, late)
    window.toggle_reminder(channel, late)
    assert not window.store.reminders


def test_every_showing(window, monkeypatch):
    now = int(time.time())
    window.player.available = True
    channel, rows = window.channels[0], [Programme(now + d, now + d + 1800, t, "") for d, t in ((3600, "Série"), (90000, "SÉRIE"), (100000, "Autre"))]
    shows(window, monkeypatch, *rows)
    planned = lambda: [i for i in window.transfers.items if i.recording]
    window.toggle_rule(channel, rows[0])
    assert len(planned()) == 2 and window.rule_of(channel, rows[1])
    window._apply_rules()
    assert len(planned()) == 2
    window.transfers.remove(planned()[0])                         # retirée à la main : elle ne revient pas
    window._apply_rules()
    assert len(planned()) == 1
    window.toggle_rule(channel, rows[0])
    assert not planned() and not window.store.rules


def test_rename_group(window, monkeypatch):
    window.show_mode("tv")
    group = window.channels[0].group
    monkeypatch.setattr("eclatv.app.QInputDialog.getText", lambda *a, **k: ("Mes chaînes", True))
    window._rename_group("tv", group)
    items = [window.categories.item(i) for i in range(window.categories.count())]
    assert any(i.text().startswith("Mes chaînes") and i.data(Qt.ItemDataRole.UserRole) == group for i in items)


def test_channel_to_dict_keeps_everything():
    from dataclasses import asdict
    from eclatv.models import Channel
    one = Channel("7", "Une", "http://x/7.ts", group="FR", number=3, archive_days=2.5)
    assert one.to_dict() == asdict(one) and Channel(**one.to_dict()) == one
