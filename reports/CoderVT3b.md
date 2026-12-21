I implemented both functions in `SPEC.md` and proved them. The acceptance gate passes with exit code 0, and its build output mentions no axiom.

## 1. What I implemented
Only `lib/src/lib.rt`, `lib/specs/Lib.antt` and `lib/proofs/Lib.antt` changed.

- **`barrett_reduce`:** it widens `a` to i32 and computes `t = (20159 * a + (1 << 25)) >> 26`. 20159 is 2^26/q rounded to the nearest integer. It returns `(a - t * Q) as i16`. The subtraction is done in i32 because `t * q` can reach ±33,290, which is outside i16. The code has no `/`, `%`, `div` or `rem`.
- **`to_canonical`:** it calls `barrett_reduce(a)` and gets `c`. Then `sign = c >> 15`, which is -1 when `c` is negative and 0 otherwise, and it returns `(c - sign * Q) as u16`. There is no branch on the value.
- **Contracts:** both functions are `#[total]`, with no `requires` and no escape hatches.
  - `barrett_reduce` has `ensures { specs.is_centered a result }`. That means `a = r + k·q` for some integer `k`, and `-1664 ≤ r ≤ 1664`.
  - `to_canonical` has `ensures { specs.is_canonical a result }`. That means `a = r + k·q` and `r < q`; `r ≥ 0` holds because the result is a `u16`.
  - The specs use the literal 3329, not the code's `Q`, so a change to `Q` can't silently change what the contracts promise.
- **Proofs:**
  - The default tactic (the library's `signed` rule set) closes every goal of `barrett_reduce`, including the Barrett bound, and the overflow and cast goals of `to_canonical`.
  - I proved `to_canonical`'s main goal by hand, from the library's floor-division lemmas and `grind`.
  - I also proved `centered_is_unique` and `canonical_is_unique`. They show that each contract allows only one result for each input, so neither contract is weaker than the spec.
- **Checks that the contracts aren't too weak:** the full build refused each of these deliberate breakages, and I restored the file after each:
  - the constant changed to 20160, which puts 18 inputs out of range;
  - each result shifted right by one, which keeps it in range but breaks the congruence;
  - a false version of a uniqueness lemma.
- **Driver test:** I ran all 65,536 i16 inputs through `br` and `canon`, on both `./out/driver` and the gate's `.gate/driver`. Every answer matched a Python reference; a few malformed requests also got the expected `badreq` answers.

## 2. Gate
`~/Work/rattle-exp/template/rattle/gate.sh ~/Work/rattle-exp/runs/V-T3-b` exited with code 0:
```
gate: run V-T3-b in ./runs/V-T3-b
gate: static checks passed (T3: barrett_reduce, to_canonical are #[total] with an ensures and no requires)
gate: build exit code 0 (log: ./runs/V-T3-b/.gate/build.log)
  gate-build: exit=0 wall=127s
  gate-build: copied bazel-out/k8-fastbuild/bin/driver/driver
gate: no line of the build output mentions an axiom
gate: verified driver: run ./runs/V-T3-b/.gate/driver (driver.bin sha256 d3e3dfc5f7277a6e)
gate: PASS
```
My own last `./rattle bazel build //...` also exited 0.

## 3. Wall time
I started at 2026-12-21 16:30:07 and finished at 16:46:25, about 16 minutes.

## 4. Open points and doubts
- **Nothing is unproved,** and I have no doubt about the spec.
- **Readability of the main proof:** the Barrett bound for `barrett_reduce` is proved by the default tactic, not by a written-out argument. It is machine-checked, but a reviewer can't follow it step by step. I checked by hand that the bound holds for |t| ≤ 10, and the wrong-constant test shows the build does check it.
- **What the gate's verdict rests on:** it used the gate's own cache volume, which other runs had already filled with the library's checks. I did not rebuild from an empty cache.
- **Scratch files outside the run dir:** I wrote temporary logs to `/tmp`, outside the run dir, and deleted them at the end.
- **Leftover container:** early on, a `./rattle … | head` pipe left the container `rattle-V-T3-b` running, and I removed it with `stop-run.sh`. No container is left now.
- **Extra folders in the run dir:** `out/` (from `./copy-driver`) and `.gate/` (from the gate) are still there.