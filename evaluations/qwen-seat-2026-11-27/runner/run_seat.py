"""Run the COI-3809 task set through opencode against one Agent Proxy route.

Usage: run_seat.py OUT_DIR ARM REPS [TASK_ID ...]
ARM is `default` (route as served) or `nothink` (task text ends with the Qwen
soft switch `/no_think`). Each run gets a fresh fixture and its raw event stream.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from fixture import build
from tasks import BY_ID, TASKS

MODEL = "agent-proxy/evaluation/qwen3-8-27b"
OPENCODE = shutil.which("opencode", path="/opt/homebrew/bin") or "opencode"
TIMEOUT_S = int(os.environ.get("SEAT_TIMEOUT_S", "600"))
CONFIG = Path(__file__).with_name("opencode-qwen.json")
CONFIG_OFF = Path(__file__).with_name("opencode-qwen-off.json")


def summarize_events(lines: list[str]) -> dict:
    steps, tools, texts, errors = [], [], [], []
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        part = ev.get("part") or {}
        if ev.get("type") == "step_finish":
            steps.append({"reason": part.get("reason"), "tokens": part.get("tokens")})
        elif ev.get("type") == "tool_use":
            st = part.get("state") or {}
            tools.append(
                {
                    "tool": part.get("tool"),
                    "status": st.get("status"),
                    "error": (st.get("error") or "")[:300],
                }
            )
        elif ev.get("type") == "text":
            texts.append(part.get("text") or "")
        elif ev.get("type") == "error":
            errors.append(json.dumps(ev.get("error") or ev)[:500])
    out_tokens = sum((s["tokens"] or {}).get("output", 0) for s in steps)
    max_input = max([(s["tokens"] or {}).get("input", 0) for s in steps] or [0])
    joined = "\n".join(texts)
    return {
        "steps": len(steps),
        "finish_reasons": [s["reason"] for s in steps],
        "last_finish": steps[-1]["reason"] if steps else None,
        "output_tokens": out_tokens,
        "max_input_tokens": max_input,
        "tool_calls": tools,
        "errors": errors,
        "markup_in_text": any(
            m in joined for m in ("<tool_call>", "</tool_call>", '{"name":', "<function=")
        ),
    }


def run_one(out: Path, arm: str, task_id: str, rep: int) -> dict:
    task = BY_ID[task_id]
    tag = f"{arm}-{task_id}-r{rep}"
    work = out / "work" / tag
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    build(work)
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    }
    env |= {"GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"}
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-qm", "fixture"]):
        subprocess.run(cmd, cwd=work, check=True, env=env)
    prompt = task.prompt + (" /no_think" if arm == "nothink" else "")
    env["OPENCODE_CONFIG"] = str(CONFIG_OFF if arm == "off" else CONFIG)
    env["PWD"] = str(work)
    start = time.monotonic()
    started = datetime.now(UTC).isoformat(timespec="seconds")
    with (
        open(out / "raw" / f"{tag}.jsonl", "w") as ev,
        open(out / "raw" / f"{tag}.stderr", "w") as er,
    ):
        try:
            p = subprocess.run(
                [OPENCODE, "run", "--format", "json", "--dir", str(work), "-m", MODEL, prompt],
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=ev,
                stderr=er,
                timeout=TIMEOUT_S,
            )
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    wall = round(time.monotonic() - start, 1)
    lines = (out / "raw" / f"{tag}.jsonl").read_text().splitlines()
    try:
        passed = bool(task.check(work))
    except Exception as e:  # a check that raises is a failed end state, recorded verbatim
        passed = False
        print(f"check raised on {tag}: {e!r}", file=sys.stderr)
    rec = {
        "arm": arm,
        "task": task_id,
        "rep": rep,
        "started": started,
        "wall_s": wall,
        "rc": rc,
        "passed": passed,
        **summarize_events(lines),
    }
    used = {t["tool"] for t in rec["tool_calls"]}
    rec["used_required_tool"] = bool(used & task.required_tools)
    rec["used_forbidden_tool"] = bool(used & task.forbidden_tools)
    return rec


def main() -> None:
    out, arm, reps = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    ids = sys.argv[4:] or [t.id for t in TASKS if not t.context_fill]
    (out / "raw").mkdir(parents=True, exist_ok=True)
    with open(out / "results.jsonl", "a") as res:
        for rep in range(1, reps + 1):
            for tid in ids:
                rec = run_one(out, arm, tid, rep)
                res.write(json.dumps(rec) + "\n")
                res.flush()
                print(
                    f"{rec['started']} {arm} {tid} r{rep} pass={rec['passed']} rc={rec['rc']} "
                    f"wall={rec['wall_s']}s steps={rec['steps']} last={rec['last_finish']} "
                    f"tools={len(rec['tool_calls'])} err={sum(t['status'] == 'error' for t in rec['tool_calls'])}",
                    flush=True,
                )


if __name__ == "__main__":
    main()
