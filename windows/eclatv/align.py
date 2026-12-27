"""Deux versions d'un même film ont la même musique et les mêmes bruits : de quoi trouver leur décalage tout seul.

On compare trois passages. S'ils donnent le même décalage, il est bon ; sinon, le montage ou la vitesse n'est pas le même.
"""
from __future__ import annotations

import array
import cmath
import ctypes
import math
import os
import tempfile
import time

RATE, STEP = 8000, 80            # 100 mesures par seconde
SHORT, MARGIN = 40, 25           # secondes écoutées, et décalage cherché de chaque côté
PLACES = (.12, .5, .84)
SURE, APART = 6.5, .45           # netteté du sommet, et écart permis entre deux passages : l'heure de départ de VLC varie un peu


class Unmatched(Exception):
    """« vitesse », « montage », « introuvable » ou « muet »."""


# --- Le son, sans passer par l'interface ---
def look(address: str, options=(), stopped=lambda: False) -> tuple[float, list[str], list[str]]:
    """Durée du film, langues de ses sons et de ses sous-titres, dans l'ordre où VLC les range."""
    import vlc
    instance = vlc.Instance("--quiet")
    media = instance.media_new(address, *options)
    try:
        media.parse_with_options(vlc.MediaParseFlag.network, 20000)
        end = time.monotonic() + 21
        while media.get_parsed_status() == 0 and time.monotonic() < end and not stopped():
            time.sleep(.05)
        # python-vlc se trompe de place pour ce champ : l'union qui le précède n'occupe qu'un pointeur.
        said = lambda t: (ctypes.c_char_p.from_address(ctypes.addressof(t) + 24 + 2 * ctypes.sizeof(ctypes.c_void_p)).value or b"").decode("utf-8", "replace")
        tracks = list(media.tracks_get() or [])
        return max(0, media.get_duration()) / 1000, [said(t) for t in tracks if t.type == vlc.TrackType.audio], [said(t) for t in tracks if t.type == vlc.TrackType.ext]
    finally:
        media.release()
        instance.release()


def slaves(addresses) -> str:
    return ":input-slave=" + "#".join(a.replace("#", "%23") for a in addresses)


def _blocks(data: bytes):
    """Les morceaux de son d'un fichier Matroska : (piste, milliseconde, octets)."""
    def size(at, keep=False):
        first = data[at]
        length = 1
        while length <= 8 and not first & 0x80 >> length - 1:
            length += 1
        value = first if keep else first & (0xFF >> length)
        for k in range(1, length):
            value = value << 8 | data[at + k]
        return value, at + length, not keep and value == (1 << 7 * length) - 1
    at, clock = 0, 0
    try:
        while at < len(data):
            name, at, _ = size(at, True)
            count, at, endless = size(at)
            if name in (0x18538067, 0x1F43B675, 0xA0):       # Segment, Cluster, BlockGroup : on entre dedans
                continue
            if endless:
                return
            if name == 0xE7:
                clock = int.from_bytes(data[at:at + count], "big")
            elif name in (0xA3, 0xA1):
                track, body, _ = size(at)
                yield track, clock + int.from_bytes(data[body:body + 2], "big", signed=True), data[body + 3:at + count]
            at += count
    except IndexError:                                       # coupé en plein morceau
        return


def _record(address: str, at: float, seconds: float, options, stopped, every=False) -> list[tuple[int, float, bytes]]:
    """Écrit le son de ce passage dans un fichier, aussi vite que la connexion le permet : (piste, seconde, octets)."""
    import vlc
    handle, path = tempfile.mkstemp(suffix=".mka", prefix="eclatv-")
    os.close(handle)
    instance = vlc.Instance("--quiet", "--sout-mux-caching=3600000", *(["--sout-all"] if every else []))
    player = instance.media_player_new()
    try:
        # L'image est demandée puis jetée : sans elle, VLC ne sait pas aller au milieu de certains fichiers.
        chain = (f"transcode{{acodec=s16l,channels=1,samplerate={RATE}}}:std{{access=file,mux=avformat{{mux=matroska}},"
                 f"dst='{path.replace(os.sep, '/')}'}}")
        media = instance.media_new(address, f':sout=#duplicate{{dst="{chain}",select="audio"}}', f":start-time={at:.3f}",
                                   f":stop-time={at + seconds:.3f}", ":network-caching=1500", *options)
        player.set_media(media)
        player.play()
        since, size = time.monotonic(), 0
        while player.get_state() not in (vlc.State.Ended, vlc.State.Error, vlc.State.Stopped):
            now = os.path.getsize(path)
            if now != size:
                since, size = time.monotonic(), now
            if stopped() or time.monotonic() - since > 40:   # plus rien n'arrive
                break
            time.sleep(.05)
        player.stop()
    finally:
        player.release()
        instance.release()
    try:
        with open(path, "rb") as file:
            return [(track, moment / 1000, piece) for track, moment, piece in _blocks(file.read())]
    finally:
        os.unlink(path)


