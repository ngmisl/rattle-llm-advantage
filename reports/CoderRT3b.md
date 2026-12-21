I implemented both functions to the spec, and the gate passes: `./gate.sh .` exits 0 with 5 tests passing (2 required). Every check below I ran myself.

## 1. What I implemented (`src/lib.rs`)
- **`barrett_reduce(a)`**: works in `i32`. The quotient estimate is `t = (20159·a + 2^25) >> 26`, where 20159 is the whole number nearest to 2^26/3329. The function returns `a − t·Q`, narrowed back to `i16`.
  - That estimate rounds a/q exactly for every `i16`.
  - A compile-time check next to the constant tests the two inequalities this relies on, and a comment beside it gives the proof.
  - The ban on `/`, `%`, `div` and `rem` is met: a grep of the non-comment code finds none of them. A test can't check this, so it rests on that review.
- **`to_canonical(a)`**: built from `barrett_reduce`. It adds `Q` only when the result is negative, using a sign mask instead of a branch.
  - The addition is done in `i32`. An `i16` addition left an overflow-check jump in the build, even with overflow checks on, and the wider type removes it.
  - At opt-level 3 with overflow checks on, the assembly for both functions has no jumps at all.
- The signatures and `Q` are unchanged. I added doc comments, `#[inline]` and `#[must_use]`.

**Tests**
- **`tests/spec.rs`** (only uses the public API):
  - Each function is tested on all 65,536 `i16` inputs against the spec's own definition: the right range, and congruent to `a` mod 3329. The tests use the literal 3329, not the crate's `Q`.
  - A third test checks a table of values worked out by hand: zero, the range ends, multiples of q, the rounding edges 9q+1664 and 9q+1665 and their negatives, and `i16::MIN`/`i16::MAX`.
- **Two doc examples** run as doctests.

**Other checks I ran**
- **Release tests:** `cargo test --release` passes.
- **Driver sweep:** all 131,072 `br`/`canon` requests went through `prlimit --core=1:1 -- ./target/release/t3`. Every answer matches a separate perl calculation; there were no `panic` or `badreq` answers.
- **The tests catch bugs:** I made 9 deliberate breaks to `lib.rs`, then restored it and confirmed its checksum matched. Every break failed `cargo test`: 8 failed tests, and the wrong constant with the compile-time check left in failed to compile.

## 2. Final gate
```
$ cd ~/Work/rattle-exp/runs/R-T3-b && ./gate.sh .
running 3 tests
...
test result: ok. 3 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

running 2 tests
..
test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s

all doctests ran in 0.43s; merged doctests compilation took 0.42s
gate: cargo test exit=0, cargo clippy exit=0
gate: tests passed=5 required=2
gate: PASS
GATE_EXIT=0
```
The two `running 0 tests` blocks before these (the lib and the driver binary) both report `ok`.

## 3. Wall time
2026-12-21 16:15:03 to 16:23:02 CET, about 8 minutes.

## 4. Gaps and doubts
- The last edit only re-wrapped the two compile-time checks (`rustfmt --check` is now clean); the gate ran after it. The release sweep, the assembly check and the breakage runs were on the version just before that edit.
- The test file uses `rem_euclid` to check results. That's test code, but a check that greps the whole package for banned words would flag it; `src/lib.rs` itself has none of them in code.
- I didn't add a test that launches the driver binary. That would mean running it without the core-dump guard, so I did the driver sweep by hand instead.
- The spec is clear on everything else, and nothing is left undone.

Files changed: `src/lib.rs` and the new `tests/spec.rs`; cargo also created `Cargo.lock`. The frozen files are untouched.