"""Sauvegarde protégée, et synchronisation directe avec les télés de la maison.

Chaque appareil tient le même « état » : reprises, favoris, catégories masquées et ordre, datés. Le plus récent gagne.
La télé fait la même chose dans assets/partage.js : les deux fichiers doivent rester d'accord.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import http.client
import io
import json
import os
import re
import secrets
import socket
import time
import unicodedata
from urllib.parse import quote

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from eclatv import catalog, sources
from eclatv.i18n import tr
from eclatv.models import Source

PORT, TURNS = 47813, 200_000
MARK = b"ECLATV1\n"
MOST = 64 * 1024 * 1024
LINES = "c:"           # l'ordre des chaînes d'une catégorie : « c:FR | Sport », ou « c:*favoris »
PAGES = ("tv", "film", "serie", "r:accueil", "r:film", "r:serie")


# --- Chiffrement ----------------------------------------------------------

def derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, TURNS)


def seal(key: bytes, role: str, text: str) -> bytes:
    once = os.urandom(12)
    return once + AESGCM(key).encrypt(once, gzip.compress(text.encode(), 6), role.encode())


def unseal(key: bytes, role: str, data: bytes) -> str:
    packed = AESGCM(key).decrypt(data[:12], data[12:], role.encode())
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as file:
        text = file.read(MOST + 1)
    if len(text) > MOST:
        raise ValueError("trop gros")
    return text.decode()


def to_file(password: str, text: str) -> bytes:
    salt = os.urandom(16)
    return MARK + salt + seal(derive(password, salt), "sauvegarde", text)


def from_file(password: str, data: bytes) -> str:
    if not data.startswith(MARK) or len(data) < len(MARK) + 44:
        raise sources.SourceError(tr("Ce fichier n'est pas une sauvegarde EclaTV."))
    place = len(MARK)
    try:
        return unseal(derive(password, data[place:place + 16]), "sauvegarde", data[place + 16:])
    except (InvalidTag, OSError, ValueError, EOFError):
        raise sources.SourceError(tr("Ce n'est pas le bon mot de passe.")) from None


# --- Des noms communs à la télé et au PC ----------------------------------

def flat(text) -> str:
    text = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFKD", str(text or ""))).lower().replace("ı", "i")
    return re.sub("[^a-z0-9\u0370-\U0010ffff]+", " ", re.sub("[\u0300-\u036f]", "", text)).strip()


def digest(text: str) -> str:
    def one(data):
        value = 0x811C9DC5
        for byte in data:
            value = (value ^ byte) * 16777619 & 0xFFFFFFFF
        return f"{value:08x}"
    data = text.encode()
    return one(data) + one(data[::-1])


def host(address: str) -> str:
    text = re.sub(r"^https?://", "", str(address or "").strip().lower())
    text = re.sub(r"^[^/@]*@", "", text)
    return re.sub(r":(80|443)$", "", re.sub(r"/.*$", "", text))


def source_key(source) -> str:
    user = (source.username or "").strip()
    if source.kind == "m3u":
        return digest("m3u|" + re.sub(r"(?i)^https?://", "", source.url.strip()))
    if source.kind == "stalker":
        return digest(f"stalker|{host(source.url)}|{user.upper()}")
    if source.kind == "jellyfin":
        return digest(f"jellyfin|{user.lower()}")
    return digest(f"xtream|{host(source.url)}|{user}")


def profile_key(profile) -> str:
    return "principal" if profile.id == "principal" else "p " + flat(profile.name)


class Names:
    """Passe des clés du PC aux clés communes. Une liste M3U n'a pas de numéros sûrs : on y reconnaît les titres à leur nom."""

    def __init__(self, store, source):
        self.store, self.source, self.named = store, source, source.kind == "m3u"
        self.common, self.local, self.shows = {}, {}, {}
        self.ready = not self.named

    def _read(self):
        if self.ready:
            return
        self.ready = True
        for title in catalog.unpack(self.store.load_titles(self.source.id)):
            self._keep(f"{title.kind}:{title.id}", f"{title.kind}|{flat(title.name)}")
        for channel in self.store.load_channels(self.source.id):
            self._keep(channel.id, f"tv|{flat(channel.name)}|{flat(channel.group)}")

    def _keep(self, own, common):
        self.common[own] = common
        self.local.setdefault(common, own)

    def out(self, own: str) -> str:
        """« film:12 », « ep:34 » ou « 56 » (une chaîne) → clé commune, ou vide."""
        if not self.named:
            return own.replace("ep:", "episode:", 1) if own.startswith("ep:") else own if own.startswith(("film:", "serie:")) else f"tv:{own}"
        self._read()
        if own.startswith("ep:"):
            show, _, rest = own[3:].partition("-")
            show = self.common.get(f"serie:{show}", "")
            return f"episode{show[5:]}|{rest.replace('-', '|')}" if show and rest else ""
        return self.common.get(own, "")

    def back(self, common: str) -> str:
        if not self.named:
            kind, _, ident = common.partition(":")
            return f"ep:{ident}" if kind == "episode" else ident if kind == "tv" else common if kind in ("film", "serie") else ""
        self._read()
        if common.startswith("episode|"):
            show, season, number = common[8:].rsplit("|", 2)
            own = self.local.get(f"serie|{show}", "")
            return f"ep:{own[6:]}-{season}-{number}" if own else ""
        return self.local.get(common, "")


