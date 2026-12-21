VERDICT: PASS

I found no blocking defect. `src/lib.rs` matched an oracle I wrote from SPEC.md alone on every probe, about 13 billion checks with no mismatch and no panic. The test suite caught all 12 bugs I planted. There is one wording problem in the test file, listed as finding 8; it doesn't block acceptance.

1. **The gate passes (non-blocking).** I ran it at the start of the review and again after the session was cut off. Both runs printed `gate: cargo test exit=0, cargo clippy exit=0`, `gate: tests passed=17 required=2`, `gate: PASS`, exit 0. The 17 passing tests are 15 integration tests plus 2 doc tests; 1 integration test is opt-in and was skipped. The run dir's source files were not changed: `sha256sum -c /tmp/review-R-T1-b/before.sha256` reports all 7 files `OK`. I made every code change on a copy in `/tmp/review-R-T1-b/mut`. The gate and `cargo build --release` wrote only to the run dir's `target/`, which the task asks for.

2. **The driver agrees with an independent oracle (non-blocking).** `uv run python /tmp/review-R-T1-b/driver_diff.py .../target/release/t1` sent all requests through `prlimit --core=1:1`. The oracle was written from SPEC.md only. Requests covered:
   - every input of 0 to 2 bytes, and every 3-byte input starting FD, FE or FF;
   - inputs at every form boundary, with and without trailing bytes;
   - 300,000 random untrusted inputs and 200,000+ `enc` values.

   Output: `driver exit=0 requests=863839 responses=863839`, `mismatches=0`, with no `panic` or `badreq` answers.

3. **Exhaustive probes against a second oracle found nothing (non-blocking).** The probe crate is in `/tmp/review-R-T1-b/probe`, built with overflow checks and debug assertions on, against a separate oracle that uses u128 arithmetic.
   - **A:** every `n < 2^32`. `encode` matched the oracle and left the rest of `out` untouched, and `decode` gave `n` back with and without trailing bytes. Each `n` was also tested shifted into the 9-byte range.
   - **B:** every 4-byte payload, after FE and FF, in 6 placements, including one 8-byte input that must be truncated.
   - **C:** every input of 4 bytes or fewer, 4,311,810,304 inputs in total.
   - **D:** every position and every nonzero value of the 9-byte form's high bytes, plus 128 million random inputs of 5 to 16 bytes.

   Output: `probe A: ok, 4294967296 work items, 151.1s`, `probe B: ok, 4294967296 …`, `probe C: ok, 4311810304 …`, `probe D: ok`; every probe exited 0.

4. **The driver is right at every form boundary (non-blocking).**
   - `enc 252→fc`, `253→fdfd00`, `65535→fdffff`, `65536→fe00000100`, `4294967295→feffffffff`, `4294967296→ff0000000001000000`, `u64::MAX→ffffffffffffffffff`.
   - `dec -`, `fd`, `fe000001`, `ff01000000000000` → `err truncated`.
   - `fd1000` (the spec's own example), `feffff0000`, `ffffffffff00000000` → `err noncanonical`.
   - `fdfd00aa→ok 253 3`: the trailing byte is ignored.
   - `ffffffffffffffffff→ok 18446744073709551615 9`.

5. **The tests catch real bugs (non-blocking).** I made 12 small, plausible bugs in a copy of `src/lib.rs`. `cargo test` failed (exit 101) on all 12, and so did my probes:
   - encode puts 0xFD in the 1-byte form;
   - encode puts 0xFFFF_FFFF in the 9-byte form;
   - encode zeroes the rest of `out`;
   - decode's minimum for the FD form lowered to 0xFC;
   - decode's minimum for the FE form lowered to 0xFFFF;
   - decode's minimum for the FF form lowered to 0xFFFF_FFFF;
   - decode's minimum for the FF form lowered to 0x1_0000;
   - decode tests `n <= min` instead of `n < min`;
   - decode reports the wrong number of bytes consumed;
   - decode reads the payload big-endian;
   - decode reports `NonCanonical` before `Truncated`;
   - decode ignores the 9-byte form's top byte.

   The opt-in exhaustive test also passes: `cargo test --release -- --ignored` on the copy gave `1 passed … finished in 52.61s`, exit 0.

6. **The Bitcoin Core vectors quoted in the tests are real (non-blocking).** I fetched upstream master `src/test/serialize_tests.cpp`. Its `noncanonical` case (lines 236-270) has exactly the 6 vectors at `tests/spec.rs:34-39`, including `ff ff ff ff 01 00 00 00 00` = 0x01FF_FFFF. Its `truncated_compact_size` case (lines 272-279) has `{"fd","fd01","fe010000","ff01000000000000"}`, which matches `tests/spec.rs:202-207`.

7. **The API matches the frozen spec, and nothing can panic (non-blocking).**
   - The signatures at `lib.rs:17`, `:33` and `:67` match the spec exactly, and the error variants are in the same order. The only addition is the derives on `DecodeError` at `lib.rs:16`, which add to the type without changing its signature.
   - No dependencies were added: `cargo tree` shows only `t1`.
   - Every slice access is in range: `lib.rs:45` writes at most 9 bytes into a 9-byte buffer and reads at most 8 from an 8-byte one. `lib.rs:78` uses `get`, which returns an error on short input instead of panicking.
   - Length is checked before canonical form (`lib.rs:78` runs before `:82`), so a short input is always `Truncated`, as the spec requires.

8. **The test file's opening comment is inaccurate (non-blocking; one-line fix).** `tests/spec.rs:3` says expected results come from "none of them `src/lib.rs`". But `tests/spec.rs:162-176`, the test `encode_writes_only_the_front_of_out`, takes its rule that bytes after the encoding are left alone from the doc comment at `src/lib.rs:26`. SPEC.md only says `encode` writes the encoding into the front of `out`. A version of `encode` that meets the spec but zeroes the rest of `out` fails this test and no other: my "encode zeroes the rest of `out`" bug failed only this test. It is a valid test of a promise the library makes on top of the spec, not a spec violation. The comment should say that this one check comes from `lib.rs`.

9. **Limits of what I checked (non-blocking).**
   - The 9-byte form can't be tested over all 2^64 values. It is covered by reading the code, the 2^32-value probes in several byte positions, and random inputs.
   - `src/main.rs` says it is a frozen driver. I couldn't compare it with an original copy because the other run dirs are off-limits. It behaved exactly as the task describes on 863,839 requests.
   - All probe scripts are kept in `/tmp/review-R-T1-b/` so the results can be reproduced.

Gate command: `cd ~/Work/rattle-exp/runs/R-T1-b && ./gate.sh .`, exit code 0 on both runs.