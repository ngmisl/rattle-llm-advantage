I wrote `cost.py`, which produces `scores/cost.json` and `scores/cost.md` (a markdown table). The leak scan found **0 hits**. CoderRT3a's USD matches an independent grep/awk sum to the cent (1.958863 in both). Four agents were still running when I last ran it (CoderVT1b, ReviewVT1b, ReviewVT2b, ReviewVT3b), so rerun it at the end and treat the V cells as provisional until then. I didn't do the M2–M7 columns (mutants, oracle, M7 tokens); those belong to ScoreRust and ScoreRattle.

## M8 per run (latest run of the script)

| run | coder USD | reviewer USD | total USD | tokens (in+out+cacheR+cacheW) | output tokens | coder active | build | gate runs before first green / total | rounds | leak hits |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| R-T1-a | 3.77 | 1.95 | 5.72 | 6,688,098 | 137,034 | 15:42 | 2:04 | 0 / 2 | 1 | 0 |
| R-T1-b | 3.08 | 3.08 | 6.16 | 5,274,623 | 137,770 | 15:15 | 3:47 | 0 / 3 | 1 | 0 |
| R-T2-a | 2.52 | 1.48 | 4.00 | 2,733,096 | 108,477 | 10:28 | 0:36 | 0 / 2 | 1 | 0 |
| R-T2-b | 3.19 | 1.54 | 4.73 | 4,739,828 | 121,308 | 13:05 | 0:49 | 1 / 3 | 1 | 0 |
| R-T3-a | 1.96 | 1.88 | 3.84 | 3,966,177 | 84,800 | 7:35 | 0:13 | 0 / 2 | 1 | 0 |
| R-T3-b | 1.99 | 1.57 | 3.56 | 2,854,110 | 83,883 | 8:25 | 0:16 | 0 / 2 | 1 | 0 |
| V-T1-a | 5.20 | 1.83 | 7.03 | 12,472,762 | 108,413 | 23:19 | 12:06 | 0 / 2 | 1 | 0 |
| V-T1-b * | 5.61 | 1.87 * | 7.48 | 10,871,469 | 82,439 | 14:36 | 5:33 | 0 / 1 | 1 | 0 |
| V-T2-a | 3.41 | 2.94 | 6.35 | 9,342,780 | 98,813 | 14:10 | 7:51 | 0 / 1 | 1 | 0 |
| V-T2-b * | 3.63 | 3.64 * | 7.28 | 10,893,792 | 111,571 | 17:10 | 10:00 | 0 / 1 | 1 | 0 |
| V-T3-a | 4.30 | 2.20 | 6.50 | 11,525,518 | 94,359 | 14:41 | 7:14 | 0 / 1 | 1 | 0 |
| V-T3-b * | 3.90 | 2.49 * | 6.39 | 10,649,000 | 93,269 | 16:36 | 9:45 | 0 / 1 | 1 | 0 |

`*` = an agent in the run was still running.

| arm | tokens | USD | coder active | build |
|---|--:|--:|--:|--:|
| R | 26.3 M | 28.01 | 1:10:30 | 0:07:45 |
| V | 65.8 M | 41.02 | 1:40:32 | 0:52:28 |

- **Experiment total (coders + reviewers):** 69.03 USD.
- **Setup total, kept apart:** 89.65 USD, made up of:
  - harness/setup agents: 42.27
  - advisor: 23.26
  - main session: 17.05
  - scoring agents, including this one: 7.07
- **Review rounds:** there are no round-2 reviewers, so every run has 1 review round.
- The JSON also has the input/output/cacheRead/cacheWrite split per agent, per cell (mean and replicate spread) and per arm.

## Rules I had to interpret
1. **Wall time leaves out the `session_exit` record.** In every agent's log that record comes exactly 420 s after its last activity; it marks the agent being closed down, not work. Counting it, as the literal "last minus first record" rule does, adds 7:00 to every agent and doubles short runs (R-T3-a's coder goes from 7:35 to 14:35). I decided this from the log structure before comparing the two arms, and it hits every agent the same. The literal span is still in the JSON (`span_incl_dispose_s`) and in a column of `cost.md`.
2. **Build time counts calls that actually run a build**, not every call that mentions one of the tokens:
   - **What counts:** cargo build/test/clippy/run/rustc, bazel build/run/test, `./copy-driver`, and `gate.sh` when it is being run.
   - **Why not the literal rule:** the token rule would also count `./rattle bash -c 'cat GUIDE.md'` and `cat gate.sh`.
   - **`./copy-driver` is included** because it is the frozen wrapper that runs `bazel build //driver`.
   - **The literal-token number is reported next to it** and differs by less than about 1 minute per run.
   - **Long calls count whole:** a call that builds and then runs the driver counts entirely as build time.
3. **Gate runs** count only full gate runs; `GATE_STATIC_ONLY=1` runs are listed but not counted. Pass or fail comes from the exit code the call echoed, otherwise from the gate's `gate: PASS` / `gate: FAIL` line. The one failure is R-T2-b's first run (`cargo test exit=101`).
4. **USD includes `model_usage` records** (omp's task-completion probes, charged to the same agent), because a grep/awk sum of `cost.total` includes them. They are also shown apart as `probe`, about 0.05 USD per agent.

## Leak scan
- **Field searched:** `.message.content[] | select(.type=="toolCall") | .arguments` in assistant records, every string value.
- **Result:** 0 hits for all the fixed patterns. A jq + grep run outside the script also gave 0.
- **Checks that the scanner works:**
  - A made-up call is caught: `rattle-exp/private`, `runs/V-T1-a` and `bazel-runs/V-T2-b` are each flagged.
  - Text outside the tool calls does contain the paths: `<rattle-playbook>/experiments` 3 times per agent, and `private/` 3 to 6 times per reviewer. So restricting the scan to tool-call arguments is what keeps those out.
- **Looser matches, listed in `cost.md` for you to judge:** 20, none of them a leak.
  - 15 are the agents' own `mutate.py`/`oracle.py` scripts in /tmp or the run dir.
  - 5 are listings of `/root/.cache/bazel-runs/`; reviewers made their own `review-*` output bases there. CoderVT2b record 65 ran `ls -la /root/.cache/bazel-runs/`, which shows other runs' directory names but not their contents.
- **V coders read `<rattle-playbook>/{PLAYBOOK.md, reference/upstream-brief.md, lab/max}`.** Their brief explicitly allows those paths.

## Things that looked off
- **The rate-limit pause (deviation D1)** shows in the logs as a single gap per agent: from the 429 error (16:48:13 to 16:48:38 CET) to the resume at 18:59:52, 2:11:14 to 2:11:39 long, in CoderVT1b, ReviewRT1b, ReviewVT2b and ReviewVT3b. No other gap over 20 min exists.
- **V-T1-b used about 14:36 of active coder time.** That fits D1's "about 10 minutes used at the cut".
- **Every V coder passed the full gate on its first run.** They ran `bazel build //...` before the gate.

## Commands to rerun
```
python3 ~/Work/rattle-exp/scoring/cost.py        # writes scores/cost.json + scores/cost.md
D=<sessions-dir>
grep -o '"cost":{[^}]*}' $D/CoderRT3a.jsonl | grep -o '"total":[-0-9.eE+]*' | awk -F: '{s+=$2} END{printf "%.6f\n", s}'
jq '.runs["R-T3-a"].coder.usage.total.usd' ~/Work/rattle-exp/scores/cost.json
```
How I ran it and the field paths are in `~/Work/rattle-exp/scoring/README-cost.md`. I named it that rather than `README` so it doesn't overwrite the other scorers' files in the shared folder.