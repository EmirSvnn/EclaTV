import time

import pytest

from eclatv import extras, i18n, meta
from eclatv.catalog import Title
from eclatv.discover import Library, likely
from eclatv.store import Store


class FakeMeta:
    def __init__(self):
        self.asked = []

    def _tmdb(self, path, key, days=14, **query):
        self.asked.append((path, query))
        if path == "/search/keyword":
            return {"results": [{"id": 9, "name": query["query"]}, {"id": 8, "name": "autre " + query["query"]}]}
        if path.startswith("/collection/"):
            number = int(path.rsplit("/", 1)[1])
            return {"name": "Orbite - Saga", "poster_path": "/s.jpg", "parts": [
                {"id": 12, "title": "Orbite 2", "release_date": "2004-01-01"}, {"id": 11, "title": "Orbite", "release_date": "2001-01-01"}][:2 if number == 10 else 1]}
        return {}

    def ranking(self, path, key, pages, days, **query):
        self.asked.append((path, query))
        return [{"id": n, "title": f"Film {n}", "release_date": "2001-01-01", "vote_average": n / 3} for n in range(11, 25)]


def films(n=20):
    return [Title(str(i), "film", f"Film {i} (2001)", "Films", url=f"http://h/{i}.mkv", tmdb=10 + i, poster=f"http://p/{i}.jpg", added=i) for i in range(1, n)]


def test_themes_and_sagas():
    i18n.use("fr")
    fake, library = FakeMeta(), Library(films())
    found = extras.theme_titles(library, fake, "film", "k", "paris")
    assert len(found) == 14 and fake.asked[-1][1]["with_keywords"] == "9"          # le mot exact, pas un voisin
    fake.asked.clear()
    extras.theme_titles(library, fake, "film", "k", "nord")
    assert [q["with_original_language"] for _, q in fake.asked] == ["sv", "da", "no", "fi", "is"]
    assert all(t["nom"] in __import__("json").load(open(extras.IMAGES_FOLDER.parent / "langues" / "tr.json", encoding="utf-8")) for k in ("film", "serie") for t in extras.data()[k])
    summer, winter = time.mktime((2026, 7, 1, 12, 0, 0, 0, 0, -1)), time.mktime((2026, 12, 25, 12, 0, 0, 0, 0, -1))
    assert not any(t["id"] == "noel" for t in extras.themes("film", summer)) and any(t["id"] == "noel" for t in extras.themes("film", winter))
    assert len(extras.daily(library, fake, "film", "k")) == 3
    sagas = extras.sagas(library, fake, "k")
    assert [s[:2] for s in sagas] == [(10, "Orbite")] and [t.id for t in sagas[0][2]] == ["1", "2"]
    assert extras.saga_name("Harry Potter - Saga") == "Harry Potter" and extras.saga_name("The Bourne Collection") == "The Bourne"


def test_likely_only_when_numbers_are_given():
    own = films()
    assert [t.id for t in likely(own, [{"id": 12}])] == ["2"]
    bare = [Title(str(i), "film", f"F {i}") for i in range(5)]
    assert likely(bare, [{"id": 12}]) is bare


def test_spare_logos():
    i18n.use("fr")
    assert extras.spare_logo("FR| TF1 FHD") == extras.spare_logo("TF1", "FRANCE") and extras.spare_logo("FR| TF1 FHD").startswith("https://")
    assert extras.spare_logo("TR: SHOW TV HD").startswith("https://") and extras.spare_logo("FR - BEIN SPORTS 1 HD").startswith("https://")
    assert extras.spare_logo("Chaîne Inventée 77") == ""


