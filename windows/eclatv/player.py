"""Lecteur vidéo : VLC piloté depuis un fil à part, pour ne jamais figer l'interface."""
from __future__ import annotations

import ctypes
import sys
import time
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer, Signal

from eclatv.i18n import colon, comma, tr
from eclatv import sources
from eclatv.align import slaves
from eclatv.models import Channel

try:
    import vlc
except (ImportError, OSError, AttributeError) as error:   # VLC absent, ou en 32 bits
    vlc, REFUSED = None, f"{type(error).__name__}: {error}"
else:
    REFUSED = ""

# Voix claires : baisse les basses, monte la zone de la voix, puis rapproche les sons forts des sons faibles.
# Écart mesuré entre une musique forte et une voix faible : 18 dB sans, 8 dB en normal, 4 dB en fort.
VOICES = {1: ("-6 -4 -1 2 4 5 3 0 -2 -2", -26, 4, 9, 10, 250), 2: ("-10 -8 -3 2 5 6 4 0 -4 -4", -30, 8, 12, 5, 300)}
SOUNDS = {"a52": "Dolby Digital", "ac-3": "Dolby Digital", "eac3": "Dolby Digital Plus", "ec-3": "Dolby Digital Plus", "trhd": "Dolby TrueHD",
          "mlp": "Dolby TrueHD", "dts": "DTS", "dtsh": "DTS", "mp4a": "AAC", "mpga": "MPEG", "opus": "Opus", "flac": "FLAC"}
RETRIES = 3
OPEN_TIMEOUT_MS = 20_000


@dataclass
class Blend:
    """Un film composé : l'image du premier fichier, le son et les sous-titres d'autres versions."""
    urls: list = field(default_factory=list)       # les autres fichiers, lus en même temps
    sound: tuple[int, str] | None = None           # place de la piste parmi toutes celles des fichiers, et langue
    text: tuple[int, str] | None = None
    shifts: dict = field(default_factory=dict)     # « audio » et « sous-titres », en millisecondes
    auto: dict = field(default_factory=dict)       # ce que le calage avait trouvé, avant un réglage à la main


