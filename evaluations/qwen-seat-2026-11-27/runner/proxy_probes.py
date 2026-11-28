"""Direct Agent Proxy probes for COI-3809: context ceiling and streaming speed.

Usage:
  proxy_probes.py ctx OUT.jsonl SIZE_TOKENS [SIZE_TOKENS ...]
  proxy_probes.py speed OUT.jsonl LABEL N PREFIX_TOKENS (cold|warm)
"""

import json
import random
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

URL = "http://kai-server:8080/v1/chat/completions"
MODEL = "evaluation/qwen3-8-27b"
FILLER = "The quiet harbor kept its ledgers in amber ink, and every page was signed twice. "


def filler(tokens: int, seed: int) -> str:
    # ~17 tokens per FILLER sentence for Qwen's tokenizer; the response's prompt_tokens is the measured size.
    rnd = random.Random(seed)
    n = max(1, tokens // 17)
    return "".join(f"[{rnd.randint(1000, 9999)}] {FILLER}" for _ in range(n))


def post(body: dict, stream: bool, timeout: int = 900):
    req = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers={"content-type": "application/json"}
    )
    return urllib.request.urlopen(req, timeout=timeout)


def ctx(out: str, sizes: list[int]) -> None:
    for size in sizes:
        a, b = f"QX-{size % 9973:04d}-A", f"QX-{size % 7919:04d}-B"
        half = filler(size // 2, size)
        rest = filler(size // 2, size + 1)
        user = (
            f"Vault code one is {a}.\n{half}\nVault code two is {b}.\n{rest}\n"
            "Reply with exactly the two vault codes, separated by one space, and nothing else."
        )
        body = {
            "model": MODEL,
            "messages": [{"role": "user", "content": user}],
            "max_tokens": 4096,
            "temperature": 0,
        }
        t0 = time.monotonic()
        rec = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "target_tokens": size,
            "chars": len(user),
        }
        try:
            with post(body, False) as r:
                j = json.loads(r.read())
            msg = j["choices"][0]["message"]
            content = msg.get("content") or ""
            rec |= {
                "status": 200,
                "finish_reason": j["choices"][0].get("finish_reason"),
                "prompt_tokens": j.get("usage", {}).get("prompt_tokens"),
                "completion_tokens": j.get("usage", {}).get("completion_tokens"),
                "content": content[:300],
                "reasoning_chars": len(msg.get("reasoning_content") or ""),
                "has_a": a in content,
                "has_b": b in content,
            }
        except urllib.error.HTTPError as e:
            rec |= {"status": e.code, "error": e.read().decode(errors="replace")[:1500]}
        except Exception as e:  # transport failure is a result here, kept verbatim
            rec |= {"status": "exception", "error": repr(e)[:500]}
        rec["wall_s"] = round(time.monotonic() - t0, 2)
        print(json.dumps(rec), flush=True)
        with open(out, "a") as f:
            f.write(json.dumps(rec) + "\n")


def speed(out: str, label: str, n: int, prefix_tokens: int, mode: str) -> None:
    base = filler(prefix_tokens, 42)
    for i in range(n):
        nonce = (
            f"Session {random.randint(10**8, 10**9)}.\n" if mode == "cold" else "Session fixed.\n"
        )
        sys_msg = nonce + base
        body = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": "Write about 250 words describing a harbor at dawn."},
            ],
            "max_tokens": 2048,
            "temperature": 0,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        t0 = time.monotonic()
        first_any = first_content = last = None
        usage, finish, n_chunks = None, None, 0
        rec = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "label": label,
            "mode": mode,
            "i": i,
        }
        try:
            with post(body, True) as r:
                for raw in r:
                    line = raw.decode().strip()
                    if not line.startswith("data:") or line == "data: [DONE]":
                        continue
                    j = json.loads(line[5:])
                    if j.get("usage"):
                        usage = j["usage"]
                    for ch in j.get("choices") or []:
                        d = ch.get("delta") or {}
                        now = time.monotonic()
                        if d.get("content") or d.get("reasoning_content"):
                            n_chunks += 1
                            first_any = first_any or now
                            last = now
                            if d.get("content"):
                                first_content = first_content or now
                        finish = ch.get("finish_reason") or finish
            ct = (usage or {}).get("completion_tokens")
            rec |= {
                "ttft_any_s": round(first_any - t0, 2) if first_any else None,
                "ttft_content_s": round(first_content - t0, 2) if first_content else None,
                "total_s": round(time.monotonic() - t0, 2),
                "prompt_tokens": (usage or {}).get("prompt_tokens"),
                "completion_tokens": ct,
                "decode_tok_s": round(ct / (last - first_any), 1)
                if ct and last and first_any and last > first_any
                else None,
                "finish_reason": finish,
                "chunks": n_chunks,
            }
        except Exception as e:  # kept verbatim as a result
            rec |= {"error": repr(e)[:500]}
        print(json.dumps(rec), flush=True)
        with open(out, "a") as f:
            f.write(json.dumps(rec) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "ctx":
        ctx(sys.argv[2], [int(x) for x in sys.argv[3:]])
    else:
        speed(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6])