@pytest.fixture
def window(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication
    from eclatv import app as A
    from eclatv.models import Source
    QApplication.instance() or QApplication([])
    i18n.use("fr")
    store = Store(tmp_path)
    store.settings["updates"] = False
    store.sources.append(Source("Maison", "m3u", "http://127.0.0.1:9/x", id="s1", vod_at=1.0))
    window = A.Window(store)
    monkeypatch.setattr(window, "_run", lambda name, work, then: True)
    window.loaded_source, window.titles_of, window.titles = "s1", "s1", films()
    yield window
    window._run = lambda *a: False
    window.close()
    window.deleteLater()


def test_intro_is_learned(window):
    from eclatv.app import Film
    from eclatv.catalog import Episode
    one, serie = Episode("e1", 1, 1, "Un", "http://h/e1"), Title("7", "serie", "Phare")
    window.film = Film("s1", "k", serie, "Phare", one, [one], place=40.0, length=3000.0)
    moves = []
    window.player.seek = moves.append
    window.last_state = "lecture"
    window.skip_intro()
    assert moves == [125.0] and window.store.intros["s1:serie:7"] == [40, 85]
    window._seek(95)                                         # l'utilisateur corrige
    assert window.store.intros["s1:serie:7"] == [40, 55]
    window.film.intro_at -= 60
    window._seek(500)                                        # un saut plus tard n'a rien à voir
    assert window.store.intros["s1:serie:7"] == [40, 55] and Store(window.store.folder).intros == window.store.intros
    window.film = Film("s1", "k2", serie, "Phare", one, [one], place=35.0, length=3000.0)
    window._watch_intro(window.film)
    assert window.skip_bubble.isVisible()
    window.film.place = 200
    window._watch_intro(window.film)
    assert not window.skip_bubble.isVisible()
    window.film = None


def test_match_alert_once(window, monkeypatch):
    from eclatv.models import Channel
    from eclatv.sport import Event
    channel, now = Channel("1", "Arena 1", "http://h/1"), int(time.time())
    soon = Event("foot", "Lyon – Lens", ("Lyon", "Lens"), "Ligue 1", now + 400, now + 7000, [(channel, None, True)])
    window.sport.events = [Event("foot", "Nice – Metz", ("Nice", "Metz"), "", now + 300, now + 7000, [(channel, None, True)]), soon]
    monkeypatch.setattr(window.sport, "look", lambda: None)
    window._look_matches()
    assert not window.match_bubble.isVisible()               # aucune équipe suivie
    window.store.teams.append({"name": "Lens", "full": "", "sport": "foot"})
    window._look_matches()
    assert window.match_bubble.isVisible() and window.match_bubble.name.text() == "Lyon – Lens" and window.match_bubble.when.text() == "Dans 7 min"
    window.match_bubble.hide()
    window._look_matches()
    assert not window.match_bubble.isVisible()
    window.store.settings["match_alert"] = False
    window.told.clear()
    window._look_matches()
    assert not window.match_bubble.isVisible()


def test_account_card_and_covers(window):
    from eclatv.settings import Settings, number
    asked = {}
    window._run = lambda name, work, then: asked.update({name.split(" ")[0] + name.split(" ")[1]: (work, then)}) or True
    window.titles[0].tmdb = 0
    dialog = Settings(window)
    assert dialog.pages.names.item(0).text() == "Sources" and dialog.facts["name"].text() == "Maison"
    work, then = asked["comptedes"]
    then(work(), None)
    assert dialog.facts["film"].text() == "19  ·  95 % avec fiche TMDB" and dialog.facts["serie"].text() == "0"
    assert number(134628) == "134\u202f628"
    from PySide6.QtWidgets import QPushButton
    dialog._clear_sheets(QPushButton())
    dialog.close()
    title = window.titles[1]
    window.store.covers[window.vod.key(title)] = "http://p/choisie.jpg"
    window.save()
    assert window.poster_of(title) == "http://p/choisie.jpg" and Store(window.store.folder).covers == window.store.covers
    window.store.remove_source("s1") if hasattr(window.store, "remove_source") else None


def test_pages_with_titles(window):
    """L'accueil, les films, les thèmes et les sagas s'ouvrent avec de vrais titres."""
    window.titles[3].tmdb = 0
    window.store.my_list.append("s1:film:4")
    window.store.mark("s1:film:5", 300, 6000, False)
    for mode in ("home", "film", "serie", "film"):
        window.show_mode(mode)
    assert [t.id for t in window.home.resume.model.rows] == ["5"] and [t.id for t in window.home.mine.model.rows] == ["4"]
    assert [t.id for t in window.home.films.model.rows][:2] == ["19", "18"]
    window.store.settings["tmdb_key"] = "x" * 20
    library = Library(window.vod.titles)
    window.shelves = {"film": ([], library, window.vod.rows, "", time.time())}
    window.vod.rows.trending = window.titles[:14]
    window.vod.rows.daily = [("t:paris", "Tournés vers Paris", window.titles[:8])]
    window.vod.rows.sagas = [(10, "Orbite", window.titles[:3], "")]
    window._fill_categories()
    window.vod.refresh()
    show = window.vod.showcase
    assert len(show.top.model.rows) == 10 and len(show.trending.model.rows) == 4 and show.daily[0].heading.text() == "Tournés vers Paris"
    window.pick_category(window.vod.SAGAS)
    assert window.vod.grid.model().rows[0][1] == "Orbite"
    window.vod.open_genre(window.vod.rows.sagas[0])
    assert window.vod.view == window.vod.SAGAS and len(window.vod.model.rows) == 3
    window.vod.leave_genre()
    assert window.vod.pages.currentWidget() is window.vod.grid
    window.show_mode("home")
    window.tops = ("s1", time.time(), [window.titles[:10], []])
    window.home.refresh()
    assert len(window.home.top_films.model.rows) == 10 and window.home.top_series.isHidden()
    assert [t.id for t in library.versions(window.titles[3])][0] == "4"


def test_pictures_are_kept_on_disk(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    from eclatv import pictures
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(pictures, "FOLDER", tmp_path / "images")
    assert pictures.light("https://image.tmdb.org/t/p/w600_and_h900_bestv2/a.jpg", 300) == "https://image.tmdb.org/t/p/w342/a.jpg"
    assert pictures.light("http://autre/a.jpg", 300) == "http://autre/a.jpg"
    image = QImage(900, 1350, QImage.Format.Format_RGB32)
    image.fill(0x336699)
    raw = QByteArray()
    buffer = QBuffer(raw)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")

    def wait(shop, url):
        end = time.time() + 60                                              # la machine de GitHub peut être très chargée
        while url not in shop.images and time.time() < end:
            app.processEvents()
        return shop.images.get(url)
    first = pictures.Pictures(size=(300, 450), ratio=1)
    pictures.workers().start(pictures._Read(first, "http://h/a.jpg", raw))
    assert wait(first, "http://h/a.jpg").width() == 300 and len(list((tmp_path / "images").glob("*"))) == 1
    second = pictures.Pictures(size=(300, 450), ratio=1)
    second._ask = lambda url: pytest.fail("déjà sur le disque")
    second.get("http://h/a.jpg")
    assert wait(second, "http://h/a.jpg").height() == 450
    end = time.time() + 5
    while list((tmp_path / "images").glob("*")) and time.time() < end:       # l'antivirus de Windows peut tenir un fichier un instant
        pictures.clear()
    assert not list((tmp_path / "images").glob("*"))
    locked = tmp_path / "images" / "dossier"                                  # impossible à effacer : sans planter
    locked.mkdir()
    pictures.clear()
