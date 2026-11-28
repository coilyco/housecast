"""Count cl100k tokens on the exact COI-3809 ctx-probe prompts and pair them with Qwen's prompt_tokens."""

import json
import sys

import tiktoken

from proxy_probes import filler

enc = tiktoken.get_encoding("cl100k_base")
for path in sys.argv[1:]:
    for line in open(path):
        r = json.loads(line)
        size = r["target_tokens"]
        a, b = f"QX-{size % 9973:04d}-A", f"QX-{size % 7919:04d}-B"
        user = (
            f"Vault code one is {a}.\n{filler(size // 2, size)}\nVault code two is {b}.\n"
            f"{filler(size // 2, size + 1)}\n"
            "Reply with exactly the two vault codes, separated by one space, and nothing else."
        )
        assert len(user) == r["chars"], (size, len(user), r["chars"])
        cl = len(enc.encode(user))
        q = r.get("prompt_tokens")
        gate = "REFUSE" if cl > 47104 else "pass"
        print(
            f"target={size:6d} chars={r['chars']:7d} cl100k={cl:6d} qwen_prompt_tokens={q} intact={r.get('has_a') and r.get('has_b')} gate@47104={gate}"
        )
