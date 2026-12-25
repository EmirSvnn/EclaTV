"""Version 1.2 : direct en pause, sous-titres, guides de secours, téléphone, acteurs, portails."""
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode

import pytest

from eclatv import epg, meta, sources, stalker, subtitles, timeshift
from eclatv.epg import Guide
from eclatv.models import Channel, Source

PACKET = b"G" + b"x" * 187


@pytest.fixture
def server():
    state = {"open": 0, "most": 0, "seen": 0}

    class Answer(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            if self.path.startswith("/hls"):
                return self.wfile.write(b"#EXTM3U\nun.ts")
            state["seen"] += 1
            state["open"] += 1
            state["most"] = max(state["most"], state["open"])
            try:
                self.wfile.write(b"debut" + PACKET * 2000)
                while not self.path.startswith("/court"):
                    self.wfile.write(PACKET * 200)
                    time.sleep(0.02)
            except OSError:
                pass
            state["open"] -= 1

        def log_message(self, *_):
            pass
    http = ThreadingHTTPServer(("127.0.0.1", 0), Answer)
    http.daemon_threads = True
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", state
    http.shutdown()


def relay(tmp_path):
    found = timeshift.Relay(tmp_path / "direct")
    found.seconds = 60
    return found


def test_live_is_kept_then_erased(server, tmp_path, monkeypatch):
    address, state = server
    monkeypatch.setattr(timeshift, "PIECE", 256 * 1024)
    own, channel = relay(tmp_path), Channel("1", "Une", f"{address}/direct")
    first = own.open(channel, lambda url: url)
    assert first.startswith("http://127.0.0.1:") and address not in first
    with urllib.request.urlopen(first) as video:
        assert video.read(188 * 20) == PACKET * 20           # calé sur le début d'un paquet
    time.sleep(1.5)
    begun, latest = own.span()
    assert latest - begun >= 1
    own.want = begun + 0.6
    again = own.open(channel, lambda url: url)
    assert int(again.split("place=")[1]) > 0 and state["seen"] == 1      # aucune nouvelle connexion
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(again.replace(own.path, "/devine"))
    own.tape.seconds = 0.5
    time.sleep(1.5)
    assert own.tape.first > 0 and own.span()[0] > begun      # les vieux morceaux partent
    place, block = own.tape.read(0)
    assert block and place > own.tape.first - 1
    own.shut()
    assert not list((tmp_path / "direct").iterdir())
    for _ in range(50):
        if not state["open"]:
            break
        time.sleep(0.05)
    assert state["open"] == 0


def test_live_left_alone(server, tmp_path):
    """HLS, serveur muet ou réglage coupé : VLC reçoit la vraie adresse."""
    address, _ = server
    own = relay(tmp_path)
    for url in (f"{address}/hls", f"{address}/liste.m3u8", "http://127.0.0.1:1/x", "rtsp://ailleurs/x"):
        assert own.open(Channel("1", "Une", url), lambda u: u) == url
        assert own.span() is None
    own.seconds = 0
    assert own.open(Channel("1", "Une", f"{address}/direct"), lambda u: u) == f"{address}/direct"


@pytest.mark.parametrize("name, wanted", [("FR| TF1 FHD", "tf1"), ("TF1.fr", "tf1"), ("TV Breizh", "tvbreizh"),
                                          ("TR: TRT 1 HD", "trt1"), ("|FR| France 2 4K", "france2"), ("CANAL+", "canal+")])
def test_simple(name, wanted):
    assert epg.simple(name) == wanted


def guide_file(path, rows):
    day = lambda t: time.strftime("%Y%m%d%H%M%S +0000", time.gmtime(t))
    now = time.time()
    path.write_text("<tv>" + "".join(f'<channel id="{i}"><display-name>{n}</display-name></channel>' for i, n, _ in rows) + "".join(
        f'<programme channel="{i}" start="{day(now - 60)}" stop="{day(now + 600)}"><title>{t}</title></programme>' for i, _, t in rows if t)
        + "</tv>", encoding="utf-8")
    return str(path)


def test_backup_guides(tmp_path, monkeypatch):
    own = guide_file(tmp_path / "a.xml", [("un", "Une", "Le sien"), ("deux", "Deux", "")])
    first = guide_file(tmp_path / "b.xml", [("Une.fr", "Une", "Pas lui"), ("Deux.fr", "Deux", "Secours")])
    second = guide_file(tmp_path / "c.xml", [("x", "Deux", "Trop tard"), ("y", "Trois", "Dernier")])
    monkeypatch.setattr(epg, "BACKUP", (first, str(tmp_path / "absent.xml"), second))
    channels = [Channel("1", "FR| Une HD", "", epg_id="un"), Channel("2", "FR| Deux HD", "", epg_id="deux"), Channel("3", "Trois", "")]
    source, guide = Source("s", "m3u", "x", guide_url=own), Guide(tmp_path / "g.db")
    guide.update(source, channels, "FR")
    guide.use(source.id)
    air = guide.on_air(time.time())
    assert [air[guide.ident(c)].title for c in channels] == ["Le sien", "Secours", "Dernier"]
    guide.update(source, channels)
    guide.use(source.id)
    assert len(guide.on_air(time.time())) == 1
    guide.close()


def test_subtitles(tmp_path, monkeypatch):
    text = "1\n00:00:01,500 --> 00:00:03,000\n<i>Bonjour</i>\nà tous\n\n2\n01:00:02,250 --> 01:00:04,000\nFin\n"
    lines = subtitles.parse(text)
    assert [(l.start, l.text) for l in lines] == [(1.5, "Bonjour à tous"), (3602.25, "Fin")]
    assert subtitles.parse("WEBVTT\n\n00:01.500 --> 00:03.000\nOui")[0].start == 1.5
    assert subtitles.decode("ığş".encode("cp1254"), "tr") == "ığş"
    asked = []

    def ask(path, key, body=None):
        asked.append((path, body))
        return {"link": "http://x/f.srt"} if body else {"data": [
            {"attributes": {"language": "fr", "release": "R", "files": [{"file_id": 7}]}}, {"attributes": {"files": []}}]}
    monkeypatch.setattr(subtitles, "_ask", ask)
    monkeypatch.setattr(sources, "fetch", lambda url: text.encode("cp1252"))
    found = subtitles.search("k", "fr", "Nom", tmdb=5, season=1, number=2)
    assert len(found) == 1 and "parent_tmdb_id=5" in asked[0][0] and "episode_number=2" in asked[0][0]
    path = subtitles.fetch("k", found[0], tmp_path)
    assert subtitles.fetch("k", found[0], tmp_path) == path and len(asked) == 2     # téléchargé une seule fois
    assert subtitles.read(str(path)) == lines


def test_phone():
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication
    from eclatv.phone import Post
    app = QCoreApplication.instance() or QApplication([])
    post, got = Post(host="127.0.0.1"), []
    post.received.connect(got.append)
    base = f"http://127.0.0.1:{post.server.server_port}/"
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(base + "faux")
    page = urllib.request.urlopen(base + post.code).read().decode()
    assert 'name="mac"' in page
    assert f'src="/{post.code}/remplir.js"' in page and "Remplir.branche({kind:" in page
    for name in ("remplir.js", "tesseract.js", "worker.js", "core.js", "eng.traineddata.gz"):
        assert len(urllib.request.urlopen(f"{base}{post.code}/{name}").read()) > 5000
    for wrong in ("/../phone.py", "/eng.bin", "/x"):
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + post.code + wrong)
    urllib.request.urlopen(base + post.code, urlencode({"kind": "m3u", "link": "https://x/é"}).encode())
    for _ in range(20):
        app.processEvents()
        time.sleep(0.01)
    assert got and got[0]["kind"] == "m3u" and got[0]["link"] == "https://x/é"
    with pytest.raises(urllib.error.HTTPError):                 # le code ne sert qu'une fois
        urllib.request.urlopen(base + post.code)
    post.close()


