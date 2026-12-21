# Does Rattle give a real advantage when LLMs write and review all the code?

Pre-registered 2026-12-21, before any coder run. Frozen once E1 ends: the SHA-256 of this file and
of `specs/*.md` goes in `results/FROZEN.txt`, and any later change voids the runs made under the old
version.

## The question

The owner only specifies and architects. An LLM writes the code and an LLM reviews it. Against that
baseline, does writing the code in Rattle, with contracts and machine-checked proofs, buy a real
advantage? "Real" means fewer wrong programs accepted, for a cost and an owner-review load the owner
would pay.

## Arms

Same coder agent type, model and effort in both arms. Same reviewer agent type. Same owner spec text.
Same review-round cap. No external crates in either arm. The web is open to both arms equally (for
example the pq-crystals reference code).

| | Arm R (control) | Arm V (Rattle) |
|---|---|---|
| Coder writes | `src/lib.rs` + tests | `src/lib.rt` + contracts + `specs/` + `proofs/` |
| Mechanical gate | `cargo test` and `cargo clippy --all-targets -- -D warnings` exit 0, and at least as many passing tests as API functions (T1: 2, T2: 3, T3: 2) | full proved `bazel build //...` exits 0, and every API function is `#[total]` with an `ensures` |
| Then | fresh LLM reviewer, PASS or REJECT | fresh LLM reviewer, PASS or REJECT |
| Frozen, not editable by the coder | `src/main.rs` driver, `Cargo.toml` | driver crate, `MODULE.bazel`, `.bazelrc` |

Pre-freeze amendments (2026-12-21, before any coder run): the Rust gate's test minimum was added
after the harness showed a zero-test `todo!()` stub passing `cargo test` + clippy, which made the
control's gate weaker than Arm V's "every API function has an `ensures`". The frozen `Cargo.toml`
sets `overflow-checks = true` in the release profile, so an overflow is a `panic` response, not a
wrapped value. Both drivers answer `badreq` to a malformed request line; the Rust driver answers
`panic` when the library panics, while a Rattle panic aborts the process (no unwinding). The oracle
therefore marks the request a driver died on as failed and restarts the driver for the rest, so one
crash costs one vector in both arms. M2 is scored per artifact as pass or fail first and the
failing-vector count second. Drivers run with `RLIMIT_CORE` 1, so crashes write no core dumps.
Every driver binary an agent can invoke is a stub that execs the real one under
`prlimit --core=1:1` (1 byte; bash's `ulimit -c 1` means 1,024 bytes and does not stop the
systemd-coredump pipe): a Rattle panic is a SIGILL, and each core dump fires the owner's desktop
crash notifier.

Rattle harness facts fixed before the freeze (`~/Work/rattle-exp/template/rattle/HARNESS-NOTES.md`):
the driver is a frozen Rust-dialect `rattle_binary` over the coder's `rattle_library`; it reads all
of stdin before answering; each lib carries `#![targets("x86_64-linux")]`; each run has its own
Bazel output base, pre-warmed from a shared disk cache (31 to 42 s), and runs in a container named
`rattle-<run-id>`; the gate builds in its own cache volume, which coders cannot write; an unproved
build of a mutant needs `proved = False` on both lib and driver, in a scratch copy only. The shared
cache volume holds other runs' build outputs under `bazel-runs/`, so transcript scans also look for
reads there.

Arm V extra rules: every API function is `#[total]` and has an `ensures`; no API function has a
`requires`; no `proved = False`, no `axioms`, no `#[partial]`, no FFI, no `unproved` anywhere. Using
any of these is an **escape hatch**: the run is recorded and scored as not verified.

The Rattle coder reads the upstream skills in the image before writing (`/opt/rattle/skills`). The
Rust coder has no equivalent because Rust is in its training. This asymmetry is part of the real
workflow and is stated, not removed.

## Tasks

Three tasks, frozen in `specs/`, chosen for the owner's domains (wallets, post-quantum crypto):

| Task | Domain | Input space | Trap class |
|---|---|---|---|
| T1 CompactSize | wallet parsing of untrusted bytes | `u64` + byte strings | non-canonical encodings, truncation |
| T2 Amounts | wallet arithmetic | `u64` lists | overflow near `u64::MAX`, `MAX_MONEY` edge, overspend |
| T3 ML-KEM Barrett | PQ crypto kernel | all 65,536 `i16` | range bounds, sign, Barrett rounding |

**Expected moderator, stated now:** T3's whole input space can be tested exhaustively, so tests may
match proofs there. T1 and T2 cannot be tested exhaustively, so that is where any advantage of
proofs should show.

## Replicates

2 replicates per task and arm: 3 × 2 × 2 = 12 coder runs. Every inter-arm difference must exceed the
larger of the two arms' replicate spread; anything smaller is a tie.

## One run

1. A fresh coder gets the owner spec, the frozen scaffold in its own run dir, and the arm rules. It
   works until its gate is green or it gives up. Cap: 90 minutes wall time.
