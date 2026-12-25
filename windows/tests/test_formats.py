"""HDR et Atmos lus dans les données. Les vraies vidéos d'essai sont faites avec ffmpeg, s'il est là."""
import shutil
import subprocess

import pytest

from eclatv import formats


class Writer:
    def __init__(self):
        self.text = ""

    def put(self, count, value):
        self.text += format(value, f"0{count}b")
        return self

    def data(self):
        text = self.text + "0" * (-len(self.text) % 8)
        return int(text, 2).to_bytes(len(text) // 8, "big")


def frame(atmos, kind=0, extra=True):
    """Une trame Dolby Digital Plus 5.1, écrite d'après la norme ETSI TS 102 366."""
    w = Writer().put(16, 0x0b77).put(2, kind).put(3, 0).put(11, 383).put(2, 0).put(2, 3).put(3, 7).put(1, 1).put(5, 16)
    w.put(5, 27).put(1, 1).put(8, 0)                       # niveau des dialogues, compression
    if kind == 1:
        w.put(1, 0)
    w.put(1, 1).put(2, 1).put(3, 4).put(3, 4).put(3, 4).put(3, 4).put(1, 1).put(5, 9)      # mixage
    if kind == 0:
        w.put(1, 0).put(1, 0).put(2, 0).put(1, 0)
    w.put(1, 1).put(3, 0).put(2, 3).put(2, 0).put(1, 0).put(1, 1)                          # informations
    w.put(1, 1 if extra else 0)
    if extra:
        w.put(6, 1).put(7, 0).put(1, int(atmos)).put(8, 16)
    return w.data().ljust(768, b"\x55")


def test_atmos():
    assert formats.is_atmos(frame(True)) is True and formats.is_atmos(frame(False)) is False
    assert formats.is_atmos(frame(True, kind=1)) is True and formats.is_atmos(frame(True, extra=False)) is False
    assert formats.is_atmos(b"rien du tout" * 9) is None
    assert formats._any_atmos(frame(True) * 4) and not formats._any_atmos(frame(True) * 2 + frame(False) * 5)
    head = b"\x1a\x45\xdf\xa3" + b"\x16\x54\xae\x6b" + b"V_MPEG4/ISO/AVC A_EAC3" + b"\x1f\x43\xb6\x75"
    assert formats.examine(head + frame(True) * 4) == formats.Format("", True, True)
    box = Writer().put(13, 768).put(3, 0).put(2, 0).put(5, 16).put(5, 0).put(3, 7).put(1, 1).put(3, 0).put(4, 0).put(1, 0).put(7, 0).put(1, 1).put(8, 16).data()
    assert formats.examine(b"\0\0\0\x18ftypisom" + (len(box) + 8).to_bytes(4, "big") + b"dec3" + box).atmos


def test_broken_data():
    for data in (b"", b"G" * 5000, b"\x1a\x45\xdf\xa3", b"\0\0\0\x18ftyphvcC\x42\x01", bytes(range(256)) * 40):
        assert formats.examine(data).hdr == ""


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
@pytest.mark.parametrize("ending", ["ts", "mkv", "mp4"])
@pytest.mark.parametrize("curve, wanted", [("smpte2084", "HDR10"), ("arib-std-b67", "HLG"), ("bt709", "")])
def test_real_videos(tmp_path, ending, curve, wanted):
    file = tmp_path / f"a.{ending}"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=2", "-pix_fmt", "yuv420p10le", "-c:v", "libx265",
                    "-preset", "ultrafast", "-x265-params", f"log-level=none:transfer={curve}:repeat-headers=1", "-color_trc", curve, str(file)], check=True)
    found = formats.examine(file.read_bytes())
    assert (found.hdr, found.video, found.atmos) == (wanted, True, False)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
