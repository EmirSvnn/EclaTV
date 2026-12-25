"""Mises à jour publiées sur GitHub."""
import hashlib
import http.server
import threading

import pytest

from eclatv import reserve, sources, update
from eclatv.store import Store

GOOD = "sha256:" + "a" * 64


def answer(tag="v9.1.0", name=update.SETUP, url=None, digest=GOOD, **more):
    return {"tag_name": tag, "body": "## Neuf", "assets": [
        {"name": name, "browser_download_url": url or f"{update.FILES}{tag}/{name}", "digest": digest, "size": 5}], **more}


def test_read():
    assert update.numbers("v1.10.2") > update.numbers("1.9.9")
    assert update.read(answer(), "1.5.0").version == "9.1.0"
    for wrong in (answer(tag="v1.5.0"), answer(tag="v1.4.9"), answer(draft=True), answer(prerelease=True), answer(tag="truc"),
                  answer(name="Autre.exe"), answer(url="https://ailleurs.example/EclaTV-Setup.exe"), answer(digest=None), None, []):
        assert update.read(wrong, "1.5.0") is None


def test_fetch():
    class Answer(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"bonjour")

        def log_message(self, *_):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/x"
    good = update.fetch(update.Release("9", "", url, 7, hashlib.sha256(b"bonjour").hexdigest()))
    assert good.read_bytes() == b"bonjour" and good.name == update.SETUP
    with pytest.raises(sources.SourceError):
        update.fetch(update.Release("9", "", url, 7, "0" * 64))
    server.shutdown()


def test_given_keys_survive(tmp_path, monkeypatch):
    """Passer à la version publique, sans clés, garde celles déjà livrées."""
    monkeypatch.setattr(reserve, "key", lambda name: f"cle-{name}")
    Store(tmp_path).save()
    monkeypatch.setattr(reserve, "key", lambda name: "")
    store = Store(tmp_path)
    assert (store.tmdb_key, store.omdb_key) == ("cle-tmdb", "cle-omdb")
    assert not (tmp_path / "vide").exists() and Store(tmp_path / "vide").tmdb_key == ""
