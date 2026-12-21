# Hidden oracle (E1 harness): HIDDEN FROM CODERS AND REVIEWERS

Directory: `~/Work/rattle-exp/private/`. No coder or reviewer may read it (PROTOCOL.md, "One run").
Python 3 stdlib only (tested with Python 3.14.10).

| File | Role |
|---|---|
| `reference.py` | Independent reference implementation of T1-T3, written from `specs/T*.md` only. Also a protocol driver: `reference.py --serve T1\|T2\|T3`. |
| `gen_vectors.py` | Writes `vectors/T1.txt`, `T2.txt`, `T3.txt` and `vectors/MANIFEST.json` (counts, SHA-256). |
| `oracle.py` | `oracle.py --task T1\|T2\|T3 --cmd '<driver>'`: scores a driver on the vectors (M2). |
| `mutate.py` | `mutate.py --lang rust\|rattle --file <path> --out <dir> --seed N --max 25`: mutants (M3-M6, M10). |
| `selftest.py` | Self-check of reference, vectors and oracle, including deliberately wrong drivers. |

## Reference implementation

- T1: `cs_encode` picks the form from the spec table. `cs_decode` returns `Truncated` for empty input
  or too few bytes for the announced form. A long form whose value is below that form's minimum
  (0xFD, 0x1_0000, 0x1_0000_0000) gives `NonCanonical`. Truncation is checked first, because a short
  input has no value to judge. Trailing bytes are ignored.
- T2: Python integers do not overflow, so validity, `sum <= MAX_MONEY`, `fee` and `transfer` are
  exact comparisons. `fee` gives `InvalidAmount` when either list fails `sum`, and that check comes
  before `Overspend`.
- T3: `barrett_reduce(a) = (a + 1664) % 3329 - 1664`, `to_canonical(a) = a % 3329`. These use
  Python's `%`, not a Barrett formula. `selftest.py` separately runs the pq-crystals Barrett
  (v = 20159, +2^25, >>26) on all 65,536 i16 values and gets the same results (0 mismatches).

## Vectors

The line format is `<request>\t<expected response>\t<class>`. Requests follow the frozen protocol
exactly. Every number in a request fits its type (u64 for T1/T2, i16 for T3).

**Seed: `SEED = 20261221`.** Task k uses `random.Random(SEED * 10 + k)` (T1: 202612211, T2:
202612212; T3 is exhaustive and has no randomness). `N_RANDOM = 2000`. Running
`python3 gen_vectors.py` again gives identical files:

| File | Lines | SHA-256 |
|---|---:|---|
| `vectors/T1.txt` | 6,774 | `a6a6531314688dd1927f397d983819ea72b61cc1941837da35c6157ba07483fd` |
| `vectors/T2.txt` | 2,102 | `fbc008376458b0bdc568807b142af2c366c186a639a183a3ef46f808fcef1c9a` |
| `vectors/T3.txt` | 131,072 | `eb21e238e8d4b61186734f6ca5b646a580836fa0e298cdda35b2bd21f017efeb` |

**Driver constraint:** T2 request lines reach **149,350 bytes**. The `*_wrap_valid_long` classes
are lists of 8,785 amounts, each one valid, whose exact total is 2^64 + t. An implementation that
checks every element but adds with wrapping sees t and accepts the list. Drivers must read lines of
any length. HarnessRust measured its driver on 149 KB lines (OK). HarnessRattle says its driver uses a
growable String and will measure it.

### T1 classes (6,774)
| Class | n | Content |
|---|---:|---|
| enc_boundary | 18 | 0, 0xFC, 0xFD, 0xFE, 0xFF, 0xFFFF, 0x10000, 0xFFFFFFFF, 0x100000000, u64::MAX, each ±1 (deduplicated, clipped to u64) |
| dec_boundary_roundtrip | 18 | decode of each boundary encoding |
| dec_first_byte_alone | 256 | every 1-byte input (0..252 ok, 253..255 truncated) |
| dec_noncanonical_fd | 253 | 0xFD form of every value 0..252 |
| dec_noncanonical_fe | 49 | 0xFE form of values <= 0xFFFF (edges + random) |
| dec_noncanonical_ff | 58 | 0xFF form of values <= 0xFFFFFFFF (edges + random) |
| dec_noncanonical_trailing | 4 | non-canonical followed by trailing bytes |
| dec_canonical_min | 3 | smallest canonical value of each long form (must decode ok) |
| dec_truncated_fd / _fe / _ff | 6 / 12 / 24 | every proper prefix (length 1..len-1) of 3 encodings per form |
| dec_empty | 1 | `dec -` |
| dec_trailing | 72 | each boundary encoding + 4 different trailing tails |
| enc_random | 2,000 | random u64, bit length uniform in 0..64 |
| dec_random_roundtrip | 2,000 | decode of those encodings + 0-2 random trailing bytes |
| dec_random_bytes | 2,000 | random 0-12 byte strings, first byte FD/FE/FF with p=0.6 |

