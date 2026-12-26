import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from eclatv import sources
from eclatv.models import Channel, Source, fold
from eclatv.store import Store

LIST = '''#EXTM3U
#EXTINF:-1 tvg-id="a.fr" tvg-logo="http://x/a.png" group-title="Info, France",Télé, la Une
http://h/live/1.ts
#EXTINF:-1,Sans groupe
#EXTGRP:Sport
#EXTVLCOPT:http-user-agent=Test/1
rtsp://h/2
#EXTINF:-1 group-title="Films",Un film
http://h/movie/u/p/3.mkv
#EXTINF:-1,Piège
file:///C:/Windows/win.ini
#EXTINF:-1 tvg-id="a.fr" group-title="Info, France",Télé, la Une
http://h/live/1b.ts|User-Agent=Foo&Referer=http://r/
'''


def test_m3u():
    channels, skipped = sources.parse_m3u(LIST)
    assert [c.name for c in channels] == ["Télé, la Une", "Sans groupe", "Télé, la Une"]
    assert skipped == 1
    assert channels[0].group == "Info, France" and channels[0].logo.endswith("a.png")
    assert channels[1].group == "Sport" and channels[1].user_agent == "Test/1"
    assert channels[2].user_agent == "Foo" and channels[2].referrer == "http://r/"
    assert channels[2].url == "http://h/live/1b.ts"
    assert len({c.id for c in channels}) == 3


def test_m3u_ids_survive_new_urls():
    before, _ = sources.parse_m3u(LIST)
    after, _ = sources.parse_m3u(LIST.replace("/live/1", "/live/jeton-neuf-1"))
    assert [c.id for c in before] == [c.id for c in after]


def test_not_m3u():
    with pytest.raises(sources.SourceError):
        sources.parse_m3u("<html>erreur</html>")


@pytest.mark.parametrize("given,wanted", [
    ("exemple.test:8080", "http://exemple.test:8080"),
    ("https://exemple.test/player_api.php", "https://exemple.test"),
    (" http://exemple.test:80/ ", "http://exemple.test:80")])
def test_server(given, wanted):
    assert sources.normalize_server(given) == wanted


def test_bad_server():
    with pytest.raises(sources.SourceError):
        sources.normalize_server("http://a:port")


class Panel(BaseHTTPRequestHandler):
    status = "Active"

    def log_message(self, *args):
        pass

    def do_GET(self):
        query = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
        if query.get("password") != "s&cret/é":
            body = {"user_info": {"auth": 0}}
        elif query.get("action") == "get_live_categories":
            body = [{"category_id": "7", "category_name": "Info"}]
        elif query.get("action") == "get_live_streams":
            body = [{"stream_id": 12, "name": "Une", "category_id": 7, "stream_icon": None}, {}]
        else:
            body = {"user_info": {"auth": 1, "status": self.status, "exp_date": "1900000000",
                                  "max_connections": "2"}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())


