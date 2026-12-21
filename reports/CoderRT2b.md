1. **What I implemented.** I wrote the three functions in `src/lib.rs` exactly as `SPEC.md` describes, with no signature changes and the frozen files untouched. No function can overflow, wrap or panic for any input:
   - `sum` adds the amounts one at a time and returns `None` as soon as an amount or the running total goes above `MAX_MONEY`, so the running total stays small enough that it never overflows.
   - `fee` returns `InvalidAmount` when `sum` of either list is `None`, which is exactly the spec's condition, so `InvalidAmount` wins over `Overspend`. Otherwise it returns `Overspend` if the outputs total more, else the difference.
   - `transfer` returns `None` under the spec's conditions, checked in the spec's order. After those checks, `to + amount` and `from - amount` cannot overflow or go below zero.

   The tests are in `tests/spec.rs` (28 tests) plus 3 doc examples. One group checks each sentence of the spec at its boundaries, including inputs where plain `u64` arithmetic would wrap. For example, 8785 copies of `MAX_MONEY` wrap to 1,755,926,290,448,384, which looks like a valid total. The other group compares all three functions with a word-for-word copy of the spec written in `u128` arithmetic. It does this for every combination of 16 boundary values, then for 100,000 random cases per function from a fixed seed. Each of those tests also checks that every outcome actually came up, and that a transfer keeps the total of the two balances.

2. **Final gate:** `cd ~/Work/rattle-exp/runs/R-T2-b && ./gate.sh .` exits **0**:
```
running 28 tests
............................
test result: ok. 28 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.05s

running 3 tests
...
test result: ok. 3 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

all doctests ran in 0.12s; merged doctests compilation took 0.11s
gate: cargo test exit=0, cargo clippy exit=0
gate: tests passed=31 required=3
gate: PASS
```

   Other checks I ran:
   - **Planted bugs:** I put 19 deliberate bugs into `lib.rs` one at a time, such as wrapping addition, `<` instead of `<=`, checking overspend before invalid amounts, a missing `from` check, and a swapped result. The tests caught 18. The one they missed removes the `amount > MAX_MONEY` check from `transfer`, which changes nothing, so no test can catch it. `lib.rs` was restored afterwards (checksum matches).
   - **Driver:** I built in release mode and sent 20,000 random requests through `prlimit --core=1:1 -- ./target/release/t2`. All 20,000 answers matched a separate Python big-integer version of the spec, with no `panic` and no `badreq`. Hand-picked edge requests also gave the expected answers, e.g. `sum 1,2` → `ok 3`.
   - `rustfmt --check` passes. I only ran rustfmt in write mode on my own `tests/spec.rs`.

3. **Wall time:** 16:15:03 to 16:27:39 CET, about 12.5 minutes.

4. **Doubts and limits:**
   - **`FeeError` has no derives.** I kept its declaration exactly as given, because adding `Debug`/`PartialEq` could clash with a test harness that adds those itself. The downside is that callers cannot call `.unwrap()` or use `assert_eq!` on `fee`'s result, so my tests convert it to a local enum first. The owner may want to add the derives to the spec.
   - **Some of `transfer`'s conditions can't be tested on their own.** An invalid `amount` always also breaks `amount <= from` (unless `from` is invalid too). An invalid `to` always also breaks the `to + amount` limit. I kept both checks so the code mirrors the spec; the `to` check is also needed to stop `to + amount` overflowing.
   - **The spec limits each balance, not their sum.** `transfer(MAX_MONEY, MAX_MONEY, 0)` returns `Some((MAX_MONEY, MAX_MONEY))`. I followed the spec as written and a test pins this case.
   - **The driver is not run inside the test suite.** Running it from `cargo test` would start it without the `prlimit` stub, so I ran it by hand under the stub instead.
   - `cargo` created `Cargo.lock`. There are no dependencies.