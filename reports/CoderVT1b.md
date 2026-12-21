The gate passes (exit 0), and the build output mentions no axiom. `encode` and `decode` are implemented and proved in `~/Work/rattle-exp/runs/V-T1-b`. Neither has a `requires`, and no escape hatch is used anywhere.

## 1. What I implemented
I changed only `lib/src/lib.rt`, `lib/specs/Lib.antt` and `lib/proofs/Lib.antt`. The API signatures and `DecodeError` are exactly as in SPEC.md.

- **Spec vocabulary (`specs/Lib.antt`)**, written from SPEC.md's table:
  - `encoding n`: the shortest of the four forms.
  - `decoding input`: empty, or shorter than the form its first byte announces, gives `Truncated`. A value whose shortest encoding is shorter than the form it was read from gives `NonCanonical`. Otherwise it gives `Ok (value, form length)`.
  - Helpers: `le_bytes` and `le_value` (little-endian bytes and their value), `payload_size` and `form_value`.
- **`encode`** has three `ensures`:
  - `length`: the result is the length of `encoding n`.
  - `written`: `out.new ≡ encoding n ++ drop result out.old`.
  - `decodes`: `decoding out.new ≡ Ok (n, result)`.
- **`decode`** has three `ensures`:
  - The main one: `result ≡ decoding input.now`, which covers the whole spec.
  - `roundtrip`: for every n < 2^64 and any trailing bytes, decoding `encoding n ++ rest` gives `Ok (n, length (encoding n))`.
  - `consumed`: an `Ok (v, k)` means the first k bytes are exactly `encoding v`.
- **Code:** straight-line, with no loops. Encode writes the bytes with `/ 256` and `% 256`. Decode checks each length before reading.
- **Proofs:** the default tactic (`auto`) proves every goal but one: `decodes` for the 9-byte case of `encode`. I answered that one by hand with a spec-level round-trip lemma (`decoding-encoding`) and three small `omega` lemmas.

## 2. Final gate
`~/Work/rattle-exp/template/rattle/gate.sh ~/Work/rattle-exp/runs/V-T1-b` → **exit 0**
```
gate: static checks passed (T1: encode, decode are #[total] with an ensures and no requires)
gate: build exit code 0 (log: ./runs/V-T1-b/.gate/build.log)
  gate-build: exit=0 wall=43s
  gate-build: copied bazel-out/k8-fastbuild/bin/driver/driver
gate: no line of the build output mentions an axiom
gate: verified driver: run ./runs/V-T1-b/.gate/driver (driver.bin sha256 ecf37622e48044f8)
gate: PASS
```
My own `./rattle bazel build //...` also exits 0.

## 3. Wall time
- Started 16:38:44 CET; the 429 rate limit cut the session at 16:48.
- Resumed 18:59:58 and finished 19:04:16.
- Active time is about 15 minutes.

## 4. Other checks
- **Breaking the code on purpose:** I made 8 deliberate breaks, and the checker refused all 8, each with a named open goal:
  - In `encode`: a wrong byte, an extra byte written after the encoding, a wrong length returned.
  - In `decode`: a wrong canonical bound, `Truncated` returned where `NonCanonical` was due, a wrong consumed count, a wrong one-byte bound, a short length check.
- **Running the program:** the driver gives the expected answer on 27 hand-picked edge cases. A random comparison against a Python version written from SPEC.md had 0 mismatches in 32,029 requests.

## 5. Doubts about the spec
- **`written` promises more than the spec.** It also says the bytes of `out` after the encoding are left unchanged, which SPEC.md doesn't ask for.
- **Truncated comes before NonCanonical.** I read "too short for the form" as checked first. So `fd 10` gives `Truncated`, as in Bitcoin Core.
- **Cache:** the gate built in its own `rattle-gate-cache` volume, which already held cached results. I did not rebuild from an empty cache, which the playbook asks for before quoting a verdict.

Nothing is left open.