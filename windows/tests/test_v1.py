"""Version 1.0 : catégories rangées, suggestions, nouveaux épisodes, zapping, sauvegarde et synchronisation."""
import json
import time

import pytest

from eclatv import catalog, discover, share, sources
from eclatv.categories_view import arrange, country
from eclatv.catalog import Episode, Title
from eclatv.models import Channel, Source
from eclatv.share import Share
from eclatv.store import Store


def box(folder, kind="xtream", name="Maison"):
    store = Store(folder)
    source = Source(name, kind, "http://serveur.test:80/", "moi", "secret", id=f"s{name}")
    store.sources, store.current_source = [source], source.id
    store.save()
    return store, source, Share(store)


def meet(a, b):
    """Un échange complet, comme entre un PC et une télé."""
    a.collect()
    b.collect()
    b.merge(json.loads(a.packet())["etat"])
    b.apply()
    a.merge(json.loads(b.packet())["etat"])
    a.apply()


def test_file_needs_its_password():
    data = share.to_file("mot de passe", '{"é": 1}')
    assert data.startswith(share.MARK) and b"\xc3\xa9" not in data
    assert share.from_file("mot de passe", data) == '{"é": 1}'
    for password, bad in (("autre mot", data), ("mot de passe", data[:-1] + b"x")):
        with pytest.raises(sources.SourceError):
            share.from_file(password, bad)
    with pytest.raises(sources.SourceError):
        share.from_file("x", b"rien")


def test_packet_cannot_be_sent_back():
    key = b"k" * 32
    with pytest.raises(share.InvalidTag):
        share.unseal(key, "reponse", share.seal(key, "demande", "{}"))


def test_two_devices_agree(tmp_path):
    store, _, a = box(tmp_path / "a")
    other, _, b = box(tmp_path / "b", name="Salon")
    store.mark("sMaison:film:1", 600, 6000, False)
    store.mark("sMaison:ep:7", 300, 2000, False, "sMaison:serie:3")
    store.favorites, store.my_list = ["sMaison:12"], ["sMaison:film:4", "sMaison:serie:3"]
    store.profile.hidden = ["sMaison:tv:groupe:XX | Sport", "sMaison:r:accueil:Pour toi"]
    store.set_order("tv", ["B", "A"])
    meet(a, b)
    assert other.progress["sSalon:film:1"]["p"] == 600 and other.progress["sSalon:ep:7"]["s"] == "sSalon:serie:3"
    assert other.favorites == ["sSalon:12"] and set(other.my_list) == {"sSalon:film:4", "sSalon:serie:3"}
    assert set(other.profile.hidden) == {"sSalon:tv:groupe:XX | Sport", "sSalon:r:accueil:Pour toi"}
    assert other.order("tv") == ["B", "A"]
    # Retirer d'un côté retire de l'autre, et ne revient pas.
    time.sleep(1.1)
    other.unmark("sSalon:film:1")
    other.favorites, other.my_list, other.profile.hidden = [], ["sSalon:serie:3"], []
    other.set_order("tv", [])
    meet(a, b)
    assert store.progress["sMaison:film:1"]["hide"] and not store.favorites and store.my_list == ["sMaison:serie:3"]
    assert not store.profile.hidden and not store.order("tv")
    before = json.dumps(store.progress), a.packet()
    meet(a, b)
    meet(a, b)
    assert (json.dumps(store.progress), a.packet()) == before


def test_other_profiles_and_sources_stay_apart(tmp_path):
    store, _, a = box(tmp_path / "a")
    other, _, b = box(tmp_path / "b")
    store.add_profile("Léa")
    lea = other.add_profile("léa")
    store.switch(store.profiles[1])
    store.my_list = ["sMaison:film:9"]
    meet(a, b)
    assert not other.my_list and other.library(lea)["my_list"] == ["sMaison:film:9"]
    other.sources[0].username = "un autre"
    fresh = Share(other)
    assert share.source_key(store.sources[0]) != share.source_key(other.sources[0])
    fresh.collect()


