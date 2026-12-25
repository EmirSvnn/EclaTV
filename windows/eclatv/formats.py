"""HDR et Dolby lus dans la vidéo elle-même, et non dans son nom.

VLC ne dit pas si une image est en HDR ni si un son est en Atmos. Les premiers mégaoctets suffisent pour le savoir.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from eclatv.i18n import tr

ENOUGH = 3 * 1024 * 1024
CURVES = {16: "HDR10", 18: "HLG"}


@dataclass(slots=True)
class Format:
    hdr: str = ""                # « HDR10 », « HLG » ou « Dolby Vision »
    atmos: bool = False
    video: bool = False          # l'image a pu être examinée : sans « hdr », elle est donc en SDR
    width: int = 0
    height: int = 0
    sounds: list = field(default_factory=list)      # langues du son, « fre », « eng », ou "" si non précisée
    texts: list = field(default_factory=list)       # langues des sous-titres
    size: int = 0                # taille du fichier, si le serveur la donne


class _Bits:
    def __init__(self, data: bytes):
        self.value, self.left = int.from_bytes(data, "big"), len(data) * 8

    def get(self, count: int = 1) -> int:
        if count > self.left:
            raise ValueError
        self.left -= count
        return self.value >> self.left & (1 << count) - 1

    def golomb(self) -> int:
        zeros = 0
        while not self.get():
            zeros += 1
            if zeros > 32:
                raise ValueError
        return (1 << zeros) - 1 + self.get(zeros)


def hevc_curve(nal: bytes) -> int:
    """La courbe de lumière annoncée par un SPS HEVC : 16 pour HDR10, 18 pour HLG. 0 : rien d'annoncé."""
    b = _Bits(nal[2:400].replace(b"\0\0\3", b"\0\0"))
    b.get(4)
    layers = b.get(3)
    b.get(1 + 88 + 8)
    flags = [(b.get(), b.get()) for _ in range(layers)]
    if layers:
        b.get(2 * (8 - layers))
    for profile, level in flags:
        b.get(88 * profile + 8 * level)
    b.golomb()
    chroma = b.golomb()
    if chroma == 3:
        b.get()
    b.golomb(), b.golomb()
    if b.get():
        for _ in range(4):
            b.golomb()
    b.golomb(), b.golomb()
    poc = b.golomb() + 4
    for _ in range(layers + 1 if b.get() else 1):
        b.golomb(), b.golomb(), b.golomb()
    for _ in range(6):
        b.golomb()
    if b.get() and b.get():                    # listes de quantification
        for size in range(4):
            for _ in range(0, 6, 3 if size == 3 else 1):
                if not b.get():
                    b.golomb()
                else:
                    if size > 1:
                        b.golomb()
                    for _ in range(min(64, 1 << 4 + 2 * size)):
                        b.golomb()
    b.get(2)
    if b.get():                                # PCM
        b.get(8)
        b.golomb(), b.golomb(), b.get()
    before = 0
    for i in range(b.golomb()):                # images de référence
        if i and b.get():
            b.get()
            b.golomb()
            count = 0
            for _ in range(before + 1):
                used = b.get()
                count += 1 if used or b.get() else 0
            before = count
        else:
            before = b.golomb() + b.golomb()
            for _ in range(before):
                b.golomb(), b.get()
    if b.get():
        for _ in range(b.golomb()):
            b.get(poc + 1)
    b.get(2)
    if not b.get():                            # pas d'informations sur l'image
        return 0
    if b.get() and b.get(8) == 255:
        b.get(32)
    if b.get():
        b.get()
    if b.get():
        b.get(4)
        if b.get():
            b.get(8)
            return b.get(8)
    return 0


