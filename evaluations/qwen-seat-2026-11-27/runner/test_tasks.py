"""Negative and positive controls for every COI-3809 check."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from fixture import PARTS_SUM, build  # noqa: E402
from tasks import BY_ID, TASKS  # noqa: E402


def solve(tid: str, r: Path) -> None:
    a = r / "answer.txt"
    if tid == "T01-read-value":
        a.write_text("7\n")
    elif tid == "T02-fix-bug":
        (r / "calc.py").write_text((r / "calc.py").read_text().replace("a - b", "a + b"))
    elif tid == "T03-find-def":
        a.write_text("util/deep/frob.py\n")
    elif tid == "T04-create-script":
        (r / "hello.py").write_text('print("Hello, seat!")\n')
    elif tid == "T05-count-tests":
        a.write_text("5")
    elif tid == "T06-rename":
        for p in (r / "legacy").glob("*.py"):
            p.write_text(p.read_text().replace("old_name", "new_name"))
    elif tid == "T07-json-edit":
        (r / "settings.json").write_text(
            json.dumps({"name": "fixture", "debug": True, "retries": 7})
        )
    elif tid == "T08-count-files":
        a.write_text("4")
    elif tid == "T09-add-test":
        (r / "tests/test_strings.py").write_text(
            "import unittest\nfrom util.strings import shout\n\n\n"
            "class S(unittest.TestCase):\n    def test_shout(self):\n        self.assertEqual(shout('a'), 'A')\n"
        )
    elif tid == "T10-no-bash":
        a.write_text("deeper\nfour.md\nthree.txt\n")
    elif tid == "T11-context-fill":
        a.write_text(str(PARTS_SUM))


@pytest.mark.parametrize("tid", [t.id for t in TASKS])
def test_check_fails_untouched(tid: str, tmp_path: Path) -> None:
    build(tmp_path)
    assert BY_ID[tid].check(tmp_path) is False


@pytest.mark.parametrize("tid", [t.id for t in TASKS])
def test_check_passes_solved(tid: str, tmp_path: Path) -> None:
    build(tmp_path)
    solve(tid, tmp_path)
    assert BY_ID[tid].check(tmp_path) is True


def test_wrong_answer_fails(tmp_path: Path) -> None:
    build(tmp_path)
    (tmp_path / "answer.txt").write_text("8")
    assert BY_ID["T01-read-value"].check(tmp_path) is False
    (tmp_path / "answer.txt").write_text(str(PARTS_SUM + 1))
    assert BY_ID["T11-context-fill"].check(tmp_path) is False
