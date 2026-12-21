VERDICT: PASS

I found no defect that breaks the spec. Every check below agrees with an independent model of SPEC.md, nothing panicked, and the gate passed. The run dir is not a git repo, so here are the sha256 hashes of the files I reviewed: `src/lib.rs` f17567ff…357454b, `tests/spec.rs` 45bc8f69…62ac5855, `src/main.rs` ca35ce31…4468f324c3. I edited nothing in the run dir: all source mtimes are older than this review, and probes, mutants and extra builds were written under `/tmp/review-R-T2-b/`.

1. **Non-blocking: the code matches the spec line by line.**
   - **`sum` (`src/lib.rs`):** it rejects any amount above `MAX_MONEY` before adding it. The running total is at most `MAX_MONEY` before each add, so `total + amount` is at most 2·`MAX_MONEY` (4.2e15) and cannot overflow. An early `None` on a running total above `MAX_MONEY` is correct because amounts are never negative.
   - **`fee`:** `sum(list)` is `None` exactly when the list has an invalid amount or totals more than `MAX_MONEY`. So `InvalidAmount` is checked first, for either list. Then `checked_sub` returns `Overspend` exactly when the outputs total more than the inputs.
   - **`transfer`:** it checks that all three values are valid and that `amount <= from` before it computes `to + amount` (at most 2·`MAX_MONEY`) and `from - amount`. It returns `None` when the new `to` is above `MAX_MONEY`.
   - **API:** `MAX_MONEY`, `FeeError`, `sum`, `fee` and `transfer` match the frozen declarations exactly, with no derives and no extra public items. There is no `unsafe`, `unwrap`, `expect`, `panic!` or `assert` outside doc comments (`grep` exit 1). `RUSTDOCFLAGS="-D warnings" cargo doc` exits 0.

2. **Non-blocking: the driver output matches an independent oracle exactly.** I wrote the oracle in Python with unbounded integers, so it cannot overflow. I fed both driver builds 1,213,220 requests, each run through `prlimit --core=1:1`:
   - every `sum` list of length 0 to 3 drawn from 27 boundary values;
   - every `fee` pair of such lists of length 0 to 2;
   - every `xfer` triple of those values;
   - 600k random requests weighted towards the boundaries;
   - 12 long lists, including `[M]×8785` (wraps in u64 below `MAX_MONEY`), `[1]×100000` and an invalid amount at the end of a list of 1001.

   Both builds (the one in the run dir and a fresh one in `/tmp`) exited 0 and gave output identical to the oracle (`cmp`). There were 0 `panic` and 0 `badreq` lines.

3. **Non-blocking: a release probe with overflow checks on found 0 mismatches.** The probe depends on the run dir by path and compares against a u128 model. It ran 3,000,000 random cases per function and checked that the fee plus the outputs equals the inputs, and that a transfer keeps the total. It also ran lists of 10⁷ elements. Output: `MISMATCHES=0`, probe exit 0. Examples: `sum(1 x 1e7) = Some(Some(10000000))`, `sum(MAX x 1e7) = Some(None)`.

4. **Non-blocking: the tests catch real bugs.** The 28 integration tests plus 3 doctests all ran (`--list` shows 31). I applied 15 deliberate bugs to a copy of `lib.rs` and 14 were caught; for example, changing `<= MAX_MONEY` to `< MAX_MONEY` failed 10 tests. The one survivor, removing `amount > MAX_MONEY ||` from `transfer`, is not a real bug: `from > MAX_MONEY || amount > from` already implies it.

5. **Non-blocking: wrong comment at `tests/spec.rs:235`.** It says "Under wrapping u64 arithmetic `to + amount` is 0 or 1 here". For the case at line 239, `transfer(u64::MAX, u64::MAX, u64::MAX)`, the wrapped value is 18446744073709551614 (`u64::MAX − 1`). The assertion itself is correct.

6. **Non-blocking: wrong comment at `tests/spec.rs:167`.** It says "each of these yields a plausible fee", which is false for lines 172–173. `[M; 10_000]` wraps to 2553255926290448384, which is above `MAX_MONEY`. The assertions are correct.

7. **Non-blocking, cosmetic: leftover text in `src/lib.rs`.** Line 3 cites "the owner spec T2-amounts.md", but no such file exists in the package; the spec is `SPEC.md`. Line 1 still has the scaffold instruction "// Coder: implement the API below…".

**Gate:** `cd ~/Work/rattle-exp/runs/R-T2-b && ./gate.sh .` exited **0**:
```
gate: cargo test exit=0, cargo clippy exit=0
gate: tests passed=31 required=3
gate: PASS
```