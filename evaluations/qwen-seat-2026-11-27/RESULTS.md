# COI-3809 results: Qwen3.8-27B as a seat model

Scientist Eager Frog, 2026-11-28, runs from 01:19Z to 03:35Z. Every number here is
MEASURED, and each one is regenerated from `results/` by the command named
beside it. Chain: opencode 1.19.0, Agent Proxy `evaluation/qwen3-8-27b`,
LiteLLM, Ollama 0.34.1 on kai-tower-3026, qwen3.8:27b Q4_K_M, `num_ctx` 48,128.
No model graded anything. Every check reads the fixture's end state. This file
reports measurements and makes no recommendation.

## Headline

* opencode's own prompt and tool schemas: **21,099 input tokens** on a one-word
  turn (`results/preflight/pilot3-events.jsonl`), which is 43.8% of the 48,128 window.
* Reasoning off is reachable only since agent-proxy `886918f` (COI-3817, live
  about 01:44Z). The default arm ran on the pod from before. Requests without the
  field behaved the same on both pods (`results/postrollout/`).

## Seat tasks T01 to T10, 3 runs each (`runner/summarize.py results/<arm>/results.jsonl`)

| arm | completed | tool calls | malformed | tool errors | finish=length | output tok/task median (mean) | wall s median |
|---|---|---|---|---|---|---|---|
| default (reasoning on) | 30/30 | 158 | 0 | 1 | 0/30 | 628.5 (1093) | 33.3 |
| nothink (`/no_think` in task text) | 30/30 | 139 | 0 | 0 | 0/30 | 494 (878) | 30.2 |
| off (`reasoning_effort: none`) | 29/30 | 135 | 0 | 0 | 0/30 | 271 (530) | 27.1 |

* Token deltas against default: nothink −21.4% median and −19.7% mean. Off −56.9% median and −51.5% mean.
* The one tool error (default T06 r3): a `read` of a path the model made up, an execution error, not malformed.
* The one failure (off T10 r3): the model listed `data/sub` with `glob`, which returns files only, so the `deeper` directory was missing from the answer.
* Markup leak: 1 default run (T07 r3) matched the detector. It is a false positive, because the reply quoted settings.json's JSON. 0 real leaks.
* Every run used a required tool (90/90), and no T10 run used bash.

## T11 context-fill, 3 runs each (`runner/summarize.py results/t11/results-*.jsonl`)

| arm | completed | peak input tokens | requests under 5,000 input (compactions) per run | wall s median |
|---|---|---|---|---|
| default | 3/3 | 36,602 | 3, 6, 1 | 142.0 |
| nothink | 3/3 | 33,079 | 2, 6, 2 | 203.5 |
| off | 2/3 | 36,801 | 6, 2, 8 | 226.1 |

* opencode never sent a request above 36,801 tokens. It compacted, and the model then re-read files from `offset` 190 or 195 (the tails) instead of in full.
* The off r3 failure: all 12 values were extracted correctly, but the model wrote the sum as 2618. The true sum is 3018 (`python3`, in the run log). Its closing text says it "read all 12 files in full", while the event log shows 10 tail reads at an offset.
* The compaction point depends on my config's output limit of 16,384. INFERENCE: it sits between 31,744 (context minus output) and the 36,801 peak observed.

## Context ceiling through the chain (`results/probes/ctx*.jsonl`)

| prompt tokens sent (as reported) | status | finish | both needles back |
|---|---|---|---|
| 11,337 to 45,225 (5 sizes) | 200 | stop | yes |
| 45,993 / 46,761 / 47,289 / 47,769 | 200 | stop | yes |
| 48,105 | 200 | length | no (the prompt fit, with no room to answer) |
| every larger prompt (target 34,317 to 64,000, 9 sizes) | 200 | length | no. `prompt_tokens` is exactly 24,066 each time |

* The usable edge is between 47,769 and 48,105 prompt tokens.
* Past it, the chain never returns an error. It processes a fixed 24,066 tokens (48,128 / 2 + 2) and answers wrong, and `finish_reason=length` is the only signal. INFERENCE: that is Ollama's overflow truncation, with the proxy marking it as length. Which layer cuts is not settled.

## Speed (`runner/speed_summary.py results/probes/speed*.jsonl`)

| condition | prompt tokens | TTFT median | decode tok/s median (range) |
|---|---|---|---|
| idle, cold prefix (n=5) | 29,681 | 23.59 s | 49.2 (45.9 to 53.7) |
| idle, warm prefix (n=5) | 29,672 | 0.30 s | 50.3 (49.8 to 50.6) |
| idle, warm (n=5) | 11,312 | 0.18 s | 55.8 (55.8 to 56.2) |
| idle, warm (n=5) | 512 | 0.12 s | 57.5 (57.3 to 57.9) |
| held, cold (n=5) | 29,681 | 23.49 s | 48.9 (47.5 to 51.1) |
| held, warm (n=5) | 29,672 | 0.32 s | 50.3 (49.9 to 50.7) |
| held, warm (n=5) | 512 | 0.12 s | 57.2 (56.9 to 57.6) |
| reload onto the hold (n=1) | 512 | 5.82 s | 58.1 |
| drift control after a clean reload (n=6) | 512 | 0.12 s | 57.8 (57.5 to 58.1) |