def _line(blocks, start: float) -> array.array:
    """Ces morceaux bout à bout, à partir de cette seconde ; du silence là où il en manque."""
    sound = array.array("h")
    for moment, piece in blocks:
        place = round((moment - start) * RATE)
        if place < 0:
            continue
        if place > len(sound) + 40:
            sound.extend([0] * (place - len(sound)))
        sound.frombytes(piece[:len(piece) // 2 * 2])
    return sound


def listen(address: str, at: float, seconds: float, options=(), stopped=lambda: False) -> array.array:
    """Le son de ce passage, à un ou deux dixièmes près : exact() fait le reste."""
    blocks = _record(address, at, seconds, options, stopped)
    if not blocks:
        return array.array("h")
    chosen = min(t for t, _, _ in blocks)
    blocks = [(moment, piece) for t, moment, piece in blocks if t == chosen]
    last = blocks[-1][0]
    # Selon le fichier, l'heure donnée est celle du film, ou repart de zéro au début ou à la dernière image clé.
    origin = 0 if abs(last - at - seconds) < .2 else at if abs(last - seconds) < .2 else at + seconds - last
    return _line(blocks, at - origin)


def _same(a, b) -> float:
    """1 : le même son. Deux langues du même film sont loin de 1."""
    a, b = ([sum(s[i:i + 16]) / 16 for i in range(0, min(len(s), RATE * 12) - 15, 16)] for s in (a, b))
    size = 1
    while size < len(a) + len(b):
        size *= 2
    z = [_fft([complex(v) for v in x] + [0j] * (size - len(x))) for x in (a, b)]
    wave = _fft([p.conjugate() * q for p, q in zip(*z)], True)
    return max(v.real for v in wave) / size / math.sqrt(max(1, sum(v * v for v in a)) * max(1, sum(v * v for v in b)))


def exact(base: str, other: str, at: float, rough: float, sample, options=(), stopped=lambda: False) -> float:
    """Le décalage à quelques millièmes près : les deux films sont lus ensemble, comme pendant la lecture.

    « sample » : le premier film seul, au même endroit. Il dit lequel est lequel, VLC les donne en désordre."""
    blocks = _record(base, at, 14 + abs(rough), (*options, slaves([other])), stopped, True)
    tracks: dict[int, list] = {}
    for track, moment, piece in blocks:
        tracks.setdefault(track, []).append((moment, piece))
    begin = min((m for m, _ in (row[min(1, len(row) - 1)] for row in tracks.values())), default=0)
    lines = [line for row in tracks.values() if len(line := _line(row, begin)) > RATE * 10]
    if len(lines) < 2:
        return rough
    alike = [_same(sample, line) for line in lines]
    first = lines[alike.index(max(alike))]
    best, cut = (rough, 0.0), max(0, int((1 - rough) * RATE))
    for line in lines:
        if line is not first:
            here, sharp = match(first[cut:cut + 10 * RATE], line)
            shift = here - cut / RATE
            if abs(shift - rough) < .5 and sharp > best[1]:
                best = shift, sharp
    return best[0]


# --- La comparaison ---
def traces(sound) -> list[list[float]]:
    """Ce qui monte d'un coup dans les graves, dans les aigus et en tout : les voix y comptent peu."""
    low = high = 0.0
    a, b = 1 - math.exp(-2 * math.pi * 160 / RATE), 1 - math.exp(-2 * math.pi * 2600 / RATE)
    rows = ([], [], [])
    for start in range(0, len(sound) - STEP + 1, STEP):
        e0 = e1 = e2 = 0.0
        for x in sound[start:start + STEP]:
            low += a * (x - low)
            high += b * (x - high)
            y = x - high
            e0 += low * low
            e1 += y * y
            e2 += x * x
        for row, e in zip(rows, (e0, e1, e2)):
            row.append(math.log(e / STEP + 30))
    found = []
    for row in rows:
        rise = [max(0.0, v - sum(row[i - 5:i]) / 5) if i > 4 else 0.0 for i, v in enumerate(row)]
        mean = sum(rise) / max(1, len(rise))
        found.append([v - mean for v in rise])
    return found


def _fft(x: list, back=False) -> list:
    n = len(x)
    levels, j = n.bit_length() - 1, 0
    x = list(x)
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            x[i], x[j] = x[j], x[i]
    for level in range(levels):
        half = 1 << level
        turn = cmath.pi * (1j if back else -1j) / half
        wheel = [cmath.exp(turn * k) for k in range(half)]
        for start in range(0, n, half * 2):
            for k in range(half):
                p, q = x[start + k], x[start + k + half] * wheel[k]
                x[start + k], x[start + k + half] = p + q, p - q
    return x


def match(short, long) -> tuple[float, float]:
    """Où « short » se trouve dans « long », en secondes, et à quel point c'est net."""
    a, b = traces(short), traces(long)
    n, m = len(a[0]), len(b[0])
    if n < 500 or m <= n:
        return 0.0, 0.0
    size, total, floor = 1, [0.0] * (m - n + 1), 0.0
    while size < n + m:
        size *= 2
    for x, y, weight in zip(a, b, (1, 1, .5)):
        power = math.sqrt(sum(v * v for v in x))
        if not power:
            continue
        # Deux suites réelles dans une seule transformée : la moitié du travail.
        z = _fft([complex(x[i] if i < n else 0, y[i] if i < m else 0) for i in range(size)])
        product = []
        for i in range(size):
            u, v = z[i], z[-i % size].conjugate()
            product.append((u - v) / 2j * ((u + v) / 2).conjugate())
        inside = _fft(product, True)
        heat, floor = sum(v * v for v in y[:n]), sum(v * v for v in y) * n / m * .3      # un passage muet ne ressemble à rien
        for k in range(m - n + 1):
            total[k] += weight * inside[k].real / size / power / math.sqrt(max(heat, floor, 1e-9))
            if k + n < m:
                heat += y[k + n] ** 2 - y[k] ** 2
    top = max(range(len(total)), key=total.__getitem__)
    rest = [v for i, v in enumerate(total) if abs(i - top) > 30]
    mean = sum(rest) / max(1, len(rest))
    spread = math.sqrt(sum((v - mean) ** 2 for v in rest) / max(1, len(rest))) or 1
    fine = 0.0
    if 0 < top < len(total) - 1:
        left, mid, right = total[top - 1:top + 2]
        fine = (left - right) / (2 * (left - 2 * mid + right)) if left - 2 * mid + right else 0
    return (top + fine) * STEP / RATE, (total[top] - mean) / spread


def decide(found: list[tuple[float, float]], first=0.0, second=0.0) -> float:
    """found : (décalage, netteté) de chaque passage ; puis la durée des deux films."""
    good = [shift for shift, sharp in found if sharp >= SURE]
    for one in good:
        near = [s for s in good if abs(s - one) <= APART]
        if len(near) >= 2:
            if len(near) < len(good):              # les autres passages sont nets, et disent autre chose
                raise Unmatched("montage")
            return sorted(near)[len(near) // 2]
    if first and second and any(abs(second / first - r) < .004 for r in (24 / 25, 25 / 24, 23.976 / 25, 25 / 23.976)):
        raise Unmatched("vitesse")
    raise Unmatched("montage" if len(good) > 1 else "introuvable")


def offset(base: str, other: str, step=lambda done, count: None, stopped=lambda: False, options=(), length=0.0, second=0.0) -> float:
    """De combien de secondes « other » est en retard sur « base ». Une seule connexion à la fois."""
    length = length or look(base, options, stopped)[0]
    second = second or look(other, options, stopped)[0]
    if min(length, second) < 240:
        raise Unmatched("introuvable")
    found, around, width = [], 0.0, MARGIN
    for i, place in enumerate(PLACES):
        at, parts = round(length * place), []
        from_ = max(0, at + around - width)
        for k, (address, start, seconds) in enumerate(((base, at, SHORT), (other, from_, SHORT + at + around + width - from_))):
            step(i * 2 + k, len(PLACES) * 2)
            for _ in range(3):                     # un flux s'arrête parfois trop tôt
                sound = listen(address, start, seconds, options, stopped)
                if stopped():
                    raise Unmatched("")
                if len(sound) > RATE * seconds * .8:
                    break
                time.sleep(.5)
            parts.append(sound)
            if not k and not i:
                sample = sound
            time.sleep(.3)                         # le temps que le serveur libère la connexion
        if min(map(len, parts)) < RATE * 20:
            raise Unmatched("muet")
        here, sharp = match(parts[0][:SHORT * RATE], parts[1])
        found.append((from_ + here - at, sharp))
        if sharp >= SURE:                          # les passages suivants n'ont plus qu'à confirmer
            around, width = found[-1][0], 3.0
        elif width < MARGIN:                       # pas confirmé : on cherche large
            around, width = 0.0, MARGIN
    rough = decide(found, length, second)
    step(len(PLACES) * 2, len(PLACES) * 2)
    return exact(base, other, round(length * PLACES[0]), rough, sample, options, stopped)
