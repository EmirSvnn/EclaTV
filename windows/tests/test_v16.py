"""Barre du haut et fiche au survol."""
import pytest

from eclatv import i18n, meta


def test_age():
    i18n.use("fr")
    film = lambda c: {"release_dates": {"results": [{"iso_3166_1": "US", "release_dates": [{"certification": "R"}]},
                                                    {"iso_3166_1": "FR", "release_dates": [{"certification": ""}, {"certification": c}]}]}}
    assert meta._age(film("12")) == "-12" and meta._age(film("U")) == "Tous publics" and meta._age({}) == ""
    assert meta._age({"content_ratings": {"results": [{"iso_3166_1": "FR", "rating": "16"}]}}) == "-16"


def test_hover_shows_without_opening(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication
    from eclatv import app as A
    from eclatv.catalog import Title
    from eclatv.store import Store
    app = QApplication.instance() or QApplication([])
    store = Store(tmp_path)
    store.settings["updates"] = False
    window = A.Window(store)
    try:
        asked = []
        monkeypatch.setattr(window, "ask_heroes", lambda titles, hero=None, brief=False: asked.append((titles[0].name, brief)))
        first, second = (Title(str(i), "film", n, "Films", url=f"http://h/{i}.mkv") for i, n in enumerate(("Orbite (2018)", "Tempo (2024)")))
        hero = window.vod.showcase.hero
        hero.show_items([first], [])
        assert hero.current is first
        hero.point(second)
        assert hero.current is second and hero.name.text() == "Tempo" and window.vod.stack.currentIndex() == 0
        hero.infos[window.vod.key(second)] = meta.Info(tmdb=5, title="Tempo", year=2024, tmdb_note=8.5, imdb_note="7.9", age="-12", minutes=95, plot="Un disque.")
        hero.refresh()
        assert hero.facts.text().startswith("★ 8,5") and "-12" in hero.facts.text() and hero.plot.text() == "Un disque."
        hero.show()
        hero.isVisible = lambda: True
        hero._ask()
        assert asked == [("Tempo (2024)", True)]          # sans OMDb
        assert not window.rail.width() < window.rail.height()
        assert set(window.mode_buttons) == {"home", "tv", "film", "serie", "sport", "videos"}
    finally:
        window.close()
        app.processEvents()


def test_graphite_once(tmp_path):
    from eclatv.store import DEFAULTS, Store
    store = Store(tmp_path)
    assert store.settings["look"] == DEFAULTS["look"] == "graphite"
    store.settings["look"] = "eclat"            # un choix fait après la mise à jour est gardé
    store.save()
    assert Store(tmp_path).settings["look"] == "eclat"