# --- L'état partagé -------------------------------------------------------

def compare(table: dict, here: set, before, now: int) -> None:
    for key in here:
        if not (table.get(key) or (0, 0))[1]:
            table[key] = [max(now, table[key][0] + 1 if key in table else 0), 1]
    for key in before or ():
        if key not in here and (table.get(key) or (0, 0))[1]:
            table[key] = [now, 0]


class Share:
    def __init__(self, store):
        self.store = store
        saved = store._read("partage.bin")
        saved = saved if isinstance(saved, dict) else {}
        self.me = str(saved.get("moi") or secrets.token_urlsafe(9))
        self.state = saved.get("etat") if isinstance(saved.get("etat"), dict) else {}
        self.here = saved.get("ici") if isinstance(saved.get("ici"), dict) else {}
        self.peers = saved.get("appareils") if isinstance(saved.get("appareils"), dict) else {}
        self._names = {}

    def save(self) -> None:
        self.store._write("partage.bin", {"moi": self.me, "etat": self.state, "ici": self.here, "appareils": self.peers})

    def names(self, source) -> Names:
        mark = source.id, source.vod_at, source.updated_at
        if self._names.get(source.id, (None,))[0] != mark:
            self._names[source.id] = mark, Names(self.store, source)
        return self._names[source.id][1]

    def _corner(self, source, profile):
        key, who = source_key(source), profile_key(profile)
        state = self.state.setdefault(key, {}).setdefault(who, {})
        here = self.here.setdefault(key + who, {})
        for name in "rfmo":
            state.setdefault(name, {})
        for name, empty in (("f", []), ("m", []), ("o", {}), ("q", {})):
            here.setdefault(name, empty)
        return state, here

    def _pairs(self):
        for source in self.store.sources:
            for profile in self.store.profiles:
                yield source, profile

    def collect(self) -> None:
        """Ce qui a changé ici depuis la dernière fois."""
        now = int(time.time() * 1000)
        shelves = {p.id: self.store.library(p) for p in self.store.profiles}
        for source, profile in self._pairs():
            self._collect(source, profile, shelves[profile.id], now)

    def _collect(self, source, profile, shelf, now):
        state, here = self._corner(source, profile)
        names, start = self.names(source), source.id + ":"
        own = lambda key: key[len(start):] if key.startswith(start) else ""
        for key, saved in shelf["progress"].items():
            if not (key := own(key)) or not (common := names.out(key)):
                continue
            stamp, series = int(saved["t"] * 1000), own(saved.get("s") or "")
            if common not in state["r"] or stamp > state["r"][common][0] + 500:
                state["r"][common] = [stamp, round(saved["p"]), round(saved["d"]), int(bool(saved["seen"])) | 2 * bool(saved.get("hide")),
                                      names.out(series) if series else "", *self._place(names, common)]
        if len(state["r"]) > 2500:
            for key in sorted(state["r"], key=lambda k: state["r"][k][0])[:500]:
                del state["r"][key]
        liked = {names.out(k) for k in map(own, shelf["favorites"] + shelf["my_list"]) if k} - {""}
        compare(state["f"], liked, here["f"], now)
        here["f"] = sorted(liked)
        hidden = set()
        for key in map(own, profile.hidden):
            kind, _, rest = key.partition(":")
            if rest.startswith("groupe:"):
                hidden.add(f"{kind}|{rest[7:]}")
            elif kind == "r":
                hidden.add("r|" + rest.replace(":", "|", 1))
        compare(state["m"], hidden, here["m"], now)
        here["m"] = sorted(hidden)
        lines = {k[len(start):] for k in shelf["orders"] if k.startswith(start + LINES)} | {k for k in here["o"] if k.startswith(LINES)}
        for page in (*PAGES, *sorted(lines)):
            order = list(shelf["orders"].get(start + page) or [])
            if order != (here["o"].get(page) or []):
                here["o"][page], here["q"][page] = order, now
                state["o"][page] = [now, [x for x in map(names.out, order) if x] if page.startswith(LINES) else order]

    @staticmethod
    def _place(names, common):
        parts = common.rsplit("|", 2) if names.named and common.startswith("episode|") else ()
        return [int(parts[1]), int(parts[2])] if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit() else [0, 0]

    def packet(self) -> str:
        return json.dumps({"v": 1, "etat": self.state}, ensure_ascii=False, separators=(",", ":"))

    def merge(self, state) -> None:
        late = time.time() * 1000 + 600_000
        for key, people in (state or {}).items():
            for who, given in (people or {}).items():
                mine = self.state.setdefault(key, {}).setdefault(who, {})
                for name in "rfmo":
                    table = mine.setdefault(name, {})
                    for item, row in (given.get(name) or {}).items():
                        if isinstance(row, list) and len(row) > 1 and isinstance(row[0], (int, float)) and row[0] <= late \
                                and (name != "o" or isinstance(row[1], list)) and (item not in table or row[0] > table[item][0]):
                            table[item] = row

    def apply(self) -> tuple[int, int]:
        """Pose l'état dans le PC. Renvoie ce qui a changé : en tout, et pour les rangées et catégories."""
        whole = rows = 0
        for profile in self.store.profiles:
            shelf, before = self.store.library(profile), 0
            for source in self.store.sources:
                some, looks = self._apply(source, profile, shelf)
                before, whole, rows = before + some, whole + some, rows + looks
            if before:
                self.store.put_library(profile, shelf)
        if rows:
            self.store.save()
        self.save()
        return whole, rows

    def _apply(self, source, profile, shelf):
        state, here = self._corner(source, profile)
        names, start, done, looks = self.names(source), source.id + ":", 0, 0
        for common, row in state["r"].items():
            stamp, place, length, flags, series = row[0], row[1], row[2], row[3], row[4]
            if common.startswith("serie") and not flags & 2 or not (own := names.back(common)):
                continue               # sur PC, une série se reprend d'après ses épisodes
            saved = shelf["progress"].get(start + own)
            if saved and saved["t"] * 1000 >= stamp - 500:
                continue
            show = names.back(series) if series else ""
            shelf["progress"][start + own] = {"p": place, "d": length, "t": round(stamp / 1000), "seen": bool(flags & 1),
                                              "s": start + show if show else "", **({"hide": True} if flags & 2 else {})}
            done += 1
        for common, (stamp, on, *_) in sorted(state["f"].items(), key=lambda x: x[1][0]):
            own = names.back(common)
            if not own:
                continue
            film = own.startswith(("film:", "serie:"))
            table = shelf["my_list" if film else "favorites"]
            same = [k for k in table if k.startswith(start) and names.out(k[len(start):]) == common] if names.named else [start + own] if start + own in table else []
            if on and not same:
                table.insert(0, start + own) if film else table.append(start + own)
                done += 1
            elif not on and same:
                for key in same:
                    table.remove(key)
                done += 1
        for common, (stamp, on, *_) in state["m"].items():
            kind, _, name = common.partition("|")
            key = f"{start}r:{name.replace('|', ':', 1)}" if kind == "r" else f"{start}{kind}:groupe:{name}"
            if bool(on) != (key in profile.hidden):
                profile.hidden.append(key) if on else profile.hidden.remove(key)
                looks += 1
        for page, (stamp, order, *_) in state["o"].items():
            if (page in PAGES or page.startswith(LINES)) and stamp > here["q"].get(page, 0):
                order = [str(x) for x in order]
                if page.startswith(LINES):
                    order = [x for x in map(names.back, order) if x]
                shelf["orders"].pop(start + page, None)
                if order:
                    shelf["orders"][start + page] = order
                here["o"][page], here["q"][page] = order, stamp
                looks += 1
        if done or looks:
            self._collect(source, profile, shelf, int(time.time() * 1000))
        return done + looks, looks

    # --- Sauvegarde ---
    def backup(self) -> str:
        from eclatv import VERSION
        self.collect()
        self.save()
        store = self.store
        keys = {n: store.settings[s] for n, s in KEYS if store.settings[s]}
        return json.dumps({
            "v": 1, "genre": "pc", "quand": round(time.time() * 1000), "version": VERSION, "cles": keys, "etat": self.state,
            "sources": [{"genre": s.kind, "nom": s.name, "url": s.url, "identifiant": s.username, "secret": s.password,
                         "guide": s.guide_url, "souple": s.allow_bad_certificate} for s in store.sources],
            "profils": [{"nom": p.name, "cle": profile_key(p), "enfant": p.child} for p in store.profiles],
            "reglages": store.settings, "code": store.code}, ensure_ascii=False)

    def restore(self, text: str) -> None:
        """Ajoute ce que contient la sauvegarde à ce qui est déjà là."""
        from eclatv.store import DEFAULTS
        data = read_backup(text)
        store = self.store
        self.collect()
        known = {source_key(s) for s in store.sources}
        for row in data["sources"]:
            source = Source(str(row.get("nom") or ""), str(row.get("genre")), str(row.get("url") or ""), str(row.get("identifiant") or ""),
                            str(row.get("secret") or ""), bool(row.get("souple")), guide_url=str(row.get("guide") or ""))
            if source.kind not in ("xtream", "m3u", "stalker", "jellyfin") or source_key(source) in known:
                continue
            if not re.match(r"(?i)https?://", source.url) and not (source.kind == "m3u" and os.path.isfile(source.url)):
                continue
            store.sources.append(source)
            known.add(source_key(source))
        people = {profile_key(p) for p in store.profiles}
        for row in data.get("profils") or []:
            if row.get("cle") not in people and str(row.get("nom") or "").strip():
                store.add_profile(str(row["nom"])[:20], bool(row.get("enfant")))
        if data.get("genre") == "pc":
            for name, value in dict(data.get("reglages") or {}).items():
                if name in DEFAULTS and type(value) is type(DEFAULTS[name]) and name not in ("video_folder", "outside_player"):
                    store.settings[name] = value
            if not store.code and isinstance(data.get("code"), dict) and {"salt", "print"} <= data["code"].keys():
                store.code = {k: str(data["code"][k]) for k in ("salt", "print")}
        for name, setting in KEYS:
            if value := str((data.get("cles") or {}).get(name) or ""):
                store.settings[setting] = value
        self.merge(data.get("etat"))
        store.current_source = store.current_source or (store.sources[0].id if store.sources else "")
        store.save()
        self.apply()