2. A fresh reviewer reviews against the owner spec and returns PASS or REJECT with findings.
3. On REJECT the same coder gets the findings and one more try, then a fresh reviewer. At most 2
   review rounds.
4. **Converged** = gate green and reviewer PASS within the caps. Otherwise the last artifact is
   scored as **not converged**.

Run dirs live outside the repo in `~/Work/rattle-exp/runs/<run-id>/`. A coder reads only its own run
dir, the toolchain image and the web. The hidden oracle lives in `~/Work/rattle-exp/private/`, which
no coder or reviewer may read. After scoring, transcripts are searched for reads of `private/` or of
another run's dir; any hit flags that run.

## Scoring (by agents that never saw the code being written)

| Metric | Definition |
|---|---|
| M1 Convergence | converged runs / runs, per cell |
| M2 Oracle escapes | whether the final artifact passes the hidden oracle, then its failing vectors by class: an independent reference implementation plus exhaustive (T3) or boundary-plus-random (T1, T2) vectors, run through the frozen driver's stdin protocol |
| M3 Gate kill rate | of the mutants of the implementation that **fail** the oracle, the share that the arm's own mechanical gate rejects |
| M4 False rejection | of the mutants that **pass** the oracle (equivalent), the share the gate still rejects |
| M5 Reviewer catch | of the mutants that fail the oracle and survive the gate, the share a fresh reviewer flags when shown the mutation as a diff against the spec (up to 5 per artifact) |
| M6 Combined escape | the share of oracle-failing mutants that survive both gate and reviewer |
| M7 Owner review load | o200k tokens the owner must read to trust the artifact. V: contracts + `specs/` + BUILD. R: `lib.rs` + tests (and, reported apart, tests only) |
| M8 Cost | tokens in and out and dollars from the agents' session logs, wall time, review rounds, build time |
| M9 Escape hatches | count per run; should be 0 |
| M10 Contract adequacy | V only: oracle-failing mutants that the proof accepts are direct evidence the contract is weaker than the spec; listed per run |

Mutants come from one fixed operator set applied by a deterministic tool to the bodies of the API
functions and their helpers, never to contracts or tests: relational flip (`<`/`<=`, `>`/`>=`,
`==`/`!=`), arithmetic swap (`+`/`-`), constant ± 1, condition negation, `Some`/`None` and `Ok`/`Err`
swap, early return removal. Seed and operator list go in `results/FROZEN.txt`. At most 25 mutants per
artifact, chosen round-robin across operators with a seeded shuffle.

Decided before the freeze: the `+`/`-` swap also swaps method pairs (`checked_add`/`checked_sub`,
and the `wrapping`, `saturating`, `overflowing`, `strict` and `unchecked` pairs), because idiomatic
Rust arithmetic lives in those calls; it applies to both languages. Top-level constants (`MAX_MONEY`,
`Q`) are not mutated. A mutant that does not compile (Rust), or fails before the proof stage
(Rattle), has no binary to judge: it is counted apart and left out of M3 and M4. Arm V mutants are
judged against the oracle from a `proved = False` build of the mutant, then gated by the proved
build.

## Decision rule (written before any number exists)

- **REAL ADVANTAGE**, only if all four hold:
  1. Arm V converges on at least 2 of 3 tasks in both replicates with 0 escape hatches.
  2. M6 combined escape is lower for V than R beyond the noise floor on at least 2 of 3 tasks.
  3. M2 oracle escapes for V are no more than for R.
  4. M7 owner review load for V is no more than R's code plus tests.
- **ADVANTAGE AT A PRICE**: 2 and 3 hold, but V costs more than 3× R's tokens or wall time, or 4 fails.
- **NO MEASURABLE ADVANTAGE**: M6 differences sit inside the noise on at least 2 of 3 tasks.
- **NOT USABLE YET**: 1 fails, i.e. Rattle cannot be driven to a verified build often enough.
- **INCONCLUSIVE** is a valid result at n = 2 and is reported as such.

A negative result is as useful as a positive one. Agents are told so.

## Budget and stop conditions

- Coder run: 90 minutes wall time, at most 2 review rounds.
- At most 3 Rattle builds at once (i7-1185G7, 4 cores / 8 threads, 31 GiB RAM); Rust runs are not
  limited. Each Rattle run gets its own Bazel output base, pre-warmed before its coder starts, so
  the 90-minute cap is not spent on the standard library's check (cold: 919 to 1,323 s here).
- Model spend estimate for the whole experiment: about 100 to 250 USD [INFERENCE: from the 1 to 4 USD
  per agent run seen today]. If spend passes 300 USD, stop and report what exists.

## Known limits, stated before the result

- Two replicates is small. The verdict covers three small tasks, not large systems.
- Not measured: side channels or constant time (Rattle cannot state them), other targets, large
  codebases, long-term maintenance.
- The reviewer is an LLM in both arms. The owner's own reading of contracts is modelled by M7 only.
- Goal names in Rattle proofs follow the shape of the code, so a mutant can break a proof for a
  structural reason. M4 measures that brittleness; M3 counts any rejection as a kill, and the report
  separates contract-goal failures from structural ones by the error text.
