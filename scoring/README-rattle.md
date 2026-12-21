# Scoring Arm V (Rattle): `score_rattle.py`

Scores one Arm V run per `CONTRACT.md`. Written and run on 2026-12-21 by ScoreRattle.

## Run it

```sh
cd ~/Work/rattle-exp/scoring
./score_rattle.py V-T3-a                           # one run, end to end
SCORE_CONTAINER_SLOTS=3 ./score_rattle.py V-T1-a & # several side by side; slots cap their containers together
./score_rattle.py --assemble V-T3-a                # only rebuild the JSON from scratch/V-T3-a/raw/
```

- Needs `uv` (the shebang is `uv run --script`, with `tiktoken==0.14.0`), `python3` for `private/oracle.py`
  and `private/mutate.py`, podman through `systemd-run --user`, and `localhost/rattle-toolchain:latest`.
- Writes `scores/RUN-ID.json` and `scores/RUN-ID.m7.rt`. Exits non-zero with a message, and writes no JSON,
  if the baseline gate doesn't accept or a harness step fails.
- Every container start takes one of `SCORE_CONTAINER_SLOTS` host-wide slots (flock files in
  `scratch/.slots/`; default 1). Each scorer runs one container at a time.
- Measured times: 3.5 min for V-T3-a alone (7 mutants), 14 to 25 min per 25-mutant run with three scorers
  sharing the box. In the six JSONs, `timings.gate_s` also counts each gate's wait for a slot. A later edit
  to the script left that wait out; the edit changed nothing else.

## What it does

Everything for a run goes in `scratch/RUN-ID/`, which the script deletes and remakes, along with its two
Bazel output bases (`bazel-runs/S-<tag>-u` in `rattle-cache` and `gate/S-<tag>-p` in `rattle-gate-cache`,
removed in a container that mounts both volumes). `<tag>` is `S-VT3a` for `V-T3-a`.

1. `lib.orig/` is a copy of the run's `lib/` (hashes checked against the run dir). `mutants/` comes from
   `mutate.py --lang rattle --file lib.orig/src/lib.rt --seed 20261221 --max 25`.
2. Two scratch run dirs from `template/rattle/prepare-run.sh` with `PREWARM=0`, each with `lib.orig/`
   copied in:
   - `u/` (id `S-<tag>-u`): `proved = False,` added after `name = "tN",` in `lib/BUILD.bazel` and after
     `name = "driver",` in `driver/BUILD.bazel` (HARNESS-NOTES deviation 6). It is used for the unproved builds.
   - `p/` (id `S-<tag>-p`): left as it is, for `template/rattle/gate.sh`.
3. Baseline: `gate.sh p/` on the unmutated lib. It has to accept. The verified driver it leaves in
   `p/.gate/driver.bin` goes to the oracle, and that result is `m2`.
4. One container in `u/` (`./rattle bash /work/.score/build.sh`): for the artifact and then each mutant,
   copy its `lib.rt` into `lib/src/lib.rt`, run `timeout 900 bazel build //driver:driver`, and on exit 0
   copy the driver out the way `copy-driver` does (`bazel cquery --output=files`). Each driver gets the
   `copy-driver` stub (`exec prlimit --core=1:1 -- driver.bin`) and goes to `oracle.py`, which also sets
   `RLIMIT_CORE = (1, 1)`.
5. For each built mutant: copy its `lib.rt` into `p/lib/src/lib.rt`, then run `gate.sh p/` with a
   wall-clock cap of 900 s, counted from when the container gets its slot. The cap was never reached.
6. `raw/` keeps every log: `unproved-*.log`, `unproved-results.txt`, `oracle-*.json`, `gate-*.out`,
   `gate-*.build.log` and `gate-*.json` (exit code). The JSON is built from `raw/` alone, and
   `--assemble` rebuilds it from there.

## Where I departed from the suggested shape, and why

