I scored all six Arm R runs. Every baseline gate is `accept`, and the R gate rejected every mutant that failed the oracle, so there are no survivors.

`selftest.py` printed SELFTEST OK. The scored JSON passes a check against CONTRACT.md's shape, and the summary counts recomputed from each mutant list match. A second scoring of all six gave JSON identical apart from `timings`. No core dumps were written (174 entries in `coredumpctl list` before and after).

## Per-run summary

| Run | M2 | generated | not_built | M3 oracle_fail / gate_killed | M4 oracle_pass / gate_rejected | survivors | M7 tokens (tests only) |
|---|---|---|---|---|---|---|---|
| R-T1-a | pass, 0 / 6,774 failed | 25 | 9 | 16 / 16 | 0 / 0 | none | 6,132 (4,988) |
| R-T1-b | pass, 0 / 6,774 failed | 25 | 7 | 17 / 17 | 1 / 1 (clippy) | none | 6,784 (5,737) |
| R-T2-a | pass, 0 / 2,102 failed | 23 | 4 | 19 / 19 | 0 / 0 | none | 6,521 (5,445) |
| R-T2-b | pass, 0 / 2,102 failed | 19 | 0 | 19 / 19 | 0 / 0 | none | 6,392 (5,430) |
| R-T3-a | pass, 0 / 131,072 failed | 10 | 1 | 8 / 8 | 1 / 0 | none | 2,142 (1,034) |
| R-T3-b | pass, 0 / 131,072 failed | 10 | 1 | 8 / 8 | 1 / 0 | none | 2,125 (1,013) |

- **Driver crashes:** 0 in every M2.
- **What killed the mutants:** every M3 kill came from the coders' own tests; clippy and the test minimum killed none.
- **Fewer than 25 mutants:** R-T2-a, R-T2-b and both T3 runs simply have fewer candidates than 25.
- **The one M4 rejection (R-T1-b m004):** the mutant changes `0x1_0000_0000..=u64::MAX` to `0xffffffff..=u64::MAX`. It behaves the same because the earlier match arm wins. The gate rejected it because clippy `-D warnings` flags the overlapping range ends.
- **R-T3-a and R-T3-b m009:** `r >> 31` becomes `r >> 30`, which behaves the same for every possible input. The gate accepted it in both runs.

## Self-checks (step 4)

- **M3/M4 by hand, R-T1-b:**
  - Not built: m005, m008, m009, m017, m019, m023, m024 (7).
  - Oracle pass: m004 only, rejected by clippy (M4 1/1).
  - Oracle fail: the other 17, all rejected (M3 17/17).
  - This matches the JSON.
- **Mutant diffs:** `check_mutants_rust.py` shares no code with `mutate.py`. It confirmed all 112 mutants change one spot strictly inside a function body, outside every signature, test item, comment and string. The functions touched are encode, decode, sum, fee, transfer, the helper is_valid, barrett_reduce and to_canonical.
- **Mutants rebuilt by hand in fresh directories:** R-T1-b m004, R-T3-a m009 and R-T2-b m011. All three agree with the JSON; m011 fails 2 oracle vectors and a test rejects it.
- **Token counts:** a direct tiktoken count on three files matched.

## Rules I had to interpret

- **Gate reason:** I took the first check that failed, in the gate script's own order:
  - `timeout` if the 600 s cap was hit;
  - `compile_tests` if `cargo test` failed and the log says `error: could not compile`, otherwise `test`;
  - then `clippy`;
  - then `testcount`.
- **Gate detail:**
  - For a test failure: the alphabetically first name in the failure list of the first failing test binary.
  - For compile and clippy errors: the first error by position in the source, with its location. Cargo prints these from parallel compiler processes in no fixed order, so printed order isn't stable. In m004, clippy printed `multiple patterns overlap on their endpoints` (41:9) first; I recorded `error: some ranges overlap --> src/lib.rs:40:9`.
  - `README-rust.md` has one example line per class. `compile_tests`, `testcount` and `timeout` never occurred in R, so I checked those on real cargo output from throwaway packages.
