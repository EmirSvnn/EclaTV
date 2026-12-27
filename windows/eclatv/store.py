"""Réglages, favoris et listes, chiffrés par la session Windows (DPAPI)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import uuid
import zlib
from dataclasses import asdict, dataclass, field
from pathlib import Path

from eclatv.i18n import tr
from eclatv import APP_NAME, OLD_NAME, mix, reserve
from eclatv.models import Channel, Source, fold

RECENT_LIMIT = 30
DEFAULTS = {
    "language": "auto",       # "auto", "fr", "en" ou "tr"
    "zoom": 100,              # taille de l'interface, en pour cent
    "solid": False,           # fonds unis
    "calm": False,            # ni animations, ni changement automatique à l'accueil
    "match_alert": True,      # prévenir avant le match d'une équipe suivie
    "start_page": "home",
    "poster_size": 162,       # largeur des affiches
    "ratings": True,          # notes sur les affiches
    "updates": True,          # chercher une nouvelle version au démarrage
    "seen": "",               # dernière version dont les nouveautés ont été montrées
    "skipped": "",            # version que l'on ne veut pas
    "badges": True,           # « 4K HDR » sur les affiches
    "probe": True,            # lire le début des films pour connaître langues et format
    "hide_seen": False,       # cache les films vus dans les listes
    "numbers": False,         # numéros des chaînes
    "channel_order": "source",
    "one_click": True,        # un clic lance la chaîne, sinon un double-clic
    "health": "utile",        # voyant de connexion : "utile", "toujours" ou "jamais"
    "merge_quality": True,    # « Une HD » et « Une FHD » sur une seule ligne
    "mix_sources": False,     # deux sources ensemble : une principale, une en complément
    "ask_quality": True,      # demander laquelle à l'ouverture
    "quality": 2,             # qualité préférée : 0 SD, 1 HD, 2 FHD, 3 4K
    "hide_separators": True,  # lignes décoratives des listes, comme « ##### SPORT ##### »
    "tap": 10,                # un appui sur une flèche, en secondes
    "taps": 30,               # deux appuis
    "jump_long": 300,
    "intro_skip": 85,
    "intro_mode": "auto",     # intro et résumé : « auto », « bouton » ou « non »
    "credits_mode": "bouton", # générique de fin
    "remind": 2,              # « Me prévenir » : minutes avant
    "clean_names": False,
    "countdown": 8,           # secondes avant l'épisode suivant
    "seen_at": 92,            # un titre compte comme vu à partir de ce pourcentage
    "picture": "",            # format de l'image
    "deinterlace": "auto",
    "voices": 0,              # voix claires : 0, 1 ou 2
    "volume_max": 100,
    "passthrough": 0,         # son d'origine envoyé à l'ampli : 0 non, 1 Dolby Digital et DTS, 2 tous
    "channel_volume": False,  # chaque chaîne garde son volume
    "outside_player": "",
    "subtitle_outline": 4,
    "subtitle_margin": 0,
    "subtitle_bold": False,
    "guide_at": "maintenant",
    "poster_from": "tmdb",
    "speed_limit": 0,         # Mo/s, 0 : sans limite
    "parallel": 1,            # téléchargements en même temps
    "look": "graphite",          # ambiance de couleurs
    "refresh": "jour",        # « lancement », « jour » ou « jamais »
    "resume": False,          # rouvrir la dernière chaîne au démarrage
    "logos": True,
    "buffer": 1500,           # réserve d'images, en millisecondes
    "hardware": True,
    "reconnect": True,
    "jump": 30,               # saut dans un replay, en secondes
    "guide_shift": 0,         # décalage du guide, en minutes
    "tmdb_key": "",
    "omdb_key": "",
    "football_key": "",
    "subtitles_key": "",
    "timeshift": 60,          # minutes de direct gardées sur le disque, 0 : jamais
    "guide_backup": "auto",   # pays des guides publics qui complètent celui de la source, ou ""
    "hide_scores": False,     # onglet Sport : pas de résultat avant de cliquer
    "competition": "FL1",     # dernier classement ouvert
    "next_episode": True,     # enchaîner les épisodes
    "no_spoil": False,        # cacher titre et résumé des épisodes pas encore vus
    "audio_language": "",
    "subtitle_language": "",
    "subtitle_size": 16,      # diviseur de VLC : plus petit = texte plus grand
    "subtitle_color": 0xFFFFFF,
    "video_folder": "",       # vide : Vidéos/EclaTV
    "margin_before": 1,       # minutes ajoutées avant et après une émission enregistrée
    "margin_after": 5,
    "ask_profile": True,      # « Qui regarde ? » au démarrage, dès deux profils
    "lock_adult": True,       # avec un code : verrouille les catégories adultes
    "subtitle_back": 0,       # opacité du fond, de 0 à 255
}
PROGRESS_LIMIT = 3000
COLORS = ("#6fe0b7", "#7db4ff", "#ffb86b", "#ff8fa3", "#c79bff", "#ffe066")
ADULT = re.compile(r"\b(xxx|x[- ]rated|adults?|adultes?|adulti|adultos|porn\w*|erotic\w*|erotique\w*|hentai|"
                   r"yetiskin)\b|(?<!\d)(\+ ?18|18 ?\+)(?!\d)")
TRIES, PENALTY = 5, 60         # essais du code, puis attente en secondes


@dataclass
class Profile:
    name: str
    color: str = COLORS[0]
    child: bool = False          # ne voit pas les catégories verrouillées, ne change pas les réglages
    locked: bool = False         # demande le code pour ouvrir ce profil
    hidden: list = field(default_factory=list)     # chaînes et catégories masquées
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])


def shared_key(file: Path = Path(__file__).parent.parent / "cle-tmdb.txt") -> str:
    """Clé TMDB de remplacement, si l'auteur pose un fichier cle-tmdb.txt à côté de l'application."""
    try:
        lines = file.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
    except OSError:
        return ""
    return next((k for line in lines if re.fullmatch(r"[\w.-]{20,}", k := line.strip())), "")


def data_folder() -> Path:
    base = os.environ.get("APPDATA") if sys.platform == "win32" else None
    root = Path(base) if base else Path.home() / ".config"
    folder, older = root / APP_NAME, root / OLD_NAME
    if older.is_dir() and not folder.exists():
        try:
            older.rename(folder)
        except OSError:         # l'ancienne version est encore ouverte : on réessaiera au prochain démarrage
            return older
    return folder


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p
    for _name in ("CryptProtectData", "CryptUnprotectData"):
        _f = getattr(_crypt32, _name)
        _f.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                       ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
        _f.restype = wintypes.BOOL

    def _dpapi(function, data: bytes) -> bytes:
        buffer = ctypes.create_string_buffer(data, len(data))
        source = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
        result = _Blob()
        # 1 = CRYPTPROTECT_UI_FORBIDDEN
        if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
            raise OSError(ctypes.get_last_error(), tr("Chiffrement Windows indisponible"))
        try:
            return ctypes.string_at(result.data, result.size)
        finally:
            _kernel32.LocalFree(ctypes.cast(result.data, ctypes.c_void_p))

    def protect(data: bytes) -> bytes:
        return _dpapi(_crypt32.CryptProtectData, data)

    def unprotect(data: bytes) -> bytes:
        return _dpapi(_crypt32.CryptUnprotectData, data)
else:
    # Développement hors Windows : pas de chiffrement, droits limités à l'utilisateur.
    def protect(data: bytes) -> bytes:
        return data

    def unprotect(data: bytes) -> bytes:
        return data


class Store:
    def __init__(self, folder: Path | None = None):
        self.folder = folder or data_folder()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.warning = ""
        self.sources: list[Source] = []
        self.favorites: list[str] = []    # « idSource:idChaîne »
        self.recents: list[str] = []
        self.current_source = ""
        self.mixed: tuple = ()                # sources ajoutées à la principale
        mix.find = self.source
        self.volume = 80
        self.settings = dict(DEFAULTS)
        self.progress: dict[str, dict] = {}   # clé → position, durée, date, vu, série
        self.my_list: list[str] = []
        self.orders: dict[str, list] = {}     # « idSource:page » → ordre choisi des catégories ou des rangées
        self.followed: dict[str, dict] = {}   # séries suivies : nombre d'épisodes connus, et combien sont nouveaux
        self.teams: list[dict] = []           # équipes suivies : nom, nom complet, sport
        self.reminders: list[dict] = []       # émissions à annoncer : source, chaîne, titre, début, fin
        self.rules: list[dict] = []           # émissions enregistrées à chaque diffusion
        self.fixes: dict[str, str] = {}       # titres corrigés à la main
        self.intros: dict[str, list] = {}     # série → [début, durée] de son intro
        self.aligned: dict[str, int] = {}     # « version|autre version » : décalage en millisecondes
        self.tracks: dict[str, list] = {}     # langues lues dans chaque vidéo : [quand, sons, sous-titres]
        self.covers: dict[str, str] = {}      # affiches choisies à la main
        self.names: dict[str, str] = {}       # chaînes renommées
        self.volumes: dict[str, int] = {}     # volume de chaque chaîne
        self.choices: dict[str, str] = {}     # qualité retenue pour une chaîne
        self.locks: dict[str, bool] = {}      # catégories verrouillées ou libérées à la main
        self.code: dict[str, str] = {}        # empreinte du code parental
        self.profiles = [Profile("Principal", id="principal")]
        self.profile = self.profiles[0]
        self._wrong, self._wait_until = 0, 0.0
        saved = self._read("reglages.bin")
        saved = saved if isinstance(saved, dict) else {}
        # Les clés livrées restent ici : une mise à jour publique, qui n'en contient pas, les garde.
        older = saved.get("given") if isinstance(saved.get("given"), dict) else {}
        self.given = {n: reserve.key(n) or str(older.get(n) or "") for n in ("tmdb", "omdb", "football", "subtitles")}
        self.shared_key = shared_key() or self.given["tmdb"]
        try:
            self.sources = [Source(**item) for item in saved.get("sources", [])]
            self.current_source = str(saved.get("current_source", ""))
            self.volume = max(0, min(200, int(saved.get("volume", 80))))
            for name, value in dict(saved.get("settings", {})).items():
                if name in DEFAULTS and type(value) is type(DEFAULTS[name]):
                    self.settings[name] = value
            if dict(saved.get("settings", {})).get("night") is True:            # l'ancien « Réduire les sons forts »
                self.settings["voices"] = 1
            if saved and "app" not in saved and self.settings["look"] == "horizon":
                self.settings["look"] = DEFAULTS["look"]      # l'ambiance d'origine a changé avec le nom
            if saved and "graphite" not in saved and self.settings["look"] == "eclat":
                self.settings["look"] = DEFAULTS["look"]      # Graphite devient l'ambiance d'origine, une seule fois
            self.names, self.locks = dict(saved.get("names", {})), dict(saved.get("locks", {}))
            self.code = dict(saved.get("code", {}))
            self.fixes = dict(saved.get("fixes", {}))
            self.covers = {str(k): str(v) for k, v in dict(saved.get("covers", {})).items()}
            self.aligned = {str(k): int(v) for k, v in dict(saved.get("aligned", {})).items()}
            self.tracks = {str(k): [int(v[0]), [str(x) for x in v[1]], [str(x) for x in v[2]]] for k, v in dict(saved.get("tracks", {})).items()}
            self.intros = {str(k): [int(v[0]), int(v[1])] for k, v in dict(saved.get("intros", {})).items()}
            self.volumes = dict(saved.get("volumes", {}))
            self.choices = dict(saved.get("choices", {}))
            self.profiles = [Profile(**item) for item in saved.get("profiles", [])] or self.profiles
        except (TypeError, ValueError, AttributeError):
            self._set_aside("reglages.bin")
        if self.sources and not any(s.active for s in self.sources):
            (self.source(self.current_source) or self.sources[0]).active = True
        if not (self.folder / "profil-principal.bin").exists():
            self._from_older(saved)
        wanted = saved.get("profile", "")
        self.profile = next((p for p in self.profiles if p.id == wanted), self.profiles[0])
        self._open_profile()

    @property
    def tmdb_key(self) -> str:
        """La clé personnelle si elle existe, sinon celle de l'application."""
        return self.settings["tmdb_key"] or self.shared_key

    @property
    def football_key(self) -> str:
        return self.settings["football_key"] or self.given["football"]

    @property
    def subtitles_key(self) -> str:
        return self.settings["subtitles_key"] or self.given["subtitles"]

    @property
    def omdb_key(self) -> str:
        return self.settings["omdb_key"] or self.given["omdb"]

    # --- Profils ---
    def _from_older(self, saved: dict) -> None:
        """Avant la 0.5, il n'y avait qu'un profil : ses données deviennent « Principal »."""
        library = self._read("reprises.bin")
        library = library if isinstance(library, dict) else {}
        self.fixes = self.fixes or dict(library.get("fixes", {}))
        self._write("profil-principal.bin", {
            "favorites": saved.get("favorites", []), "recents": saved.get("recents", []),
            "progress": library.get("progress", {}), "my_list": library.get("my_list", [])})

    SHELF = ("favorites", "recents", "progress", "my_list", "teams", "orders", "followed", "reminders", "rules")

    def _open_profile(self) -> None:
        for name, value in self._profile_file(self.profile).items():
            setattr(self, name, self._inside(value))

    # --- Sources mélangées ---
    OWN = ("fixes", "names", "volumes", "covers", "intros", "tracks")

    def _turn(self, value, change, ids):
        """Change les clés d'une étagère : liste de clés, table, ou liste de rappels."""
        if isinstance(value, dict):
            return {change(k): {**v, "s": change(v["s"])} if isinstance(v, dict) and v.get("s") else v for k, v in value.items()}
        return [change(v) if isinstance(v, str) else ids(v) if isinstance(v, dict) and "source" in v and "id" in v else v for v in value]

    def _inside(self, value):
        if not self.mixed:
            return value
        base = self.current_source
        return self._turn(value, lambda k: mix.local(k, base, self.mixed),
                          lambda r: {**r, "source": base, "id": f"{r['source']}~{r['id']}"} if r["source"] in self.mixed else r)

    def _outside(self, value):
        if not self.mixed:
            return value
        return self._turn(value, mix.real, lambda r: {**r, "source": mix.of(r["id"]) or r["source"], "id": mix.bare(r["id"])})

    def set_mix(self, base: str, others) -> None:
        """Choisit la source principale et celles qui s'y ajoutent."""
        others = tuple(others)
        if (base, others) == (self.current_source, self.mixed):
            return
        names = self.SHELF + self.OWN
        kept = {n: self._outside(getattr(self, n)) for n in names}
        self.current_source, self.mixed = base, others
        for name in names:
            setattr(self, name, self._inside(kept[name]))

    def adopt(self, source_id: str) -> None:
        """Une source rejoint les autres : ses catégories masquées, verrouillées ou renommées le restent."""
        base, start = self.current_source, source_id + ":"
        if not base or base == source_id:
            return
        move = lambda key: base + ":" + key[len(start):]
        for table, sign in ((self.locks, ":groupe:"), (self.names, ":g:")):
            for key in [k for k in table if k.startswith(start) and sign in k]:
                table.setdefault(move(key), table[key])
        for profile in self.profiles:
            profile.hidden += [move(k) for k in profile.hidden if k.startswith(start) and ":groupe:" in k and move(k) not in profile.hidden]

    def _profile_file(self, profile: Profile) -> dict:
        data = self._read(f"profil-{profile.id}.bin")
        data = data if isinstance(data, dict) else {}
        found = {n: list(data.get(n) or []) for n in ("favorites", "recents", "my_list")}
        found["teams"] = [t for t in data.get("teams", []) if isinstance(t, dict) and t.get("name")]
        found["reminders"], found["rules"] = ([r for r in data.get(n) or [] if isinstance(r, dict) and {"source", "id", "title"} <= r.keys()]
                                              for n in ("reminders", "rules"))
        found["progress"] = {k: v for k, v in dict(data.get("progress", {})).items()
                             if isinstance(v, dict) and {"p", "d", "t", "seen"} <= v.keys()}
        found["orders"] = {k: v for k, v in dict(data.get("orders") or {}).items() if isinstance(v, list)}
        found["followed"] = {k: v for k, v in dict(data.get("followed") or {}).items() if isinstance(v, dict)}
        return found

    def library(self, profile: Profile) -> dict:
        """Reprises, favoris et ordres d'un profil, ouvert ou non."""
        return {n: self._outside(getattr(self, n)) for n in self.SHELF} if profile is self.profile else self._profile_file(profile)

    def put_library(self, profile: Profile, shelf: dict) -> None:
        if profile is self.profile:
            for name in self.SHELF:
                setattr(self, name, self._inside(shelf[name]))
            self.save_library()
        else:
            self._write(f"profil-{profile.id}.bin", {n: shelf[n] for n in self.SHELF})

    def switch(self, profile: Profile) -> None:
        self.save_library()
        self.profile = profile
        self._open_profile()
        self.save()

    def add_profile(self, name: str, child: bool = False) -> Profile:
        used = {p.color for p in self.profiles}
        color = next((c for c in COLORS if c not in used), COLORS[len(self.profiles) % len(COLORS)])
        profile = Profile(name, color, child)
        self.profiles.append(profile)
        self.save()
        return profile

    def remove_profile(self, profile: Profile) -> None:
        self.profiles.remove(profile)
        (self.folder / f"profil-{profile.id}.bin").unlink(missing_ok=True)
        self.save()

    # --- Code parental ---
    @staticmethod
    def _print(code: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", code.encode(), bytes.fromhex(salt), 200_000).hex()

    def set_code(self, code: str) -> None:
        salt = secrets.token_hex(16)
        self.code = {"salt": salt, "print": self._print(code, salt)} if code else {}
        if not code:
            for profile in self.profiles:
                profile.child = profile.locked = False
        self.save()

    def wait_left(self) -> int:
        return max(0, round(self._wait_until - time.monotonic()))

    def check_code(self, code: str) -> bool:
        if self.wait_left() or not self.code:
            return False
        if hmac.compare_digest(self._print(code, self.code["salt"]), self.code["print"]):
            self._wrong = 0
            return True
        self._wrong += 1
        if self._wrong >= TRIES:
            self._wrong, self._wait_until = 0, time.monotonic() + PENALTY
        return False

    @staticmethod
    def group_key(source_id: str, kind: str, group: str) -> str:
        return f"{source_id}:{kind}:groupe:{group}"

    def is_locked(self, key: str) -> bool:
        """Cette catégorie demande-t-elle le code ? Sans code choisi, jamais."""
        if not self.code:
            return False
        if key in self.locks:
            return self.locks[key]
        return self.settings["lock_adult"] and bool(ADULT.search(fold(key.split(":groupe:", 1)[-1])))

    # --- Fichiers ---
    def _read(self, name: str):
        path = self.folder / name
        if not path.exists():
            return None
        try:
            return json.loads(zlib.decompress(unprotect(path.read_bytes())))
        except (OSError, ValueError, zlib.error):
            self._set_aside(name)
            return None

    def _set_aside(self, name: str) -> None:
        """Un fichier illisible est gardé de côté, jamais écrasé en silence."""
        path = self.folder / name
        try:
            path.replace(path.with_name(f"{name}.illisible-{int(time.time())}"))
        except OSError:
            pass
        if name == "reglages.bin":
            self.warning = (tr("Tes réglages n'ont pas pu être lus. L'ancien fichier est gardé dans {0}.").format(self.folder))

    def _write(self, name: str, value) -> None:
        path = self.folder / name
        temporary = path.with_suffix(".tmp")
        data = protect(zlib.compress(json.dumps(value, ensure_ascii=False).encode(), 3))
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC
                             | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(descriptor, "wb") as file:
            file.write(data)
        os.replace(temporary, path)

    def save(self) -> None:
        self._write("reglages.bin", {
            "graphite": True, "app": APP_NAME, "given": self.given,
            "sources": [s.to_dict() for s in self.sources],
            "current_source": self.current_source, "volume": self.volume,
            "settings": self.settings, "names": self._outside(self.names), "locks": self.locks, "code": self.code,
            "fixes": self._outside(self.fixes), "covers": self._outside(self.covers), "tracks": dict(sorted(self._outside(self.tracks).items(), key=lambda x: x[1][0])[-900:]), "intros": dict(list(self._outside(self.intros).items())[-500:]), "volumes": self._outside(self.volumes), "choices": self.choices, "aligned": dict(list(self.aligned.items())[-400:]), "profile": self.profile.id,
            "profiles": [asdict(p) for p in self.profiles]})

    # --- Films et séries ---
    def save_library(self) -> None:
        if len(self.progress) > PROGRESS_LIMIT:
            newest = sorted(self.progress, key=lambda k: self.progress[k]["t"])[-PROGRESS_LIMIT:]
            self.progress = {k: self.progress[k] for k in newest}
        self._write(f"profil-{self.profile.id}.bin", {n: self._outside(getattr(self, n)) for n in self.SHELF})

    def mark(self, key: str, position: float, duration: float, seen: bool, series: str = "") -> None:
        self.progress[key] = {"p": round(position), "d": round(duration), "t": round(time.time()),
                              "seen": seen, "s": series}

    def unmark(self, key: str, series: str = "") -> None:
        """Ni vu ni commencé. La date reste, pour que la télé l'apprenne aussi."""
        self.progress[key] = {"p": 0, "d": 0, "t": round(time.time()), "seen": False, "s": series, "hide": True}

    def order(self, page: str) -> list:
        return self.orders.get(f"{self.current_source}:{page}") or []

    def lines(self, group: str) -> list:
        """L'ordre des chaînes d'une catégorie, ou des favoris avec « *favoris »."""
        return self.order(f"c:{group}")

    def set_order(self, page: str, names: list) -> None:
        key = f"{self.current_source}:{page}"
        self.orders.pop(key, None)
        if names:
            self.orders[key] = list(names)

    def seen(self, key: str) -> bool:
        return bool(self.progress.get(key, {}).get("seen"))

    def resume_at(self, key: str) -> float:
        """Où reprendre, en secondes. 0 : depuis le début."""
        saved = self.progress.get(key)
        return max(0, saved["p"] - 5) if saved and not saved["seen"] and saved["p"] > 30 else 0

    def save_transfers(self, rows: list) -> None:
        self._write("videos.bin", rows)

    def load_transfers(self) -> list:
        rows = self._read("videos.bin")
        return rows if isinstance(rows, list) else []

    def save_titles(self, source_id: str, rows: list) -> None:
        self._write(f"films-{source_id}.bin", rows)

    def load_titles(self, source_id: str) -> list:
        return self._read(f"films-{source_id}.bin") or []

    # --- Chaînes ---
    def save_channels(self, source_id: str, channels: list[Channel]) -> None:
        self._write(f"chaines-{source_id}.bin", [c.to_dict() for c in channels])

    def load_channels(self, source_id: str) -> list[Channel]:
        try:
            return [Channel(**item) for item in self._read(f"chaines-{source_id}.bin") or []]
        except TypeError:
            self._set_aside(f"chaines-{source_id}.bin")
            return []

    # --- Sources, favoris, récentes ---
    def source(self, source_id: str) -> Source | None:
        return next((s for s in self.sources if s.id == source_id), None)

    def remove_source(self, source_id: str) -> None:
        self.set_mix(self.current_source, ())
        prefix = source_id + ":"
        self.sources = [s for s in self.sources if s.id != source_id]
        gone = lambda key: key.startswith(prefix)
        current = self.profile
        self.save_library()
        for profile in self.profiles:        # chaque profil a ses favoris et ses reprises
            self.profile = profile
            self._open_profile()
            self.favorites = [k for k in self.favorites if not gone(k)]
            self.recents = [k for k in self.recents if not gone(k)]
            self.my_list = [k for k in self.my_list if not gone(k)]
            self.progress, self.orders, self.followed = ({k: v for k, v in table.items() if not gone(k)}
                                                         for table in (self.progress, self.orders, self.followed))
            self.reminders, self.rules = ([r for r in rows if r["source"] != source_id] for rows in (self.reminders, self.rules))
            profile.hidden = [k for k in profile.hidden if not gone(k)]
            self.save_library()
        self.profile = current
        self._open_profile()
        for kept in (self.fixes, self.names, self.locks, self.volumes, self.choices, self.covers, self.intros, self.tracks):
            for key in [k for k in kept if gone(k)]:
                del kept[key]
        for name in ("chaines", "films"):
            (self.folder / f"{name}-{source_id}.bin").unlink(missing_ok=True)
        if self.current_source == source_id:
            self.current_source = next((s.id for s in self.sources if s.active), self.sources[0].id if self.sources else "")
        self.save()

    def toggle_favorite(self, key: str) -> bool:
        added = key not in self.favorites
        self.favorites.append(key) if added else self.favorites.remove(key)
        self.save_library()
        return added

    def add_recent(self, key: str) -> None:
        self.recents = [key] + [k for k in self.recents if k != key][:RECENT_LIMIT - 1]
        self.save_library()