def is_atmos(frame: bytes) -> bool | None:
    """Une trame Dolby Digital Plus porte-t-elle de l'Atmos ? None : ce n'est pas une telle trame."""
    if frame[:2] != b"\x0b\x77":
        return None
    try:
        b = _Bits(frame[2:120])
        kind = b.get(2)
        b.get(3 + 11)
        rate = b.get(2)
        blocks = 6 if rate == 3 else 0
        blocks = (b.get(2), blocks)[1] if blocks else (1, 2, 3, 6)[b.get(2)]
        mode, bass = b.get(3), b.get()
        if b.get(5) != 16 or kind == 3:
            return None
        for _ in range(1 if mode else 2):
            b.get(5)
            if b.get():
                b.get(8)
        if kind == 1 and b.get():
            b.get(16)
        if b.get():                            # mixage
            if mode > 2:
                b.get(2)
                b.get(6 * (mode & 1) + 6 * (mode >> 2 & 1))
            if bass and b.get():
                b.get(5)
            if kind == 0:
                for _ in range(1 if mode else 2):
                    if b.get():
                        b.get(6)
                if b.get():
                    b.get(6)
                more = b.get(2)
                b.get({0: 0, 1: 5, 2: 12}[more] if more < 3 else b.get(5) + 2 << 3)
                if mode < 2:
                    for _ in range(1 if mode else 2):
                        if b.get():
                            b.get(14)
                if b.get():
                    for _ in range(blocks):
                        if blocks == 1 or b.get():
                            b.get(5)
        if b.get():                            # informations
            b.get(5)
            if mode == 2:
                b.get(4)
            if mode >= 6:
                b.get(2)
            for _ in range(1 if mode else 2):
                if b.get():
                    b.get(8)
            if rate != 3:
                b.get()
        if kind == 0 and blocks != 6:
            b.get()
        if kind == 2 and (blocks == 6 or b.get()):
            b.get(6)
        if b.get() and b.get(6) >= 1:
            b.get(7)
            return bool(b.get())
        return False
    except ValueError:
        return None


def _any_atmos(sound: bytes) -> bool:
    """Trois trames d'accord : deux octets au hasard ne suffisent pas."""
    place, yes = 0, 0
    while (place := sound.find(b"\x0b\x77", place)) >= 0 and yes < 3:
        yes += is_atmos(sound[place:place + 120]) is True
        place += 2
    return yes >= 3


def _nals(video: bytes, result: Format) -> None:
    place = 0
    while (place := video.find(b"\0\0\1", place)) >= 0 and place + 5 < len(video):
        kind = video[place + 3] >> 1 & 63
        if kind == 33 and not result.video:
            _sps(video[place + 3:place + 403], result)
        elif kind == 62 and video[place + 4] == 1 and video[place + 5] == 0x19:       # métadonnées Dolby Vision
            result.hdr = "Dolby Vision"
            return
        place += 3


def _sps(nal: bytes, result: Format) -> None:
    try:
        curve = hevc_curve(nal)
    except ValueError:
        return
    result.video = True
    result.hdr = result.hdr or CURVES.get(curve, "")