* **The held arm is not a game-sized hold.** Quick Turtle's WDDM capture at 03:27:58Z showed the 27b reload evicting vram_hold.py from 8,468 to 3,948 MiB dedicated. So these rows measure the model beside about 3.9 GiB. Filed as COI-3821. A held re-run waits on it.
* After the hold was released, llama-server showed 3,772 MiB shared (paged to system RAM), against 916 before, and `/api/ps` did not show it. The model was unloaded and reloaded clean before the drift control.
* Decode is about 57 tok/s even at 512 tokens, against COI-3270's 86.3 tok/s on Echo turns. Prompt length explains about 7 tok/s of that. The rest is unexplained (open: Ollama version, `num_ctx` 48,128 against Echo's, clocks).

## Predictions (stamped before data in PREREGISTER.md)

* P1, default completion 24/30 or more: **held**, 30/30.
* P2, tool calls 95% or more well formed: **held**, with 0 malformed out of 432 across the three arms.
* P3, `finish=length` 2/30 or fewer: **held**, 0/90.
* P4, nothink tokens at least 30% lower: **failed**, −21.4% median. Its completion clause held (30 against 30).
* P4b, off tokens at least 50% lower with completion within 3: **held**, −56.9% and 29 against 30.
* P5, T11 fails at least 2/3 per arm: **failed**. Failures were 0, 0 and 1, because opencode compacts.
* P6, the proxy trims rather than errors, losing the start needle first: the first half **held** (no 4xx or 5xx). The second **failed**: both needles were lost together, and the prompt drops to a fixed 24,066.
* P7: idle decode 75 to 95 **failed** (49.2 to 57.5). Cold TTFT 8 to 25 s **held** (23.6 s, on 29.7k, not 21k). Warm TTFT under 3 s **held** (0.30 s).
* P8, held decode 55 to 75: **not tested as stated**, because the effective hold was 3.9 GiB (COI-3821).
* C1 (added), edge at about 47,100: **low**. The edge is between 47,769 and 48,105.
* C2 (added), decode 80 or more at about 500 tokens: **failed**, 57.5.

## Confounds and limits

* My filler made prompts about 1.41× the target tokens, so the "seat-sized" speed prefix was 29,681 tokens, not 21,000.
* opencode sampling is its default and unseeded. n=3 per task cell carries that variance.
* opencode's events carry no reasoning field, so "off" is shown indirectly: median first-step output tokens were 125 default, 89 nothink and 60 off (`results/<arm>/raw`), plus the route probe at 0 reasoning chars.
* The default arm ran on the agent-proxy pod from before COI-3817. The nothink and off arms ran on the pod after.
* One discarded run (`results/discarded-cwd-defect/`): opencode followed the inherited `PWD`, not the process cwd, and worked in the runner directory. Fixed in `601cf4d`.
* Two parity calls straight to Ollama (pre-registration) reloaded the model once at 32,768 context.
* I wrote the tasks, the checks and the runner, so the subject's criteria and the instrument come from one hand.

## Held re-run, 2026-11-28 04:12Z to 04:53Z (infrastructure 392d2989, operator Spry Turtle)

Command: `runner/speed_summary.py results/probes/speed-heldA.jsonl results/probes/speed-heldB.jsonl results/probes/speed-drift2.jsonl`.

| arm | hold resident (WDDM) | llama-server dedicated / shared MiB | prompt | TTFT median | decode tok/s median (range) |
|---|---|---|---|---|---|
| A, touched (`--touch-ms 50`), cold, n=2 | 8,467 MiB on all 111+ lines | 15,528 / 5,180 | 29,681 | 354.68 s | 7.0 (6.7 to 7.3) |
| A, warm, n=3 | same | same | 512 | 0.26 s | 18.0 (17.9 to 18.1) |
| B, untouched (`--touch-ms 0`), cold, n=2 | 8,467 MiB on all 480 lines | 15,482 / 5,226 | 29,681 | 337.81 s | 7.7 (7.6 to 7.7) |
| B, warm, n=3 | same | same | 512 | 0.24 s | 18.7 (18.6 to 18.8) |
| drift control after a clean reload, n=6 | no hold | 19,777 / 916 | 512 | 0.12 s | 57.5 (57.4 to 58.0) |

* With an 8 GiB hold resident, the 27b pages about 5.1 GiB to system RAM. Decode falls from 50.3 to about 7 tok/s at 29.7k, and from 57.5 to about 18 tok/s at 512. Cold TTFT goes from 23.6 s to about 340 to 355 s. `/api/ps` reports 17.48 GB in VRAM throughout and never shows the paging.
* **Correction to the first held arm.** In this re-run the untouched hold (arm B) was never evicted. Quick Turtle's 03:27Z eviction to 3,948 MiB did not reproduce. The touched and untouched holds placed the same, so the touch loop changed nothing measurable here. The earlier inference that COI-3270's 66.1 tok/s came from an evicted hold is **unsupported**: what decides which side WDDM demotes is not established.
* After release, the model stayed paged (5,180 shared) until it was unloaded. Placement recovers only on a reload.
* **Deviations:** each arm was cut from 15 calls to 2 cold plus 3 warm, because one cold call took about 7 minutes. The first arm A warm call (TTFT 392.2 s) queued behind the cold request I abandoned when I cut the arm, so it is left out of the TTFT median and kept in the raw file. The touch loop added GPU time: the slowest touch went from 0.9 to 8.6 ms, and util read 16% with the model idle (Spry Turtle).
* Predictions: P9 **held** (the hold stayed at 8 GiB or more and the model paged). P10 **failed, worse than predicted** (7.0 tok/s against 25 to 45). P11 **failed** (no eviction, and decode collapsed the same as arm A).
