"""Des noms de chaînes et de catégories plus propres, sans les décorations des fournisseurs."""
from __future__ import annotations

import re

from eclatv.models import plain

DECOR = re.compile("[\u2190-\u21ff\u2300-\u23ff\u2500-\u27bf\u2900-\u297f\u2b00-\u2bff\ufe0f\u200d\U0001f300-\U0001f9ff]")
CODES = set("FR VF FRA TR TUR TURK DE GER DEU UK GB US USA EN ENG BE BEL CH SUI CA CAN QC ES ESP SPA IT ITA PT POR BR BRA NL HOL AR ARA ARB MENA "
            "MA MAR DZ ALG TN TUN PL POL RO ROM AZ AZE AL ALB RU RUS GR GRE SE NO DK FI IN JP KR LAT MULTI".split())
BEFORE = re.compile(r"^[\s|\[(]*([A-Z]{2,5})\s*(?:[|:\])»]+\s*|\s[-–]\s+)(?=\S)")
GROUP = re.compile(r"^[\s|\[(]*([A-Z]{2,5})\s*[|:\])»]+\s*(?=\S)")
EDGES = re.compile(r"^[\s|:.\-–]+|[\s|:\-–]+$")


def _bare(name: str) -> str:
    return " ".join(re.sub(r"([#*=_~+|-])\1+", " ", DECOR.sub(" ", plain(name))).split())


def _enough(name: str, before: str) -> str:
    return name if sum(c.isalnum() for c in name) >= 2 else before.strip()


def clean_channel(name: str) -> str:
    """« |FR| ★ TF1 HD ★ » → « TF1 HD »"""
    text = _bare(name)
    for _ in range(2):
        found = BEFORE.match(text)
        if not found or found.group(1) not in CODES:
            break
        text = text[found.end():]
    return _enough(EDGES.sub("", text), name)


def clean_group(name: str) -> str:
    """« |FR| SPORT ★ » → « FR · SPORT » : le pays distingue deux catégories, il reste."""
    text = GROUP.sub(lambda m: f"{m.group(1)} · " if m.group(1) in CODES else m.group(), _bare(name))
    return _enough(EDGES.sub("", text), name)
