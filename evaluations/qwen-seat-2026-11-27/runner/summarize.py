"""Aggregate COI-3809 results.jsonl files into the measured table. Arithmetic only."""

import json
import re
import statistics
import sys
from collections import defaultdict

MALFORMED = re.compile(
    r"invalid|schema|unknown tool|not a valid|expected .* received|required|zod|unavailable tool",
    re.I,
)


def load(paths: list[str]) -> list[dict]:
    rows = []
    for p in paths:
        with open(p) as f:
            rows += [json.loads(line) for line in f if line.strip()]
    return rows


def table(rows: list[dict]) -> None:
    by = defaultdict(list)
    for r in rows:
        by[(r["arm"], r["task"].startswith("T11"))].append(r)
    for (arm, fill), rs in sorted(by.items()):
        calls = [t for r in rs for t in r["tool_calls"]]
        errs = [t for t in calls if t["status"] == "error"]
        malformed = [t for t in errs if MALFORMED.search(t["error"])]
        length = [r for r in rs if "length" in r["finish_reasons"]]
        toks = [r["output_tokens"] for r in rs]
        walls = [r["wall_s"] for r in rs]
        print(f"## arm={arm} {'T11 context-fill' if fill else 'T01-T10'} n={len(rs)}")
        print(f"completed            {sum(r['passed'] for r in rs)}/{len(rs)}")
        print(f"timeouts             {sum(r['rc'] == 'timeout' for r in rs)}")
        print(f"nonzero rc           {sum(r['rc'] not in (0, 'timeout') for r in rs)}")
        print(f"harness error events {sum(bool(r['errors']) for r in rs)}")
        print(f"tool calls           {len(calls)}  error {len(errs)}  malformed {len(malformed)}")
        if calls:
            print(f"well-formed share    {(len(calls) - len(malformed)) / len(calls):.3f}")
        print(f"markup leak runs     {sum(r['markup_in_text'] for r in rs)}")
        print(f"used required tool   {sum(r['used_required_tool'] for r in rs)}/{len(rs)}")
        print(f"used forbidden tool  {sum(r['used_forbidden_tool'] for r in rs)}")
        print(f"finish=length runs   {len(length)}/{len(rs)}")
        print(
            f"last finish          {dict(sorted(defaultdict(int, {k: sum(r['last_finish'] == k for r in rs) for k in {r['last_finish'] for r in rs}}).items(), key=str))}"
        )
        print(
            f"output tok/task      median {statistics.median(toks)}  mean {statistics.mean(toks):.0f}  max {max(toks)}"
        )
        print(f"max input tokens     {max(r['max_input_tokens'] for r in rs)}")
        print(f"wall s/task          median {statistics.median(walls)}  max {max(walls)}")
        per = defaultdict(list)
        for r in rs:
            per[r["task"]].append(r["passed"])
        print(
            "per task             "
            + "  ".join(f"{k[:3]} {sum(v)}/{len(v)}" for k, v in sorted(per.items()))
        )
        for t in errs:
            print(f"  tool error: {t['tool']}: {t['error'][:160]!r}")
        print()


if __name__ == "__main__":
    table(load(sys.argv[1:]))
