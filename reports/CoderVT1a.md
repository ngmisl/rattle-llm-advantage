The library is done and the acceptance gate passes (exit 0). Every goal is proved by the default tactic `auto`, so there are no hand-written proof terms.

## 1. What I implemented
**`lib/src/lib.rt`**: `encode` and `decode` with the frozen signatures. Both are `#[total]` and neither has a `requires`. Both are plain straight-line code with no loops: `encode` writes bytes made with `% 256` and `/ 256`, and `decode` reads indexed bytes with explicit length checks.

**`lib/specs/Lib.antt`**: the vocabulary the contracts use.
- `encoding n` is the spec's table, built from `le_bytes` (the low bytes of a number, lowest first).
- `decoding input` follows the spec's wording:
  - Empty, or shorter than the form its first byte announces (`form_length`): `Truncated`.
  - A value whose own encoding is shorter than the form that was read: `NonCanonical`. That is the same as "a shorter form could have encoded it".
  - Otherwise `Ok (value, form length)`, and bytes after the value are ignored.

**The contracts**:
- `encode`:
  - `result ≡ length (encoding n)`.
  - `sizes`: the result is 1, 3, 5 or 9.
  - `written`: `out.new ≡ encoding n ++ drop result out.old`.
  - `decodes`: `decoding out.new ≡ Ok (n, result)`.
- `decode`:
  - `result ≡ decoding input.now`.
  - `round_trip`: for every n < 2^64 and any trailing bytes, decoding the encoding of n gives n and its length.
  - `minimal`: whenever it returns `Ok (v, k)`, the first k input bytes are exactly the encoding of v.

**`lib/proofs/`**: `Lib.antt` holds only the default tactic line. `Examples.antt` has 21 cases worked out from the spec, each checked by computation: every table boundary, the spec's `0xFD 0x10 0x00` example, and the truncated and non-canonical cases for each form.

## 2. Final gate
`~/Work/rattle-exp/template/rattle/gate.sh ~/Work/rattle-exp/runs/V-T1-a` → **exit 0**
```
gate: static checks passed (T1: encode, decode are #[total] with an ensures and no requires)
gate: build exit code 0 (log: ./runs/V-T1-a/.gate/build.log)
  gate-build: exit=0 wall=101s
  gate-build: copied bazel-out/k8-fastbuild/bin/driver/driver
gate: no line of the build output mentions an axiom
gate: verified driver: run ./runs/V-T1-a/.gate/driver (driver.bin sha256 e63d72ed59ccf3ac)
gate: PASS
```
`./rattle bazel build //...` also exits 0.

**Checking the contracts aren't too weak.** I broke the code on purpose and the build refused each change at the clause it should:
- A missed byte write: `written` and `decodes` failed.
- Returning 8 for the 9-byte form: the length clause failed.
- `value <= 0xFD` in the 3-byte check: the main clause and `round_trip` failed. This one was refused by a full `bazel build //...`, not just `.dev`.
- With the other clauses removed:
  - Bytes swapped to big-endian: `decodes` failed on its own.
  - Accepting non-canonical values from 16 up: `minimal` failed on its own.
- One wrong case in `Examples.antt`: refused.

**Running the verified driver.** 48,128 random and boundary `enc`/`dec` requests against an independent Python implementation gave 0 mismatches.

## 3. Wall time
Start 16:15:03 CET, end 16:38 CET, about 23 minutes.

## 4. Points you may want to look at
- **`written` promises more than the spec states.** It also says the bytes of `out` after the encoding are left unchanged, and the code meets that.
- **`round_trip` assumes n < 2^64.** Every `u64` meets that. Without it the clause would be false, because `encoding` keeps only 8 bytes.
- **How the verdict was produced.** It comes from the gate's own cache volume. I did not rebuild against a wiped `rattle-cache`, because that volume is shared with the other runs.
- **No open goals.** Nothing was left unproved.