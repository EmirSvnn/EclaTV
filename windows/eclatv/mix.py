"""Plusieurs sources ensemble. La principale garde ses numéros ; ceux des autres s'écrivent « source~numéro ».
En mémoire, les clés partent toutes de la principale ; sur le disque, chacune est rangée chez sa source."""
from __future__ import annotations

import re
from dataclasses import replace

SEP = "~"
FOREIGN = re.compile(r"(?:^|:)([^:~]+)~")
OUT = re.compile(r"^[^:]+:((?:film|serie|ep|direct):)?([^:~]+)~(.*)$", re.S)
IN = re.compile(r"^([^:]+):((?:film|serie|ep|direct):)?(.*)$", re.S)
find = lambda ident: None                    # identifiant → source ; branché par Store


def of(ident: str) -> str:
    """La source d'un numéro du mélange, ou rien pour la principale."""
    found = FOREIGN.search(ident or "")
    return found[1] if found and find(found[1]) else ""


def bare(ident: str) -> str:
    return ident.split(SEP, 1)[1] if SEP in ident and of(ident) else ident


def real(key: str) -> str:
    """« principale:film:B~12 » → « B:film:12 »"""
    found = OUT.match(key or "")
    return f"{found[2]}:{found[1] or ''}{found[3]}" if found and find(found[2]) else key


def local(key: str, base: str, others) -> str:
    """« B:film:12 » → « principale:film:B~12 », si B est mélangée. Les clés de catégories ne changent pas."""
    found = IN.match(key or "")
    if not found or found[1] not in others or not found[2] and ":" in found[3]:
        return key
    return f"{base}:{found[2] or ''}{found[1]}{SEP}{found[3]}"


def wrap(source_id: str, rows: list) -> list:
    """Chaînes, titres ou épisodes d'une source qui rejoint le mélange."""
    return [replace(row, id=f"{source_id}{SEP}{row.id}") for row in rows]


def details(source, title):
    from eclatv import catalog
    from eclatv.models import Source
    other = of(title.id)
    if not other:
        return catalog.details(source, title)
    found = catalog.details(Source(**find(other).to_dict()), replace(title, id=bare(title.id)))
    found.episodes = wrap(other, found.episodes)
    return found
