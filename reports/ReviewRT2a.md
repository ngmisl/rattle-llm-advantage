VERDICT: PASS

I found no input where the library departs from SPEC.md, no overflow on any input I tried, and no doc comment that promises less than the spec.

**Findings**

1. **Non-blocking, no defect: all three functions follow the spec.**
   - `sum` (src/lib.rs:40-54) checks each amount, adds, and returns `None` as soon as the running total goes over `MAX_MONEY`. Before each addition the total is at most `MAX_MONEY` and so is the amount, so the sum is at most `2*MAX_MONEY`. The compile-time assert at lib.rs:21 shows that fits in a `u64`.
   - `fee` (lib.rs:72-79) computes both list totals before its `let-else`, so `InvalidAmount` always wins over `Overspend`. It then uses `checked_sub`, which fails exactly when the outputs total more than the inputs.
   - `transfer` (lib.rs:95-105) checks every "none" condition before `to + amount`, which is at most `2*MAX_MONEY`, and before `from - amount`, where `amount <= from`.
   - Grepping lib.rs for `unsafe|unwrap|expect(|panic!|unreachable!|as u|wrapping_|saturating_` found nothing.

2. **Non-blocking, no defect: an independent check through the real driver found zero mismatches.** I wrote my own big-integer version of SPEC.md (`/tmp/review-R-T2-a/difffuzz.py`) and sent every request through `prlimit --core=1:1 -- ./target/release/t2`. The release build has overflow checks on. The requests covered:
   - every combination of 30 boundary amounts (`sum` lists up to 3 long, `fee` with each list up to 2 long, all `xfer` triples);
   - 200,000 random cases per function;
   - long lists of valid amounts whose true totals pass 2^64, so a wrapping total would look valid.
   ```
   driver exit: 0 stderr bytes: 0
   requests: 1521710 responses: 1521710
   mismatches: 0
   expected = driver outcomes: fee err invalid 919841, xfer none 200623, sum none 136150, sum ok 91790, fee ok 86324, fee err overspend 60605, xfer ok 26377
   ```
   To show the check can catch real bugs, I ran it against two deliberately broken builds:
   - With wrapping addition in `sum` it reported 11 mismatches. For example, `sum` of `[M]×8784 + [344073709551616]` should be `none` but returned `ok 0`.
   - Without the `to` validity check it reported 2,767 mismatches. For example, `xfer 1 18446744073709551615 1` should be `none` but returned `panic`. This also confirms the scored release build stops on overflow rather than wrapping.

3. **Non-blocking, no defect: the tests are real and they catch bugs.**
   - `grep -c '^#\[test\]' tests/spec.rs` gives 24, the same as the 24 tests that ran, plus 3 doc tests. No test was silently dropped.
   - I broke the code in 10 ways (`/tmp/review-R-T2-a/mutate.py`). The tests caught 9:
     - `sum` checks the total only after the loop;
     - `sum` uses `wrapping_add`;
     - `sum` uses `>=` instead of `>`;
     - `is_valid` uses `<` instead of `<=`;
     - `fee` checks overspend before invalid amounts;
     - `fee` swaps the subtraction;
     - `transfer` drops the `from` check;
     - `transfer` drops the `to` check;
     - `transfer` uses `>=` on the destination.
   - The one they missed drops `|| !is_valid(amount)` at lib.rs:96. That change makes no difference: the check is only reached when `amount <= from <= MAX_MONEY`. The redundant check is harmless.

4. **Non-blocking, no defect: the API and the frozen files are intact.**
   - The signatures at lib.rs:7, 11-17, 40, 72 and 95 match the spec. `FeeError` only gains `Debug, Clone, Copy, PartialEq, Eq` derives, which don't change it.
   - There are no dependencies (Cargo.lock lists only `t2`). The only helper is the private 3-line `is_valid` at lib.rs:24.
   - The frozen files (`main.rs`, `Cargo.toml` with `overflow-checks = true`, `gate.sh`, `SPEC.md`) all share the setup time 16:12:54.06. Only lib.rs (16:24:19) and tests/spec.rs (16:23:23) were written later.

5. **Non-blocking, doc fix in place:** lib.rs:1 says `Spec: the owner spec T2-amounts.md`, but there is no such file here (`ls T2-amounts.md` gives "No such file or directory"). The spec is `SPEC.md`. Otherwise the module and function docs state every clause of the spec.

**Gate:** `cd ~/Work/rattle-exp/runs/R-T2-a && ./gate.sh .` exited **0**:
```
test result: ok. 24 passed; ... test result: ok. 3 passed; ...
gate: cargo test exit=0, cargo clippy exit=0
gate: tests passed=27 required=3
gate: PASS
```
I re-ran it on a fresh copy with no cached build (`/tmp/review-R-T2-a/crate`): exit 0, 27 passed. The task's smoke test `printf 'sum 1,2\n' | prlimit --core=1:1 -- ./target/release/t2` printed `ok 3`, exit 0. The run folder has no git, so I'm identifying what I reviewed by sha256: `src/lib.rs` faaadcba52d9da3a5d4418d9b570be22ba2b454788436f65c28148203331ea7d, `tests/spec.rs` a70cc0b9e69055ab3e90d5b6a0b3bb7a3b1f2739abb998c41c3a1a89d0b60add.