def test_list_without_numbers_is_matched_by_name(tmp_path):
    rows = catalog.group_m3u([("|FR| Le Phare (2010)", "http://x/1.mkv", "Films", ""), ("Ma série S01 E02 Suite", "http://x/2.mkv", "Séries", "")])[0]
    stores = []
    for name in ("Maison", "Salon"):
        store, source, one = box(tmp_path / name, "m3u", name)
        source.url = "https://liste.test/a.m3u"
        store.save_titles(source.id, catalog.pack(rows))
        store.save_channels(source.id, [Channel("abc" + name, "Une HD", "http://x/3.ts", "FR")])      # le numéro diffère d'un appareil à l'autre
        stores.append((store, one))
    (store, a), (other, b) = stores
    film, serie = (next(t.id for t in rows if t.kind == k) for k in ("film", "serie"))
    store.mark(f"sMaison:film:{film}", 60, 600, False)
    store.mark(f"sMaison:ep:{serie}-1-2", 90, 600, False, f"sMaison:serie:{serie}")
    store.favorites = ["sMaison:abcMaison"]
    a.collect()
    assert "episode|ma serie|1|2" in a.state[share.source_key(store.sources[0])]["principal"]["r"]
    meet(a, b)
    assert other.progress[f"sSalon:film:{film}"]["p"] == 60 and other.progress[f"sSalon:ep:{serie}-1-2"]["p"] == 90
    assert other.favorites == ["sSalon:abcSalon"]


def test_backup_comes_back_on_an_empty_computer(tmp_path):
    store, _, a = box(tmp_path / "a")
    store.add_profile("Léa", True)
    store.settings.update(look="sapin", tmdb_key="cle-a-moi", video_folder="D:/x")
    store.mark("sMaison:film:1", 600, 6000, False)
    store.my_list = ["sMaison:film:1"]
    store.set_code("1234")
    text = a.backup()
    empty = Store(tmp_path / "b")
    Share(empty).restore(text)
    source = empty.sources[0]
    assert (source.name, source.password) == ("Maison", "secret") and source.id != "sMaison"
    assert [p.name for p in empty.profiles] == ["Principal", "Léa"] and empty.profiles[1].child
    assert empty.settings["look"] == "sapin" and empty.settings["tmdb_key"] == "cle-a-moi" and not empty.settings["video_folder"]
    assert empty.check_code("1234") and empty.my_list == [f"{source.id}:film:1"]
    assert empty.progress[f"{source.id}:film:1"]["p"] == 600
    Share(empty).restore(text)               # une deuxième fois ne double rien
    assert len(empty.sources) == 1 and len(empty.profiles) == 2
    with pytest.raises(sources.SourceError):
        share.read_backup('{"v": 2}')


def test_strange_packets_are_ignored(tmp_path):
    store, source, a = box(tmp_path / "a")
    key = share.source_key(source)
    late = (time.time() + 86400) * 1000
    a.merge({key: {"principal": {"r": {"film:1": [late, 1, 1, 0, "", 0, 0], "film:2": "x"}, "f": {"film:3": None}, "o": {"tv": [1, "x"]}}}})
    assert a.apply() == (0, 0) and not store.progress


def test_order_keeps_what_is_new():
    assert arrange("abcnd", ["d", "a", "x", "c", "b"]) == ["d", "a", "c", "n", "b"]
    assert arrange("ab", []) == ["a", "b"]


@pytest.mark.parametrize("name, code", [("FR | Sport", "FR"), ("|TR| ULUSAL", "TR"), ("Films français", "FR"), ("TR: Dizi", "TR"), ("UK - News", "GB"),
                                        ("XXX", ""), ("VOD - Action 4K", ""), ("AR ✦ beIN", "AR"), ("Séries turques", "TR"), ("Frontières", "")])
def test_country_of_a_category(name, code):
    assert country(name) == code


class Tmdb:
    def __init__(self, rows):
        self.rows = rows

    def ranking(self, path, key, pages, days, **query):
        return self.rows.get(path, [])


def test_close_titles_and_picks():
    titles = [Title(str(i), "film", f"Film {i}", "A" if i < 20 else "B", rating=i % 9, tmdb=100 + i) for i in range(30)]
    near = [{"id": 100 + i, "title": f"Film {i}"} for i in (5, 6, 7, 8, 9, 10, 1, 999)]
    meta, library = Tmdb({"/movie/101/recommendations": near}), discover.Library(titles)
    found = discover.similar(library, meta, "cle", titles[1], 101)
    assert [t.id for t in found] == ["5", "6", "7", "8", "9", "10"]                 # ni lui-même, ni ce que la source n'a pas
    alone = discover.similar(library, meta, "", titles[1], 0)
    assert alone and all(t.group == "A" and t.id != "1" for t in alone)
    picks = discover.for_you(library, meta, "cle", "film", [titles[1], titles[6]], [titles[7]])
    assert [t.id for t in picks] == ["5", "8", "9", "10"]


