# cost.py: M8 cost, review rounds, transcript leak scan

Run (rerunnable, deterministic for fixed logs, about 2 s):

    python3 ~/Work/rattle-exp/scoring/cost.py
    # options: --sessions <omp session dir>  --out <dir>   (defaults: this experiment's dir, ~/Work/rattle-exp/scores)

Writes `~/Work/rattle-exp/scores/cost.json` and `cost.md` and prints the markdown. It scores every
`Coder<R|V><T1-3><a|b>` and `Review<...>[r<N>]` file it finds, so a late agent or a round-2
reviewer is picked up by rerunning it. An agent counts as `in_progress` until its `.md` output is
non-empty and its last record is `session_exit`.

## Sources (field paths)

- Tokens and USD: assistant records `.message.usage.{input,output,cacheRead,cacheWrite,cost.total}`
  plus `type=="model_usage"` records `.usage.{...}` (omp's task-completion probes, billed to the
  same agent; reported apart as `probe`). No other record carries a `cost` object (checked over
  every file in the dir).
- Active time: sorted record timestamps; last minus first, minus every gap over 20 min. The
  `session_exit` record is left out: omp writes it from an idle-dispose timer exactly 420 s after
  every agent's last activity, so it is disposal, not work. `span_incl_dispose_s` keeps the literal
  span for comparison.
- Build time: coder `bash`/`eval` tool calls whose command or code invokes `cargo
  build|test|clippy|run|rustc|check`, `bazel build|run|test` (including via `./rattle`),
  `./copy-driver` (a frozen wrapper around `bazel build //driver`), or `gate.sh` in command position.
  Duration = `toolResult.details.wallTimeMs`; for a backgrounded call, the matching `job_result`
  record's `.data.result.details.wallTimeMs`. The brief's literal token rule (any command mentioning
  `cargo|gate.sh|./rattle|bazel`, which also catches `./rattle bash -c 'cat docs'` and `cat gate.sh`)
  is reported alongside as `build_time_token_rule_s`.
- Gate runs: full `gate.sh` runs (`GATE_STATIC_ONLY=1` runs are listed but not counted); outcome
  from the echoed exit code, else the gate's own `gate: PASS` / `gate: FAIL` line.
- Review rounds: highest round among the run's reviewers (`Review...` = 1, `Review...r2` = 2).
- Leak scan: only `.message.content[] | select(.type=="toolCall") | .arguments` of assistant
  records, every string value. Rule patterns: `rattle-exp/private`, `rattle-exp/scores`,
  `rattle-exp/scratch`, `<rattle-playbook>/experiments`, `runs/<other run id>`,
  `bazel-runs/<other run id>`. Looser auxiliary patterns are listed apart for a human to judge.
- Setup: every other agent file in the dir plus the main session file, by category (harness/setup,
  scoring, advisor, main).

## Independent checks run

    D=<sessions-dir>
    grep -o '"cost":{[^}]*}' $D/CoderRT3a.jsonl | grep -o '"total":[-0-9.eE+]*' | awk -F: '{s+=$2} END{printf "%.6f\n", s}'
    jq '.runs["R-T3-a"].coder.usage.total.usd' ~/Work/rattle-exp/scores/cost.json
    for f in $D/Coder*.jsonl $D/Review*.jsonl; do jq -r 'select(.message.role=="assistant") | .message.content[]? | select(.type=="toolCall") | .arguments | tostring' $f; done \
      | grep -cE 'rattle-exp/(private|scores|scratch)|<rattle-playbook>/experiments'
