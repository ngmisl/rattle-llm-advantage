# Does Rattle give a real advantage when LLMs write and review all the code?

Experiment run on 2026-12-21. Phases: E0 protocol and specs, E1 harness, E2 coder and review runs,
E3 scoring, E4 this report. The protocol's "frozen once E1 ends" means once the harness was built,
before any coder ran. `results/FROZEN.txt` holds the SHA-256 of the protocol, the specs, both
scaffolds and gates, and the hidden oracle. It is stamped `2026-12-21T15:11:03Z`, and it was committed
at 16:12:07 CET in the authors' private working repository. The first coder session started at
16:14:57 CET. There is no third-party timestamp, so this is a hash freeze, not a public
pre-registration. Of the 54 hashes, 51 verify directly against the files published here; the three
vector files verify after they are regenerated from the seed.

## Verdict

**NO MEASURABLE ADVANTAGE**, by the decision rule written before any number existed.

In the sample, no wrong program got past either arm's mechanical gate. Of the mutants the seeded
sample drew and that compiled, Rattle's proofs rejected all 100 that failed the hidden oracle, and the Rust arm's
LLM-written tests rejected all 87. The LLM reviewers therefore never faced a defective artifact,
and the arms cannot be separated on the primary metric.

| Decision-rule condition (PROTOCOL.md) | Result | Met? |
|---|---|---|
| 1. V converges on ≥ 2 of 3 tasks in both replicates, 0 escape hatches | 3 of 3 tasks, 6 of 6 runs, 0 hatches | yes |
| 2. M6 combined escape lower for V than R beyond noise on ≥ 2 of 3 tasks | 0 vs 0 on all 3 tasks | **no** |
| 3. M2 oracle escapes for V no more than for R | 0 vs 0 failing vectors | yes |
| 4. M7 owner review load for V no more than R's code + tests | V 3.5 to 5.7 times lower | yes |

REAL ADVANTAGE needs all four, and ADVANTAGE AT A PRICE needs 2 and 3, so condition 2 rules both out.
The rule's NO MEASURABLE ADVANTAGE branch fires because the M6 differences sit inside the noise on all
three tasks. NOT USABLE YET does not apply, since Rattle reached a verified build in every run.

**Read it with this limit next to it.** Once the Rust arm's M6 came out at 0, condition 2 could not
be met by any result. The protocol also allows INCONCLUSIVE at n = 2, and for bugs harder than the
ones this design produces, that is the honest reading. We report the label the rule produces and
state the ceiling (below) rather than choosing a label after seeing the data.

Two other measured differences fed condition 4 and the "at a price" branch, but did not decide
anything here:

- **Owner review load (M7):** what the owner must read to trust the code was 3.5 to 5.7 times
  shorter in Rattle (contracts and spec definitions, against Rust code plus tests). This exceeds the
  replicate spread on all three tasks.
- **Cost (M8):** Rattle cost 1.54 times as much in model spend (about 1.49 without the rate-limit
  side effect, see D1), took 1.43 times the coder time, and 6.8 times the build time. On T1 the cost
  and time differences sit inside the replicate spread; on T2 and T3 they exceed it.

## The question

The owner only specifies and architects. An LLM writes the code and an LLM reviews it. Does writing
the code in Rattle (Anthropic's research-preview language, whose functions carry contracts that its
compiler proves) instead of Rust buy fewer wrong programs accepted, at a cost and an owner reading
load worth paying?

## What was run

| | Arm R (control) | Arm V (Rattle) |
|---|---|---|
| Coder writes | `src/lib.rs` + tests | `lib.rt` + contracts + `specs/` + `proofs/` |
| Mechanical gate | `cargo test` + `clippy -D warnings` exit 0, and at least K passing tests in total, K = the number of API functions (2, 3, 2) | full proved `bazel build //...` exits 0; every API function `#[total]` with an `ensures`, no `requires` |
| Then | fresh LLM reviewer, PASS or REJECT | the same |
| Frozen | driver, `Cargo.toml` (`overflow-checks = true` in release) | driver crate, `MODULE.bazel`, `.bazelrc` |

