VERDICT: PASS

I found no defect in `src/lib.rs` or `tests/spec.rs` against SPEC.md. The only findings are two small wording points that don't block acceptance (items 6 and 7).

**Reviewed state.** The sha256 of each file was the same at the start and end of the review:
- `src/lib.rs` bb0112f9…71d5
- `tests/spec.rs` f4d36340…563b
- `src/main.rs` bb3dc3f2…0370
- `Cargo.toml` cba48fa9…4d35
- `SPEC.md` 903903c0…6daa

Someone was still working in the run dir just before I started. `tests/spec.rs` was last changed at 16:30:01 and `target/mutants-scratch` was built at 16:30:04–14. My review started at 16:31:49, so I reviewed the files as they stood after those changes.

**Findings**

1. **Non-blocking — no defect found: the driver matches a second implementation I wrote from SPEC.md alone.** That checker is `/tmp/review-R-T1-a/probe.py`, and it runs the driver as `prlimit --core=1:1 -- <bin>`. I ran `uv run --python 3.14 python /tmp/review-R-T1-a/probe.py ./target/release/t1`:
   ```
   driver exit=0 stderr_bytes=0 requests=1795953 responses=1795953
   response kinds: {'err noncanonical': 138308, 'err truncated': 673063, 'hex': 231429, 'ok': 753153}
   mismatches=0
   ```
   - **Encode inputs:** every value in 0..=0x200FF, ±2000 around every edge of the spec's table, 2^k−1, 2^k and 2^k+1, and 2000 random values at each bit length.
   - **Decode inputs:** every input of up to 2 bytes; every 3-byte input starting with 00, FC, FD, FE or FF; every proper prefix of an encoding, plus encodings with junk bytes after them; values written in a longer form than needed; and 400k random byte strings.
   - **Fresh build:** a separate build from a copy of the hashed sources gave the same result.
   - **The check can catch errors:** 10 deliberately broken copies of the library each produced at least 1 mismatch.

2. **Non-blocking — no defect found: spec edge cases, run by hand through the stub.**

   | Input | Output |
   |---|---|
   | `enc 0` | `00` |
   | `enc 252` | `fc` |
   | `enc 253` | `fdfd00` |
   | `enc 65535` | `fdffff` |
   | `enc 65536` | `fe00000100` |
   | `enc 4294967295` | `feffffffff` |
   | `enc 4294967296` | `ff0000000001000000` |
   | `enc 18446744073709551615` | `ffffffffffffffffff` |
   | `dec -`, `fd`, `fd01`, `fe010000`, `ff01000000000000` | `err truncated` |
   | `dec fd1000`, `fdfc00`, `feffff0000`, `ffffffffff00000000` | `err noncanonical` |
   | `dec fdfd00` | `ok 253 3` |
   | `dec fe00000100` | `ok 65536 5` |
   | `dec ff0000000001000000` | `ok 4294967296 9` |
   | `dec ffffffffffffffffff` | `ok 18446744073709551615 9` |
   | `dec 05ff` | `ok 5 1` |
   | `dec fd3412aaaa` | `ok 4660 3` |
   | `dec ff` × 11 bytes | `ok 18446744073709551615 9` |

   `rc=0` for every request.

3. **Non-blocking — no defect found: no function needs a precondition.**
   - Array indices are fixed and always valid, and the library does no arithmetic.
   - `#![forbid(unsafe_code)]` is set.
   - The compiler checks that the `decode` slice patterns (`lib.rs:68-83`) cover every input, and the `encode` ranges cover all of `u64`.
   - None of the 1.8M requests got a `panic` response, with overflow checks on in the release build.

4. **Non-blocking — no defect found: the signatures match the spec.**
   - `lib.rs:14` `pub enum DecodeError { Truncated, NonCanonical }` (with added derives only).
   - `lib.rs:32` `encode(n: u64, out: &mut [u8; 9]) -> usize`.
   - `lib.rs:67` `decode(input: &[u8]) -> Result<(u64, usize), DecodeError>`.
   - There are no other public items.
   - The doc comments state every spec rule (`lib.rs:5-8`, `54-59`).
   - `main.rs`, `Cargo.toml`, `gate.sh` and `SPEC.md` all still have the original timestamp of 16:12:54. [INFERENCE] so they were not edited. I could not diff them against the originals because the other run dirs are off-limits.

5. **Non-blocking — no defect found: the tests are real and their sources check out.**
   - cargo-mutants 27.1.0, run on a copy: `9 mutants tested in 23s: 9 caught`.
   - My own 10 broken copies (wrong minimum value for each form, 1-byte range widened to `0..=0xFD`, big-endian 5-byte form, too-short input reported as `NonCanonical`, 3-byte form accepted only at exact length, 9-byte length returned as 8, 5-byte length returned as 4) each made `cargo test` fail (exit 101, 2–8 failing tests).
   - The sources cited in the test header exist upstream:
     - Bitcoin Core `serialize_tests.cpp`: `compactsize` (line 189), `noncanonical` (236), `truncated_compact_size` (272).
     - rust-bitcoin `bitcoin-0.32.0` `encode.rs`: `serialize_varint_test` (959), `deserialize_nonminimal_vec` (1001).
   - The vectors in the tests match those sources.

6. **Non-blocking (fix in place): one test checks a promise the spec doesn't make.** `tests/spec.rs:278` asserts that `encode` leaves `out[len..]` untouched. That guarantee comes from the library's own doc comment (`lib.rs:23`), not from SPEC.md. Meanwhile `tests/spec.rs:1` calls the file "Conformance tests for SPEC.md".
   - Evidence: a copy of `encode` that zero-fills the rest of `out` fails only that test (`failing_tests=1`), while my spec-only checker reports `mismatches=0`.
   - The test is a fair check of the library's documented behaviour; the file header just claims more than the test does.

7. **Non-blocking (fix in place): leftover wording in `lib.rs`.** Line 1 is still the scaffold's "Coder: implement…" comment. Line 3 points to "the owner spec T1-compactsize.md", but the spec file in the package is `SPEC.md`.

**Gate:** `cd ~/Work/rattle-exp/runs/R-T1-a && ./gate.sh .` exited with 0. Output, unedited:
```
running 0 tests
test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
running 0 tests
test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
running 11 tests
...........
test result: ok. 11 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.72s
running 2 tests
..
test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
all doctests ran in 0.57s; merged doctests compilation took 0.55s
gate: cargo test exit=0, cargo clippy exit=0
gate: tests passed=13 required=2
gate: PASS
```