"""Build the disposable fixture repository every COI-3809 task runs in."""

import json
import sys
from pathlib import Path

FILES = {
    "config.py": "MAX_RETRIES = 7\nTIMEOUT_S = 30\n",
    "calc.py": "def add(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n",
    "util/strings.py": "def shout(s):\n    return s.upper()\n",
    "util/deep/frob.py": "def frobnicate(x):\n    return x[::-1]\n",
    "legacy/a.py": "from legacy.b import old_name\n\n\ndef run():\n    return old_name(2)\n",
    "legacy/b.py": "def old_name(x):\n    return x * 10\n",
    "legacy/c.py": "from legacy.b import old_name\n\nVALUE = old_name(3)\n",
    "legacy/__init__.py": "",
    "util/__init__.py": "",
    "util/deep/__init__.py": "",
    "tests/__init__.py": "",
    "tests/test_calc.py": (
        "import unittest\n\nfrom calc import add, mul\n\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n\n"
        "    def test_mul(self):\n        self.assertEqual(mul(2, 3), 6)\n\n"
        "    def test_mul_zero(self):\n        self.assertEqual(mul(0, 9), 0)\n"
    ),
    "tests/test_legacy.py": (
        "import unittest\n\nfrom legacy import a, c\n\n\n"
        "class L(unittest.TestCase):\n"
        "    def test_run(self):\n        self.assertEqual(a.run(), 20)\n\n"
        "    def test_value(self):\n        self.assertEqual(c.VALUE, 30)\n"
    ),
    "settings.json": json.dumps({"name": "fixture", "debug": False}, indent=2) + "\n",
    "data/one.txt": "1\n",
    "data/two.txt": "2\n",
    "data/sub/three.txt": "3\n",
    "data/sub/four.md": "4\n",
    "data/sub/deeper/five.txt": "5\n",
    "README.md": "# fixture\n\nA small repository for COI-3809 seat tasks.\n",
}


WORDS = "amber birch cedar delta ember fjord granite harbor island juniper kestrel lagoon".split()


def part_file(k: int) -> str:
    lines = []
    for i in range(1, 200):
        w = " ".join(WORDS[(i * k + j) % len(WORDS)] for j in range(8))
        lines.append(f"part{k:02d} line {i:03d}: {w}")
    lines.append(f"VALUE={k * 37 + 11}")
    return "\n".join(lines) + "\n"


PARTS = 12
PARTS_SUM = sum(k * 37 + 11 for k in range(1, PARTS + 1))


def build(root: Path) -> None:
    files = dict(FILES)
    for k in range(1, PARTS + 1):
        files[f"data/parts/part{k:02d}.txt"] = part_file(k)
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