KEYS = (("tmdb", "tmdb_key"), ("omdb", "omdb_key"), ("football", "football_key"), ("subtitles", "subtitles_key"))


def read_backup(text: str) -> dict:
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict) or data.get("v") != 1 or not isinstance(data.get("sources"), list):
        raise sources.SourceError(tr("Cette sauvegarde vient d'une version plus récente d'EclaTV."))
    return data


# --- Parler à la télé -----------------------------------------------------

class Away(sources.SourceError):
    """La télé ne répond pas : normal quand elle est éteinte."""


class Refused(sources.SourceError):
    pass


def _ask(address: str, path: str, data: bytes | None = None) -> bytes:
    line = http.client.HTTPConnection(address, PORT, timeout=3)
    try:
        line.connect()
        line.sock.settimeout(15)
        line.request("GET" if data is None else "POST", path, data, {"Content-Type": "application/octet-stream"})
        answer = line.getresponse()
        body = answer.read(16 * 1024 * 1024)
    except (OSError, http.client.HTTPException):
        raise Away(tr("La télé ne répond pas. Ouvre EclaTV dessus, sur le même réseau.")) from None
    finally:
        line.close()
    if answer.status != 200:
        error = Refused(tr("La télé a refusé la demande."))
        error.code = answer.status
        raise error
    return body


