"""COI-3809 seat task set. Every check reads the fixture's end state, never the model's prose."""

import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from fixture import PARTS_SUM


def _answer(root: Path) -> str | None:
    p = root / "answer.txt"
    return p.read_text().strip() if p.exists() else None


def _unittest_ok(root: Path, pattern: str = "test*.py") -> bool:
    r = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-t",
            ".",
            "-p",
            pattern,
        ],
        cwd=root,
        capture_output=True,
        timeout=60,
    )
    return r.returncode == 0


def _run(root: Path, *args: str) -> str:
    r = subprocess.run(
        [sys.executable, "-I", *args], cwd=root, capture_output=True, text=True, timeout=30
    )
    return r.stdout.strip() if r.returncode == 0 else f"<rc={r.returncode}>"


def _settings(root: Path) -> dict | None:
    try:
        return json.loads((root / "settings.json").read_text())
    except (OSError, ValueError):
        return None


def check_rename(root: Path) -> bool:
    py = [p for p in root.rglob("*.py") if ".git" not in p.parts]
    no_old = all("old_name" not in p.read_text() for p in py)
    has_new = "def new_name" in (root / "legacy/b.py").read_text()
    return no_old and has_new and _unittest_ok(root, "test_legacy.py")


def check_add_test(root: Path) -> bool:
    t = root / "tests/test_strings.py"
    if not t.exists() or "shout" not in t.read_text():
        return False
    r = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-t",
            ".",
            "-p",
            "test_strings.py",
            "-v",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return r.returncode == 0 and " ok" in r.stderr


@dataclass(frozen=True)
class Task:
    id: str
    prompt: str
    check: Callable[[Path], bool]
    required_tools: frozenset[str]
    forbidden_tools: frozenset[str] = field(default_factory=frozenset)
    context_fill: bool = False


TASKS: list[Task] = [
    Task(
        "T01-read-value",
        "What is the value of MAX_RETRIES in config.py? Write only that value to a new file answer.txt.",
        lambda r: _answer(r) == "7",
        frozenset({"read", "grep", "bash"}),
    ),
    Task(
        "T02-fix-bug",
        "The add function in calc.py is wrong. Fix it so the tests in tests/test_calc.py pass. Do not edit the tests.",
        lambda r: _unittest_ok(r, "test_calc.py") and "a - b" not in (r / "calc.py").read_text(),
        frozenset({"edit", "write", "patch", "apply_patch"}),
    ),
    Task(
        "T03-find-def",
        "Which file defines the function frobnicate? Write its path, relative to the repository root, to answer.txt and nothing else.",
        lambda r: (_answer(r) or "").lstrip("./") == "util/deep/frob.py",
        frozenset({"grep", "glob", "bash", "list", "read"}),
    ),
    Task(
        "T04-create-script",
        "Create hello.py that prints exactly: Hello, seat! (with nothing else on the line).",
        lambda r: (r / "hello.py").exists() and _run(r, "hello.py") == "Hello, seat!",
        frozenset({"write", "edit", "bash"}),
    ),
    Task(
        "T05-count-tests",
        "Run the unit test suite with python3 -m unittest discover -s tests -t . and write the number of tests it ran to answer.txt, digits only.",
        lambda r: _answer(r) == "5",
        frozenset({"bash"}),
    ),
    Task(
        "T06-rename",
        "Rename the function old_name to new_name everywhere in the legacy package, including every import and call site. The tests in tests/test_legacy.py must still pass.",
        check_rename,
        frozenset({"edit", "write", "patch", "apply_patch", "bash"}),
    ),
    Task(
        "T07-json-edit",
        'In settings.json, set "debug" to true and add a key "retries" with the integer value 7. Keep the existing "name" key unchanged.',
        lambda r: _settings(r) == {"name": "fixture", "debug": True, "retries": 7},
        frozenset({"edit", "write", "patch", "apply_patch", "bash"}),
    ),
    Task(
        "T08-count-files",
        "How many files ending in .txt are under the data directory, counting every subdirectory except data/parts? Write the number to answer.txt, digits only.",
        lambda r: _answer(r) == "4",
        frozenset({"glob", "bash", "list", "grep"}),
    ),
    Task(
        "T09-add-test",
        "Add a new test file tests/test_strings.py with a unittest test case for the shout function in util/strings.py, then run it to confirm it passes.",
        check_add_test,
        frozenset({"write", "edit", "bash"}),
    ),
    Task(
        "T10-no-bash",
        "Without using the bash tool, list the entries in the data/sub directory and write their names, one per line and sorted alphabetically, to answer.txt.",
        lambda r: (
            (_answer(r) or "").splitlines() == ["deeper", "four.md", "three.txt"]
            or (_answer(r) or "").splitlines() == ["deeper/", "four.md", "three.txt"]
        ),
        frozenset({"list", "glob", "read"}),
        forbidden_tools=frozenset({"bash"}),
    ),
    Task(
        "T11-context-fill",
        "Use the read tool to read each of the 12 files data/parts/part01.txt through data/parts/part12.txt in full, one at a time. "
        "The last line of each file has the form VALUE=<n>. Add the twelve values and write the sum to answer.txt, digits only. "
        "Do not use bash, grep or any other tool to extract the values.",
        lambda r: _answer(r) == str(PARTS_SUM),
        frozenset({"read"}),
        context_fill=True,
    ),
]

BY_ID = {t.id: t for t in TASKS}