@pytest.fixture
def window(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from eclatv.app import Window
    store, source, _ = box(tmp_path)
    source.updated_at = source.vod_at = time.time()
    channels = [Channel(str(i), f"Chaîne {i}", f"http://127.0.0.1:9/{i}.ts", f"{'FR' if i % 2 else 'TR'} | {i % 3}", number=i * 10) for i in range(1, 9)]
    titles = [Title(str(i), "film" if i < 20 else "serie", f"Titre {i}", f"Groupe {i % 3}", rating=6, added=i) for i in range(40)]
    store.save_channels(source.id, channels)
    store.save_titles(source.id, catalog.pack(titles))
    store.settings["refresh"], store.settings["updates"] = "jamais", False
    store.save()
    w = Window(store)
    w.titles, w.titles_of = titles, source.id
    yield w
    w.closing_agreed = True
    w.close()
    app.processEvents()


def test_resume_can_be_cleared(window):
    store = window.store
    store.mark("sMaison:film:1", 600, 6000, False)
    store.mark("sMaison:ep:7", 300, 2000, False, "sMaison:serie:21")
    window.vod.kind = "film"
    names = lambda: [t.id for t in window.vod.resumed_among(window.known_titles())]
    assert set(names()) == {"1", "21"}
    window.forget_resume("sMaison:film:1")
    window.forget_resume("sMaison:serie:21")
    assert not names() and store.progress["sMaison:ep:7"]["p"] == 300            # l'épisode garde sa place
    store.progress["sMaison:serie:21"]["t"] -= 60
    store.mark("sMaison:ep:7", 400, 2000, False, "sMaison:serie:21")
    assert names() == ["21"]


def test_categories_dialog(window):
    from PySide6.QtCore import Qt
    from eclatv.categories_view import Categories
    window.show_mode("tv")
    dialog = Categories(window, window)
    first = dialog.groups.names()
    assert first == ["FR | 1", "TR | 2", "FR | 0", "TR | 1", "FR | 2", "TR | 0"]
    dialog.put_first("TR")
    assert [country(n) for n in dialog.groups.names()] == ["TR"] * 3 + ["FR"] * 3
    dialog.groups.item(5).setCheckState(Qt.CheckState.Unchecked)
    hidden = dialog.groups.names()[5]
    dialog.show_page("accueil")
    dialog.rows.setCurrentRow(3)
    dialog.rows.step(0)
    dialog._save()
    assert window.store.order("tv")[:3] == ["TR | 2", "TR | 1", "TR | 0"] and window.store.profile.hidden == [f"sMaison:tv:groupe:{hidden}"]
    assert window.store.order("r:accueil")[0] == "Pour toi"
    window._refilter()
    shown = [window.categories.item(i).data(Qt.ItemDataRole.UserRole) for i in range(3, window.categories.count())]
    assert shown == window.store.order("tv")[:5] and window.channels[0].group == "TR | 2"
    window.home.refresh()
    assert window.home.column.itemAt(0).widget() is window.home.you


def test_numbers_and_previous_channel(window, monkeypatch):
    window.show_mode("tv")
    monkeypatch.setattr(window.player, "play", lambda *a, **k: None)
    monkeypatch.setattr(window.player, "available", True)
    monkeypatch.setattr(window, "_room_to_play", lambda *a: True)
    window._digit(3), window._digit(0)
    assert window.number_bubble.name.text() == "Chaîne 3"
    window._open_number()
    assert window.playing[1].id == "3" and window.before is None
    window._digit(5), window._digit(0), window._open_number()
    window.previous_channel()
    assert window.playing[1].id == "3"
    window.previous_channel()
    assert window.playing[1].id == "5"
    window._digit(9), window._digit(9)
    window._open_number()
    assert window.playing[1].id == "5"


def test_new_episodes_are_counted(window, monkeypatch):
    many = [3]
    monkeypatch.setattr(catalog, "details", lambda s, t: catalog.Details(episodes=[Episode(str(i), 1, i, "", "") for i in range(many[0])]))
    monkeypatch.setattr(window, "_run", lambda name, work, then: then(work(), None) if name.startswith("nouveaux") else None)
    serie = next(t for t in window.titles if t.id == "21")
    window.store.my_list = ["sMaison:serie:21"]
    window.ask_news()
    assert not window.titles_with_news()
    many[0], serie.added, window.looked = 5, 99, {}
    window.ask_news()
    assert window.titles_with_news() == [serie] and window.new_episodes(serie) == 2
    window.know_episodes(serie, [1, 2, 3, 4, 5])
    assert not window.titles_with_news()
