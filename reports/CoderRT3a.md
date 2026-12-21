The library is implemented and `./gate.sh .` exits 0 (5 tests pass, clippy is clean). Both functions give the right answer for all 65,536 `i16` inputs and never panic, including in the overflow-checked release driver.

## 1. What I implemented
**`src/lib.rs`** (signatures and `Q = 3329` unchanged):
- **`barrett_reduce`** is the standard ML-KEM Barrett reduction. It computes `t = (a·20159 + 2^25) >> 26`, which is `a` divided by `q`, rounded. It returns `a - t·q`.
  - All of this is done in `i32`, so nothing can overflow. The code has no `/`, `%` or div/rem methods; those characters appear only in comments.
- **`to_canonical`** calls `barrett_reduce`, then adds `q` exactly when the result is negative. It does this with a sign mask in `i32`, so there is no branch.
- **Why 20159 and 26 work:** a short comment in the file shows why this constant and shift give exactly the right result for every `i16`. Three compile-time checks confirm the numbers behind it.
- **No branches:** I checked the release build's assembly (with overflow checks on). `to_canonical`, with `barrett_reduce` inlined into it, is straight-line code with no jumps and no panic path.
  - My first version did the final addition in `i16`. That left one overflow-check branch, which could never fire, so I moved the addition to `i32`.

**`tests/spec.rs`** (public API only), plus 2 small examples in the function docs that also run as tests:
- **Every input:** for all 65,536 inputs, `barrett_reduce` lands in [-1664, 1664] and `to_canonical` in [0, 3328], and both are congruent to `a` mod 3329. That is exactly the spec's definition.
- **Hand-computed cases:** 22 known answers. They cover the `i16` extremes, both sides of each point where the centered result changes sign (including the largest such inputs, ±31625 and ±31626, where the method has the least slack), and multiples of `q`.

## 2. Final gate
`cd ~/Work/rattle-exp/runs/R-T3-a && ./gate.sh .` (run at 16:22):
```
test result: ok. 3 passed; 0 failed; ...   (tests/spec.rs)
test result: ok. 2 passed; 0 failed; ...   (doc tests)
gate: cargo test exit=0, cargo clippy exit=0
gate: tests passed=5 required=2
gate: PASS
gate.sh exit code: 0
```

**Other checks I ran:**
- **Release driver:** I sent all 131,072 `br`/`canon` requests through `prlimit --core=1:1 -- ./target/release/t3`. The output matched an awk-computed answer list line for line, with 0 `panic` and 0 `badreq` responses. `br 5` returns `5`.
- **Do the tests catch bugs?** I planted 11 deliberate bugs one at a time, and the test run failed for 10 of them. These included no rounding term, constant 20158 or 20160, a halved rounding term, plain `i16` arithmetic (it overflows and panics), and three wrong corrections in `to_canonical`. Changing the constant itself is rejected at compile time by the constant checks.
  - The one that passed changed `>> 31` to `>> 30`. That gives the same result for every value that can reach that line, so it is not a real bug.
- **Clippy:** I added a deliberate warning in each of `src/lib.rs` and `tests/spec.rs`. Clippy failed both times, so it does check both files. Then I put the files back.

## 3. Wall time
16:15:03 to 16:22:11, about 7 minutes.

## 4. Open points
- **`rem_euclid` in the tests:** the tests use it to check congruence, reading the spec's ban as applying to the library code only. `src/lib.rs` itself contains none of the banned operators.
- **Files:** `Cargo.lock` was created by cargo during the gate run. The frozen files are untouched.
- **Scope of the no-branch check:** it covers only x86-64 assembly from rustc 1.100.1. The spec doesn't score it.
- Nothing is left undone, and I have no doubts about the spec.