# COI-3809 pre-registration: Qwen3.8-27B as a seat model

Seat: scientist Eager Frog. Stamped 2026-11-28T01:18:50Z, before any arm ran. The only
model calls so far were the probes and pilot listed under "Already observed".
housecast base `9ac012b`. agent-proxy `d122685f`. deploy `a286b1e4`.

## Claim under test

Through the chain eng-junior would use (opencode 1.19.0, then Agent Proxy
`evaluation/qwen3-8-27b`, then LiteLLM, then Ollama 0.34.1 on kai-tower-3026),
how reliably Qwen3.8-27B makes tool calls and finishes seat tasks, what
reasoning costs, where the context window ends and how it fails there, and how
fast it is idle and beside a game-sized VRAM hold.

## Already observed (before this stamp)

* The route injects `num_ctx` 48,128 (`/api/ps` context_length 48128). That is
  the 49,152 ceiling minus 1,024 headroom (agent-proxy `docs/proxy-num-ctx.md`).
* **Reasoning cannot be turned off through the route.** Agent Proxy maps only
  temperature, top_p, max_tokens, stop and seed into Ollama options
  (agent-proxy `app/main.py:241-257`). `reasoning_effort:none`, `think:false`,
  `reasoning.effort:none` and `chat_template_kwargs.enable_thinking:false` all
  returned the same 43-char reasoning trace. One parity call straight to Ollama
  with `reasoning_effort:none` returned 0 reasoning chars and 14 tokens, against
  147 tokens through the route. So "reasoning off" is blocked on a proxy change.
* An in-band `/no_think` reduced but did not remove reasoning (179 chars, 83 tokens).
* opencode's own prompt and tool schemas take 21,099 input tokens on a one-word turn.
* Side effect I caused: the two parity calls reloaded the model at Ollama's
  default context (`/api/ps` showed 32768). The next route call reloads at 48128.

## Arms

* `default`: the route as served, reasoning on.
* `nothink`: same task text with ` /no_think` appended. This is the only
  reasoning reduction the route allows. It is NOT reasoning off.
* Reasoning off proper: not run. Blocked on the proxy change above.

opencode config: `runner/opencode-qwen.json`, merged over the seat home's
global config. Model limit context 48,128, output 16,384. The output limit is my
choice, since no eng-junior Qwen config exists yet. Sampling is opencode's
default, so runs are not seeded and n=3 per cell carries the variance.

## Task set (frozen in `runner/tasks.py`, checks in the same file)

Ten tasks, T01 to T10, each run 3 times per arm in a fresh fixture
(`runner/fixture.py`) = 60 runs. One context-fill task, T11, run 3 times per arm.
Each check reads files and runs python on the fixture's end state. No model
reads anything. Controls: `runner/test_tasks.py` shows every check fails on the
untouched fixture and passes on a hand solution (23 passed).

## Measures, defined now

* **Completion:** the check passed. Timeout 600 s counts as not completed.
* **Tool-call well-formed:** share of tool_use events whose error is not a schema,
  argument-validation or unknown-tool error. Execution errors (file not found,
  edit string not found) are counted separately and are not malformed.
* **Markup leak:** tool-call markup in plain text (`<tool_call>`, `{"name":`, `<function=`).
* **Right tool:** the run used at least one tool from the task's required set,
  and T10 used no bash.
* **finish_reason=length rate:** share of runs with any step ending `length`.
* **Tokens per task:** sum of opencode step output tokens.
* **Context ceiling:** `runner/proxy_probes.py ctx`, a needle at the start and one
  in the middle, at target sizes 8k to 64k. Recorded: HTTP status, prompt_tokens,
  finish_reason, whether each needle came back.
* **Speed:** `runner/proxy_probes.py speed`, streaming, a ~21k-token seat-sized
  system prefix, n=5 cold (unique nonce) and n=5 warm (fixed prefix), idle. Then
  the same beside sysadmin's 8 GiB hold (COI-3274) if the sysadmin seat runs it.
  TTFT = first reasoning or content delta. Decode = completion_tokens over first
  to last delta.

