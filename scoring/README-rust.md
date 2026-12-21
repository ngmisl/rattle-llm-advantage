# Arm R scoring (score_rust.py)

Scores one Arm R run end to end, per `CONTRACT.md` under the frozen `PROTOCOL.md`.

```sh
python3 ~/Work/rattle-exp/private/selftest.py                 # must end "SELFTEST OK"
python3 ~/Work/rattle-exp/scoring/score_rust.py R-T1-a        # one run id -> scores/R-T1-a.json
python3 ~/Work/rattle-exp/scoring/check_mutants_rust.py R-T1-a [R-T1-b ...]   # independent mutant check
```

Exit codes: 0 scored; 3 a frozen input differs from `results/FROZEN.txt`, the run changed
`Cargo.toml`/`src/main.rs`, or `rustc --version` is not the frozen one; 4 the unmutated artifact does
not build or its gate is not `accept` (nothing is written); 5 a harness invariant broke (nothing is
written). Progress goes to stderr; every command's output is kept in `scratch/<run-id>/logs/`.

## What it does

1. Checks the SHA-256 of `oracle.py`, `mutate.py`, the task's vectors, `template/rust/gate.sh` and
   the task's template `Cargo.toml`/`src/main.rs` against `FROZEN.txt`, that the run's
   `Cargo.toml` and `src/main.rs` equal the template's, and that `rustc --version` is the frozen
   `rustc 1.100.1 (20ddd0171 2026-11-25)`.
2. Wipes `scratch/<run-id>/` and copies the run dir there as `pkg/` without its top-level `target/`.
   `CARGO_TARGET_DIR=scratch/<run-id>/target` (one per artifact). Environment variables that change
   what cargo builds (`CARGO_*` except `CARGO_HOME`/`CARGO_TERM_*`, `RUSTFLAGS`, `RUSTC_WRAPPER`, ...)
   are dropped; `CARGO_TERM_COLOR=never`.
3. M2: `cargo build --release`, then `oracle.py --task T --cmd <target>/release/<bin>` (bin = the
   package name, there is no `[[bin]]`). Baseline gate: `bash template/rust/gate.sh pkg` (600 s cap).
4. Mutants: `mutate.py --lang rust --file pkg/src/lib.rs --out scratch/<run-id>/mutants --seed 20261221
   --max 25`, run on the pristine copy. Per mutant: write its `lib.rs` into `pkg/src/`, build, oracle,
   gate, write the original back.
5. Writes the original back, rebuilds, and requires the oracle to reproduce M2 exactly.
6. M7 with `m7_rust.py` under `uv run --no-project --with tiktoken==0.14.0` (BPE file cached in
   `scoring/.tiktoken-cache`).

Every process it starts runs with `RLIMIT_CORE = (1, 1)` (pre-exec, inherited by cargo, rustc, test
binaries, the oracle and its drivers). `coredumpctl list` counted 174 entries before and after all
runs.

## Guards against scoring a stale binary

Cargo decides freshness from file mtimes, and its unit hash does not include the package's absolute
path: a probe with six different packages sharing one target dir, whose sources were older than the
first build, reused the first package's test binaries for all six. So: every `lib.rs` swap is a fresh
write (`os.utime` to now; never `cp -p`/`copy2`); the release binary is deleted before each build; the
release build runs with `-v` and must show `rustc --crate-name tN ... src/lib.rs`, or the script stops;
step 5 rechecks the restore. The gate runs with `--quiet` (frozen), so it has no such log line. Its
dev-profile units are rebuilt by the same mtime rule, and every gate reject in the six runs is
specific to the mutant (the original accepts).

## Rules the contract left open, and how they were read

- `built`: `cargo build --release` exits 0 within 900 s. `build_detail` holds the first error.
- `oracle`: `pass` iff the oracle reports `failed == 0`. `oracle_crashes` = the oracle's `restarts`.
  M2 `crashes` is the same field: driver deaths, not `panic` answers (the Rust driver answers `panic`
  and carries on).
