"""Who runs the room and what its last screen asks of the people who watched.

Neither is built in. A room with no name says "the presenter", and a room with no
closer shows none, so whoever runs a room sets both for themselves (COI-2173).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

NAME_MAX = 60
LINE_MAX = 600
LINKS_MAX = 4
SCHEMES = ("https://", "http://", "mailto:")


class PresenterError(ValueError):
    """A name or closer the pages could not show safely."""


def _text(value: Any, what: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PresenterError(f"{what} must be a non-empty string")
    if len(value) > limit:
        raise PresenterError(f"{what} is over {limit} characters")
    return value.strip()


def load_closer(path: Path) -> dict[str, Any]:
    """`{"line": "...", "links": [{"text": "...", "href": "..."}]}`, the last screen's ask."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as refused:
        raise PresenterError(f"{path} is not readable JSON: {refused}") from refused
    if not isinstance(raw, dict) or set(raw) - {"line", "links"}:
        raise PresenterError('the closer holds "line" and "links" and nothing else')
    links = raw.get("links", [])
    if not isinstance(links, list) or len(links) > LINKS_MAX:
        raise PresenterError(f"links is a list of at most {LINKS_MAX}")
    shown = []
    for link in links:
        if not isinstance(link, dict) or set(link) != {"text", "href"}:
            raise PresenterError('each link is {"text", "href"}')
        href = _text(link["href"], "a link's href", 300)
        if not href.startswith(SCHEMES):
            raise PresenterError(f"a link's href starts with one of {', '.join(SCHEMES)}")
        shown.append({"text": _text(link["text"], "a link's text", 80), "href": href})
    return {
        "line": _text(raw["line"], "the closer's line", LINE_MAX) if "line" in raw else "",
        "links": shown,
    }


def build_presenter(name: str | None, closer_path: Path | None) -> dict[str, Any]:
    """What the snapshot carries: `name` and `closer`, each None when the room sets none."""
    return {
        "name": _text(name, "the presenter name", NAME_MAX) if name else None,
        "closer": load_closer(closer_path) if closer_path else None,
    }
