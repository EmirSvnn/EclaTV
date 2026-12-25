import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from eclatv import transfers as T
from eclatv.models import Source
from eclatv.store import Store

DATA = bytes(range(1, 251)) * 12000      # 3 Mo


class Web(BaseHTTPRequestHandler):
    asked: list = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        Web.asked.append((self.path, self.headers.get("Range")))
        if self.path.startswith("/absent"):
            self.send_response(404)
            self.end_headers()
            return
        start = int(m[1]) if (m := re.match(r"bytes=(\d+)-", self.headers.get("Range") or "")) else 0
        live, page = "live" in self.path, "page" in self.path
        self.send_response(206 if start else 200)
        if not live:
            self.send_header("Content-Length", str(len(DATA) - start))
        if start:
            self.send_header("Content-Range", f"bytes {start}-{len(DATA) - 1}/{len(DATA)}")
        self.end_headers()
        try:
            if page:
                self.wfile.write(b"<html>non</html>")
            elif live:                    # une coupure toutes les 0,6 s
                end = time.time() + 0.6
                while time.time() < end:
                    self.wfile.write(b"G" * 65536)
                    time.sleep(0.02)
            else:
                stop = start + 900_000 if "coupe" in self.path and start < 1_800_000 else len(DATA)
                for i in range(start, stop, 65536):
                    self.wfile.write(DATA[i:min(i + 65536, stop)])
                    if "lent" in self.path:
                        time.sleep(0.03)
        except OSError:
            pass


@pytest.fixture
def web():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Web)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Web.asked = []
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def engine(tmp_path):
    store = Store(tmp_path / "d")
    store.sources.append(Source("S", "xtream", "h", id="s", max_connections=1))
    made = T.Transfers(store, lambda: tmp_path / "vidéos d'été")
    made._wait = lambda item, seconds: time.sleep(0.05)
    yield made
    made.close()


def until(test, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.02)
    return False


def film(engine, url, name="Un film"):
    return engine.add(T.Item("telechargement", name, "", url, engine.place(name, T.ending(url)), "s"))


def test_names(engine):
    assert T.safe_name('../..\\a:b*?"<>|.') == "a b" or "/" not in T.safe_name("../a")
    assert T.safe_name("CON").lower() not in T.RESERVED and T.safe_name("...") == "Vidéo"
    assert T.ending("http://h/a.exe?x=.mp4") == ".mp4" and T.ending("http://h/a.MKV") == ".mkv"
    assert Path(engine.place("../../x", ".ts")).parent == engine.folder()


def test_download_survives_cuts(engine, web):
    item = film(engine, f"{web}/coupe.mkv")
    engine.tick()
    assert until(lambda: item.state == T.DONE)
    assert Path(item.path).read_bytes() == DATA and not item.part.exists()
    assert len([1 for _, r in Web.asked if r]) >= 2


def test_pause_then_restart(engine, web):
    item = film(engine, f"{web}/lent.mp4")
    engine.tick()
    assert until(lambda: item.done > 200_000)
    engine.pause(item)
    assert until(lambda: item.state == T.PAUSED and item.id not in engine.threads)
    size = item.part.stat().st_size
    engine.save()
    again = T.Transfers(engine.store, engine.folder)      # EclaTV relancé
    same = again.get(item.id)
    assert same.state == T.PAUSED
    again.resume(same)
    again.tick()
    assert until(lambda: same.state == T.DONE)
    assert Path(same.path).read_bytes() == DATA and Web.asked[-1][1] == f"bytes={size}-"


def test_download_yields_to_watching(engine, web):
    item = film(engine, f"{web}/lent.mp4")
    engine.watched = {"s": 1}
    engine.tick()
    assert item.state == T.WAITING
    engine.watched = {}
    engine.tick()
    assert until(lambda: item.done > 100_000)
    engine.watched = {"s": 1}
    assert until(lambda: item.state == T.WAITING)
    engine.watched = {}
    assert until(lambda: engine.tick() is not None and item.state == T.DONE)
    assert Path(item.path).read_bytes() == DATA


def test_bad_answers(engine, web):
    gone, page = film(engine, f"{web}/absent.mp4", "a"), film(engine, f"{web}/page.mp4", "b")
    assert until(lambda: engine.tick() is not None and gone.state == page.state == T.FAILED)
    assert "404" in gone.error and "vidéo" in page.error and "127.0.0.1" not in gone.error + page.error


def record(engine, url, start, stop):
    return engine.add(T.Item("enregistrement", "Émission", "Une", url, engine.place("Émission", ".ts"), "s",
                             state=T.SCHEDULED, start=start, stop=stop))


def test_recording_continues_after_cuts(engine, web):
    now = time.time()
    item = record(engine, f"{web}/live.ts", now + 0.3, now + 2.8)
    assert not engine.tick()
    assert engine.conflict("s", now + 1, now + 9) is item and not engine.conflict("s", now + 9, now + 10)
    time.sleep(0.35)
    assert engine.tick() == [item]
    assert until(lambda: item.state == T.DONE)
    assert item.cuts >= 2 and Path(item.path).stat().st_size == item.done > 1_000_000


def test_stop_and_remove_recording(engine, web):
    now = time.time()
    item = record(engine, f"{web}/live.ts", now, now + 600)
    engine.tick()
    assert until(lambda: item.done > 100_000) and item.file == item.part
    engine.halt(item)
    assert until(lambda: item.state == T.DONE) and item.late
    assert engine.remove(item) and not Path(item.path).exists() and not engine.items


def test_missed_recording(engine):
    now = time.time()
    item = record(engine, "http://h/x", now - 100, now - 10)
    engine.tick()
    assert item.state == T.FAILED and "fermé" in item.error


def test_missing_disk(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(T.Path, "home", lambda: tmp_path / "ailleurs")     # sous Windows, tmp_path est dans le dossier personnel
    engine.folder = lambda: tmp_path / "usb" / "absente"
    item = film(engine, "http://h/x.mp4")
    engine.tick()
    assert until(lambda: item.state == T.FAILED) and "introuvable" in item.error


def test_margins_give_way(engine):
    """Deux émissions qui se suivent, une seule connexion : les marges se touchent sans se croiser."""
    now = time.time() + 5000
    one = record(engine, "http://h/x", now - 60, now + 3900)
    one.first, one.last = now, now + 3600
    start, stop = engine.fit("s", now + 3540, now + 7500, now + 3600, now + 7200)
    assert (start, stop) == (now + 3600, now + 7500) and one.stop == now + 3600
    assert not engine.conflict("s", start, stop)
    start, stop = engine.fit("s", now - 3660, now + 300, now - 3600, now)
    assert stop == now == one.start and not engine.conflict("s", start, stop)
    engine.fit("s", now + 1000, now + 2000, now + 1000, now + 2000)
    assert engine.conflict("s", now + 1000, now + 2000) is one      # un vrai conflit reste refusé