## Predictions (EXPECTED)

* P1 default completion on T01 to T10 is 24/30 or more.
* P2 tool calls well-formed 95% or more in both arms.
* P3 finish_reason=length in 2/30 default runs or fewer. Seat output budget is 16,384, not Echo's 4,800.
* P4 nothink output tokens per task at least 30% below default, with completion within 3 runs of default.
* P5 T11 context-fill fails at least 2 of 3 runs in each arm. The task needs about 48k tokens of reads on top of 21k of harness.
* P6 the proxy trims rather than errors above the window. Needle one (start) is lost first, and no request returns a 4xx or 5xx.
* P7 idle decode 75 to 95 tok/s (COI-3270: 86.3). Cold TTFT on the 21k prefix 8 to 25 s. Warm TTFT under 3 s.
* P8 held decode 55 to 75 tok/s (COI-3270: 66.1).

## Budget

$0 API spend, local model. EXPECTED tower GPU time 60 to 120 minutes.

## Amendment stamped 2026-11-28T01:59:11Z, after the default arm and before any off arm

COI-3817 (agent-proxy `886918f`) went live at about 01:44Z. Verified at
01:58:54Z: `reasoning_effort:"none"` through the route gave 0 reasoning chars and
4 completion tokens. The same probe without it gave 43 chars and 42 tokens,
which is unchanged from before the rollout. The default arm ran on the old pod.
Requests without the field behave the same, per eng-platform and the control probe.

* New arm `off`: opencode sends `reasoningEffort: "none"` via
  `runner/opencode-qwen-off.json`. Same tasks, same 3 reps, plus T11.
* Order: nothink, off, T11 (default, nothink, off), ctx probe, idle speed, held speed.
* P4b (EXPECTED): off output tokens per task at least 50% below default, and
  completion within 3 runs of default (30/30).
* Default arm result, known at this stamp: 30/30 completed, 0 malformed, 0 length.
  P1 to P3 are already settled and are not restated.

## Added after data, stamped 2026-11-28T03:18:41Z, before these two ran

Neither was pre-registered. Both came out of the context and speed probes.

* C1, ceiling edge: the 45,225-token prompt was intact, and every larger one came back
  at exactly 24,066 prompt tokens. A ctx sweep with targets 32548, 33114, 33468, 33822,
  34034 and 34317 aims at measured sizes from 46,000 to 48,500, using the 1.4133
  tokens-per-target ratio measured at the 32000 target. EXPECTED: intact up to about
  47,100 (48,128 minus about 1,024 of template and output room), and 24,066 above that.
* C2, decode against prompt length: idle decode was about 50 tok/s on a 29,681-token
  prompt, against COI-3270's 86.3 tok/s on Echo turns. Warm speed runs at prefix targets 350
  and 8000 (about 500 and 11,300 measured), n=5 each. EXPECTED: decode rises as
  the prompt shortens, reaching 80 tok/s or more at about 500 tokens.

## Held re-run on infrastructure 392d2989 (COI-3821), stamped 2026-11-28T04:07:58Z, before either arm

Operator: sysadmin-senior Spry Turtle. Each arm runs the 27b reloaded on top of
the hold, then `proxy_probes.py speed`: held cold n=5 and warm n=5 at the 21000
target (29.7k measured), and warm n=5 at 350 (512 measured).

* Arm A, touched (`--touch-ms 50`). Arm B, control (`--touch-ms 0`, the old hold).
* P9 (EXPECTED): in A, the hold stays at 8,000 MiB or more dedicated for the whole arm.
  The 27b then cannot fit (17.48 GB + 8.47 GiB > 24 GiB), so llama-server shared rises
  well above its idle 916 MiB.
* P10 (EXPECTED): A's warm decode at 29.7k falls to 25 to 45 tok/s, against idle 50.3.
  Cold TTFT rises above idle 23.6 s.
* P11 (EXPECTED): B reproduces the eviction (hold at about 4 GiB) and decode within
  2 tok/s of idle.