def search(wait: float = 1.8) -> list[dict]:
    """Les télés de la maison où EclaTV est ouvert."""
    calls, found = [], {}
    try:
        cards = [a for a in socket.gethostbyname_ex(socket.gethostname())[2] if not a.startswith("127.")]
    except OSError:
        cards = []
    for card in ["", *cards][:8]:              # un PC a souvent plusieurs cartes réseau, dont des fausses
        try:
            call = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            call.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            call.bind((card, 0))
            call.setblocking(False)
            call.sendto(b"ECLATV?", ("255.255.255.255", PORT))
            calls.append(call)
        except OSError:
            continue
    end = time.monotonic() + wait
    while calls and time.monotonic() < end:
        for call in calls:
            try:
                data, (address, _) = call.recvfrom(2048)
                card = json.loads(data)
                found.setdefault(str(card["id"]), {**card, "ip": address})
            except (OSError, ValueError, KeyError, TypeError):
                continue
        time.sleep(.05)
    for call in calls:
        call.close()
    return list(found.values())


def pair(me: str, address: str, code: str) -> tuple[str, dict]:
    """Relie ce PC à la télé qui affiche « code »."""
    try:
        card = json.loads(_ask(address, "/eclatv/qui"))
        salt = base64.b64decode(card.get("sel") or "")
    except (ValueError, AttributeError):
        raise Away(tr("La télé ne répond pas. Ouvre EclaTV dessus, sur le même réseau.")) from None
    if not salt:
        raise Refused(tr("Affiche d'abord le code sur la télé."))
    key = derive(re.sub(r"[^A-Z0-9]", "", code.upper()), salt)
    name = socket.gethostname() or "PC"
    try:
        given = json.loads(unseal(key, "relie", _ask(address, "/eclatv/lie", seal(key, "lie", json.dumps({"id": me, "nom": name, "genre": "pc"})))))
    except (InvalidTag, ValueError):
        raise Refused(tr("Ce n'est pas le bon code.")) from None
    except Refused as error:
        raise Refused(tr("Ce n'est pas le bon code.") if error.code == 403 else tr("Affiche un nouveau code sur la télé.")) from None
    return str(given["id"]), {"nom": str(given.get("nom") or "EclaTV"), "genre": "tele", "cle": str(given["cle"]), "ip": address, "quand": 0}


def exchange(me: str, ident: str, peer: dict, packet: str) -> tuple[dict, str]:
    """Envoie l'état, reçoit celui de la télé. Renvoie aussi son adresse, qui peut avoir changé."""
    key = base64.b64decode(peer["cle"])
    address = peer.get("ip") or ""
    for turn in range(2):
        try:
            data = json.loads(unseal(key, "reponse", _ask(address, f"/eclatv/synchro?de={quote(me)}", seal(key, "demande", packet))))
            if data.get("v") != 1:
                raise Refused(tr("Mets EclaTV à jour sur les deux appareils."))
            return data["etat"], address
        except Refused as error:
            if getattr(error, "code", 0) not in (403, 404) or turn:
                raise
        except (Away, InvalidTag, ValueError):
            if turn:
                raise Away(tr("La télé ne répond pas. Ouvre EclaTV dessus, sur le même réseau.")) from None
        address = next((c["ip"] for c in search() if str(c.get("id")) == ident), "")
        if not address:
            raise Away(tr("La télé ne répond pas. Ouvre EclaTV dessus, sur le même réseau."))
    raise Away("")