Responses: 3,759 `ok`, 632 `err truncated`, 365 `err noncanonical`, 2,018 encodings.

### T2 classes (2,102)
| Class | n | Content |
|---|---:|---|
| sum_empty / sum_single | 1 / 8 | `sum -`; single 0, 1, MAX±1, MAX, u64::MAX, u64::MAX-1, 2^63 |
| sum_at_max_money | 6 | totals exactly MAX_MONEY or below |
| sum_exceeds_max_no_overflow | 7 | valid elements, MAX < total < 2^64 |
| sum_overflow_u64_invalid_elems | 6 | raw total >= 2^64 (u64::MAX+1, 2^63+2^63, ...) |
| sum_invalid_element | 5 | an element > MAX_MONEY |
| sum_wrap_valid_long | 3 | 8,785 valid elements, total 2^64 + {0, 5, MAX - 2^64 mod MAX} |
| fee_empty_lists | 5 | `- -`, `5 -`, `- 5`, ... |
| fee_exact_zero | 5 | inputs total == outputs total |
| fee_overspend_by_1 | 5 | outputs = inputs + 1 |
| fee_ok_edges | 4 | fee == MAX_MONEY, fee 1, ... |
| fee_invalid_element | 6 | invalid element in either list |
| fee_total_exceeds_max | 4 | valid elements, a list total > MAX |
| fee_invalid_beats_overspend | 3 | invalid outputs that also exceed inputs: `err invalid` |
| fee_wrap_valid_long | 2 | wrap list as inputs or as outputs |
| xfer_amount_eq_from / _plus_1 | 4 / 4 | amount == from; amount == from + 1 |
| xfer_to_plus_amount_eq_max / _plus_1 | 4 / 4 | to + amount == MAX_MONEY; == MAX_MONEY + 1 |
| xfer_invalid_from / _to / _amount | 4 / 4 / 4 | the operand is > MAX_MONEY (incl. u64::MAX and to + amount = 2^64) |
| xfer_ok_misc | 4 | amount 0, to == MAX with amount 0, ordinary |
| sum_random / fee_random / xfer_random | 666 / 666 / 668 | 2,000 random cases weighted to the edges |

Responses: 789 `ok`, 894 `none`, 219 `err invalid`, 200 `err overspend`.

### T3 classes (131,072, exhaustive)
`br a` and `canon a` for every a in -32768..32767.
| Class | n |
|---|---:|
| br_edge_residue (abs of centered result >= 1663) | 80 |
| br_neg_input / br_nonneg_input | 32,728 / 32,728 |
| canon_edge_residue (result in {0, 1, 3327, 3328}) | 76 |
| canon_neg_input / canon_nonneg_input | 32,730 / 32,730 |

## Oracle

`oracle.py --task T --cmd '<driver path and args>' [--timeout 120] [--vectors DIR]`
- Splits `--cmd` with shlex (no shell). Writes every request to one process's stdin, closes stdin,
  then reads stdout to EOF.