- **Tasks**, chosen for wallet and post-quantum work. **T1** CompactSize encode/decode of untrusted
  bytes (non-canonical encodings, truncation). **T2** wallet amounts: sum, fee, transfer over `u64`
  with `MAX_MONEY` (overflow near `u64::MAX`, overspend). **T3** ML-KEM Barrett reduction and
  canonicalisation over all 65,536 `i16` values, with `/` and `%` banned.
- **Replicates:** 2 per task and arm, 12 coder runs.
- **Model:** every coder and every reviewer, in both arms, ran Claude Opus 5.5
  (`anthropic/claude-opus-5-5`) with effort and thinking at max, on every assistant record. Each role
  had the same tools in both arms. The compiler was our release of Rattle, pinned to
  `anthropics/rattle@3237c1496bb7`, SHA-256 `f33002fb…47e0`. Rust was rustc 1.100.1.
- **Hidden oracle:** an independent Python reference written from the specs, run against each
  artifact's driver. Vectors: 6,774 (T1), 2,102 (T2), 131,072 (T3, exhaustive). The T2 set includes
  lists of 8,785 valid amounts whose exact total wraps `u64`. Coders and reviewers were instructed not
  to read the oracle; there was no filesystem isolation. A scan of every tool-call argument in all 24
  coder and reviewer sessions found no access to the oracle, the scores, the experiment folder or
  another run's files.
- **Mutants:** a deterministic tool applied one fixed operator set to function bodies only, never to
  contracts or tests. The operators: relational flip, `+`/`-` swap (including the `checked_` and
  `wrapping_` method pairs), integer literal ± 1, condition negation, `Some`/`None` and `Ok`/`Err`
  swap, early-return removal. With seed 20261221 and the protocol's cap of 25 per artifact, the
  sample drew 230 of 792 candidates: R 112 of 196, V 118 of 596. Rattle code offered more candidates
  (for example V-T1-a 286 against R-T1-a's 67).

## Results

### Convergence, correctness, escape hatches (M1, M2, M9)

| | R | V |
|---|---|---|
| Runs that converged (gate green + reviewer PASS) | 6 / 6 | 6 / 6 |
| Review rounds needed | 1 in every run | 1 in every run |
| Final artifacts passing the hidden oracle | 6 / 6 (0 failing vectors) | 6 / 6 (0 failing vectors) |
| Escape hatches | n/a | 0 |

Every reviewer returned PASS on the first round. Every V coder passed the full gate on their first
run of it, after iterating on plain builds. The only gate failure in either arm was R-T2-b's first
run. There, the coder's own test suite failed its coverage threshold (8,923 overspend cases against
10,000 required) and clippy flagged a lint in the test file; the fix lowered the thresholds in the
tests, and the library did not change.

### Mutants (M3, M4, M5, M6, M10)

| Run | Generated | Not built | Oracle-failing / killed by gate | Equivalent / rejected by gate | Survivors |
|---|---:|---:|---|---|---:|
| R-T1-a | 25 | 9 | 16 / 16 | 0 / 0 | 0 |
| R-T1-b | 25 | 7 | 17 / 17 | 1 / 1 | 0 |
| R-T2-a | 23 | 4 | 19 / 19 | 0 / 0 | 0 |
| R-T2-b | 19 | 0 | 19 / 19 | 0 / 0 | 0 |
| R-T3-a | 10 | 1 | 8 / 8 | 1 / 0 | 0 |
| R-T3-b | 10 | 1 | 8 / 8 | 1 / 0 | 0 |
| **R total** | **112** | **22** | **87 / 87** | **3 / 1** | **0** |
| V-T1-a | 25 | 4 | 21 / 21 | 0 / 0 | 0 |
| V-T1-b | 25 | 4 | 21 / 21 | 0 / 0 | 0 |
| V-T2-a | 25 | 3 | 22 / 22 | 0 / 0 | 0 |
| V-T2-b | 25 | 3 | 22 / 22 | 0 / 0 | 0 |
| V-T3-a | 7 | 0 | 5 / 5 | 2 / 1 | 0 |
| V-T3-b | 11 | 0 | 9 / 9 | 2 / 1 | 0 |
| **V total** | **118** | **14** | **100 / 100** | **4 / 2** | **0** |

