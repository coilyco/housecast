"""Speed table for COI-3809 from proxy_probes.py speed output. Arithmetic only.

Warm TTFT skips call 0, which primes the prefix cache, unless it is the only call.
"""

import json
import statistics as st
import sys

rows = [json.loads(line) for path in sys.argv[1:] for line in open(path) if line.strip()]
groups: dict[tuple[str, str], list[dict]] = {}
for r in rows:
    groups.setdefault((r["label"], r["mode"]), []).append(r)
for (label, mode), rs in groups.items():
    tt = [r["ttft_any_s"] for r in rs if not (mode == "warm" and r["i"] == 0)] or [
        r["ttft_any_s"] for r in rs
    ]
    dec = [r["decode_tok_s"] for r in rs]
    print(
        f"{label:12s} {mode:5s} n={len(rs)} prompt={rs[0]['prompt_tokens']:6d} "
        f"ttft_med={st.median(tt):6.2f}s ttft_range={min(tt)}-{max(tt)} "
        f"decode_med={st.median(dec):5.1f} range={min(dec)}-{max(dec)} "
        f"finish={sorted({r['finish_reason'] for r in rs})}"
    )