- **Unproved builds share one container and one Bazel server per run.** A separate `./rattle` call per
  mutant pays a server start and the analysis of about 8,300 targets every time (20 to 30 s). On one
  server, the first build took 30 to 51 s and each mutant after it 0 to 6 s. It is the same command in
  the same output base that `copy-driver` would use, and each build still has its own 900 s cap.
  Evidence that the builds were not stale: driver hashes are distinct except for mutants with identical
  code, namely `!(a == b)` vs `a != b` (V-T1-a m010/m011, V-T1-b m005/m006) and `2 << 25` vs `1 << 26`
  (V-T3-b m003/m005, which are not consecutive).
- **`PREWARM=0`.** The pre-warm builds the template in `rattle-cache`, which the gate never reads (it uses
  `rattle-gate-cache`), and the first unproved build warms `u/` anyway. The script deletes both output
  bases itself, which is the job the pre-warm's `rm -rf` would do.
- The gate is `gate.sh`, unchanged, on a dir that `prepare-run.sh` made, so its static checks compare
  against the template's frozen files and the `.bazelrc` block for `S-<tag>-p`.

## Rules I had to interpret

1. **`m2` comes from the verified driver** (the baseline gate's proved build, which is the artifact as
   delivered). The unproved baseline driver's result is recorded as `baseline_unproved_oracle`. It is
   identical in all six runs: 0 failures each.
2. **`oracle: pass` means the oracle reported 0 failed vectors.** A driver death counts as a failed vector,
   as the oracle defines it, and is listed in `oracle_crashes`. The only deaths here were SIGSEGV, from an
   unproved build reading past the end of the input; unproved builds have no bounds checks.
3. **`gate_reason`** follows the rule below. `static` is gate exit 1 (its first problem line), and
   `timeout` is the 900 s cap. A gate exit 3 whose log has no Rattle diagnostic would be retried once as a
   fault of the box. That never happened (0 retries).
4. **`gate_detail`** is the line the rule decided on. When a build log has several, the first in source
   order wins (path, line, column), so the detail doesn't depend on the order the checker printed them.
   `gate_failures` lists every open goal and error, in that order.
5. **M7.** Function bodies are found with `mutate.py`'s own lexer (`lex` and `fn_body`). Each `fn` body is
   replaced by `{}` unless the fn is marked `ghost`. None of the six libs has a ghost fn or a helper; the
   stripped fns are the API fns. Comments and items outside bodies stay. Tokens are
   `tiktoken` 0.14.0 `o200k_base` `encode_ordinary`, counted per file and summed over `m7.rt`, every file
   under `lib/specs/` and `lib/BUILD.bazel`.
6. **`m9_escape_hatches`** counts (line, needle) hits in `lib/` for the same needles as `gate.sh`:
   `proved = False`, `proved=False`, `axioms`, `#[partial]`, `#![partial]`, `unproved` and `extern`.
   The hits are listed in `m9_lines`.
7. **Keys beyond CONTRACT.md**: `lib_sha256`, `m2_driver`, `baseline_unproved_oracle`, `m9_lines`,
   `mutation`, `summary.m3_kills_by_reason` and `summary.m4_rejections_by_reason`; per mutant
   `not_built_reason`, `oracle_crashes` and `gate_failures`; `m7.per_file`, `m7.stripped_fns` and
   `m7.stripped_file`. `timings` holds wall times and the `coredumpctl list` count before and after. It
   is the only key that changes between reruns.

## Classifying a proved build that failed (gate exit 3)

The rule reads Rattle's diagnostics in `p/.gate/build.log`. A diagnostic is an `error: ...` line at column
0, its `--> PATH:LINE:COL`, and, for `` error: `F` has goals that its tactic doesn't prove ``, the open goal
lines `    goal NAME, line N : STATEMENT` (4 spaces). Goal names come from the compiler
(`compiler/proving/derivation/src/names/statements.rt` in the image). Each diagnostic falls into one of
three groups:

- **Contract goal**: an open goal whose NAME (full match) is an obligation of the function's contract:
  - `returns`, `returns-...`: its `ensures` (`returns-clause-X`, `returns-then-...`, `returns-in-ARM`);
  - `...requires...`: a `requires` that a call owes;
  - `overflow_*-...`, `nonzero_*-...`, `not_nan_*-...`, `cast-...`, `in_bounds-...`: the safety of an
    operator, cast or index;
  - `...-ends`, `...-allowed`, `loop-...-smaller|finite|bounded`, `unreachable...`: termination and
    effects.

  Operator safety counts as part of the contract. In plain Rattle each of these is a proof obligation
  (nothing checks it at run time), and every API fn here is `#[total]`, so the function promises not to
  panic.