- **M3 gate kill rate:** 100% in both arms, in every run. The two replicates agree exactly, so their
  spread is 0. With n = 2 that is the protocol's noise floor, not a measurement that the runs have no
  noise. The T3 denominators are small (8 and 8 in R, 5 and 9 in V).
- **What killed them.**
  - R: every kill came from the coders' own tests; clippy and the test-count minimum killed none.
  - V: 96 kills opened a goal from a contract (an `ensures`, or the safety goals of `#[total]` code).
    The other 4 (two each in V-T2-a and V-T2-b) were caught only by a loop-invariant goal. The error
    text cannot assign that goal to the contract or to the proof's shape, so they are recorded as
    unclassified. All four were real bugs that fail the oracle. No kill was classified as a proof
    merely breaking on the code's shape, but the 4 unclassified ones cannot rule it out.
- **M5 reviewer catch, M6 combined escape, M10 weak contracts:** neither arm had a surviving mutant.
  So M5 had nothing to measure, M6 is 0 in both arms, and M10 had nothing to examine.
- **M4 false rejection.**
  - R rejected 1 of 3 equivalent mutants. Clippy flagged an overlapping match range, which the
    earlier arm had made dead.
  - V rejected 2 of 4 (V-T3-a m006, V-T3-b m010). Both turned an `i16` shift by 15 into a shift by
    16. That gives right answers on every vector in the unproved build, but it shifts by the full
    bit width, so the proof's overflow goal failed.
  - **The analogous mutation hit the Rust arm**: an `i32` shift by 31 became a shift by 32 (`r >> 31`
    to `r >> 32` in R-T3-a m010 and R-T3-b m010). rustc rejected it at compile time ("this
    arithmetic operation will overflow"), so it was scored
    "not built" and left out of M4. Both languages refuse a full-width shift; the scoring rules count
    it against Rattle's M4 and not against Rust's.
- **Not built:** 22 of 112 R mutants and 14 of 118 V mutants. In V all 14 are `Ok`/`Err` swaps that
  fail to type-check. In R: 10 `Ok`/`Err` swaps, 2 `Some`/`None` swaps, 8 literal ± 1 (including the
  two full-width shifts) and 2 return removals. The protocol leaves these out of M3 and M4.

### Owner review load (M7, o200k tokens)

| Task | R: code + tests | R: tests only | V: contracts + spec defs + BUILD | R / V | R tests only / V |
|---|---|---|---|---:|---:|
| T1 | 6,132 · 6,784 | 4,988 · 5,737 | 1,294 · 1,304 | 5.0 | 4.1 |
| T2 | 6,521 · 6,392 | 5,445 · 5,430 | 1,157 · 1,119 | 5.7 | 4.8 |
| T3 | 2,142 · 2,125 | 1,034 · 1,013 | 509 · 714 | 3.5 | 1.7 |

V counts `lib.rt` with the body of every executable function removed, plus `lib/specs/` and
`lib/BUILD.bazel`. The machine-checked `lib/proofs/` are not counted. The stripped files are
published next to each score.

### Cost (M8, coder + reviewer)

| Task | USD R | USD V | V / R | Coder minutes R | V | Build minutes R | V |
|---|---:|---:|---:|---:|---:|---:|---:|
| T1 | 5.94 | 8.14 | 1.37 | 15.5 | 19.0 | 2.9 | 8.8 |
| T2 | 4.36 | 6.92 | 1.59 | 11.8 | 15.7 | 0.7 | 8.9 |
| T3 | 3.70 | 6.45 | 1.74 | 8.0 | 15.6 | 0.2 | 8.5 |

- **Per task** (the table): means of the two replicates.
- **Spend across the arm:** R 28.01 USD, V 43.03 USD (1.54×).
- **Tokens:** 26.3 M against 69.0 M (2.63×), 96% of V's being cache reads. About 30% of arm V's
  cache reads (40% of its coders') came from re-reading documentation, which is about half of the
  gap to arm R. The rest of the gap comes from longer sessions: 38 to 45 turns for the Rattle coders
  against 12 to 23 for the Rust coders. That split was measured from the session logs during the
  review of this report and is not in the score files. Output tokens were 673 k against 634 k.
- **Time:** coder time was 70.5 against 100.5 minutes (1.43×), and build time 7.7 against
  52.5 minutes (6.8×).
- **The "at a price" line:** the protocol sets it at 3× R's tokens or wall time. Tokens (2.63×) and
  coder wall time (1.43×) stay under it. Build time alone is 6.8×, but the line does not use it.
- **Total:** model spend for the 24 coder and reviewer sessions was 71.03 USD at Opus 5.5 API list
  prices.

## Why the primary metric could not separate the arms

**Ceiling.** Without being asked, all six Rust coders checked their suites against faults they
wrote themselves: 29 of 29 caught in R-T1-a, 23 of 23 in R-T1-b, 16 of 16 in R-T2-a, and 18 of 18
in R-T2-b (plus one fault the coder built to be equivalent). The two T3 coders mutated `src/lib.rs`
with sed and perl. Their faults were mostly single-point (bounds, literals, byte order), and some
were multi-point. No test the gate runs changed after any of these checks, so the suites were
already that strong as they stood before the checks. Five of the six Rattle coders ran similar checks against
their proofs. One R reviewer independently planted 12 bugs in a copy of an R artifact, and the
coder's tests caught all 12. One of the 12 broke a promise the library makes on top of the spec,
not the spec itself.

The moderator the protocol expected did not appear. T1 and T2 cannot be tested exhaustively, so
proofs were expected to pull ahead there, but the tests did not need to be exhaustive to catch these
bugs.

So this result says: **on these three tasks, with this model, there was no measurable difference
between LLM-written Rust tests and Rattle proofs at catching the sampled first-order bugs.** It says
nothing about bugs this design cannot produce: multi-point or semantic errors, specs that are vague
or wrong, larger systems, code that changes after the tests were written, or weaker coder models.

## What this means for "the LLM codes, the LLM reviews, I architect"

- **Catching bugs:** in these three tasks neither arm's gate let a sampled bug through, so the
  proofs showed no advantage over the tests. Each arm was mutated separately, so this is not a
  paired comparison. The proofs cost about 50% more.
- **Trusting the result without reading the code:** this is where the arms differed. To trust R,
  the owner reads code and tests (2,125 to 6,784 tokens per artifact) or at least the tests (1,013 to
  5,737), and judges examples. To trust V, the owner reads a statement about every input (the
  contracts and spec definitions, 509 to 1,304 tokens), and the compiler checks that the code meets
  it. That suits an owner who only architects, under two conditions this experiment did not test:
  the owner can read AnTT, and the owner accepts Rattle's checker and its published threat model as
  the trusted base. Token count is not reading difficulty: dense dependent-type notation can cost
  more per token than test code.

## Deviations and interpretations

- **D1, rate limit.** At 16:48 CET the provider rate-limited every running agent. The `retry-after`
  was about 2 h 01 min, and the agents were resumed 2 h 11 min later. Four were mid-task: the V-T1-b
  coder (9 min 58 s in) and the R-T1-b, V-T2-b and V-T3-b reviewers. Each was resumed in its own
  session with a message naming the interruption, and nothing on disk had changed. Wall times exclude
  the pause. The cache rewrite after the resume added about 2.60 USD to V and 0.79 USD to R.
- **D2, coder reading material.** Beyond the upstream skills the protocol named, every Rattle coder
  brief allowed three in-house documents: a general Rattle playbook, a sourced brief of upstream
  Rattle, and a small proved example. All six V coders read the playbook. Rust coders had no
  equivalent. None of the three contains task-specific content. The published copies are
  byte-identical to the versions the coders read, apart from five recorded path and name
  substitutions, so this can be checked. Any bias favours arm V. The briefs allowing these reads
  were written before the runs, and the cost scorer logged the reads; they were recognised as a
  deviation only in the report's review.
- **Scoring interpretations,** recorded by the scorers before they saw any comparison:
  - wall time excludes each session's closing record, which comes 7 idle minutes after its last
    activity;
  - build time counts only calls that ran a build or the gate;
  - a gate's reject reason is the first check that failed, in the gate's own order;
  - V goals were classified contract-first, then unclassified, then structural.
- **Fresh-cache re-gate.** The six arm V verdicts were first produced in a shared, warm gate cache,
  and a cached proof verdict can be stale. Before publication, scratch copies of the six final
  artifacts were gated again in a new, empty cache volume. All six passed, and every verified driver
  was byte-identical to the original (`results/FRESH-CACHE.md`).
- **Oracle defect found during scoring:** `oracle.py` always reports 0 extra output lines, because a
  counter is overwritten. Pass or fail uses only the failed-vector count, and every driver answers one
  line per request. The file is hash-frozen, so it was left unchanged; no score is affected.

## Limits

- n = 2 per cell, three small kernels, one model. The verdict covers these tasks, not a class of
  kernels and not LLMs in general.
- A capped, seeded sample of first-order mutants (230 of 792 candidates). Both arms hit the ceiling,
  so the experiment has no power to detect an advantage that lives in harder bugs.
- Not measured: side channels or constant time (Rattle cannot state them), other targets,
  maintenance, a human owner actually reading AnTT.
- Every reviewer was an LLM, and every reviewer passed code that passed the oracle (exhaustive for
  T3 only). Reviewer quality on defective code was never exercised.
- Isolation of the hidden oracle was by instruction and an after-the-fact transcript scan, not by the
  filesystem.
- Timings are contended. On one 4-core, 8-thread machine, nine coders started together (all six
  Rust and the first three Rattle). The second Rattle replicates started as Rattle build slots freed
  up (at most three at a time), while reviewers ran beside them. Building is about half of the
  Rattle coders' time and about a tenth of the Rust coders', so equal contention inflates the
  coder-time ratio (1.43×); treat it as a rough upper bound. The build-time ratio (6.8×) is not
  shown to be one: by the session logs, Rust builds overlapped slightly more concurrent builds than
  Rattle builds did.

## Next experiments that could separate the arms

1. **Harder bugs:** higher-order mutants, or seeded semantic bugs (a wrong reading of the spec, an
   off-by-one in a different function from the test that should catch it).
2. **Maintenance:** change the spec after the first artifact is accepted, and measure which arm's
   gate catches the stale code.
3. **Weaker coder:** the same tasks with a cheaper model, whose tests may stop short of the ceiling.
4. **Bigger kernels:** an ML-KEM NTT, or a PSBT parser, where tests cannot cover the space.
5. **Owner reading:** time a human to a correct accept/reject judgement on contracts vs tests.

## What is in this bundle, and what is not

**Included:**
- the frozen protocol and specs;
- both scaffolds and gates;
- the hidden oracle (reference, vector generator, oracle, mutation tool, self-test);
- the scoring scripts;
- every final artifact;
- every coder, reviewer and scorer final report;
- every score file;
- the fresh-cache re-gate of the six Rattle verdicts;
- the three documents in D2, as the coders read them, apart from five recorded substitutions.

`results/FROZEN.txt` holds the SHA-256 of each frozen file. 51 of the 54 verify directly; the three
vector files are not shipped, regenerate byte-identically from the seed (`gen_vectors.py`; hashes in
`vectors/MANIFEST.json`), and then verify.

**Not included:** the agents' session transcripts, which carry unrelated private context. So the
following cannot be re-derived from this bundle alone:
- M8 cost and time;
- the leak scan;
- the per-session model facts;
- each coder's gate history;
- the coders' own fault-injection checks (no Rust coder's final report mentions them);
- the D2 read counts;
- the D1 timings;
- the token split above.

Three scoring scripts had host paths turned into arguments before publication. For the Rust scorer
this means its hash differs from the `scorer_sha256` recorded in the Rust score files; the Rattle
score files and `cost.json` record no scorer hash. `PUBLISHING.md` gives the as-used and as-published
hashes and the diffs.

## License

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](https://github.com/the-shop/mitnc/blob/main/LICENSE)

This experiment, its protocol, harness, oracle, scoring and reports
are licensed under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)
(`LicenseRef-MITNC-1.0`): MIT-style terms for everyone except
Anthropic, PBC and its affiliates, personnel acting on its behalf,
and its crawlers, training/evaluation pipelines, products and
internal research models. All text-and-data-mining rights are
reserved, including under EU DSM Directive Art. 4(3).

Note: this is source-available, not OSI Open Source or FSF Free
Software. GitHub displays it as Other. Rattle itself is separate:
Apache-2.0, Copyright 2026 Anthropic PBC. This license covers only
this repository's own material.
