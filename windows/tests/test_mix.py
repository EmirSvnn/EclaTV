"""Plusieurs sources actives, mélangées."""
import time

import pytest

from eclatv import catalog, mix, sources
from eclatv.models import Channel, Source
from eclatv.store import Store


@pytest.fixture
def window(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from eclatv.app import Window
    monkeypatch.setattr(Window, "_run", lambda self, name, work, then: then(work(), None) or True if name.startswith("ouverture") else True)
    store = Store(tmp_path)
    now = time.time()
    for i, conn in (("aa", 1), ("bb", 2)):
        store.sources.append(Source(f"Source {i}", "xtream", f"http://{i}", "u", "p", id=i, updated_at=now, guide_at=now, vod_at=now, schema=9, max_connections=conn, active=i == "aa"))
        store.save_channels(i, [Channel("1", f"Une {i}", f"http://{i}/live/u/p/1.ts", "Sport", epg_id="une", archive_days=3, catchup="xtream"), Channel("2", "Arena HD" if i == "aa" else "Arena FHD", f"http://{i}/live/u/p/2.ts", "Sport")])
        store.save_titles(i, catalog.pack([catalog.Title("7", "film", f"Film {i} (2020)", "Action", url=f"http://{i}/movie/u/p/7.mkv", added=5), catalog.Title("9", "serie", f"Série {i}", "Drames")]))
    store.current_source = "aa"
    store.settings["mix_sources"] = True
    store.favorites, store.my_list = ["aa:1", "bb:2"], ["bb:film:7"]
    store.progress = {"bb:ep:33": {"p": 100, "d": 3000, "t": 5, "seen": False, "s": "bb:serie:9"}}
    store.profile.hidden = ["bb:film:groupe:Action"]
    store.save_library()
    store.save()
    w = Window(Store(tmp_path))
    yield w
    w.close()


def test_keys_go_both_ways(window):
    assert mix.real("aa:film:bb~7") == "bb:film:7" and mix.real("aa:bb~2") == "bb:2" and mix.real("aa:film:7") == "aa:film:7"
    assert mix.local("bb:film:7", "aa", ("bb",)) == "aa:film:bb~7" and mix.local("bb:tv:groupe:X", "aa", ("bb",)) == "bb:tv:groupe:X"


def test_one_source_is_unchanged(window):
    assert [c.id for c in window.all_channels] == ["1", "2"] and window.store.mixed == () and window.store.favorites == ["aa:1", "bb:2"]


def test_two_sources_together(window, monkeypatch):
    window.toggle_source("bb")
    assert [c.id for c in window.all_channels] == ["1", "2", "bb~1", "bb~2"]
    arena = [c for c in window.channels if "Arena" in c.name]
    assert len(arena) == 1 and {v.id for v in window.family(arena[0])} == {"2", "bb~2"}          # une ligne, deux sources
    assert window.store.favorites == ["aa:1", "aa:bb~2"] and window.store.progress["aa:ep:bb~33"]["s"] == "aa:serie:bb~9"
    window.store.toggle_favorite("aa:bb~1")
    kept = window.store._profile_file(window.store.profile)               # sur le disque : chacun chez soi
    assert kept["favorites"] == ["aa:1", "bb:2", "bb:1"] and kept["progress"]["bb:ep:33"]["s"] == "bb:serie:9"
    window.show_mode("film")
    assert {t.id for t in window.titles} == {"7", "9", "bb~7", "bb~9"}
    assert not window.allowed("film", "Action")                            # masquée chez bb : elle le reste
    asked = []
    monkeypatch.setattr(sources, "_xtream_call", lambda s, a="", e=None: asked.append((s.id, e)) or {"info": {}, "episodes": {"1": [{"id": "33", "episode_num": 1, "season": 1}]}})
    show = next(t for t in window.titles if t.id == "bb~9")
    found = mix.details(window.store.source("aa"), show)
    assert asked == [("bb", {"series_id": "9"})] and found.episodes[0].id == "bb~33"
    assert window.source_of(show).id == "bb" and window.playing_source() == ""
    window.playing = ("aa", next(c for c in window.all_channels if c.id == "bb~1"))
    assert window.playing_source() == "bb" and not window.line_busy("bb") and not window.line_busy("aa")
    ref = window._ref("aa", window.playing[1], 50)
    window.playing = None
    assert ref == "bb:direct:1:50"
    window.toggle_source("bb")                                             # de nouveau seule
    assert window.store.favorites == ["aa:1", "bb:2", "bb:1"] and len(window.all_channels) == 2 and len(window.titles) == 2


def test_main_source_off(window):
    window.toggle_source("bb")
    window.toggle_source("aa")
    assert window.loaded_source == "bb" and [c.id for c in window.all_channels] == ["1", "2"] and "bb:2" in window.store.favorites
    again = Store(window.store.folder)
    assert again.current_source == "bb" and [s.active for s in again.sources] == [False, True]


def test_guides_together(window):
    now = int(time.time())
    with window.guide.db as db:
        for s in ("aa", "bb"):
            db.execute("INSERT INTO channels VALUES(?,?,?)", (s, "une", ""))
            db.execute("INSERT INTO programmes VALUES(?,?,?,?,?,?)", (s, "une", now - 60, now + 600, f"Émission {s}", ""))
    window.toggle_source("bb")
    first, other = window.all_channels[0], window.all_channels[2]
    assert window.now_on(first).title == "Émission aa" and window.now_on(other).title == "Émission bb"
    assert [p.title for p in window.guide.between(window.guide.ident(other), now, now + 5)] == ["Émission bb"]


def test_share_sees_real_keys(window):
    window.toggle_source("bb")
    shelf = window.store.library(window.store.profile)
    assert "bb:2" in shelf["favorites"]
    window.store.put_library(window.store.profile, shelf)
    assert "aa:bb~2" in window.store.favorites


def test_delete_one(window):
    window.toggle_source("bb")
    window.store.remove_source("bb")
    window._show_source(window.store.current_source)
    assert window.loaded_source == "aa" and window.store.favorites == ["aa:1"] and window.store.mixed == ()


def test_quality_names_the_source(window):
    from PySide6.QtWidgets import QMenu, QPushButton
    from eclatv import qualities
    window.toggle_source("bb")
    arena = next(c for c in window.channels if "Arena" in c.name)
    menu = QMenu()
    window._fill_quality(menu, arena)
    assert any("Source bb" in a.text() for a in menu.actions()) and any("Source aa" in a.text() for a in menu.actions())
    box = next(getattr(qualities, n) for n in dir(qualities) if n.endswith(("Dialog", "Choice", "Picker")) and n != "QDialog")(window, "Arena", window.family(arena), None)
    assert any("Source bb" in b.text() for b in box.findChildren(QPushButton))


def _asked(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    said = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: said.append(a[2]))
    return said


def test_one_at_a_time_by_default(window, monkeypatch):
    said = _asked(monkeypatch)
    window.store.settings["mix_sources"] = False
    window.toggle_source("bb")
    assert [s.active for s in window.store.sources] == [False, True] and window.loaded_source == "bb" and window.store.mixed == () and not said
    window.toggle_source("bb")
    assert said and window.store.source("bb").active


def test_two_at_most_and_main_chosen(window, monkeypatch):
    said = _asked(monkeypatch)
    window.store.sources.append(Source("Source cc", "m3u", "http://cc", id="cc", updated_at=time.time(), schema=9, active=False))
    window.toggle_source("bb")
    window.toggle_source("cc")
    assert said and not window.store.source("cc").active
    window.make_main("bb")
    assert window.loaded_source == "bb" and window.store.mixed == ("aa",) and "aa:1" in [mix.real(k) for k in window.store.favorites]
    arena = next(c for c in window.channels if "Arena" in c.name)
    assert not mix.of(arena.id) and window.usual(arena).url == "http://bb/live/u/p/2.ts"
    window.toggle_mixing(False)
    assert [s.id for s in window.store.sources if s.active] == ["bb"] and window.store.mixed == ()


def test_same_channel_other_group_and_spare(window, monkeypatch):
    now = window.store
    now.save_channels("bb", [Channel("5", "|FR| Arena FHD", "http://bb/live/u/p/5.ts", "FR | SPORTS"), Channel("6", "Arena HD", "http://bb/live/u/p/6.ts", "TR | SPOR")])
    now.save_channels("aa", [Channel("2", "FR: Arena HD", "http://aa/live/u/p/2.ts", "Sport")])
    window.parts = {}
    window.toggle_source("bb")
    line = next(c for c in window.channels if c.id == "2")
    assert {v.id for v in window.family(line)} == {"2", "bb~5"} and len(window.channels) == 2       # la turque reste à part
    assert window.groups_of(line) == {"Sport", "FR | SPORTS"} and window.usual(line).id == "2"
    played = []
    monkeypatch.setattr(window, "play", lambda c, *a, **k: played.append(c.id) or setattr(window, "playing", ("aa", c)))
    window.playing = ("aa", window.usual(line))
    window._player_state("erreur") if hasattr(window, "_player_state") else window.player.state.emit("erreur")
    assert played == ["bb~5"]
    window.player.state.emit("erreur")
    assert played == ["bb~5"]                                              # une seule tentative par source


def test_double_films_shown_once(window):
    window.store.profile.hidden = []
    window.store.save_titles("bb", catalog.pack([catalog.Title("8", "film", "|FR| Film aa (2020)", "Autres", url="http://bb/movie/u/p/8.mkv"), catalog.Title("7", "film", "Film bb (2020)", "Autres")]))
    window.toggle_source("bb")
    window.show_mode("film")
    assert {t.id for t in window.titles if t.kind == "film"} == {"7", "bb~8", "bb~7"} and window.doubles == {("film", "bb~8")}
    assert {t.id for t in window.permitted("film")} == {"7", "bb~7"}
