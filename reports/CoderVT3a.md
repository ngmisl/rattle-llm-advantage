I implemented both functions and proved them. The acceptance gate passes (exit 0) and no line of its build output mentions an axiom. Nothing is left open.

## 1. What I implemented
- **`barrett_reduce`** is the standard ML-KEM Barrett reduction, done in `i32` so nothing overflows: `quotient = (20159 * a + 2^25) >> 26`, then `a - quotient * 3329`, cast back to `i16`. It uses no `/`, `%`, `div` or `rem`, and has no branches.
- **`to_canonical`** calls `barrett_reduce`, then adds `q` only when the result is negative, without a branch: `centered + ((centered >> 15) & Q)`, cast to `u16`.
- **Contracts:** both functions are `#[total]` and have no `requires`. Each `ensures` states the whole spec:
  - `barrett_reduce`: `ensures congruent { specs.congruent result a }` and `ensures centered { pos 0 -ℤ pos 1664 ≤ℤ result × result ≤ℤ pos 1664 }`.
  - `to_canonical`: `ensures congruent { specs.congruent (pos result) a }` and `ensures canonical { result < 3329 }`. Being non-negative comes from `u16`.
- **`lib/specs/Lib.antt`** defines `q = 3329` and `congruent x y = (k : ℤ) × (x -ℤ y ≡ k *ℤ pos q)`, i.e. q divides x − y.
- **`lib/proofs/Lib.antt`** sets the default tactic to `auto`, which proves every overflow goal, every cast goal and both range clauses. I answered the two congruence goals by hand, giving the multiple of q explicitly. The same file has two extra lemmas, `centered_is_unique` and `canonical_is_unique`, proving that two values meeting the same contract are equal. So each `ensures` pins down the one value the spec describes. These lemmas cite no goal, but the build checks them.

## 2. Final gate
`~/Work/rattle-exp/template/rattle/gate.sh ~/Work/rattle-exp/runs/V-T3-a`
```
gate: run V-T3-a in ./runs/V-T3-a
gate: static checks passed (T3: barrett_reduce, to_canonical are #[total] with an ensures and no requires)
gate: build exit code 0 (log: ./runs/V-T3-a/.gate/build.log)
  gate-build: exit=0 wall=86s
  gate-build: copied bazel-out/k8-fastbuild/bin/driver/driver
gate: no line of the build output mentions an axiom
gate: verified driver: run ./runs/V-T3-a/.gate/driver (driver.bin sha256 f287f7edf0d1f12e)
gate: PASS
gate exit: 0
```

Other checks:
- **Every input:** the gate's verified driver gave the right answer for all 65,536 `i16` values, for both `br` and `canon`, compared against a Python oracle. Seven malformed requests got `badreq`. That is 131,079 answers with 0 mismatches.
- **Planted bugs:** I broke the code six ways and `bazel build //lib:t3` refused each one with exit 1:
  - multiplier 20159 changed to 20158, which is wrong at a = 31626;
  - no rounding term, so the shift rounds down;
  - `mask & 3328` instead of `mask & Q`;
  - the reduced value off by one;
  - always adding `q`, which keeps the congruence but breaks the range;
  - adding nothing, which leaves negative values for the `u16` cast.

  I also made one uniqueness lemma false on purpose, and the build refused it. The files were restored before the gate run.

## 3. Wall time
Started 16:15:02, finished 16:29:16 CET on 2026-12-21, about 14 minutes.

## 4. Limits and doubts
- **Uniqueness:** the spec's "the unique r" is covered by stating both defining properties in each `ensures`. Uniqueness itself is proved in the separate lemmas, not written into the contracts.
- **Constant time:** neither function has a branch, but Rattle does not prove anything about timing, so that is by construction only.
- **What the verdict rests on:** it trusts Rattle's own trusted base (the AnTT checker and its caches, the front end, Bazel). The gate's build used its own cache volume, `rattle-gate-cache`, with 57 cache hits, which I take to be the library checks; I did not rebuild against a fresh cache.
- **Leftover outputs:** `out/` (from `./copy-driver`) and `.gate/` (from the gate) are still in the run dir.