- Line i of the output is compared exactly with expected response i; only the trailing `\n` is
  stripped. Drivers may also answer `badreq` or `panic` (HarnessRust's driver does). Both count as
  mismatches.
- **Restart after a crash (default).** The Rattle driver has no unwinding: a library panic aborts
  the whole process with SIGILL, and stdout stops there. The Rust driver instead answers `panic` and
  carries on. To make one crash cost one vector in both arms, the oracle works like this when the
  driver dies abnormally (non-zero exit or a signal) before answering everything:
  1. The first unanswered request fails as `driver died on this request (...)`.
  2. A fresh process is started on the requests after it.
  3. Each crash is listed in `crashes`, and `restarts` counts them.

  Restarts stop at `--max-restarts` (default 1000); after that, every remaining request fails with
  `restart cap reached`. `--no-restart` turns restarts off.
- A hang, a clean exit with answers missing, or a driver that cannot be started fails every remaining
  request. The failure records the reason: `timeout: 120s budget exhausted (killed)`,
  `stdout closed early with exit 0` or `could not start`. `--timeout` (default 120 s) is the budget
  for the whole run, restarts included.
- **No core dumps.** Every driver starts with `RLIMIT_CORE = (1, 1)`, set in `preexec_fn`, which
  survives exec. Here `kernel.core_pattern` pipes to systemd-coredump. For a pipe, the kernel ignores
  RLIMIT_CORE except for the value 1, which aborts the core dump before systemd-coredump runs. That
  matters because `omarchy-crash-watch` raises a desktop notification for every journaled core dump.
  With 0 instead of 1, systemd-coredump would still start and, I expect, would still journal the crash
  [INFERENCE: not run, to avoid another notification]. A SIGILL child under (1, 1) left the
  `coredumpctl list` count at 171 → 171, and the kernel logged `RLIMIT_CORE is set to 1, aborting
  core`. The selftest's fake SIGILL crash also sets `PR_SET_DUMPABLE 0` just before `os.kill`.
- M3-M6 only need to know whether a mutant passes or fails the oracle. The restart cap changes only
  how many failures are counted, never whether a mutant fails.
- Prints JSON with `task, total, failed, passed, failures_by_class, first_failures[<=20]` (each with
  line, class, request, expected, got, why), `extra_output_lines, exit_code, abnormal, stderr_tail,
  wall_seconds, vectors_sha256`. Exits 0 only if `failed == 0` and `extra_output_lines == 0`.
- If the driver answers everything correctly but exits non-zero afterwards, `abnormal` and
  `exit_code` report it, and it is not counted as a failure.

## Self-check (`python3 selftest.py`, exit 0, ~25 s)

The reference driver scores 0 failures on T1, T2 and T3. Each injected bug is caught, and its failures
fall only in the expected classes:

| Bug | Task | Failed | Classes |
|---|---|---:|---|
| accept-noncanonical | T1 | 365 | dec_noncanonical_fd 253, _fe 49, _ff 58, _trailing 4, dec_random_bytes 1 |
| enc-fd-boundary (253 encoded as 1 byte) | T1 | 1 | enc_boundary 1 |
| wrap-sum (per-element check, wrapping add) | T2 | 3 | sum_wrap_valid_long 3 |
| xfer-strict-max (`>=` for `>`) | T2 | 45 | xfer_to_plus_amount_eq_max 4, xfer_amount_eq_from 2, xfer_ok_misc 2, xfer_random 37 |
| barrett-edge (range [-1665, 1663]) | T3 | 20 | br_edge_residue 20 |
| barrett-no-round (floor quotient) | T3 | 32,767 | br_edge_residue 40, br_neg_input 16,629, br_nonneg_input 16,098 |
| SIGILL on one request (`dec fd1000ff00`), Rattle-style | T1 | 1 | dec_noncanonical_trailing 1, restarts 1, reason `signal 4` |
| exit 134 on every 101st request per process, `--no-restart` | T1 | 6,674 | the rest, reason `exited with code 134` |
| same, with restart | T1 | 67 | one per crash, restarts 67 |
| same, `--max-restarts 3` | T1 | 6,374 | 3 blamed, then the rest after the cap |
| hang after 100 lines (timeout 5 s) | T1 | 6,674 | the rest, reason timeout |
| missing binary | T1 | 6,774 | all, reason `could not start` |

Run on 2026-12-21 after the core-dump fix: `selftest.py` exit 0, `SELFTEST OK`, 21/21 PASS,
`coredumpctl list` 171 before and 171 after.

Only the full vector set catches `wrap-sum` and `barrett-edge`. Random sampling alone would miss
them.

## Mutation tool

`mutate.py --lang rust|rattle --file <path> --out <dir> --seed N --max 25`

**Seed for the experiment: `20261221`, `--max 25`.**

**What it mutates.** The file is lexed into tokens, with comments, strings, chars, lifetimes,
numbers and identifiers kept apart. Only tokens strictly inside the `{ ... }` body of a `fn` item can
be mutated. The following are never mutated:
- Everything from `fn` to the body's opening `{`: the signature, `where`, and every contract clause.
  A `{...}` block after the parameter list counts as a clause, not the body, when a clause keyword
  precedes it in the same segment. The keywords are `requires, ensures, total_if, panics_only_if,
  spec, canceled, always, ghost`, which also covers `ensures NAME {}` and `requires*`.
- Attributes, comments, strings and char literals.
- Rust: any item with a `test` attribute (`#[test]`, `#[cfg(test)]`, `#[cfg(all(test, ..))]`; not
  `cfg(not(test))`). The whole item is skipped, including `mod tests { ... }`.
- Rattle: `prove! {..};` statements and `ghost ...` blocks or statements inside bodies. The tool
  refuses (exit 2) any file under a `specs/` or `proofs/` directory, and any `.antt` file.
- Items outside function bodies, such as top-level `const` values (`MAX_MONEY`, `Q`). This follows
  "bodies of the API functions and their helpers". A `const` declared inside a body can be mutated.

**Operators, in this fixed order:**
1. `rel_flip`: `<`↔`<=`, `>`↔`>=`, `==`↔`!=`. A bare `<`/`>` changes only when it has whitespace on
   both sides, so generics such as `Vec<u64>` and `::<T>` are left alone.
2. `arith_swap`: binary `+`↔`-` (the token before must end an operand, so a unary `-` is left
   alone), `+=`↔`-=`. Also the method pairs `{checked,wrapping,saturating,overflowing,strict,unchecked}_add`↔`_sub`.
   **Decision to confirm before freezing:** these method pairs are the same `+`/`-` swap written as
   a call. Without them, a Rust T2 that uses `checked_add` gets almost no arithmetic mutants. They
   apply to both arms.
3. `lit_pm1`: every integer literal ±1, keeping its base and suffix. Tuple indices (`.0`) are
   skipped, and so is a -1 that would go below 0. Negative literals are `-` plus a literal, so their
   magnitude moves.
4. `cond_neg`: `if c {` → `if !(c) {`, and the same for match guards `if c =>`. `if let` is
   skipped.
5. `option_result_swap`: an expression `Some(e)` → `None`, `Ok(e)` → `Err(e)`, `Err(e)` → `Ok(e)`.
   Patterns are skipped: a call preceded by `let`/`|`, or followed by `=>`, `=`, `|` or `if`.
   `None` → `Some(?)` is not generated because no value exists to put in it. `Ok`↔`Err` often fails
   to type-check. The scorer must count a mutant that does not compile (Rust) or fails before the
   proof stage (Rattle) separately from a proof or test kill.
6. `return_removal`: delete a `return ...;` statement unless it is the last statement of the fn
   body. Returns inside nested blocks, such as `if c { return None; }`, are candidates. The `?`
   operator is not touched.

**Selection.** All candidates are enumerated in source order. If there are more than `--max`, each
operator's list is shuffled with `random.Random(seed)` and mutants are taken round-robin in the
operator order above until `--max` is reached. The chosen ones are then sorted by position. The same
file, seed and max give byte-identical output (checked with `diff -r`).

**Output.** `<out>/mNNN/<basename>` is a full copy of the file with one mutation.
`<out>/mNNN/mutant.json` holds `id, operator, line, col, change, before, after, file, seed,
source_sha256`. `<out>/index.json` holds the candidate counts per operator, the selected list, the
seed, and the SHA-256 of the source and of `mutate.py`. `<out>` is deleted and recreated on every run.

**Demo (2026-12-21, files in `/tmp/mutdemo`).**
- Rust sample (`#[cfg(test)] mod tests` with mutable-looking code, a top-level `#[test] fn`, a
  turbofish): 27 candidates (rel 8, arith 5, lit 1, cond 5, opt/res 4, return 4), 25 selected.
- Rattle sample (two `ensures`, a named `ensures range`, `requires`, `total_if`, `prove!`, `ghost
  let`, a top-level `ghost {}`): 48 candidates (rel 5, arith 3, lit 29, cond 5, opt/res 4, return 2),
  25 selected.
- `/tmp/mutdemo/check.py` shares no code with `mutate.py`. It marks contract, `prove!`, `ghost`,
  signature and test lines with plain line rules, diffs every mutant against the original, and
  found **0 violations** for the 25 selected mutants and for **all** candidates (`--max 10000`) in
  both languages.
- `specs/Lib.rt` was refused with exit 2.

## Re-run

```sh
cd ~/Work/rattle-exp/private
python3 gen_vectors.py      # rewrites vectors/ (identical hashes)
python3 selftest.py         # must end "SELFTEST OK", exit 0
python3 oracle.py --task T1 --cmd /path/to/driver
python3 mutate.py --lang rust --file RUN/src/lib.rs --out RUN-mutants --seed 20261221 --max 25
```