class Player(QObject):
    stalled = Signal()           # la vidéo s'arrête pour attendre la suite
    state = Signal(str)          # "ouverture", "lecture", "pause", "erreur", "arret"
    _event = Signal(int, str)    # numéro de lecture, événement VLC

    def __init__(self, parent=None, settings: dict | None = None, silent: bool = False):
        super().__init__(parent)
        style = settings or {}
        self.relay = None        # retour en arrière dans le direct (timeshift.Relay)
        self.silent = silent     # multi-écran : la piste son est coupée
        self.available, self.refused = vlc is not None, REFUSED      # refused : pourquoi VLC n'a pas démarré
        self.channel: Channel | None = None
        self._turn = 0
        self._playing_turn = 0   # lecture à laquelle VLC est réellement rendu
        self._tries = 0
        self.replay = False
        self.film = False
        self.start = 0.0         # film : seconde où commencer
        self.audio_language = self.subtitle_language = ""
        self.wanted = ("", "")              # piste demandée pour ce film : (« sounds » ou « texts », langues)
        self.wanted_text = (-1, ())         # place de ces sous-titres dans le fichier, et noms possibles
        self.blend: Blend | None = None     # film composé de plusieurs versions
        self.shifts = {"audio": 0, "sous-titres": 0}     # décalages, en millisecondes
        self.rate = 1.0
        self.caching = 1500      # réglables pendant l'utilisation
        self.hardware = True
        self.retries = RETRIES
        self._full, self._smooth = False, 0.0
        self._last = 0.0
        self._zero = None        # première heure lue dans le flux
        self._window = 0
        self._volume = 80
        self._muted = False
        self._jobs = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vlc")
        self._event.connect(self._on_event)
        self._watchdog = QTimer(self, singleShot=True, interval=OPEN_TIMEOUT_MS)
        self._watchdog.timeout.connect(self._failed)
        self._again = QTimer(self, singleShot=True)
        self._again.timeout.connect(self._open)
        # Un changement rapide de chaîne n'ouvre que la dernière : beaucoup
        # d'abonnements n'acceptent qu'une connexion à la fois.
        self._settle = QTimer(self, singleShot=True, interval=220)
        self._settle.timeout.connect(self._open)
        if not self.available:
            return
        try:
            options = ["--no-video-title-show", "--quiet",
                                     "--no-snapshot-preview",
                                     f"--freetype-rel-fontsize={style.get('subtitle_size', 16)}",
                                     f"--freetype-color={style.get('subtitle_color', 0xFFFFFF)}",
                                     f"--freetype-background-opacity={style.get('subtitle_back', 0)}",
                                     f"--freetype-outline-thickness={style.get('subtitle_outline', 4)}",
                                     f"--sub-margin={style.get('subtitle_margin', 0)}",
                                     *(["--freetype-bold"] if style.get("subtitle_bold") else []),
                                     "--deinterlace=" + {"oui": "1", "non": "0"}.get(style.get("deinterlace"), "-1")]
            # Le multi-écran garde un son ordinaire : un ampli ne reçoit qu'un flux à la fois.
            direct = style.get("passthrough", 0) if sys.platform == "win32" and not silent else 0
            sound = ["--spdif", f"--mmdevice-passthrough={direct}"] if direct else []
            self._options, self._sound = options, sound
            self.voices = self._built = 0 if silent else style.get("voices", 0)
            self._build()
        except Exception as error:
            self.available, self.refused = False, f"{type(error).__name__}: {error}"

    def _build(self) -> None:
        """Crée VLC. Il ne sait pas changer ses filtres de son en route : on le refait quand ils changent."""
        options, level = self._options, self._built
        if level in VOICES:
            bands, threshold, ratio, gain, attack, release = VOICES[level]
            options = [*options, "--audio-filter=equalizer:compressor", f"--equalizer-bands={bands}", "--equalizer-preamp=12",
                       f"--compressor-threshold={threshold}", f"--compressor-ratio={ratio}", f"--compressor-makeup-gain={gain}",
                       f"--compressor-attack={attack}", f"--compressor-release={release}"]
        self._vlc = vlc.Instance(*options, *self._sound) or vlc.Instance(*options)      # option inconnue : son normal
        self._media = self._vlc.media_player_new()
        self._media.video_set_mouse_input(False)
        self._media.video_set_key_input(False)
        events = self._media.event_manager()
        for kind, name in ((vlc.EventType.MediaPlayerPlaying, "lecture"),
                           (vlc.EventType.MediaPlayerPaused, "pause"),
                           (vlc.EventType.MediaPlayerEncounteredError, "erreur"),
                           (vlc.EventType.MediaPlayerEndReached, "fin")):
            events.event_attach(kind, lambda _e, n=name: self._event.emit(self._playing_turn, n))
        events.event_attach(vlc.EventType.MediaPlayerBuffering, self._buffering)
    voices = _built = 0

    def set_voices(self, level: int) -> None:
        """0, 1 ou 2 : appliqué à la prochaine ouverture."""
        self.voices = level

    def attach(self, window_id: int) -> None:
        self._window = window_id

    # --- Commandes ---
    def play(self, channel: Channel, replay: bool = False,
             film: bool = False, start: float = 0) -> None:
        if not self.available:
            return
        self._turn += 1
        self._tries = 0
        self._zero, self._last = None, 0.0
        self.replay, self.film, self.start = replay, film, start
        self.shifts = {"audio": 0, "sous-titres": 0, **(self.blend.shifts if film and self.blend else {})}
        self.rate = 1.0
        self.channel = channel
        self._again.stop()
        self._watchdog.stop()
        self.state.emit("ouverture")
        self._settle.start()

    def stop(self) -> None:
        self._turn += 1
        self.channel = None
        for timer in (self._again, self._settle, self._watchdog):
            timer.stop()
        if self.available:
            self._jobs.submit(self._media.stop)
            if self.relay:
                self._jobs.submit(self.relay.close)
        self.state.emit("arret")

    def go_back(self, moment: float) -> None:
        """Dans le direct gardé sur le disque : reprend à cette heure, ou au direct avec 0."""
        span = self.relay.span() if self.relay else None
        if not span or not self.channel:
            return
        self._turn += 1
        self._zero, self._last = None, 0.0
        self._again.stop()
        # Trois secondes d'avance évitent d'attendre la suite dès la première image.
        self.relay.want = max(span[0], min(moment or span[1], span[1] - 3))
        self._open()

    def live_place(self) -> float:
        """L'heure du direct que l'on est en train de voir."""
        return self.relay.base + self.position() if self.relay else 0.0

    def settle(self) -> None:
        """Attend que VLC ait lâché le fichier, avant de le supprimer."""
        if self.available:
            try:
                self._jobs.submit(lambda: None).result(4)
            except TimeoutError:
                pass

    def set_silent(self, silent: bool) -> None:
        """Coupe la piste son elle-même : sous Windows, le volume est commun à toutes les vidéos."""
        changed, self.silent = silent != self.silent, silent
        if self.available and self.channel and changed:
            self._jobs.submit(self._sound_track)

    def _hush(self, turn: int) -> None:
        if self.available and self.silent and turn == self._turn:
            self._jobs.submit(self._sound_track)

    def _sound_track(self) -> None:
        if self.silent:
            if self._media.audio_get_track() != -1:
                self._media.audio_set_track(-1)
            return
        found = [i for i, _ in self._media.audio_get_track_description() or [] if i != -1]
        if found and self._media.audio_get_track() == -1:
            self._media.audio_set_track(found[0])

    def toggle_pause(self) -> None:
        if self.available and self.channel:
            self._jobs.submit(self._media.pause)

    def set_volume(self, volume: int) -> None:
        self._volume = volume
        if self.available:
            self._jobs.submit(self._media.audio_set_volume, volume)

    def set_muted(self, muted: bool) -> None:
        self._muted = muted
        if self.available:
            self._jobs.submit(self._media.audio_set_mute, muted)

    def _many(self) -> bool:
        """Plusieurs fichiers lus ensemble ?"""
        return bool(self.film and self.blend and self.blend.urls)

    def position(self) -> float:
        """Secondes lues depuis l'ouverture du flux."""
        if self._many() and self._playing_turn != self._turn:
            return self._last
        if not self.available or not self.channel or self._playing_turn != self._turn:
            return 0.0
        now = self._media.get_time()
        if now < 0 or not now and self._many():              # flux fini ou coupé : on garde le dernier point connu
            return self._last
        if self.film:
            self._last = now / 1000
            return self._last
        if self._zero is None:   # certains serveurs ne commencent pas le compte à zéro
            self._zero = now if now > 20_000 else 0
        self._last = max(0, now - self._zero) / 1000
        return self._last

    def length(self) -> float:
        if not self.available or not self.channel or self._playing_turn != self._turn:
            return 0.0
        return max(0, self._media.get_length()) / 1000

    def seek(self, seconds: float) -> None:
        self._last, self._smooth = seconds, time.monotonic()
        if self._many():       # VLC cale mal plusieurs fichiers après un saut : on rouvre à cet endroit
            self._turn += 1
            self.start = max(0, seconds)
            self._again.stop()
            self._settle.start()
            return
        self._jobs.submit(self._media.set_time, int(seconds * 1000))

    def shift(self, kind: str, milliseconds: int) -> None:
        """Retarde (ou avance) le son ou les sous-titres."""
        self.shifts[kind] = milliseconds
        action = self._media.audio_set_delay if kind == "audio" else self._media.video_set_spu_delay
        self._jobs.submit(action, milliseconds * 1000)

    def set_picture(self, picture: str, width: int, height: int) -> None:
        """Format : "" adapté, « 16:9 », « 4:3 », « etire » ou « rempli »."""
        self.picture = picture
        self._jobs.submit(self._shape, picture, f"{max(1, width)}:{max(1, height)}")

    def _shape(self, picture: str, screen: str) -> None:
        self._media.video_set_crop_geometry(screen if picture == "rempli" else None)
        self._media.video_set_aspect_ratio(screen if picture == "etire" else
                                           picture if ":" in picture else None)

    picture = ""

    def facts(self) -> list[str]:
        """Ce que l'on sait du flux en cours, en clair."""
        media = self._media.get_media() if self.available and self.channel else None
        if not media:
            return []
        found = []
        width, height = self._media.video_get_size(0) or (0, 0)
        if height:
            fps = self._media.get_fps()
            found.append(tr("Image : {0} × {1}").format(width, height) + (tr(", {0:.0f} images/s").format(fps) if fps else ""))
        try:
            codecs = {t.type: vlc.libvlc_media_get_codec_description(t.type, t.codec) for t in media.tracks_get() or []}
            for kind, label in ((vlc.TrackType.video, tr("Vidéo")), (vlc.TrackType.audio, tr("Son"))):
                if kind in codecs:
                    text = codecs[kind]
                    found.append(f"{label}{colon()}{text.decode('utf-8', 'replace') if isinstance(text, bytes) else text}")
        except Exception:                # selon la version de VLC, ce détail peut manquer
            pass
        stats = vlc.MediaStats()
        if media.get_stats(ctypes.byref(stats)):
            rate = stats.demux_bitrate * 8000 / 1000
            if rate > 0:
                found.append(tr("Débit : {0:.1f} Mbit/s").format(rate).replace(".", comma()))
            shown = stats.displayed_pictures + stats.lost_pictures
            if shown:
                found.append(tr("Images perdues : {0} sur {1}").format(stats.lost_pictures, shown))
        return found

    def format(self) -> tuple[int, int, str]:
        """Largeur, hauteur et code du son en cours, d'après VLC."""
        media = self._media.get_media() if self.available and self.channel else None
        if not media or self._playing_turn != self._turn:
            return 0, 0, ""
        width, height = self._media.video_get_size(0) or (0, 0)
        try:
            now = self._media.audio_get_track()
            sounds = [t for t in media.tracks_get() or [] if t.type == vlc.TrackType.audio]
            chosen = next((t for t in sounds if t.id == now), sounds[0] if sounds else None)
            code = chosen.codec.to_bytes(4, "little").decode("latin-1").strip() if chosen else ""
        except Exception:                # selon la version de VLC, ce détail peut manquer
            code = ""
        return width, height, code

    def _buffering(self, event) -> None:
        """Depuis VLC : seul le début d'une attente compte."""
        full = event.u.new_cache >= 100
        if not full and self._full:
            self._event.emit(self._playing_turn, "attente")
        self._full = full

    def flow(self) -> tuple[float, int, int]:
        """Débit du flux en Mbit/s, images montrées, images perdues."""
        media = self._media.get_media() if self.available and self.channel else None
        stats = vlc.MediaStats() if media else None
        if not media or not media.get_stats(ctypes.byref(stats)):
            return 0.0, 0, 0
        return max(0.0, stats.demux_bitrate * 8), stats.displayed_pictures, stats.lost_pictures

    def set_rate(self, rate: float) -> None:
        self.rate = rate
        self._jobs.submit(self._media.set_rate, rate)

    def add_subtitles(self, address: str) -> None:
        self._jobs.submit(self._media.add_slave, vlc.MediaSlaveType.subtitle, address, True)

    def tracks(self, kind: str) -> tuple[list[tuple[int, str]], int]:
        """Pistes disponibles et piste active. kind : « audio » ou « sous-titres »."""
        if not self.available or not self.channel:
            return [], -1
        if kind == "audio":
            found, active = self._media.audio_get_track_description(), self._media.audio_get_track()
        else:
            found, active = self._media.video_get_spu_description(), self._media.video_get_spu()
        more = self._sound_kinds() if kind == "audio" else {}
        return [(i, (n.decode("utf-8", "replace") if isinstance(n, bytes) else str(n)) + more.get(i, ""))
                for i, n in found or [] if i != -1], active

    def _sound_kinds(self) -> dict[int, str]:
        """« Dolby Digital Plus 5.1 » pour chaque piste son."""
        media, found = self._media.get_media(), {}
        try:
            for t in media.tracks_get() or [] if media else []:
                if t.type == vlc.TrackType.audio:
                    code = t.codec.to_bytes(4, "little").decode("latin-1").strip().lower()
                    count = t.audio.contents.channels if t.audio else 0
                    text = " ".join(x for x in (SOUNDS.get(code, ""), {1: "mono", 2: "stéréo", 6: "5.1", 8: "7.1"}.get(count, "")) if x)
                    found[t.id] = f"  ·  {text.replace('stéréo', tr('stéréo'))}" if text else ""
        except Exception:                # selon la version de VLC, ce détail peut manquer
            return {}
        return found

    def set_track(self, kind: str, track: int) -> None:
        action = self._media.audio_set_track if kind == "audio" else self._media.video_set_spu
        self._jobs.submit(action, track)

    def close(self) -> None:
        if self.available:
            self.stop()
            self._jobs.shutdown(wait=True, cancel_futures=False)
            if self.relay:
                self.relay.shut()
            self._media.release()
            self._vlc.release()
            self.available = False

    # --- Intérieur ---
    def _open(self) -> None:
        if not self.channel:
            return
        self._smooth = time.monotonic()
        self._watchdog.start()
        self._jobs.submit(self._open_now, self._turn, self.channel)

    def _open_now(self, turn: int, channel: Channel) -> None:
        if turn != self._turn:
            return
        self._media.stop()          # libère la connexion avant d'en ouvrir une autre
        if self._built != self.voices:
            old, self._built = (self._media, self._vlc), self.voices
            self._build()
            for part in old:
                part.release()
        self._playing_turn = turn
        try:
            direct = self.relay and not self.replay and not self.film
            others = [sources.plain(u) for u in self.blend.urls] if self.film and self.blend else []
            address = self.relay.open(channel, sources.plain) if direct else sources.plain(channel.url)
            if self.relay and not direct:
                self.relay.close()
        except Exception:           # le portail ne répond pas : comme une chaîne coupée
            self._event.emit(turn, "erreur")
            return
        if turn != self._turn:
            if self.relay and not self.channel:
                self.relay.close()
            return
        options = [f":network-caching={self.caching}"]
        if not self.replay and not self.film:
            options.append(":http-reconnect")
        if not self.hardware:
            options.append(":avcodec-hw=none")
        if others:
            options.append(slaves(others))
        if self.film and self.start > 0:
            options.append(f":start-time={self.start:.0f}")
        kind, languages = self.wanted if self.film else ("", "")
        if kind == "sounds":
            options.append(f":audio-language={languages}")
        elif self.audio_language:
            options.append(f":audio-language={self.audio_language}")
        if kind == "texts":
            options.append(f":sub-language={languages}")
        elif self.subtitle_language:
            options.append(f":sub-language={self.subtitle_language}")
        if channel.user_agent:
            options.append(f":http-user-agent={channel.user_agent}")
        if channel.referrer:
            options.append(f":http-referrer={channel.referrer}")
        self._media.set_media(self._vlc.media_new(address, *options))
        if sys.platform == "win32":
            self._media.set_hwnd(self._window)
        else:
            self._media.set_xwindow(self._window)
        if self._media.play() == -1:
            self._event.emit(turn, "erreur")

    def _on_event(self, turn: int, name: str) -> None:
        if turn != self._turn or not self.channel:
            return                  # événement d'une chaîne déjà quittée
        if name == "attente":
            # Les premières secondes et les sauts dans un film font toujours attendre.
            if time.monotonic() - self._smooth > 6:
                self.stalled.emit()
            return
        if name == "lecture":
            self._smooth = time.monotonic()
            self._watchdog.stop()
            QTimer.singleShot(8000, lambda t=turn: self._stable(t))
            self.set_volume(self._volume)
            self.set_muted(self._muted)
            if self.silent:          # la piste son n'est parfois connue qu'un peu plus tard
                for delay in (0, 300, 1000, 2500):
                    QTimer.singleShot(delay, lambda t=turn: self._hush(t))
            if self.film and self.wanted[0] == "texts" and self._picked != turn:      # VLC n'allume pas les sous-titres de lui-même
                for delay in (100, 600, 1500, 3500, 7000):
                    QTimer.singleShot(delay, lambda t=turn: self._jobs.submit(self._pick_text, t) if self.available else None)
            if self.film and self.blend and self._blended != turn:
                for delay in (0, 150, 500, 1200, 2500, 5000, 9000):
                    QTimer.singleShot(delay, lambda t=turn, d=delay: self._jobs.submit(self._mix, t, d == 9000) if self.available else None)
            self.state.emit("lecture")
        elif name == "pause":
            self.state.emit("pause")
        elif (self.replay or self.film) and (name == "fin" or self._last > self.start + 5):
            self._watchdog.stop()
            self.state.emit("fini")
        else:
            self._failed()

    _blended = -1
    unblended = Signal()         # le son ou les sous-titres de l'autre version ne viennent pas

    def _mix(self, turn: int, last: bool) -> None:
        """Prend le son et les sous-titres dans les autres fichiers, une seule fois, puis les cale."""
        blend = self.blend
        if turn != self._turn or self._blended == turn or not blend:
            return
        ready = True
        for wanted, found, pick in ((blend.sound, self._media.audio_get_track_description, self._media.audio_set_track),
                                    (blend.text, self._media.video_get_spu_description, self._media.video_set_spu)):
            if wanted is None:
                continue
            rows = [i for i, _ in found() or [] if i != -1]
            if wanted[0] < len(rows):
                pick(rows[wanted[0]])
            else:
                ready = False
        self._media.audio_set_delay(self.shifts["audio"] * 1000)
        self._media.video_set_spu_delay(self.shifts["sous-titres"] * 1000)
        if ready:
            self._blended = turn
        elif last:
            self.unblended.emit()

    _picked = -1

    def _pick_text(self, turn: int) -> None:
        """Allume les sous-titres demandés, une seule fois : ensuite, le menu du lecteur a le dernier mot."""
        if turn != self._turn or self._picked == turn:
            return
        found = [(i, (n or b"").decode("utf-8", "replace").lower()) for i, n in self._media.video_get_spu_description() or [] if i != -1]
        place, names = self.wanted_text
        # La place lue dans le fichier est sûre ; pour un épisode pas encore lu, il reste le nom que VLC donne à la piste.
        track = found[place][0] if 0 <= place < len(found) else next((i for i, n in found if any(f"[{name}" in n for name in names)), None)
        if track is not None and self._media.video_set_spu(track) == 0:
            self._picked = turn

    def _stable(self, turn: int) -> None:
        if turn == self._turn and not self._again.isActive() and not self._watchdog.isActive():
            self._tries = 0

    def _failed(self) -> None:
        self._watchdog.stop()
        if self._again.isActive() or not self.channel:
            return
        self._tries += 1
        if self._tries > self.retries:
            self._jobs.submit(self._media.stop)
            self.state.emit("erreur")
        else:
            self.state.emit("reconnexion")
            self._again.start(1000 * self._tries)