def _transport(data: bytes, start: int) -> Format:
    result, streams, tables = Format(), {}, set()
    video, sound, kinds = bytearray(), bytearray(), {}
    for place in range(start, len(data) - 187, 188):
        packet = data[place:place + 188]
        if packet[0] != 0x47:
            continue
        pid, begins, control = (packet[1] & 31) << 8 | packet[2], packet[1] & 64, packet[3] >> 4 & 3
        body = packet[4 + (1 + packet[4] if control & 2 else 0):] if control & 1 else b""
        if not body:
            continue
        if pid == 0 and begins:
            table = body[1 + body[0]:]
            end = 3 + ((table[1] & 15) << 8 | table[2]) - 4
            tables |= {(table[i + 2] & 31) << 8 | table[i + 3] for i in range(8, min(end, len(table) - 3), 4) if table[i] << 8 | table[i + 1]}
        elif pid in tables and begins and not streams:
            table = body[1 + body[0]:]
            end = min(len(table), 3 + ((table[1] & 15) << 8 | table[2]) - 4)
            i = 12 + ((table[10] & 15) << 8 | table[11]) if len(table) > 12 else end
            while i + 5 <= end:
                size = (table[i + 3] & 15) << 8 | table[i + 4]
                facts = table[i + 5:i + 5 + size]
                streams[(table[i + 1] & 31) << 8 | table[i + 2]] = table[i]
                if b"DOVI" in facts:
                    result.hdr = "Dolby Vision"
                tags, j, language = set(), 0, ""
                while j + 1 < len(facts):
                    tags.add(facts[j])
                    if facts[j] in (0x0a, 0x59):
                        language = facts[j + 2:j + 5].decode("latin-1")
                    j += 2 + facts[j + 1]
                kinds[(table[i + 1] & 31) << 8 | table[i + 2]] = "eac3" if table[i] in (0x87, 0xc2) or 0x7a in tags or b"EAC3" in facts else ""
                if 0x59 in tags:
                    result.texts.append(language)
                elif table[i] in (3, 4, 0x0f, 0x11, 0x81, 0x87, 0xc1, 0xc2) or tags & {0x6a, 0x7a, 0x7b, 0x7c}:
                    result.sounds.append(language)
                i += 5 + size
        elif streams.get(pid) == 0x24 and len(video) < 1500000:
            video += body
        elif kinds.get(pid) and len(sound) < 200000:
            sound += body[9 + body[8]:] if begins and len(body) > 9 else body
    _nals(bytes(video), result)
    if streams and 0x24 not in streams.values():
        result.video = True                    # H.264 : jamais en HDR chez les diffuseurs
    result.atmos = _any_atmos(bytes(sound))
    return result


def _inside(data: bytes, start: int, end: int):
    """Les boîtes d'un MP4 : (nom, début du contenu, fin)."""
    while start + 8 <= end:
        size, name, head = int.from_bytes(data[start:start + 4], "big"), data[start + 4:start + 8], 8
        if size == 1:
            size, head = int.from_bytes(data[start + 8:start + 16], "big"), 16
        if size < head:
            size = end - start
        yield name, start + head, start + size
        start += size


def index_place(data: bytes) -> int:
    """Certains MP4 rangent leur description à la fin : l'endroit où la lire, ou 0 si elle est déjà là."""
    if data[4:8] not in (b"ftyp", b"styp"):
        return 0
    place = 0
    for name, _, end in _inside(data, 0, len(data)):
        if name == b"moov":
            return 0
        place = end
    return place if place > len(data) else 0


def _mp4_tracks(data: bytes, result: Format) -> None:
    for moov, a, b in _inside(data, 0, len(data)):
        for trak, c, d in _inside(data, a, min(b, len(data))) if moov == b"moov" else ():
            if trak != b"trak":
                continue
            language, kind, size = "", b"", (0, 0)
            for name, e, f in _inside(data, c, min(d, len(data))):
                if name == b"tkhd":
                    size = int.from_bytes(data[f - 8:f - 6], "big"), int.from_bytes(data[f - 4:f - 2], "big")
                for part, g, _ in _inside(data, e, min(f, len(data))) if name == b"mdia" else ():
                    if part == b"mdhd":
                        code = int.from_bytes(data[(p := g + (32 if data[g] == 1 else 20)):p + 2], "big")
                        language = "".join(chr((code >> s & 31) + 96) for s in (10, 5, 0)) if code >= 0x400 else ""
                    elif part == b"hdlr":
                        kind = data[g + 8:g + 12]
            if kind == b"vide":
                result.width, result.height = size
            elif kind == b"soun":
                result.sounds.append(language)
            elif kind in (b"sbtl", b"subt", b"text"):
                result.texts.append(language)