@pytest.fixture
def panel():
    server = HTTPServer(("127.0.0.1", 0), Panel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{server.server_port}"
    server.shutdown()
    Panel.status = "Active"


def test_xtream(panel):
    source = Source("Test", "xtream", panel, "moi", "s&cret/é")
    channels, _ = sources.load(source)
    assert channels[0].url == f"http://{panel}/live/moi/s%26cret%2F%C3%A9/12.ts"
    assert channels[0].group == "Info" and channels[0].logo == ""
    assert source.max_connections == 2 and source.expires_at == 1900000000


def test_xtream_refused(panel):
    with pytest.raises(sources.SourceError, match="refusé"):
        sources.load(Source("Test", "xtream", panel, "moi", "faux"))
    Panel.status = "Expired"
    with pytest.raises(sources.SourceError, match="expiré"):
        sources.load(Source("Test", "xtream", panel, "moi", "s&cret/é"))


def test_errors_never_show_the_password():
    for address in ("http://127.0.0.1:1", "http://nulle-part.invalid"):
        with pytest.raises(sources.SourceError) as caught:
            sources.load(Source("Test", "xtream", address, "moi", "motdepasse"))
        assert "motdepasse" not in str(caught.value)


def test_store(tmp_path):
    store = Store(tmp_path)
    source = Source("Maison", "m3u", "http://h/l.m3u")
    store.sources.append(source)
    store.save_channels(source.id, [Channel("1", "Une", "http://h/1")])
    key = f"{source.id}:1"
    assert store.toggle_favorite(key)
    store.add_recent(key)
    again = Store(tmp_path)
    assert again.favorites == [key] and again.recents == [key]
    assert again.load_channels(source.id)[0].name == "Une"
    again.remove_source(source.id)
    assert not Store(tmp_path).favorites and not list(tmp_path.glob("chaines-*"))


def test_unreadable_store_is_kept(tmp_path):
    (tmp_path / "reglages.bin").write_bytes(b"abime")
    store = Store(tmp_path)
    assert store.warning and list(tmp_path.glob("reglages.bin.illisible-*"))


def test_fold():
    assert fold("Télé ÉTÉ") == "tele ete"


# --- Étape 2 : guide et replay ---
import gzip
import time

from eclatv import replay
from eclatv.epg import Guide, parse_time


def xmltv(now):
    stamp = lambda t: time.strftime("%Y%m%d%H%M%S +0000", time.gmtime(t))
    return f'''<?xml version="1.0"?><tv>
<channel id="Une.fr"><display-name>La Une</display-name></channel>
<channel id="deux"><display-name>Télé Deux</display-name></channel>
<channel id="autre"><display-name>Autre</display-name></channel>
<programme channel="une.FR" start="{stamp(now - 600)}" stop="{stamp(now + 600)}"><title>Le journal</title><desc>Infos &amp; météo</desc></programme>
<programme channel="Une.fr" start="{stamp(now + 600)}" stop="{stamp(now + 4000)}"><title>Film</title></programme>
<programme channel="deux" start="{stamp(now - 60)}"><title>Jeu</title></programme>
<programme channel="autre" start="{stamp(now)}" stop="{stamp(now + 60)}"><title>Non</title></programme>
<programme channel="deux" start="n'importe quoi"><title>Cassé</title></programme>
</tv>'''.encode()


def test_parse_time():
    assert parse_time("20261224213000 +0100") == 1798144200
    assert parse_time("20261224203000") == 1798144200
    assert parse_time("20261224153000 -0500") == 1798144200


def test_guide(tmp_path):
    now = time.time()
    file = tmp_path / "g.xml.gz"
    file.write_bytes(gzip.compress(xmltv(now)))
    source = Source("M", "m3u", "http://h/l", guide_url=str(file))
    une, deux = Channel("1", "Une HD", "u", epg_id="UNE.FR"), Channel("2", "Tele deux", "u")
    guide = Guide(tmp_path / "guide.db")
    assert guide.update(source, [une, deux]) == 3
    guide.use(source.id)
    air = guide.on_air(now)
    assert air[guide.ident(une)].title == "Le journal"
    assert air[guide.ident(une)].text == "Infos & météo"
    assert air[guide.ident(deux)].title == "Jeu"
    assert len(guide.between(guide.ident(une), now, now + 7200)) == 2
    # Un guide illisible ne doit pas effacer l'ancien.
    file.write_bytes(b"<html>")
    with pytest.raises(sources.SourceError):
        guide.update(source, [une])
    assert guide.on_air(now)
    guide.forget(source.id)
    assert not guide.on_air(now)


def test_damaged_guide(tmp_path):
    (tmp_path / "guide.db").write_bytes(b"pas une base" * 500)
    assert Guide(tmp_path / "guide.db").on_air(0) == {}


def test_replay_xtream():
    source = Source("X", "xtream", "http://h:80", timezone="Europe/Paris")
    channel = Channel("5", "Une", "http://h:80/live/moi/s%26c/5.ts", archive_days=3, catchup="xtream")
    assert replay.address(source, channel, 1798144200, 1798144200 + 5400) \
        == "http://h:80/timeshift/moi/s%26c/90/2026-12-24:21-30/5.ts"
    source.timezone, source.utc_offset = "Inconnu/Ici", 7200
    assert "2026-12-24:22-30" in replay.address(source, channel, 1798144200, 1798144260)
    now = 1798144200 + 86400
    assert replay.available(channel, 1798144200, now)
    assert not replay.available(channel, now - 4 * 86400, now)
    assert not replay.available(channel, now + 60, now)


def test_replay_m3u():
    source = Source("M", "m3u", "http://h/l")
    text = ('#EXTM3U url-tvg="http://g/a.xml.gz"\n'
            '#EXTINF:-1 catchup="default" catchup-days="5" catchup-source="http://r/${start}-{duration:60}?j={Y}{m}{d}",A\nhttp://h/a\n'
            '#EXTINF:-1 catchup="append" catchup-days="2" catchup-source="?t={utc}",B\nhttp://h/b\n'
            '#EXTINF:-1 catchup="shift" catchup-days="2",C\nhttp://h/c?k=1\n'
            '#EXTINF:-1 catchup="flussonic" catchup-days="2",D\nhttp://h/d/index.m3u8?token=z\n'
            '#EXTINF:-1,E\nhttp://h/e\n')
    a, b, c, d, e = sources.parse_m3u(text)[0]
    go = lambda channel: replay.address(source, channel, 1798144200, 1798144200 + 3600)
    assert go(a) == "http://r/1798144200-60?j=20261224" and a.archive_days == 5
    assert go(b) == "http://h/b?t=1798144200"
    assert go(c).startswith("http://h/c?k=1&utc=1798144200&lutc=")
    assert go(d) == "http://h/d/archive-1798144200-3600.m3u8?token=z"
    assert not e.archive_days
    assert sources.m3u_header(text)["url-tvg"] == "http://g/a.xml.gz"


def test_old_settings_still_open(tmp_path):
    store = Store(tmp_path)
    store._write("reglages.bin", {"sources": [{"name": "A", "kind": "m3u", "url": "u", "id": "x"}],
                                  "settings": {"jump": "faux", "buffer": 5000, "inconnu": 1}})
    again = Store(tmp_path)
    assert again.sources[0].schema == 0
    assert again.settings["jump"] == 30 and again.settings["buffer"] == 5000


# --- Étape 3 : films et séries ---
from eclatv import catalog, meta


@pytest.mark.parametrize("given,wanted", [
    ("|FR| Mon film (2024) 4K", ("Mon film", 2024)), ("FR - Le Départ 2019", ("Le Départ", 2019)),
    ("1917 (2019)", ("1917", 2019)), ("2012", ("2012", 0)), ("[VOSTFR] Été HD", ("Été", 0)),
    ("Blade Runner 2049 (2017)", ("Blade Runner 2049", 2017)), ("Spider-Man: Rouge", ("Spider-Man: Rouge", 0)),
    ("HD", ("HD", 0))])
def test_clean(given, wanted):
    assert catalog.clean(given) == wanted


def test_m3u_catalog():
    vod = []
    sources.parse_m3u('#EXTM3U\n#EXTINF:-1 tvg-logo="http://p/1" group-title="SF",Étoiles (2020)\nhttp://h/movie/u/p/1.mkv\n'
                      '#EXTINF:-1,Ma Série S01E02 Deux\nhttp://h/series/u/p/3.mp4\n'
                      '#EXTINF:-1,Ma série S01 E01\nhttp://h/series/u/p/2.mp4\n'
                      '#EXTINF:-1,Ma Série S01E02\nhttp://h/series/u/p/9.mp4\n'
                      '#EXTINF:-1,Direct\nhttp://h/live/1\n', vod)
    titles, episodes = catalog.group_m3u(vod)
    film, show = titles
    assert (film.kind, film.name, film.year, film.group, film.poster) == \
        ("film", "Étoiles (2020)", 2020, "SF", "http://p/1")
    assert show.kind == "serie" and [(e.number, e.name) for e in episodes[show.id]] == [(1, ""), (2, "Deux")]
    assert catalog.unpack(json.loads(json.dumps(catalog.pack(titles)))) == titles


def test_xtream_catalog(monkeypatch):
    answers = {
        "get_vod_categories": [{"category_id": 1, "category_name": "SF"}],
        "get_vod_streams": [{"stream_id": 5, "name": "A (2001)", "category_id": "1", "rating": "7.5",
                             "container_extension": "mkv", "added": "99"}, "abîmé"],
        "get_series_categories": [], "get_series": [{"series_id": 8, "name": "B", "cover": "http://c"}],
        "get_vod_info": {"info": {"plot": "P", "tmdb_id": "42", "youtube_trailer": "https://youtu.be/abcdefghijk",
                                  "duration_secs": 5400}},
        "get_series_info": {"info": [], "episodes": {
            "0": [{"id": "1", "episode_num": 1, "title": "Bonus", "info": []}],
            "1": [{"id": "3", "episode_num": "2", "title": "B - S01E02 - Suite", "container_extension": "mp4"},
                  {"id": "2", "episode_num": 1, "title": "B - S01E01", "info": {"plot": "Début"}}]}}}
    monkeypatch.setattr(sources, "_xtream_call", lambda s, action="", extra=None: answers[action])
    source = Source("X", "xtream", "h:80", "m", "p&")
    film, show = catalog.load(source)
    assert film.url == "http://h:80/movie/m/p%26/5.mkv" and film.year == 2001 and film.rating == 7.5
    assert show.poster == "http://c" and not show.url
    found = catalog.details(source, film)
    assert (found.tmdb, found.trailer, found.seconds) == (42, "abcdefghijk", 5400)
    episodes = catalog.details(source, show).episodes
    assert [(e.season, e.number, e.name) for e in episodes] == [(1, 1, ""), (1, 2, "Suite"), (0, 1, "Bonus")]
    assert episodes[0].url == "http://h:80/series/m/p%26/2.mp4" and episodes[0].plot == "Début"


def test_meta(tmp_path, monkeypatch):
    asked = []

    def download(url, sink, allow=False, headers=None):
        asked.append(url)
        if "omdbapi" in url:
            if "mauvaise" in url:
                raise sources.SourceError("non", 401)
            body = {"imdbRating": "8.1", "imdbVotes": "12,345",
                    "Ratings": [{"Source": "Rotten Tomatoes", "Value": "91%"}]}
        elif "/search/" in url:
            body = {"results": [{"id": 1, "title": "Tout autre chose", "release_date": "2001-01-01"},
                                {"id": 2, "title": "L'Été", "release_date": "2020-05-01"}]}
        else:
            body = {"id": 2, "title": "L'Été", "imdb_id": "tt2", "release_date": "2020-05-01", "runtime": 95,
                    "vote_average": 7.2, "genres": [{"name": "Drame"}],
                    "credits": {"cast": [{"name": "Ann", "character": "Zoé", "profile_path": "/z.jpg"}],
                                "crew": [{"name": "Bob", "job": "Director"}]},
                    "videos": {"results": [{"site": "YouTube", "type": "Trailer", "key": "en1", "iso_639_1": "en"},
                                           {"site": "YouTube", "type": "Trailer", "key": "fr1", "iso_639_1": "fr"}]}}
        sink.write(json.dumps(body).encode())
    monkeypatch.setattr(sources, "download", download)
    service = meta.Meta(tmp_path / "m.db")
    info = service.lookup("film", "l'ete", 2020, 0, "cle", "cle2")
    assert (info.imdb_note, info.imdb_votes, info.tomatoes) == ("8.1", "12,345", "91%")
    assert (info.tmdb, info.trailer, info.director, info.cast[0][1]) == (2, "fr1", "Bob", "Zoé")
    count = len(asked)
    service.lookup("film", "l'ete", 2020, 0, "cle", "cle2")
    assert len(asked) == count                                  # tout vient du cache
    assert service.lookup("film", "l'ete", 1950, 0, "cle", "").tmdb == 0      # mauvaise année : rien
    assert b"cle2" not in (tmp_path / "m.db").read_bytes()
    other = meta.Meta(tmp_path / "n.db").lookup("film", "l'ete", 2020, 0, "cle", "mauvaise")
    assert other.title and "OMDb refuse" in other.problems[0]
    assert service.lookup("film", "x", 0, 0, "", "").title == ""


def test_progress(tmp_path):
    store = Store(tmp_path)
    store.mark("x:film:1", 600, 5400, False)
    store.mark("x:ep:2", 2400, 2500, True, "x:serie:9")
    store.my_list.append("x:film:1")
    store.save_library()
    again = Store(tmp_path)
    assert again.resume_at("x:film:1") == 595 and again.resume_at("x:ep:2") == 0 and again.seen("x:ep:2")
    again.sources.append(Source("X", "m3u", "u", id="x"))
    again.remove_source("x")
    assert not Store(tmp_path).progress and not Store(tmp_path).my_list


def test_language_tag():
    pytest.importorskip("PySide6.QtWidgets")
    from eclatv.vod_view import language_tag
    assert [language_tag(n) for n in ("|FR| Film", "EN - Film", "[VOST] Film", "Film", "IT Chapitre")] \
        == ["FR", "EN", "VOST", "", ""]


# --- Profils et code parental ---
def test_old_data_becomes_main_profile(tmp_path):
    store = Store(tmp_path)
    (tmp_path / "profil-principal.bin").unlink()
    store._write("reglages.bin", {"sources": [], "favorites": ["s:1"], "recents": ["s:2"], "volume": 30})
    store._write("reprises.bin", {"progress": {"s:film:1": {"p": 90, "d": 900, "t": 1, "seen": False, "s": ""}},
                                  "my_list": ["s:film:1"], "fixes": {"s:film:1": "Vrai titre"}})
    new = Store(tmp_path)
    assert (new.favorites, new.recents, new.my_list, new.volume) == (["s:1"], ["s:2"], ["s:film:1"], 30)
    assert new.resume_at("s:film:1") == 85 and new.fixes == {"s:film:1": "Vrai titre"}
    new.save()
    assert Store(tmp_path).fixes == new.fixes and Store(tmp_path).favorites == ["s:1"]


def test_profiles_are_separate(tmp_path):
    store = Store(tmp_path)
    store.toggle_favorite("s:1")
    other = store.add_profile("Léa", child=True)
    store.switch(other)
    assert not store.favorites
    store.toggle_favorite("s:2")
    store.mark("s:film:1", 100, 900, False)
    store.save_library()
    again = Store(tmp_path)
    assert again.profile.name == "Léa" and again.profile.child and again.favorites == ["s:2"]
    again.switch(again.profiles[0])
    assert again.favorites == ["s:1"] and not again.progress
    again.sources.append(Source("S", "m3u", "u", id="s"))
    again.remove_source("s")
    assert not again.favorites
    again.switch(again.profiles[1])
    assert not again.favorites and not again.progress
    again.switch(again.profiles[0])
    again.remove_profile(again.profiles[1])
    assert len(Store(tmp_path).profiles) == 1 and len(list(tmp_path.glob("profil-*.bin"))) == 1


def test_code(tmp_path, monkeypatch):
    store = Store(tmp_path)
    key = store.group_key("s", "tv", "XXX | Adultes")
    assert not store.is_locked(key) and not store.check_code("1234")
    store.set_code("1234")
    assert "1234" not in json.dumps(store.code)
    store = Store(tmp_path)
    assert store.is_locked(key) and store.check_code("1234")
    assert not store.is_locked(store.group_key("s", "tv", "Sport"))
    store.locks[store.group_key("s", "tv", "Sport")] = True
    store.locks[key] = False
    assert store.is_locked(store.group_key("s", "tv", "Sport")) and not store.is_locked(key)
    assert not any(store.check_code("0000") for _ in range(5))
    assert store.wait_left() > 50 and not store.check_code("1234")      # attente, même avec le bon code
    store._wait_until = 0
    assert store.check_code("1234")
    store.add_profile("A", child=True)
    store.set_code("")
    assert not store.code and not store.profiles[1].child


@pytest.mark.parametrize("group,wanted", [
    ("FR| ADULTES", True), ("XXX", True), ("For Adults", True), ("Films +18", True), ("18+ VOD", True),
    ("Érotique", True), ("Sport", False), ("Films 2018", False), ("Canal 180", False), ("Essex", False)])
def test_adult_names(tmp_path, group, wanted):
    store = Store(tmp_path)
    store.set_code("1111")
    assert store.is_locked(store.group_key("s", "film", group)) is wanted


def test_quality_names():
    pytest.importorskip("PySide6.QtWidgets")
    from eclatv.app import SEPARATOR, base_name, quality
    assert [quality(n) for n in ("Une 4K", "Une FHD", "Une HD", "Une SD", "Une", "Une ᶠᴴᴰ")] == [3, 2, 1, 0, 1, 2]
    assert {base_name(n) for n in ("Une FHD", "Une HD", "Une (SD)", "Une HEVC", "Une ᴴᴰ")} == {"Une"}
    assert base_name("HD") == "HD" and base_name("HD1 HD") == "HD1"
    assert SEPARATOR.match("##### SPORT #####") and SEPARATOR.match("--- FR ---")
    assert not SEPARATOR.match("Canal+ (FR)") and not SEPARATOR.match("Une !!")


def test_every_setting_is_offered_and_used():
    """Pas de réglage décoratif : chacun est proposé dans la page et lu ailleurs."""
    from pathlib import Path

    from eclatv.store import DEFAULTS
    folder = Path(sources.__file__).parent
    page = (folder / "settings.py").read_text(encoding="utf-8")
    rest = "".join(f.read_text(encoding="utf-8") for f in folder.glob("*.py")
                   if f.name not in ("settings.py", "store.py")) + (folder / "store.py").read_text(
                       encoding="utf-8").split("class Store", 1)[1]
    for name in DEFAULTS:
        assert f'"{name}"' in page or name in ("tmdb_key", "omdb_key", "football_key", "video_folder", "competition", "skipped", "seen"), name
        assert f'"{name}"' in rest or f"'{name}'" in rest, name


def test_channel_numbers():
    channels, _ = sources.parse_m3u('#EXTM3U\n#EXTINF:-1 tvg-chno="12",A\nhttp://h/a\n#EXTINF:-1,B\nhttp://h/b\n')
    assert [c.number for c in channels] == [12, 0]


def test_data_from_the_old_name(tmp_path, monkeypatch):
    """Mirador est devenu EclaTV : rien ne se perd, et un ancien dossier n'écrase jamais le nouveau."""
    from eclatv import store as S
    monkeypatch.setattr(S.sys, "platform", "linux")
    monkeypatch.setattr(S.Path, "home", lambda: tmp_path)
    old = Store(tmp_path / ".config" / "Mirador")
    old.sources, old.favorites = [Source("Démo", "m3u", "http://h/l")], ["a:b"]
    old.settings["look"] = "horizon"
    old.save()
    old.save_library()
    saved = old._read("reglages.bin")
    del saved["app"]
    old._write("reglages.bin", saved)
    new = Store()
    assert new.folder.name == "EclaTV" and not old.folder.exists()
    assert new.sources[0].name == "Démo" and new.favorites == ["a:b"] and new.settings["look"] == "graphite"
    new.settings["look"] = "horizon"
    new.save()
    old.folder.mkdir()
    again = Store()
    assert again.folder == new.folder and again.settings["look"] == "horizon" and again.favorites == ["a:b"]


def test_old_folder_still_in_use(tmp_path, monkeypatch):
    from eclatv import store as S
    monkeypatch.setattr(S.sys, "platform", "linux")
    monkeypatch.setattr(S.Path, "home", lambda: tmp_path)
    (tmp_path / ".config" / "Mirador").mkdir(parents=True)

    def busy(*_):
        raise PermissionError
    monkeypatch.setattr(S.Path, "rename", busy)
    assert S.data_folder().name == "Mirador"


def test_discover_only_shows_owned_titles():
    from eclatv import discover as D
    from eclatv.catalog import Title
    owned = [Title("1", "film", "|FR| Le Phare (2020)", "Drame", "p", 0, 7.1, 30),
             Title("2", "film", "Le Phare 4K (2020)", "UHD", "p", 0, 7.1, 40),
             Title("3", "film", "Le Phare (1954)", "Vieux", "p", 0, 6.0, 1),
             Title("4", "film", "Autre nom", "Films d'horreur", "p", 2021, 9.9, 50, tmdb=77),
             Title("5", "film", "Sans rien", "Divers")]
    library = D.Library(owned)
    found = library.matched([{"id": 5, "title": "Le Phare", "release_date": "2020-01-01", "vote_average": 8.04},
                             {"id": 77, "title": "Titre officiel", "release_date": "2021-05-05"},
                             {"id": 6, "title": "Le Phare", "release_date": "1999-01-01"},
                             {"id": 7, "title": "Absent", "release_date": "2020-01-01"}])
    assert [t.id for t in found] == ["1", "4"] and found[0].rating == 8.0      # la version française d'abord
    rows = D.local(library, "film")
    assert "4" not in [t.id for t in rows.best]                    # note douteuse
    assert len([t for t in rows.fresh if "2020" in t.name]) == 1   # une seule version
    assert [t.id for t in rows.genres[27]] == ["4"] and [t.id for t in rows.genres[18]] == ["1"]


def test_shared_key(tmp_path):
    from eclatv.store import shared_key, unprotect
    file = tmp_path / "cle-tmdb.txt"
    assert shared_key(file) == ""
    file.write_text("# Colle ta clé TMDB sur la dernière ligne\n\n  " + "a1" * 16 + "  \n", encoding="utf-8-sig")
    assert shared_key(file) == "a1" * 16
    store = Store(tmp_path)
    store.shared_key = "partagee"
    assert store.tmdb_key == "partagee"
    store.settings["tmdb_key"] = "perso"
    assert store.tmdb_key == "perso"
    store.settings["tmdb_key"] = ""
    store.save()
    assert b"partagee" not in __import__("zlib").decompress(unprotect((tmp_path / "reglages.bin").read_bytes()))


def test_quality_families():
    pytest.importorskip("PySide6.QtWidgets")
    from eclatv import qualities as Q
    make = lambda name, group: Channel(name, name, "http://h/x", group)
    names = [("FR| TF Une FHD", "FRANCE FHD"), ("FR| TF Une HD", "FRANCE HD"), ("FR| TF Une ⁴ᴷ", "FRANCE 4K"),
             ("FR| TF Une FULL HD HEVC", "FRANCE FHD"), ("DE| TF Une HD", "ALLEMAGNE"), ("FR| TF Une +1 HD", "FRANCE HD"),
             ("FR| Canal+ ʜᴅ", "FRANCE HD"), ("FR| Canal", "FRANCE HD")]
    found = Q.families([make(*n) for n in names])
    assert [len(f) for f in found] == [4, 1, 1, 1, 1]
    assert Q.base_name("FR| Canal+ ʜᴅ") == "FR| Canal+"
    assert [Q.quality(Q.raw(c)) for c in found[0]] == [2, 1, 3, 2]
    assert Q.choose(found[0], 3).name.endswith("⁴ᴷ") and Q.choose(found[0], 0).name.endswith("Une HD")
    assert Q.label(found[0][3]) == "Full HD  ·  HEVC"
    twice = Q.labels([make("Une HD", "a"), make("Une HD", "b"), make("Une", "a")])
    assert len(set(twice)) == 3 and twice[2] == "Qualité normale"


@pytest.mark.parametrize("title,sides", [
    ("Football : Ligue 1\nPSG / OM", ("PSG", "OM")), ("Ligue 1 - PSG - OM", ("PSG", "OM")), ("Football: PSG-OM", ("PSG", "OM")),
    ("Live: Premier League - Arsenal vs. Chelsea", ("Arsenal", "Chelsea")),
    ("Ligue des champions 21:00 Real Madrid vs Manchester City", ("Real Madrid", "Manchester City")),
    ("Top 14 : 12e journée - Toulon - Clermont", ("Toulon", "Clermont")),
    ("Basket : EuroLeague. Monaco / Paris Basketball", ("Monaco", "Paris Basketball")),
    ("UFC 312 : Du Plessis vs Strickland", ("Du Plessis", "Strickland")),
    ("Futbol: Süper Lig, Galatasaray - Fenerbahçe (Canlı)", ("Galatasaray", "Fenerbahçe")),
    ("Ligue 1 - Journée 15", ()), ("Football : Coupe de France - 1/8 de finale", ()), ("Tennis : ATP Paris", ())])
def test_teams_in_titles(title, sides):
    from eclatv.sport import versus
    assert versus(title) == sides


def test_sport_events():
    from eclatv import sport as S
    make = lambda i, name, group="Généralistes": Channel(i, name, "http://h/x", group)
    lines = [make("1", "Canal+ Sport"), make("2", "beIN Sports 1"), make("3", "Sky Sports"), make("4", "TF Une"), make("5", "RMC Sport 2"),
             make("6", "PPV 4 | UFC 399 MAIN CARD", "PPV"), make("7", "Ciné Star")]
    own = {c.id: [c] for c in lines}
    t, h = int(time.time()) // 3600 * 3600, 3600
    rows = [("1", t + h, t + 3 * h, "Football : Ligue 1", "PSG / OM\nEn direct"),
            ("2", t + h - 900, t + 3 * h, "Ligue 1 - Paris Saint-Germain - Olympique de Marseille", ""),
            ("3", t + h, t + 3 * h, "Live: French Ligue 1 - Marseille v Paris SG", ""),
            ("4", t + h, t + 3 * h, "Soirée foot", "Le classique entre Paris et Marseille, présenté depuis le stade."),
            ("1", t + 6 * h, t + 8 * h, "Football : Ligue 1", "PSG / OM"),
            ("2", t + 24 * h, t + 26 * h, "Football : Ligue 1 féminine", "PSG féminines / OM féminines"),
            ("5", t + 10 * h, t + 14 * h, "MMA : UFC 399", "Main card"),
            ("3", t + 10 * h, t + 13 * h, "UFC 399: Dupont vs Martin", ""),
            ("7", t + h, t + 3 * h, "Kramer contre Kramer", "Drame"), ("7", t + 3 * h, t + 5 * h, "Batman v Superman", "Film d'action"),
            ("1", t + 4 * h, t + 5 * h, "Football : Magazine de la Ligue 1", "PSG / OM, les réactions")]
    events = S.find(rows, own, lines)
    first = events[0]
    assert (first.sport, first.sides, first.competition, first.start) == ("foot", ("Paris Saint-Germain", "Olympique de Marseille"),
                                                                        "Ligue 1", t + h)
    assert {c.id for c, _, _ in first.shows} == {"1", "2", "3", "4"} and not first.again
    again = next(e for e in events if e.start == t + 6 * h)
    assert again.again and len(again.shows) == 1
    women = next(e for e in events if e.start == t + 24 * h)
    assert len(women.shows) == 1 and not women.again
    fights = [e for e in events if e.sport == "combat"]
    assert len(fights) == 1 and fights[0].title == "Dupont – Martin" and fights[0].competition == "UFC 399"
    assert {c.id for c, _, _ in fights[0].shows} == {"3", "5", "6"}
    assert not any("Kramer" in e.title or "Batman" in e.title for e in events)
    assert len(events) == 4


def test_health_verdicts():
    pytest.importorskip("PySide6.QtWidgets")
    from eclatv.health import judge
    verdict = lambda *a: judge(*a)[1]
    lines, text, _ = judge("cable", 14, 20, 2.8, 0, 0.0, True)
    assert text == "Tout va bien" and [(x.name, x.text) for x in lines] == [
        ("Câble", "Connexion filaire"), ("Internet", "Répond en 14 ms"), ("Serveur", "Répond en 20 ms"), ("Flux", "besoin 2,8 Mb/s")]
    assert verdict("coupe", -1, -1, 0, 0, 0, False) == "Pas de réseau"
    assert verdict("wifi", -1, -1, 0, 0, 0, False) == "Internet ne répond pas"
    assert verdict("cable", 12, -1, 0, 0, 0, False) == "Le serveur de ta source ne répond pas"
    assert verdict("cable", -1, 30, 3, 0, 0, True) == "Tout va bien"            # adresse de test bloquée, mais la vidéo passe
    assert verdict("cable", 12, 30, 3, 2, 0, True) == "Le serveur de ta source est instable"
    assert verdict("wifi", 400, 30, 3, 1, 0, True) == "Ta connexion est lente"
    assert verdict("cable", 12, None, 3, 0, .2, True) == "Le PC a du mal à suivre"


def test_translations_are_complete():
    """Chaque texte marqué existe dans chaque langue, avec les mêmes valeurs à remplir."""
    import re
    from pathlib import Path
    folder = Path(sources.__file__).parent
    marked = set()
    import ast
    for file in folder.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and isinstance(node.args[0], ast.Constant):
                marked.add(node.args[0].value)
    fields = lambda text: set(re.findall(r"\{(\d+)", text))
    assert len(marked) > 600
    for name in ("en", "tr"):
        table = json.loads((folder / "langues" / f"{name}.json").read_text(encoding="utf-8"))
        assert not marked - table.keys(), marked - table.keys()
        assert all(value.strip() and fields(value) <= fields(key) for key, value in table.items())


def test_languages():
    from eclatv import i18n
    try:
        i18n.use("tr")
        assert i18n.tr("Réglages") == "Ayarlar" and i18n.tr("inconnu au bataillon") == "inconnu au bataillon" and i18n.comma() == ","
        i18n.use("en")
        assert i18n.tr("Lecture") == "Play" and i18n.tr("Lecture", "settings") == "Playback" and i18n.comma() == "."
    finally:
        i18n.use("fr")
    assert i18n.tr("Réglages") == "Réglages" and fold("IŞIK ışık") == "isik isik"


def _football_answer(start, status="TIMED", goals=(None, None), ident=1, home="Paris Saint-Germain FC", short="PSG"):
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start))
    team = lambda name, tag: {"id": 1, "name": name, "shortName": tag, "crest": "https://crests.example/1.png"}
    return {"id": ident, "utcDate": stamp, "status": status, "matchday": 15, "stage": "REGULAR_SEASON",
            "competition": {"code": "FL1", "name": "Ligue 1"}, "homeTeam": team(home, short),
            "awayTeam": team("Olympique de Marseille", "Marseille"),
            "score": {"duration": "REGULAR", "fullTime": {"home": goals[0], "away": goals[1]}}}


