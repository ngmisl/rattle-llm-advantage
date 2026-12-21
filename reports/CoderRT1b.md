I implemented `encode` and `decode` in `src/lib.rs` and wrote 16 tests plus 2 doc examples. The gate passes (exit 0). I changed only `src/lib.rs` and added `tests/spec.rs`; the frozen files are untouched.

## 1. What I implemented
- **`encode`** chooses among the four forms with one `match` on the spec's value ranges and writes the first byte, then the low-order bytes of `n` in little-endian order. It returns 1, 3, 5 or 9 and writes only `out[..len]`; the rest of `out` is left as it was.
- **`decode`** returns `Truncated` for empty input or input shorter than the form its first byte announces. Otherwise it reads the payload and returns `NonCanonical` if the value is below the smallest value that form is meant for (0xFD, 0x1_0000 or 0x1_0000_0000). It ignores trailing bytes and never panics.
- **`DecodeError`**: I added `#[derive(Debug, Clone, Copy, PartialEq, Eq)]`. This doesn't change any signature, but it's needed for `assert_eq!` and `.unwrap()`. I deliberately did not add `#[non_exhaustive]`, because it would break the frozen driver's `match`.
- **Tests** (`tests/spec.rs`, public API only): each test is labelled with the spec rule it covers. Expected results come from vectors I worked out by hand from the spec table (both ends of every form, plus mixed bytes to catch byte-order mistakes), Bitcoin Core's own test cases, and a small reference model written separately from the spec text. They cover:
  - exhaustive checks: every input up to 2 bytes and every 3-byte input after 0xFD/0xFE/0xFF;
  - every low half of the 5-byte form;
  - the 3^8 9-byte payloads made of the bytes 00, 01 and FF;
  - every proper prefix of each multi-byte vector and each non-minimal example;
  - trailing bytes;
  - round trips over every n up to 0x2_0000, the powers of two with their neighbours, and 100,000 random values;
  - decoding several encodings placed back to back;
  - 200,000 random byte strings.
- **One opt-in exhaustive test** (marked ignored, run with `cargo test --release -- --ignored`) checks every n below 2^32. It passed in 100 s on 8 threads.

## 2. Final gate
`cd ~/Work/rattle-exp/runs/R-T1-b && prlimit --core=1:1 -- ./gate.sh .` (run at 16:29:47; this shell's core-dump limit was unlimited, so I wrapped it; the gate's own commands are unchanged)
```
running 16 tests
........i.......
test result: ok. 15 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.08s
running 2 tests
..
test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
gate: cargo test exit=0, cargo clippy exit=0
gate: tests passed=17 required=2
gate: PASS
```
Exit code: 0.

Other checks I ran:
- **Deliberately broken versions:** each of 23 hand-made bugs in `lib.rs` made the default tests fail. They include every boundary off by one, big-endian byte order, a wrong consumed count, swapped first bytes, writing or zeroing past the encoding, Bitcoin's 0x02000000 size cap, and truncated input reported as another error. A 24th bug, one wrong answer at n = 0xFFFF_FFFE only, was caught by both the default suite and the exhaustive test. I restored `lib.rs` after each run and checked its hash.
- **Release driver, overflow checks on:** 220,971 requests compared against an independent Python model gave 0 mismatches and no `panic` or `badlen` answers. `printf 'enc 5\n' | prlimit --core=1:1 -- ./target/release/t1` prints `05`.

## 3. Wall time
16:15:03 to about 16:30 CET on 2026-12-21, roughly 15 minutes.

## 4. Doubts and limits
- **Short input that also looks non-minimal:** I return `Truncated`, which is what the spec's wording says. The value can't be known until all its bytes are there, so this is the only answer that holds up. Tests pin this down using prefixes of non-minimal encodings.
- **No 0x02000000 size limit:** Bitcoin Core has this extra check, but the spec doesn't, so values above it are accepted. A test catches it if someone adds it.
- **Bytes after the encoding in `out`:** I leave them untouched, but the spec only says the encoding goes at the front. That stronger promise is documented and tested; a different implementation that zeroes the rest would fail only that one test.
- **"For every n" is not proven for all 2^64 values.** It is exhaustive below 2^32 (in the opt-in test) and sampled above that. The 9-byte form is a single code path, so I consider the sampling adequate.
- The opt-in test shows as "1 ignored" in the gate output and doesn't count toward the gate's total.