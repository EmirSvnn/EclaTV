"""Langues de l'application. Le français est dans le code ; les autres dans « langues »."""
from __future__ import annotations

import json
from pathlib import Path

LANGUAGES = ("fr", "en", "tr")
CODES = {"fr": "fr-FR", "en": "en-US", "tr": "tr-TR"}         # pour TMDB
language = "fr"
_table: dict[str, str] = {}


def use(wanted: str) -> None:
    """À appeler avant de charger les écrans. « auto » : la langue de Windows, ou l'anglais si elle manque."""
    global language, _table
    if wanted not in LANGUAGES:
        from PySide6.QtCore import QLocale
        found = (QLocale.system().uiLanguages() or [QLocale.system().name()])[0][:2].lower()
        wanted = found if found in LANGUAGES else "en"
    language, _table = wanted, {}
    if wanted != "fr":
        file = Path(__file__).parent / "langues" / f"{wanted}.json"
        try:
            _table = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            language = "fr"


def tr(text: str, place: str = "") -> str:
    """« place » sépare deux sens d'un même mot."""
    return _table.get(f"{text}§{place}") or _table.get(text, text)


def comma() -> str:
    """Ce qui sépare les décimales."""
    return "." if language == "en" else ","


def colon() -> str:
    return " : " if language == "fr" else ": "
