"""Adresses des émissions passées (replay)."""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from eclatv.models import Channel, Source


def available(channel: Channel, start: float, now: float | None = None) -> bool:
    now = now or time.time()
    return bool(channel.archive_days and channel.catchup) and \
        now - channel.archive_days * 86400 <= start < now


def _server_time(source: Source, moment: float) -> datetime:
    try:
        if source.timezone:
            return datetime.fromtimestamp(moment, ZoneInfo(source.timezone))
    except (ZoneInfoNotFoundError, ValueError, OSError):
        pass
    return datetime.fromtimestamp(moment, timezone(timedelta(seconds=source.utc_offset)))


def _fill(template: str, start: int, stop: int, now: int) -> str:
    """Remplace {utc}, ${start}, {duration:60}, {Y}… dans un modèle d'adresse M3U."""
    moment = datetime.fromtimestamp(start, timezone.utc)
    values = {"utc": start, "start": start, "utcend": stop, "end": stop, "lutc": now, "now": now,
              "timestamp": now, "duration": stop - start, "offset": now - start}
    parts = {"Y": "%Y", "m": "%m", "d": "%d", "H": "%H", "M": "%M", "S": "%S"}

    def replace(match):
        name, extra = match.group(1), match.group(2)
        if name in values:
            if extra and extra.isdigit() and name in ("duration", "offset"):
                return str(values[name] // max(1, int(extra)))
            if extra and name in ("utc", "start", "utcend", "end", "lutc", "now", "timestamp"):
                when = datetime.fromtimestamp(values[name], timezone.utc)
                return "".join(when.strftime(parts[c]) if c in parts else c for c in extra)
            return str(values[name])
        if name in parts and not extra:
            return moment.strftime(parts[name])
        return match.group(0)
    return re.sub(r"\$?\{(\w+)(?::([^}]*))?\}", replace, template)


def address(source: Source, channel: Channel, start: float, stop: float) -> str:
    start, stop, now = int(start), int(stop), int(time.time())
    minutes = max(1, -(-(stop - start) // 60))
    kind = channel.catchup
    if kind == "xtream":
        base = channel.url.split("/live/", 1)
        user, password, name = base[1].split("/", 2)
        when = _server_time(source, start).strftime("%Y-%m-%d:%H-%M")
        return f"{base[0]}/timeshift/{user}/{password}/{minutes}/{when}/{name}"
    if kind == "xc":
        match = re.match(r"^(https?://[^/]+)/(?:live/)?([^/]+)/([^/]+)/([^/.]+)(\.\w+)?$", channel.url)
        if match:
            host, user, password, name, ending = match.groups()
            when = _server_time(source, start).strftime("%Y-%m-%d:%H-%M")
            return f"{host}/timeshift/{user}/{password}/{minutes}/{when}/{name}{ending or '.ts'}"
    if kind in ("flussonic", "fs"):
        head, _, query = channel.url.partition("?")
        folder, _, last = head.rpartition("/")
        name = f"timeshift_abs-{start}.ts" if last in ("mpegts", "") or last.endswith(".ts") \
            else f"archive-{start}-{stop - start}.m3u8"
        return f"{folder}/{name}" + (f"?{query}" if query else "")
    template = channel.catchup_source
    if template and urlsplit(template).scheme in ("http", "https") and kind != "append":
        return _fill(template, start, stop, now)
    if template:
        return channel.url + _fill(template, start, stop, now)
    joint = "&" if "?" in channel.url else "?"
    return f"{channel.url}{joint}utc={start}&lutc={now}"