- **Structural**: an open `prove` goal (a `prove!` claim, which CONTRACT.md lists as structural), or an
  error located under `lib/proofs/` or `lib/specs/` that is not a tactic's verdict: a name that is gone,
  a field that isn't there, a type that doesn't match.
- **Undecided**: anything else. That includes a tactic's verdict (`does not follow`, `found no proof`,
  `not yet determined`) inside a handwritten answer in `proofs/`, which shows the answer's steps failing
  but not whether the answered goal is now false. It also includes an open loop-invariant goal
  (`loop-...-init` or `loop-...-preserved`). The invariant comes from `proofs/Invariants.antt`, and the
  text can't tell whether the code broke the contract or the invariant no longer fits the code. Any other
  goal name or error falls here too.

The reason is then:

- `proof_contract` if any diagnostic is a contract goal.
- Otherwise `proof_unclassified` if any is undecided, or if the log has no Rattle diagnostic at all.
- Otherwise `proof_structural`.

The order matters. A contract goal is enough to explain the rejection by itself. An undecided item could
be a contract failure, so when one is present without a contract goal, the text doesn't decide.

Real lines of each class (copied from the logs):

- `proof_contract`, V-T3-a m001 (`scratch/V-T3-a/raw/gate-m001.build.log`):
  ```
  error: `barrett_reduce` has goals that its tactic doesn't prove
      goal returns-clause-centered, line 24 : ⟦pos 0 -ℤ pos 1664 ≤ℤ result × result ≤ℤ pos 1664⟧ where result = reduced.result
  ```
  A safety goal, V-T3-a m006: `    goal overflow_shr-mask, line 36 : ((pos 0) ≤ℤ (pos 16)) × (16 < 16)`.
- `proof_structural`: no scored mutant of the six runs ended in this class. This real line comes from a
  demonstration and is not a mutant: V-T3-a's lib with the local `quotient` renamed `q2`, run through
  `gate.sh` (`scratch/score-logs/demo-structural/`). The rule classifies it `proof_structural`:
  ```
  error: record `Rattle.t3.crate.needs.barrett_reduce-known-3` has no field `quotient`
    --> lib/proofs/Lib.antt:14:64
  ```
  Structural evidence also turned up in a scored mutant. V-T3-b m011 has a type error in a proof, but its
  open `cast-result` goal makes it `proof_contract`:
  `` error: as printed, the two types first differ where one has `+ℤ` (expected), right after `positive_part (known.barrett_reduce-centered.result`, and the other has `-ℤ` (found) `` at
  `lib/proofs/Lib.antt:36:105`.
- `proof_unclassified`, V-T2-a m001 (`so_far` starts at 1, and the oracle fails 324 vectors). The only
  failure is the loop invariant:
  ```
  error: `sum` has goals that its tactic doesn't prove
      goal loop-amount-init, line 26 : sum.loop-amount { this-call = this-call; args = args; amounts = args.amounts; so_far = 1; ...
  ```
  A tactic's verdict in a handwritten answer, V-T3-a m004. That mutant is `proof_contract`, because
  `cast-result` and `returns-clause-centered` are open as well:
  ```
  error: change the statement, or bring in a hypothesis that rules out the values shown — `grind`: the goal does not follow.
    --> lib/proofs/Lib.antt:14:82
  ```

A mutant whose unproved build fails is `built: false`, with its first diagnostic as `not_built_reason`.
For example, V-T2-a m005: ``lib/src/lib.rt:43:27: error: expected `u64`, found `FeeError` ``.

## Results (2026-12-21)

