"""Objets simples partagés par toute l'application."""
from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import asdict, dataclass, field


MARKS = {c: None for c in range(0x1F000) if unicodedata.combining(chr(c))}      # accents isolés
MARKS[ord("ı")] = "i"             # le i sans point du turc


# « ᶠᴴᴰ », « ⁴ᴷ », « ʜᴅ » : les petites lettres qu'aiment les listes
SMALL = re.compile(r"[\u02b0-\u02ff\u1d2c-\u1d6a\u2c7c\u2c7d\u1d78\u1d9b-\u1dbf\u2070-\u209c\u00b2\u00b3\u00b9ʜᴅꜰꜱᴋᴜʀᴀᴡ]+")
CAPITALS = str.maketrans("ʜᴅꜰꜱᴋᴜʀᴀᴡ", "HDFSKURAW")


def plain(name: str) -> str:
    """« NETFLIX ⁴ᴷ ᴰⱽ » → « NETFLIX 4K DV »"""
    if name.isascii():
        return name
    return SMALL.sub(lambda m: " " + unicodedata.normalize("NFKC", m.group()).translate(CAPITALS) + " ", name)


def fold(text: str) -> str:
    """Minuscules sans accents, pour chercher « tele » et trouver « Télé »."""
    if text.isascii():
        return text.casefold()
    return unicodedata.normalize("NFKD", text).translate(MARKS).casefold()


@dataclass(slots=True)
class Channel:
    id: str            # stable d'une mise à jour à l'autre : sert aux favoris
    name: str
    url: str
    group: str = "Sans catégorie"
    logo: str = ""
    epg_id: str = ""
    user_agent: str = ""
    referrer: str = ""
    archive_days: float = 0        # jours de replay gardés par le fournisseur
    catchup: str = ""              # façon de demander le replay
    catchup_source: str = ""
    number: int = 0
    source_name: str = ""          # nom d'origine, si l'utilisateur a renommé la chaîne

    def to_dict(self) -> dict:     # « asdict » est dix fois plus lent, et il y a des dizaines de milliers de chaînes
        return {name: getattr(self, name) for name in self.__slots__}


@dataclass(slots=True)
class Source:
    name: str
    kind: str                      # "xtream", "m3u", "jellyfin" ou "stalker" (« username » est alors l'adresse MAC)
    url: str                       # serveur Xtream, lien M3U ou chemin de fichier
    username: str = ""
    password: str = ""
    allow_bad_certificate: bool = False
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    updated_at: float = 0.0
    expires_at: float = 0.0
    max_connections: int = 0       # ce que la source annonce
    allowed: int = 0               # ce qu'elle accepte vraiment, d'après l'utilisateur ; 0 : ce qu'elle annonce
    guide_url: str = ""            # guide choisi par l'utilisateur
    active: bool = False           # mélangée avec les autres sources actives
    guide_auto: str = ""           # guide annoncé par la liste M3U
    guide_at: float = 0.0
    timezone: str = ""             # fuseau du serveur, pour le replay Xtream
    utc_offset: int = 0
    vod_at: float = 0.0            # dernière lecture des films et séries
    schema: int = 0                # 2 : la liste contient les infos de replay

    def to_dict(self) -> dict:
        return asdict(self)