def test_person(tmp_path, monkeypatch):
    monkeypatch.setattr(meta.Meta, "_tmdb", lambda *a, **k: {"name": "Ana", "combined_credits": {"cast": [
        {"id": 1, "media_type": "movie", "title": "Petit", "vote_count": 1}, {"id": 2, "media_type": "tv", "name": "Grand", "vote_count": 9},
        {"id": 3, "media_type": "tv", "name": "Plateau", "character": "Self"}, {"id": 2, "media_type": "tv", "name": "Grand"}]}})
    person = meta.Meta(tmp_path / "m.db").person(5, "k")
    assert [(kind, row["id"]) for kind, row in person.roles] == [("serie", 2), ("film", 1)]


def test_portal(monkeypatch):
    assert stalker.clean_mac("00-1a-79-ab-cd-ef") == "00:1A:79:AB:CD:EF" and stalker.clean_mac("00:1A") == ""
    source = Source("p", "stalker", "http://x", "00:1A:79:AB:CD:EF")
    asked = []

    def ask(self, **query):
        asked.append(query)
        return {"cmd": "ffmpeg http://y/jeton"} if query["cmd"] == "a b" else {"cmd": "ffrt http://localhost/ch/1"}
    monkeypatch.setattr(stalker.Portal, "ask", ask)
    resolve = stalker.resolver({source.id: source}.get)
    assert resolve("http://simple") == "http://simple"
    assert resolve(stalker.link(source.id, "vod", "a b", "3")) == "http://y/jeton" and asked[0]["series"] == "3"
    with pytest.raises(sources.SourceError):                    # « localhost » n'est jamais une vraie adresse
        resolve(stalker.link(source.id, "itv", "ffrt http://localhost/ch/1"))
    with pytest.raises(sources.SourceError):
        resolve(stalker.link("inconnue", "itv", "x"))
    with pytest.raises(sources.SourceError):
        stalker.load(Source("p", "stalker", "http://x", "abc"))


def test_shifted_subtitles(tmp_path):
    file = tmp_path / "a.srt"
    file.write_text("1\n00:00:01,000 --> 00:00:02,000\nUn\n\n2\n00:00:09,000 --> 00:00:12,500\nDeux\n", encoding="utf-8")
    copy = subtitles.shifted(str(file), -9.75, tmp_path / "c")
    assert [(l.start, l.stop, l.text) for l in subtitles.read(str(copy))] == [(0, 2.75, "Deux")]
    assert subtitles.shifted(str(tmp_path / "absent.srt"), 1, tmp_path) is None
