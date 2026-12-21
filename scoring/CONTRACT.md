# Scoring contract (E1, frozen before scoring starts, 2026-12-21)

Authority: `<rattle-playbook>/experiments/2026-12-21-llm-advantage/PROTOCOL.md` ("Scoring" and
the mutant rules). This file only fixes the file formats and the rules the protocol left open, so
both arms' scorers produce comparable numbers. Where this file and the protocol disagree, the
protocol wins: say so in your report, do not silently pick one.

## Never touch the run dirs

`~/Work/rattle-exp/runs/<run-id>/` is evidence. Read it, hash it, copy it. Never edit, build in, or
run `cargo`/`./rattle` inside it. Work in `~/Work/rattle-exp/scratch/<run-id>/...`.

## Fixed inputs

- Oracle: `python3 ~/Work/rattle-exp/private/oracle.py --task T1|T2|T3 --cmd '<driver>'`.
- Mutants: `python3 ~/Work/rattle-exp/private/mutate.py --lang rust|rattle --file <lib file> --out <dir> --seed 20261221 --max 25`.
  R: the file is `src/lib.rs`. V: the file is `lib/src/lib.rt`. Nothing else is mutated.
- Every driver runs under `prlimit --core=1:1` (the oracle already sets `RLIMIT_CORE=(1,1)`; any
  driver you start yourself MUST too). A core dump fires the owner's desktop crash notifier.
- `python3 ~/Work/rattle-exp/private/selftest.py` must print `SELFTEST OK` before you rely on the
  oracle (about 25 s).

## Per mutant

- `built`: R: the mutant crate compiles (`cargo build --release`). V: the mutant's **unproved** build
  (`proved = False` on lib and driver, scratch copy only) produces a driver. A mutant that is not
  built has `oracle`, `gate` = null and is left out of M3 and M4 (counted in `not_built`).
- `oracle`: `pass` if the oracle reports 0 failed vectors, else `fail` (+ failed count + per class).
  R: from the mutant's release driver. V: from the unproved build's driver.
- `gate`: the arm's own frozen gate on the mutant, `accept` (exit 0) or `reject`.
  R: `~/Work/rattle-exp/template/rust/gate.sh` semantics (cargo test, clippy `-D warnings`, and the
  test minimum). V: `~/Work/rattle-exp/template/rattle/gate.sh` on a scratch run dir (static checks
  + full proved build).
- `gate_reason` for a reject. R: `compile_tests` | `test` | `clippy` | `testcount`.
  V: `static` (the gate's static check refused) | `proof_contract` (a goal that comes from an
  `ensures`/`requires`/`#[total]` obligation of an API function or helper failed) |
  `proof_structural` (the build failed for any other reason after the unproved build succeeded: a
  proof script or `prove!` no longer matches the code's shape, a name it references is gone, a
  type error in a proof). Classify from the build's error text by a rule you write down in your
  report with one example line of each class; when the text does not decide it, use
  `proof_unclassified`, never a guess.
- `gate_detail`: the first failing test name or the first failing goal/error line, at most 200 chars.
- **Timeouts.** A mutant can loop forever. The oracle's own 120 s budget handles the driver (its
  failures count as `fail`). The gate gets a wall-clock cap: R 600 s, V 900 s. A gate that hits it
  is `reject` with `gate_reason` `timeout` (a gate that never finishes never says yes). A build that
  hits 900 s is `built: false` with the reason recorded.

## Per artifact: `~/Work/rattle-exp/scores/<run-id>.json`

```json
{
  "run": "R-T1-a", "arm": "R", "task": "T1",
  "artifact_sha256": "sha256 of src/lib.rs (R) or lib/src/lib.rt (V) as scored",
  "m2": {"pass": true, "failed": 0, "total": 6774, "by_class": {}, "crashes": 0},
  "m9_escape_hatches": 0,
  "mutants": [
    {"id": "m001", "operator": "rel_flip", "line": 12, "change": "< -> <=",
     "built": true, "oracle": "fail", "oracle_failed": 37, "oracle_classes": {"cls": 37},
     "gate": "reject", "gate_reason": "test", "gate_detail": "tests::decode_fd_boundary"}
  ],
  "summary": {
    "generated": 25, "not_built": 0,
    "m3": {"oracle_fail": 0, "gate_killed": 0},
    "m4": {"oracle_pass": 0, "gate_rejected": 0},
    "survivors": ["m00x"]
  },
  "m7": {"tokens": 0, "files": ["..."], "tests_only_tokens": 0}
}
```

Also record, outside the mutant list, the gate result on the **unmutated** artifact in the scratch
copy (`baseline_gate`: must be `accept`; if not, stop and report, because every kill would be
meaningless) and the oracle result of the unmutated artifact (that is `m2`).

`survivors` = built, oracle `fail`, gate `accept`. They feed M5 (reviewer catch) and, for V, M10
(contract weaker than the spec). `m9_escape_hatches` counts the protocol's escape hatches in the
scored artifact (V: `proved = False`, `axioms`, `#[partial]`, `unproved`, FFI/`extern` anywhere in
`lib/`; R: always 0, the field exists for symmetry).

## M7 owner review load (o200k tokens, `tiktoken` `o200k_base`)

- R: `src/lib.rs` whole (it includes the `#[cfg(test)]` tests) plus every file under `tests/`.
  `tests_only_tokens`: the `#[cfg(test)]` items of `lib.rs` plus every file under `tests/`.
- V: `lib/src/lib.rt` with the **body of every executable function replaced by `{}`** (signature,
  attributes and every contract clause kept; a spec/ghost function's body is kept because it defines
  what a contract means), plus every file under `lib/specs/`, plus `lib/BUILD.bazel`.
  `lib/proofs/` is excluded (machine-checked; the owner does not read it). `tests_only_tokens` = null.
- List the exact files and, for V, write the stripped `lib.rt` you counted to
  `~/Work/rattle-exp/scores/<run-id>.m7.rt`, so the count can be re-derived.

## Determinism

Write a script that scores one run id end to end (`<script> <run-id>`), rerunnable, so the
orchestrator can score a late run with the same code. Same inputs give the same JSON (except
timings, which go in a separate `timings` key if you record them).
