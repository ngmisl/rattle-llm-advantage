The gate passes: `sum`, `fee` and `transfer` are implemented, each `#[total]` with no `requires`, and each `ensures` states the whole owner spec. The default tactic closed every goal on its own, with no hand-written answers.

## 1. What I implemented
- **Spec (`lib/specs/Lib.antt`)**: the owner spec as AnTT functions over unbounded naturals, so a total can never wrap. `max_money` is the literal `2100000000000000`, not the code's `types.MAX_MONEY`, so editing the code constant can't quietly change the claim. The other definitions are `valid`, `all_valid`, `total` and `summable`, plus one spec function per API function: `sum_of`, `fee_of` and `transfer_of`. The order of the checks follows the spec: `InvalidAmount` before `Overspend`, and an empty list totals 0.
- **Contracts (`lib/src/lib.rt`)**: each function's result equals its spec function, which fixes the result exactly for every input:
  - `sum`: `ensures { result ≡ specs.sum_of amounts.now }`
  - `fee`: `ensures { result ≡ specs.fee_of inputs.now outputs.now }`
  - `transfer`: `ensures { result ≡ specs.transfer_of from to amount }`, plus `ensures conserved`, which says outright that the two balances keep their total.
- **Code**:
  - `sum` is one `for` loop that returns `None` on an invalid amount, or as soon as the running total passes `MAX_MONEY`. The running total stays at most `MAX_MONEY`, so no addition can overflow.
  - `fee` calls `sum` on both lists.
  - `transfer` checks every condition before it adds or subtracts.
  - Every `+` and `-` is proved not to overflow or wrap.
- **Proofs**:
  - `proofs/Invariants.antt` has the loop invariant: the running total is at most `MAX_MONEY`, and the spec's answer for the whole list equals what the unread rest gives from that running total.
  - `proofs/Lib.antt` sets the default tactic to `(auto)`.
  - `proofs/Examples.antt` has 21 cases at the spec's boundaries, each checked by evaluation (`refl`).

## 2. Gate
`~/Work/rattle-exp/template/rattle/gate.sh ~/Work/rattle-exp/runs/V-T2-b`
```
gate: run V-T2-b in ./runs/V-T2-b
gate: static checks passed (T2: sum, fee, transfer are #[total] with an ensures and no requires)
gate: build exit code 0 (log: ./runs/V-T2-b/.gate/build.log)
  gate-build: exit=0 wall=121s
  gate-build: copied bazel-out/k8-fastbuild/bin/driver/driver
gate: no line of the build output mentions an axiom
gate: verified driver: run ./runs/V-T2-b/.gate/driver (driver.bin sha256 b83fbd162d56167e)
gate: PASS
GATE EXIT: 0
```

Other checks I ran:
- **Breaking the code on purpose**: I changed the code or spec in 11 ways (e.g. `>` to `>=` at a boundary, removing a check, swapping an error, wrong initial total, changing the spec constant or branch, falsifying `conserved`). The proved build refused all 11 (exit 1), and each time it named the open goal. Afterwards `lib/` was byte-identical to its backup.
- **A false example**: changing one example to `Some 4` failed the build, so the examples module really is checked.
- **Random testing against a reference**: 30,000 random requests through the gate's verified driver (`.gate/driver`), compared with a separate Python model of the spec. There were 0 mismatches, and every outcome came up: `ok`, `none`, `err invalid`, `err overspend`.

## 3. Wall time
16:29:39 to 16:46:32 CET, about 17 minutes.

## 4. Open points
- Nothing is left unproved or failing.
- To check the claim, read `lib/specs/Lib.antt` alongside the contracts. The `ensures` clauses only name `specs.sum_of`, `specs.fee_of` and `specs.transfer_of`, so what they promise is in that file.
- In `transfer`, the explicit `amount > MAX_MONEY` test is redundant, because `amount > from` already covers it once `from` is valid. I kept it so the code reads like the spec.
- `./copy-driver` left a non-`lib/` folder, `out/`, in the run dir, and the gate left `.gate/`. I created no other files outside `lib/`.