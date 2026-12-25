import urllib.request

import pytest
from fake_jellyfin import FILM, Fake

from eclatv import catalog, i18n, jellyfin, sources, stalker
from eclatv.models import Source


@pytest.fixture
def fake():
    i18n.use("fr")
    fake = Fake()
    yield fake
    fake.close()


def test_address():
    assert jellyfin.normalize("192.168.1.20") == "http://192.168.1.20:8096"
    assert jellyfin.normalize("http://192.168.1.20:8096/web/index.html#/home") == "http://192.168.1.20:8096"
    assert jellyfin.normalize("https://jelly.exemple.fr") == "https://jelly.exemple.fr"
    assert jellyfin.normalize("http://nas:9000/jellyfin/") == "http://nas:9000/jellyfin"


def test_films_series_and_family_videos(fake):
    source = Source("Chez moi", "jellyfin", fake.url, "emir", "secret")
    channels, many = sources.load(source)
    assert channels == [] and many == 622
    titles = catalog.load(source)
    films = [t for t in titles if t.kind == "film"]
    assert len(films) == 621 and {t.group for t in titles} == {"Mes films", "Mes séries", "Vidéos de famille"}
    first = next(t for t in films if t.id == "f1")
    assert first.tmdb == 501 and first.year == 2001 and first.rating == 7.5 and catalog.marks(first.name, first.group)[1] == "4K"
    assert first.poster.startswith(f"{fake.url}/Items/f1/Images/Primary?") and "jeton" not in first.poster + first.url and "secret" not in first.url
    assert first.url == f"jellyfin://{source.id}/f1.mkv" and next(t for t in films if t.id == "f2").url.endswith("/f2.mov")
    assert catalog.unpack(catalog.pack(titles)) == titles and catalog.allowed(first.url)
    sheet = catalog.details(source, first)
    assert (sheet.plot, sheet.genres, sheet.cast, sheet.director, sheet.seconds) == ("Mon résumé.", "Drame", "Ann Exemple", "Denis Démo", 6000) and sheet.backdrop
    serie = next(t for t in titles if t.kind == "serie")
    episodes = catalog.details(source, serie).episodes
    assert [(e.season, e.number) for e in episodes] == [(1, 1), (1, 2), (2, 1), (2, 2), (0, 1), (0, 2)]          # sans l'épisode seulement annoncé


def test_the_file_is_read_as_it_is(fake):
    """Lecture directe : exactement les mêmes octets, avec avance et retour."""
    source = Source("Chez moi", "jellyfin", fake.url, "emir", "secret")
    plain = stalker.resolver(lambda i: source if i == source.id else None)
    address = plain(jellyfin.link(source.id, "f1", "mkv"))
    assert "static=true" in address and urllib.request.urlopen(address).read() == FILM
    part = urllib.request.urlopen(urllib.request.Request(address, headers={"Range": "bytes=1000-1999"}))
    assert part.status == 206 and part.read() == FILM[1000:2000]
    with pytest.raises(sources.SourceError):
        plain("jellyfin://autre/f1.mkv")


def test_lost_session_comes_back_alone(fake):
    source = Source("Chez moi", "jellyfin", fake.url, "emir", "secret")
    sources.load(source)
    fake.tokens.clear()
    assert len(jellyfin.server(source).libraries()) == 3 and fake.serial == 2


def test_clear_messages(fake):
    with pytest.raises(sources.SourceError, match="refuse cet identifiant"):
        sources.load(Source("x", "jellyfin", fake.url, "emir", "faux"))
    fake.items.clear()
    with pytest.raises(sources.SourceError, match="aucune vidéo"):
        sources.load(Source("x", "jellyfin", fake.url, "emir", "secret"))
    fake.password = ""
    fake.items.append({"Id": "h1", "Name": "Vacances", "Type": "Video", "Parent": "v3"})
    assert sources.load(Source("x", "jellyfin", fake.url, "emir", ""))[1] == 1            # sans mot de passe


def test_found_at_home(fake, monkeypatch):
    monkeypatch.setattr(jellyfin, "PORT", 1)
    monkeypatch.setattr(jellyfin, "CALL", 17359)
    assert jellyfin.discover(.2) == []
    try:
        fake.announce(17359)
        found = jellyfin.discover(1)
    except OSError:
        pytest.skip("pas de réseau ici")
    if found:                                   # certains réseaux d'essai bloquent l'appel à tous
        assert found == [("PC du salon", fake.url)]
    monkeypatch.setattr(jellyfin, "PORT", fake.server.server_port)
    assert jellyfin.discover(.2)[0] == ("PC du salon", fake.url)


def test_window_adds_and_opens_it(fake, tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    import time
    from PySide6.QtWidgets import QApplication
    from eclatv import app as A
    from eclatv.store import Store
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(jellyfin, "discover", lambda: [("PC du salon", fake.url)])
    store = Store(tmp_path)
    store.settings.update(updates=False)
    window = A.Window(store)

    def until(ready):
        end = time.time() + 10
        while not ready() and time.time() < end:
            app.processEvents()
        assert ready()
    try:
        dialog = A.AddSource(window)
        dialog.show()
        dialog.tabs.setCurrentIndex(3)
        until(lambda: dialog.home.text() == fake.url)
        dialog.home_user.setText("emir")
        dialog.home_password.setText("secret")
        dialog._submit()
        until(lambda: dialog.result_value or not dialog.message.isHidden())
        window._keep(*dialog.result_value)
        until(lambda: window.mode == "film" and len(window.vod.titles) == 621)
        assert Store(tmp_path).sources[0].kind == "jellyfin"
        again = A.AddSource(window, store.sources[0])
        assert again.tabs.currentIndex() == 3 and again.home_user.text() == "emir"
    finally:
        window.close()
        window.deleteLater()