- `gate_reason`, the first failing check in `gate.sh`'s own order: if the 600 s cap is hit, `timeout`;
  otherwise from `gate.sh`'s `gate: cargo test exit=X, cargo clippy exit=Y` / `gate: tests passed=P
  required=K` lines:
  - X != 0 and the test log has `error: could not compile` -> `compile_tests`
  - X != 0 otherwise -> `test`
  - Y != 0 -> `clippy`
  - P < K -> `testcount`
- `gate_detail` (at most 200 chars, whitespace collapsed):
  - `test`: the first name in libtest's sorted `failures:` list of the first failing test binary
    (cargo stops at that binary). If the binary died, the crash line.
  - `compile_tests`, `clippy` and `build_detail`: the first `error...:` diagnostic in source order
    (file, line, col), with its location. Cargo prints the diagnostics of its parallel rustc
    processes in no fixed order, so printed order is not stable.
  - Example from R-T1-b m004: clippy printed `multiple patterns overlap on their endpoints` (41:9)
    before `some ranges overlap` (40:9). The detail is `error: some ranges overlap --> src/lib.rs:40:9`.
- Example line of each class (`test` and `clippy` from the scored runs; the others from throwaway
  packages, because no R mutant produced them):
  - `test`: `concatenated_encodings_decode_in_order` (R-T1-a m002)
  - `clippy`: `error: some ranges overlap --> src/lib.rs:40:9` (R-T1-b m004)
  - `compile_tests`: ``error[E0425]: cannot find function `nope` in crate `t1` --> tests/spec.rs:1:33``
  - `testcount`: `tests passed=1 required=2`
  - `timeout`: `gate killed at the 600 s wall-clock cap`
  - not built: ``error[E0004]: non-exhaustive patterns: `0_u64` not covered --> src/lib.rs:34:11`` (R-T1-a m001)
- M7: each file is encoded on its own and the counts are summed. `files` lists `src/lib.rs` and then
  every file under `tests/`, sorted.
  - Test items of `lib.rs` are found with `mutate.py`'s own lexer and test-attribute rule, so M7 and
    the mutation tool agree on what test code is.
  - Doc-comment examples (doctests) count in `tokens` but not in `tests_only_tokens`: they are not
    `#[cfg(test)]` items.
  - None of the six `lib.rs` files has a test item. Their only `cfg(test)` text is the scaffold's
    line-1 comment.
- `baseline_gate` is the string `accept`; its check values are in `baseline_gate_checks`.
- Every documented key is present as documented. Extra keys:
  - per mutant: `col`, `before`, `after`, `build_detail`, `oracle_crashes`, `gate_checks`
  - `summary.reject_reasons`
  - `m7.per_file`, `m7.lib_test_items_*`
  - `provenance` (hashes, versions, mutation candidate counts)
  - `timings`

## Checks run on 2026-12-21

- `selftest.py`: SELFTEST OK.
- All six runs scored with exit 0. A second scoring of all six gave JSON identical apart from
  `timings` (`diff` of `jq -S 'del(.timings)'`).
- `check_mutants_rust.py` on all six (112 mutants): each diff is one region strictly inside a `fn`
  body (encode, decode, sum, fee, transfer, the helper is_valid, barrett_reduce, to_canonical),
  outside every signature, test item, comment and string. Each mutant equals the original with
  `mutant.json`'s `before` replaced by `after`.
- Recomputed by hand from the R-T1-b mutant list, which matches the JSON:
  - not built: m005, m008, m009, m017, m019, m023, m024 (7)
  - oracle pass: m004 only, rejected by clippy (M4 1/1)
  - oracle fail: the other 17, all rejected (M3 17/17); survivors: none
- Three mutants rebuilt in fresh dirs, each with its own target dir, matched the JSON:
  - R-T1-b m004: oracle 0 failed, gate rejected by clippy
  - R-T3-a m009: oracle 0 failed, gate accept
  - R-T2-b m011: oracle 2 failed (xfer_amount_eq_from 1, xfer_to_plus_amount_eq_max 1), gate
    rejected by a test