def test_football_calendar(tmp_path):
    from datetime import date, timedelta
    from eclatv import scores as F, sport as S
    from eclatv.meta import Meta
    t = int(time.time()) + 3600
    found = F.read_matches({"matches": [_football_answer(t), _football_answer(t - 9000, "FINISHED", (2, 1), 2), {"id": 3}, None]})
    assert [(f.state, f.score, f.detail) for f in found] == [("avenir", (), "Journée 15"), ("fini", (2, 1), "Journée 15")]
    event = S.Event("foot", "OM – Paris SG", ("OM", "Paris SG"), "Ligue 1", t + 600, t + 7200)
    other = S.Event("combat", "Durand – Moreau", ("Durand", "Moreau"), "", t, t + 7200)
    rows = F.join(found[:1], [event, other])
    assert rows == [(found[0], event), (None, other)]
    fc = F.read_matches({"matches": [_football_answer(t, home="Paris FC", short="Paris FC")]})[0]
    assert not fc.is_event(event)                               # Paris FC n'est pas le PSG
    teams = [{"name": "PSG", "full": "Paris Saint-Germain FC", "sport": "foot"}, {"name": "Inter", "full": "", "sport": ""}]
    assert F.followed(teams, "foot", ("Paris SG", "Nice")) and not F.followed(teams, "foot", ("Paris FC", "Inter Miami"))
    assert not F.followed(teams, "basket", ("Paris",)) and F.followed(teams, "foot", ("Inter Milan",))
    assert F.chunks(2026, 2)[-1] == (date(2026, 2, 25), date(2026, 2, 28))
    asked = []
    meta = Meta(tmp_path / "f.db")
    meta._json = lambda url, headers=None: asked.append((url, headers)) or {"matches": [_football_answer(t)]}
    scores = F.Scores(meta, lambda: "cle")
    today = date.today()
    assert len(scores.between(today, today + timedelta(days=7))) == 1 and scores.between(today, today + timedelta(days=7))
    assert len(asked) == 1 and "cle" not in asked[0][0] and asked[0][1] == {"X-Auth-Token": "cle"}
    meta._json = lambda url, headers=None: {"standings": [{"type": "TOTAL", "group": None, "table": [
        {"position": 1, "team": {"name": "A FC", "shortName": "A"}, "playedGames": 3, "won": 2, "draw": 1, "lost": 0,
         "goalDifference": 4, "points": 7}]}, {"type": "HOME", "table": [{}]}]}
    assert [(g, r[0]["team"].name, r[0]["points"]) for g, r in scores.table("FL1")] == [("", "A", 7)]


def test_followed_teams_are_kept(tmp_path):
    store = Store(tmp_path)
    store.teams = [{"name": "PSG", "full": "", "sport": "foot"}]
    store.save_library()
    assert Store(tmp_path).teams == store.teams
