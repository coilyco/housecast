"""The presenter name and closer a room sets for itself (COI-2173)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from housecast.room.presenter import PresenterError, build_presenter, load_closer
from housecast.room.store import Room


def closer_file(tmp_path: Path, body: object) -> Path:
    path = tmp_path / "closer.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def test_a_room_that_sets_nothing_names_nobody_and_shows_no_closer() -> None:
    assert build_presenter(None, None) == {"name": None, "closer": None}
    snap = Room(subjects=[]).snapshot("attendee")
    assert snap["presenter"] == {"name": None, "closer": None}


def test_the_name_and_closer_reach_every_view(tmp_path: Path) -> None:
    path = closer_file(
        tmp_path,
        {
            "line": "Write to us.",
            "links": [{"text": "us@example.test", "href": "mailto:us@example.test"}],
        },
    )
    room = Room(subjects=[], presenter=build_presenter("Ada", path))
    for view in ("attendee", "presenter", "screen"):
        shown = room.snapshot(view)["presenter"]
        assert shown["name"] == "Ada"
        assert shown["closer"] == {
            "line": "Write to us.",
            "links": [{"text": "us@example.test", "href": "mailto:us@example.test"}],
        }


@pytest.mark.parametrize(
    "body",
    [
        {"line": "x", "links": [{"text": "t", "href": "javascript:alert(1)"}]},
        {"line": "x", "links": [{"text": "t", "href": "data:text/html,x"}]},
        {"line": "x", "links": [{"text": "t"}]},
        {"line": "x", "links": [{"text": "t", "href": "https://a.test"}] * 5},
        {"line": "", "links": []},
        {"line": "x" * 601},
        {"line": "x", "extra": 1},
        ["not", "an", "object"],
    ],
)
def test_a_closer_the_pages_could_not_show_safely_is_refused(tmp_path: Path, body: object) -> None:
    with pytest.raises(PresenterError):
        load_closer(closer_file(tmp_path, body))


def test_an_unreadable_closer_file_is_refused(tmp_path: Path) -> None:
    broken = tmp_path / "closer.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(PresenterError):
        load_closer(broken)
    with pytest.raises(PresenterError):
        build_presenter("x" * 61, None)