def _boxes(data: bytes) -> Format:
    result = Format()
    _mp4_tracks(data, result)
    if any(name in data for name in (b"dvcC", b"dvvC", b"dvwC")):
        result.hdr, result.video = "Dolby Vision", True
    place = data.find(b"colrnclx")
    if place >= 0:
        result.video, result.hdr = True, result.hdr or CURVES.get(int.from_bytes(data[place + 10:place + 12], "big"), "")
    place = data.find(b"hvcC")
    if place >= 0:
        _private(data[place + 4:place + 1500], result)
    result.video = result.video or b"avcC" in data
    place = data.find(b"dec3")
    if place >= 4:
        size = int.from_bytes(data[place - 4:place], "big") - 8
        if 5 <= size < 64:
            try:
                b = _Bits(data[place + 4:place + 4 + size])
                b.get(13)
                for _ in range(b.get(3) + 1):
                    b.get(19)
                    b.get(9 if b.get(4) else 1)
                b.get(7)
                result.atmos = bool(b.get())
            except ValueError:
                pass
    return result


def _private(config: bytes, result: Format) -> None:
    """Le SPS rangé dans l'en-tête d'un MP4 ou d'un MKV."""
    place = config.find(b"\x42\x01")
    if place >= 0:
        _sps(config[place:place + 400], result)


def _elements(data: bytes, start: int, end: int):
    """Les éléments d'un MKV : (identifiant, début du contenu, fin)."""
    while start + 2 <= end:
        first = data[start]
        size = 8 - first.bit_length() + 1 if first else 9
        if size > 4:
            return
        ident, start = int.from_bytes(data[start:start + size], "big"), start + size
        first = data[start]
        size = 8 - first.bit_length() + 1 if first else 9
        if size > 8:
            return
        length, start = int.from_bytes(data[start:start + size], "big") & (1 << 7 * size) - 1, start + size
        yield ident, start, min(end, start + length)
        start += length


def _mkv_tracks(head: bytes, result: Format) -> None:
    for tracks, a, b in _elements(head, 0, len(head)):
        if tracks != 0x1654AE6B:
            return
        for entry, c, d in _elements(head, a, b):
            if entry != 0xAE:
                continue
            kind, language = 0, ""
            for ident, e, f in _elements(head, c, d):
                if ident == 0x83:
                    kind = head[e]
                elif ident in (0x22B59C, 0x22B59D):       # le plus récent des deux, « fr-FR », vient en dernier
                    language = head[e:f].decode("latin-1").strip("\0")
                elif ident == 0xE0:
                    for part, g, h in _elements(head, e, f):
                        if part == 0xB0:
                            result.width = int.from_bytes(head[g:h], "big")
                        elif part == 0xBA:
                            result.height = int.from_bytes(head[g:h], "big")
            if kind == 2:
                result.sounds.append(language)
            elif kind == 17:
                result.texts.append(language)


def _matroska(data: bytes) -> Format:
    result = Format()
    begin = data.find(b"\x16\x54\xae\x6b")       # la description des pistes
    if data[begin - 3:begin - 1] == b"\x53\xab":   # ce n'était que le sommaire, qui la cite
        begin = max(begin, data.find(b"\x16\x54\xae\x6b", begin + 4))
    end = data.find(b"\x1f\x43\xb6\x75", begin)     # les premières images
    head = data[max(0, begin):end if end > 0 else len(data)]
    _mkv_tracks(head, result)
    if b"dvcC" in head or b"dvvC" in head or b"dvwC" in head:
        result.hdr, result.video = "Dolby Vision", True
    place = head.find(b"\x55\xba\x81")            # la courbe de lumière
    if place >= 0:
        result.video, result.hdr = True, result.hdr or CURVES.get(head[place + 3], "")
    place = head.find(b"V_MPEGH/ISO/HEVC")
    if place >= 0:
        _private(head[place:place + 3000], result)
    elif b"V_" in head:
        result.video = True
    if b"A_EAC3" in head and end > 0:
        result.atmos = _any_atmos(data[end:])
    return result


def examine(data: bytes) -> Format:
    try:
        if data[:4] == b"\x1a\x45\xdf\xa3":
            return _matroska(data)
        if data[4:8] in (b"ftyp", b"moov", b"styp"):
            return _boxes(data)
        for start in range(min(376, len(data))):
            if data[start:start + 1] == data[start + 188:start + 189] == data[start + 376:start + 377] == b"G":
                return _transport(data, start)
    except (IndexError, ValueError):
        pass
    return Format()