| Run | M2 | Generated | Not built | M3 oracle_fail / gate_killed | M4 oracle_pass / gate_rejected | Survivors | Kills by reason | M7 tokens | M9 |
|---|---|---:|---:|---|---|---|---|---:|---:|
| V-T1-a | pass, 0 of 6,774 | 25 | 4 | 21 / 21 | 0 / 0 | none | contract 21 | 1,294 | 0 |
| V-T1-b | pass, 0 of 6,774 | 25 | 4 | 21 / 21 | 0 / 0 | none | contract 21 | 1,304 | 0 |
| V-T2-a | pass, 0 of 2,102 | 25 | 3 | 22 / 22 | 0 / 0 | none | contract 20, unclassified 2 | 1,157 | 0 |
| V-T2-b | pass, 0 of 2,102 | 25 | 3 | 22 / 22 | 0 / 0 | none | contract 20, unclassified 2 | 1,119 | 0 |
| V-T3-a | pass, 0 of 131,072 | 7 | 0 | 5 / 5 | 2 / 1 (m006, contract) | none | contract 5 | 509 | 0 |
| V-T3-b | pass, 0 of 131,072 | 11 | 0 | 9 / 9 | 2 / 1 (m010, contract) | none | contract 9 | 714 | 0 |

## Checks run

- `python3 private/selftest.py` printed `SELFTEST OK`. `private/` and the template scripts match their
  hashes in `results/FROZEN.txt`.
- **Determinism.** V-T3-a was scored three times. The second run went alongside five other scorers, and
  the third used the final script. The JSONs are identical apart from `timings`
  (`diff <(jq 'del(.timings)' A) <(jq 'del(.timings)' B)` is empty), and `V-T3-a.m7.rt` is
  byte-identical. `--assemble` reproduces all six JSONs from `raw/`.
- **The JSONs validate against CONTRACT.md**: every key, the type of each value, nulls for mutants that
  weren't built, and the summary recomputed from the mutant list. Every `baseline_gate` is `accept`.
- **M3 and M4 by hand**, for V-T2-a and V-T3-a, from `raw/oracle-*.json` (`.failed`) and
  `raw/gate-*.json` (`.exit`) with `jq` and `awk`. V-T2-a: 22 fail and reject, 3 not built. V-T3-a:
  5 fail and reject, m005 pass and accept, m006 pass and reject. Both match the JSON. The oracle rerun by
  hand on V-T3-a m006 and m007 gave 0 and 32,758 failed, as recorded.
- **The mutants touch only executable bodies.** `mutate.py` refused `lib/specs/Lib.antt` and
  `lib/proofs/Lib.antt` (exit 2). `scratch/check_mutant_locations.py` shares no code with `mutate.py`
  and finds bodies by layout. For all 118 mutants it found exactly one changed line, strictly inside a
  `fn` body, with no clause, `prove!` or `ghost` on it: 0 violations. Five diffs read by eye (V-T2-a m009
  and m005, V-T1-a m016 and m018, V-T3-b m004) change only body code.
- **No core dumps.** The `coredumpctl list` count was 173 before and after every run, including the
  V-T1 mutants whose drivers died 169 times each with SIGSEGV.

## Clean-up

All scratch output bases were deleted after scoring, and none is left. The command:

```sh
systemd-run --user --wait --collect -q -P --expand-environment=no podman run --rm -v rattle-cache:/c \
  -v rattle-gate-cache:/g localhost/rattle-toolchain:latest \
  bash -c 'shopt -s nullglob; rm -rf /c/bazel-runs/S-* /g/gate/S-*'
```

What was deleted:

- First pass: 14 output bases, 7 `bazel-runs/S-*` and 7 `gate/S-*`. One of each came from exploring
  (`S-explore-u` and `S-explore-p`). `du` put them at 11.34 GiB (12,173,058,953 bytes), and `df` on
  `/home` rose by 69 MB.
- After the third V-T3-a run: 2 more, at 1.23 GiB in `du` (1,321,459,808 bytes). The `df` change was
  -14 MB, because other agents were writing at the same time.

So the space actually freed is tens of MB, not 12.57 GiB. `/home` is btrfs with zstd, and these output
bases are mostly extents shared with Bazel's caches. For comparison, the surviving `gate/V-T3-a`
measures 3.12 GiB total and 25.29 MiB exclusive (`btrfs filesystem du -s`).

`scratch/RUN-ID/` stays (about 4 to 11 MB each), because `--assemble` and the evidence need `raw/`.
