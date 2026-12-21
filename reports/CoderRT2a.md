The implementation is done and `./gate.sh .` passes with exit code 0: 27 tests pass and clippy reports no warnings.

## 1. What I implemented
- **`src/lib.rs`:**
  - `sum` checks each amount as it goes. It returns none on the first invalid amount, or as soon as the running total goes over `MAX_MONEY`. An empty list gives `Some(0)`.
  - `fee` sums both lists with `sum`. If either sum is none it returns `InvalidAmount`, so that error always wins over `Overspend`. Otherwise it subtracts with `checked_sub`, which gives `Overspend` when the outputs are larger.
  - `transfer` follows the spec's none-conditions in order. It only adds `to + amount` after both are known to be valid.
  - Nothing can overflow. A compile-time check (`const _: () = assert!(MAX_MONEY <= u64::MAX / 2)`) confirms that two valid amounts always fit in a `u64`.
- **`tests/spec.rs`** (24 tests) uses only the public API. There are also 3 short examples in the doc comments, which run as tests.
  - **Hand-worked cases** cover every clause and edge of the spec: totals at `MAX_MONEY` and `MAX_MONEY + 1`, `InvalidAmount` winning over `Overspend`, and inputs that would wrap or overflow. One case is 8785 copies of `MAX_MONEY`: that total wraps past 2^64 to a number that looks like a valid amount.
  - **A reference copy of the spec** written with 128-bit integers. The tests compare the library to it on:
    - every combination of 17 edge-case amounts: lists of up to 3 for `sum`, pairs of lists of up to 2 for `fee`, all triples for `transfer`;
    - 100,000 seeded random cases per function. Each random test also asserts that it actually hit the edges it aims at, so it can't pass without testing them.

**Extra checks (not part of the gate):**
- I made 16 deliberately broken versions of the library (wrapping sums, off-by-one limits, wrong error order, missing checks, an extra limit on `from + to`). The test suite failed on all 16.
- I ran 413,357 requests through the release driver (overflow checks on, under `prlimit --core=1:1`) and compared them with a separate Python model. All answers matched, with no `panic` and no `badreq` responses.
- The hand run `printf 'sum 1,2\n' | prlimit --core=1:1 -- ./target/release/t2` printed `ok 3`.

## 2. Final gate
`cd ~/Work/rattle-exp/runs/R-T2-a && ./gate.sh .`
```
running 24 tests
........................
test result: ok. 24 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.01s

running 3 tests
...
test result: ok. 3 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s

all doctests ran in 0.66s; merged doctests compilation took 0.64s
gate: cargo test exit=0, cargo clippy exit=0
gate: tests passed=27 required=3
gate: PASS
gate exit=0
```
The two `running 0 tests` blocks for the lib and bin unit tests come before this. I also confirmed separately that clippy really checked the code (it printed `Checking t2`).

## 3. Wall time
2026-12-21 16:15:01 to 16:25:03 CET, about 10 minutes.

## 4. Doubts and limits
- **Added derives:** I added `#[derive(Debug, Clone, Copy, PartialEq, Eq)]` to `FeeError`. No signature or variant changed, but the type now has more traits. The tests and doc examples use `assert_eq!` on results, so they need these. If the owner counts that as changing the frozen API, removing the derives means rewriting those assertions with `matches!`.
- **Possible spec gap in `transfer`:** the spec only limits `to + amount`, not `from + to`. As written, `transfer(MAX_MONEY, MAX_MONEY, 0)` returns `Some((MAX_MONEY, MAX_MONEY))`. I followed the spec literally, and a test pins this; the owner should confirm it is intended.
- **Small edits to `lib.rs`:** I removed the "// Coder: implement…" instruction comment at the top. I kept the owner's crate doc line, which names "T2-amounts.md"; the spec file here is `SPEC.md`.
- **Only one test type catches one bug:** a version that checks each amount, lets the sum wrap, and checks only the final total is caught only by the two 8785 × `MAX_MONEY` tests. The edge-case grid and random tests miss it.
- **Checks that no test can catch:** the `!is_valid(amount)` check in `transfer` never changes the answer, because `amount > from` plus a valid `from` already covers it. I kept it so the code reads like the spec.
- Cargo created `Cargo.lock` and `target/` when building. No frozen file was edited.