def test_languages(tmp_path):
    (tmp_path / "s.srt").write_text("1\n00:00:00,100 --> 00:00:00,900\nA\n")
    source = str(tmp_path / "a.mkv")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=5:d=1", "-f", "lavfi", "-i", "sine=d=1", "-f", "lavfi", "-i", "sine=d=1",
                    "-i", str(tmp_path / "s.srt"), "-map", "0", "-map", "1", "-map", "2", "-map", "3", "-c:v", "libx264", "-c:a", "aac", "-c:s", "srt", "-metadata:s:a:0", "language=eng",
                    "-metadata:s:a:1", "language=fre", "-metadata:s:s:0", "language=tur", source], check=True)
    for ending, more in (("mkv", []), ("mp4", ["-c:s", "mov_text", "-movflags", "+faststart"]), ("ts", ["-sn"])):
        file = tmp_path / f"b.{ending}"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", source, "-map", "0", "-c", "copy", *more, str(file)], check=True)
        found = formats.examine(file.read_bytes())
        assert formats.language_names(found.sounds) == ["Anglais", "Français"], ending
        assert ending == "ts" or (formats.language_names(found.texts), found.width, found.height) == (["Turc"], 1280, 720)


def test_index_at_the_end(tmp_path, monkeypatch):
    """Un MP4 dont la description est à la fin demande une seconde lecture, au bon endroit."""
    import http.server
    import threading
    box = lambda name, body: (len(body) + 8).to_bytes(4, "big") + name + body
    data = box(b"ftyp", b"isom" * 6) + box(b"mdat", b"x" * 900) + box(b"moov", box(b"trak", box(b"mdia", box(
        b"mdhd", bytes(20) + (6 << 10 | 18 << 5 | 1).to_bytes(2, "big") + b"\0\0") + box(b"hdlr", bytes(8) + b"soun" + bytes(12)))))

    class Answer(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            start, end = self.headers["Range"][6:].split("-")
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            self.end_headers()
            self.wfile.write(data[int(start):int(end) + 1])

        def log_message(self, *_):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(formats, "ENOUGH", 200)
    found = formats.probe(f"http://127.0.0.1:{server.server_port}/a.mp4")
    server.shutdown()
    assert (found.sounds, found.size) == (["fra"], len(data))


@pytest.mark.parametrize("name, group, wanted, title", [
    ("4K-FR-HDR - Avatar Aang, le dernier maître de l'air (2026)", "", ("fr", "4K HDR"), "Avatar Aang, le dernier maître de l'air"),
    ("|FR| Mon film (2024) 4K", "", ("fr", "4K"), "Mon film"), ("EN - Some Movie (2020)", "", ("en", ""), "Some Movie"),
    ("Mon film VOSTFR (2020)", "Films", ("vost", ""), "Mon film"), ("Mon film", "FR | FILMS 4K HDR", ("fr", "4K HDR"), "Mon film"),
    ("Mon film (2020) [MULTI]", "", ("multi", ""), "Mon film"), ("Spider-Man - Homecoming", "Action", ("", ""), "Spider-Man - Homecoming"),
    ("TR | Film Adı", "", ("tr", ""), "Film Adı"), ("FR - Mon film (2026)", "NETFLIX MOVIES ⁴ᴷ ³⁸⁴⁰ᴾ ᴰᵒˡᴮʸ", ("fr", "4K"), "Mon film"),
    ("Mon film (2026)", "NETFLIX DOCU-MOVIES ⁴ᴷ ᴰⱽ", ("", "4K Dolby Vision"), "Mon film"), ("Mon film ⁴ᴷ ᴴᴰᴿ", "", ("", "4K HDR"), "Mon film"), ("4K-DV - Dune", "", ("", "4K Dolby Vision"), "Dune"), ("UP (2009)", "", ("", ""), "UP")])
def test_marks(name, group, wanted, title):
    from eclatv import catalog
    assert catalog.marks(name, group) == wanted and catalog.clean(name)[0] == title


def test_best_version():
    """La pastille annonce la meilleure des versions, même quand le titre est écrit autrement ou sans numéro TMDB."""
    from eclatv.catalog import Title
    from eclatv.discover import Library
    make = lambda i, name, group="", tmdb=0: Title(str(i), "film", name, group, year=2026, tmdb=tmdb)
    titles = [make(1, "FR - Avatar Aang: Le dernier maître de l'air (2026)", tmdb=9), make(2, "4K-FR-HDR - Avatar Aang, le dernier maître de l'air (2026)"),
              make(3, "EN - The Legend of Aang (2026)", tmdb=9), make(4, "FR - Autre (2026)"), make(5, "FR - Avatar Aang, le dernier maître de l'air (1999)")]
    titles[4].year = 1999
    library = Library(titles)
    assert {t.id for t in library.versions(titles[0])} == {"1", "2", "3"}
    assert [library.quality(t) for t in titles] == ["4K HDR", "4K HDR", "4K HDR", "", ""]