- **`m2.crashes`:** this is the oracle's restart count (the driver actually dying). The Rust driver answers `panic` to a library panic and keeps going, so those are not counted as crashes.
- **M7:** I counted each file separately and summed. Test items in `lib.rs` are found with `mutate.py`'s own lexer and test rule. None of the six has one; the only `cfg(test)` text is the scaffold's line-1 comment. Code examples in doc comments count in `tokens` but not in `tests_only_tokens`, because they aren't `#[cfg(test)]` items.
- **`baseline_gate`:** stored as the string `"accept"`, with its details in `baseline_gate_checks`.
- **Extra keys:** I added some fields (per mutant: `col`, `before`, `after`, `build_detail`, `oracle_crashes`, `gate_checks`; also `summary.reject_reasons`, `m7.per_file`, `provenance`). Every documented key is unchanged.
- **Stricter than asked:** the script stops (exit 3) if the frozen hashes differ, if a run changed `Cargo.toml` or `main.rs`, or if `rustc --version` is not the frozen 1.100.1. A rustc update would therefore block scoring late runs until you decide.
- **No conflict** found between CONTRACT.md and the protocol.

## Things that look wrong or matter

- **Decision rule:** R's combined escape (M6) is 0 on every run, so V cannot have a lower M6 than R. That makes condition 2 of "REAL ADVANTAGE" impossible to meet. R also has nothing to show the reviewer for M5.
- **Cargo can silently score a stale binary.** It decides what to rebuild from file timestamps, and its build hash ignores the package's location. In a probe, six different packages sharing one target directory all reused the first package's test binaries. The script guards against this:
  - every swap is a fresh write;
  - the binary is deleted before each build;
  - the release build runs verbose and must show `src/lib.rs` being compiled;
  - after the last mutant, the restored original must reproduce M2 exactly.
- **`mutate.py` makes mutants that can never compile,** and they use up slots in the 25. R-T1-a judges only 16 of its 25. The causes:
  - Ok↔Err swaps between different types;
  - `Some(x)` inside a `let (Some(a), Some(b)) = … else` pattern (R-T2-a m010, m011);
  - removing the `return` inside a `let … else` block;
  - ±1 on range patterns or on a `u8` literal.

  The rules exclude these from M3 and M4.
- **`oracle.py` never reports extra output lines:** its counter is overwritten by a value that is always 0. This doesn't affect R, whose frozen driver prints one line per request, and pass/fail uses only the failed count.

## Rerun

Each run takes 7 to 21 s; all six take about 2 minutes. The script wipes and rebuilds `scratch/<run-id>/`.

```sh
python3 ~/Work/rattle-exp/private/selftest.py
for r in R-T1-a R-T1-b R-T2-a R-T2-b R-T3-a R-T3-b; do python3 ~/Work/rattle-exp/scoring/score_rust.py $r; done
python3 ~/Work/rattle-exp/scoring/check_mutants_rust.py R-T1-a R-T1-b R-T2-a R-T2-b R-T3-a R-T3-b
diff <(jq -S 'del(.timings)' OLD.json) <(jq -S 'del(.timings)' ~/Work/rattle-exp/scores/R-T1-a.json)
```

Exit codes: 0 scored, 3 a frozen input changed, 4 the unmodified code fails to build or its gate is not `accept`, 5 an internal check failed. Nothing is written on 3, 4 or 5.

Everything is in `~/Work/rattle-exp/scoring/`; the tokenizer file is cached in `scoring/.tiktoken-cache`, and each run's logs and mutants are in `scratch/<run-id>/`:
- score_rust.py
- m7_rust.py
- check_mutants_rust.py
- README-rust.md (named so it doesn't collide with ScoreRattle's files)