def probe(url: str, allow_bad: bool = False, headers: dict | None = None, opened=lambda response: None) -> Format:
    """Lit le début d'une vidéo en ligne. « opened » reçoit chaque connexion, pour pouvoir la couper."""
    from eclatv import sources

    def read(start):
        with sources.connect(url, allow_bad, {**(headers or {}), "Range": f"bytes={start}-{start + ENOUGH - 1}"}) as response:
            opened(response)
            if start and response.status != 206:
                return b"", 0
            total = str(response.headers.get("Content-Range") or "").rpartition("/")[2]
            total = total if total.isdigit() else str(response.headers.get("Content-Length") or "") if response.status == 200 else ""
            data, end = bytearray(), time.monotonic() + 12
            while len(data) < ENOUGH and time.monotonic() < end and (block := response.read(1 << 16)):
                data += block
            return bytes(data), int(total) if total.isdigit() else 0
    data, size = read(0)
    place = index_place(data)
    if place:
        tail, _ = read(place)
        # Les 32 premiers octets ne sont gardés que pour reconnaître un MP4.
        data = b"\0\0\0\x20" + data[4:32] + tail if tail[4:8] == b"moov" else data
    found = examine(data)
    found.size = size
    return found


# --- Noms ---
LANGUAGES = {
    "fr": tr("Français"), "en": tr("Anglais"), "tr": tr("Turc"), "ar": tr("Arabe"), "es": tr("Espagnol"), "de": tr("Allemand"), "it": tr("Italien"),
    "pt": tr("Portugais"), "nl": tr("Néerlandais"), "pl": tr("Polonais"), "ru": tr("Russe"), "ro": tr("Roumain"), "el": tr("Grec"), "sq": tr("Albanais"),
    "sv": tr("Suédois"), "no": tr("Norvégien"), "da": tr("Danois"), "fi": tr("Finnois"), "hi": tr("Hindi"), "ja": tr("Japonais"), "ko": tr("Coréen"),
    "zh": tr("Chinois"), "cs": tr("Tchèque"), "sk": tr("Slovaque"), "hu": tr("Hongrois"), "bg": tr("Bulgare"), "hr": tr("Croate"), "sr": tr("Serbe"), "uk": tr("Ukrainien"),
    "he": tr("Hébreu"), "fa": tr("Persan"), "ku": tr("Kurde"), "th": tr("Thaï"), "vi": tr("Vietnamien"), "id": tr("Indonésien"), "ca": tr("Catalan")}
SHORT = {"fre": "fr", "fra": "fr", "eng": "en", "tur": "tr", "ara": "ar", "spa": "es", "ger": "de", "deu": "de", "ita": "it", "por": "pt", "dut": "nl", "nld": "nl",
         "pol": "pl", "rus": "ru", "rum": "ro", "ron": "ro", "gre": "el", "ell": "el", "alb": "sq", "sqi": "sq", "swe": "sv", "nor": "no", "nob": "no", "dan": "da",
         "fin": "fi", "hin": "hi", "jpn": "ja", "kor": "ko", "chi": "zh", "zho": "zh", "cze": "cs", "ces": "cs", "slo": "sk", "slk": "sk", "hun": "hu", "bul": "bg",
         "hrv": "hr", "srp": "sr", "ukr": "uk", "heb": "he", "per": "fa", "fas": "fa", "kur": "ku", "tha": "th", "vie": "vi", "ind": "id", "cat": "ca"}


def language_names(codes: list) -> list[str]:
    """Des noms lisibles, chacun une seule fois."""
    names = []
    for code in codes:
        code = code.lower().split("-")[0]
        code = SHORT.get(code, code)
        name = LANGUAGES.get(code) or (code.upper() if code and code not in ("und", "mis", "mul", "zxx") else tr("Non précisée"))
        if name not in names:
            names.append(name)
    return names
