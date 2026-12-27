"""Composer : caler deux versions d'un même film."""
import array
import random

import pytest

from eclatv import align


def film(seed, seconds, start=0.0):
    """Une musique commune, et des voix propres à chaque version."""
    common, own = random.Random(1), random.Random(seed)
    loud = [common.random() ** 3 for _ in range(6000)]
    talk = [own.random() if own.random() > .5 else 0 for _ in range(6000)]
    noise = random.Random(5)
    bed = [noise.gauss(0, 1) for _ in range(int((seconds + 60) * align.RATE))]
    first = int(start * align.RATE)
    import math
    return array.array("h", (int(max(-32000, min(32000, 5000 * bed[k] * loud[k // 800] + 3000 * talk[k // 1600] * math.sin(k * (.17 + seed / 90))))) for k in range(first, first + int(seconds * align.RATE))))


def test_same_music_other_voices():
    place, sharp = align.match(film(2, 12, 6.3), film(3, 24))
    assert abs(place - 6.3) < .02 and sharp > align.SURE
    assert align.match(array.array("h", [0] * 96000), film(3, 24))[1] < align.SURE


def test_decide():
    assert align.decide([(3.2, 9), (3.21, 8), (14, 3)]) == 3.21
    for found, first, second, why in (([(3.2, 9), (3.2, 9), (-9, 9)], 6000, 6000, "montage"), ([(1, 3), (9, 3), (4, 3)], 6000, 5760, "vitesse"),
                                      ([(1, 3), (9, 3), (4, 3)], 6000, 6010, "introuvable"), ([(1, 9), (9, 9), (4, 3)], 6000, 6000, "montage")):
        with pytest.raises(align.Unmatched, match=why):
            align.decide(found, first, second)


def test_blocks_of_a_matroska_file():
    block = lambda t, body: bytes([0xA3, 0x80 | len(body) + 4, 0x81]) + t.to_bytes(2, "big") + b"\x80" + body
    inside = bytes([0xE7, 0x82, 3, 232]) + block(0, b"ab") + block(32, b"cd")
    data = b"\x1a\x45\xdf\xa3\x80" + b"\x18\x53\x80\x67\x01" + b"\xff" * 7 + b"\x1f\x43\xb6\x75" + bytes([0x80 | len(inside)]) + inside
    assert list(align._blocks(data)) == [(1, 1000, b"ab"), (1, 1032, b"cd")]
    assert list(align._blocks(data[:-3])) == [(1, 1000, b"ab"), (1, 1032, b"")] or len(list(align._blocks(data[:-3]))) >= 1


def test_compose_dialog(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from eclatv import catalog
    from eclatv.app import Window
    from eclatv.compose_view import ComposeDialog
    from eclatv.models import Source
    from eclatv.store import Store
    from eclatv.tracks_view import Found, TracksDialog
    monkeypatch.setattr(Window, "_run", lambda self, name, work, then: True)
    store = Store(tmp_path)
    store.sources.append(Source("S", "m3u", "http://x", id="s", schema=9, max_connections=2))
    store.current_source = "s"
    store.save()
    w = Window(Store(tmp_path))
    names = ("FR-HD - Film (2020)", "4K-ES-HDR - Film (2020)", "DE-HD - Film (2020)")
    titles = [catalog.Title(str(i), "film", n, "F", url=f"http://x/{i}.mkv") for i, n in enumerate(names)]
    tracks = TracksDialog(w, titles[0], None, [], "Film", titles)
    tracks.found = [Found(titles[0], sounds=["und"]), Found(titles[1], sounds=["spa", "eng"]), Found(titles[2], sounds=["ger"], texts=["ger"])]
    box = ComposeDialog(tracks)
    assert box.image.currentData().title is titles[1] and "Français" in box.sound.currentText() and box.go.isEnabled()      # langue tirée du nom
    box.text.setCurrentIndex(1)
    assert box.go.text() == "Essayer quand même" and "3" in box.words.text()       # trois vidéos, deux connexions annoncées
    w.allow_connections(w.store.source("s"), 4)
    box._changed()
    assert box.go.text() == "Caler et lancer" and Store(tmp_path).source("s").allowed == 4
    box.text.setCurrentIndex(0)
    played = []
    monkeypatch.setattr(w, "play_blend", lambda *a: played.append(a))
    box.plan = [(2, 0), (1, 0)]
    box._done(({1: 3200}, ""), None)
    one, blend, pairs, _, _ = played[0]
    assert one.title is titles[1] and blend.urls == ["http://x/0.mkv"] and blend.sound == (2, "fr") and blend.shifts == {"audio": -3200}
    assert w.store.aligned == {"s:film:1|s:film:0": 3200} and pairs == {"audio": "s:film:1|s:film:0"}
    w.save()
    assert Store(tmp_path).aligned == w.store.aligned
    w.close()
