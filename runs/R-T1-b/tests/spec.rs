//! Black-box tests of the T1 CompactSize spec (`SPEC.md`), through the public API only.
//!
//! Expected results come from three places, none of them `src/lib.rs`: byte vectors computed
//! by hand from the spec's table, Bitcoin Core's own CompactSize test vectors, and a small
//! oracle (`spec_encoding`, `spec_decode`) written straight from the spec's wording.

use t1::{DecodeError, decode, encode};

/// Hand-computed encodings from the spec's table: both ends of every form, the spec's
/// example value 16, the last payload byte set alone, and payloads whose bytes all differ,
/// so the byte order is pinned.
const VECTORS: &[(u64, &[u8])] = &[
    (0, &[0x00]),
    (1, &[0x01]),
    (0x10, &[0x10]),
    (0xFC, &[0xFC]),
    (0xFD, &[0xFD, 0xFD, 0x00]),
    (0xFE, &[0xFD, 0xFE, 0x00]),
    (0xFF, &[0xFD, 0xFF, 0x00]),
    (0x100, &[0xFD, 0x00, 0x01]),
    (0x1234, &[0xFD, 0x34, 0x12]),
    (0xFFFF, &[0xFD, 0xFF, 0xFF]),
    (0x1_0000, &[0xFE, 0x00, 0x00, 0x01, 0x00]),
    (0x0100_0000, &[0xFE, 0x00, 0x00, 0x00, 0x01]),
    (0x1234_5678, &[0xFE, 0x78, 0x56, 0x34, 0x12]),
    (0xFFFF_FFFF, &[0xFE, 0xFF, 0xFF, 0xFF, 0xFF]),
    (0x1_0000_0000, &[0xFF, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00]),
    (0x0100_0000_0000_0000, &[0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01]),
    (0x0123_4567_89AB_CDEF, &[0xFF, 0xEF, 0xCD, 0xAB, 0x89, 0x67, 0x45, 0x23, 0x01]),
    (u64::MAX, &[0xFF; 9]),
];

/// Non-minimal encodings: each holds a value that a shorter form could have encoded.
const NON_CANONICAL: &[&[u8]] = &[
    // Bitcoin Core, src/test/serialize_tests.cpp, test case `noncanonical`:
    &[0xFD, 0x00, 0x00],                                     // 0
    &[0xFD, 0xFC, 0x00],                                     // 0xFC
    &[0xFE, 0x00, 0x00, 0x00, 0x00],                         // 0
    &[0xFE, 0xFF, 0xFF, 0x00, 0x00],                         // 0xFFFF
    &[0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00], // 0
    &[0xFF, 0xFF, 0xFF, 0xFF, 0x01, 0x00, 0x00, 0x00, 0x00], // 0x01FF_FFFF
    // The spec's own example, and the top of each shorter form inside each longer one:
    &[0xFD, 0x10, 0x00],                                     // 16
    &[0xFE, 0xFC, 0x00, 0x00, 0x00],                         // 0xFC, fits 1 byte
    &[0xFE, 0xFD, 0x00, 0x00, 0x00],                         // 0xFD, fits 3 bytes
    &[0xFF, 0xFC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00], // 0xFC, fits 1 byte
    &[0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00], // 0xFFFF, fits 3 bytes
    &[0xFF, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00], // 0x1_0000, fits 5 bytes
    &[0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00], // 0xFFFF_FFFF, fits 5 bytes
];

/// `encode(n)`'s output as a vector, after checking `encode` returned a length the spec allows.
fn enc(n: u64) -> Vec<u8> {
    let mut out = [0; 9];
    let len = encode(n, &mut out);
    assert!(matches!(len, 1 | 3 | 5 | 9), "encode({n:#X}) returned length {len}");
    out[..len].to_vec()
}

/// The spec's Encode table, written independently of `src/lib.rs`: pick the form by the
/// table's bounds, then append the payload one byte at a time, low-order byte first.
fn spec_encoding(n: u64) -> Vec<u8> {
    if n < 0xFD {
        return vec![n as u8];
    }
    let (first, width): (u8, u32) = if n <= 0xFFFF {
        (0xFD, 2)
    } else if n <= 0xFFFF_FFFF {
        (0xFE, 4)
    } else {
        (0xFF, 8)
    };
    let mut bytes = vec![first];
    bytes.extend((0..width).map(|i| (n >> (8 * i)) as u8));
    bytes
}

/// The spec's Decode rules, written independently of `src/lib.rs`. An input is accepted only
/// if its bytes are exactly the encoding of the value they hold: that is what "only the
/// minimal encoding is accepted" means.
fn spec_decode(input: &[u8]) -> Result<(u64, usize), DecodeError> {
    let len = match input.first().copied() {
        None => return Err(DecodeError::Truncated),
        Some(b @ 0..=0xFC) => return Ok((u64::from(b), 1)),
        Some(0xFD) => 3,
        Some(0xFE) => 5,
        Some(0xFF) => 9,
    };
    let Some(bytes) = input.get(..len) else {
        return Err(DecodeError::Truncated);
    };
    let value = bytes[1..].iter().rev().fold(0, |acc, &b| (acc << 8) | u64::from(b));
    if spec_encoding(value) != bytes {
        return Err(DecodeError::NonCanonical);
    }
    Ok((value, len))
}

/// Checks `decode(input)` against the spec oracle, and that whatever `decode` accepts is
/// exactly what `encode` writes for that value.
fn check_decode(input: &[u8]) {
    let got = decode(input);
    assert_eq!(got, spec_decode(input), "decode({input:02X?})");
    if let Ok((n, consumed)) = got {
        assert_eq!(enc(n), input[..consumed], "decode({input:02X?}) accepted a non-encoding");
    }
}

/// SplitMix64: a fixed-seed pseudo-random sequence, so every run checks the same inputs.
struct SplitMix64(u64);

impl SplitMix64 {
    fn next_u64(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    /// A value of random bit length, so that all four forms come up often.
    fn any_length_u64(&mut self) -> u64 {
        let x = self.next_u64();
        x >> (self.next_u64() % 64)
    }
}

/// Values to sweep: every `n` up to 0x2_0000 (all of the 1- and 3-byte forms and the start of
/// the 5-byte form), each power of two and its neighbours (so both sides of the 5-to-9-byte
/// boundary), the top of `u64`, and 100 000 pseudo-random values of every bit length.
fn sweep() -> Vec<u64> {
    let mut values: Vec<u64> = (0..=0x2_0000).collect();
    for shift in 0..64 {
        let p = 1_u64 << shift;
        values.extend([p - 1, p, p + 1]);
    }
    values.extend([u64::MAX - 1, u64::MAX]);
    let mut rng = SplitMix64(0x5EED);
    values.extend((0..100_000).map(|_| rng.any_length_u64()));
    values
}

// ---- Encode ----

/// Spec, Encode: the hand-computed vectors.
#[test]
fn encode_writes_the_hand_computed_vectors() {
    for &(n, bytes) in VECTORS {
        assert_eq!(enc(n), bytes, "encode({n:#X})");
    }
}

/// Spec, Encode: `n` is encoded in the shortest of the four forms, payload little-endian, for
/// every swept value (each form boundary is swept on both sides).
#[test]
fn encode_matches_the_spec_table_across_the_sweep() {
    for n in sweep() {
        assert_eq!(enc(n), spec_encoding(n), "encode({n:#X})");
    }
}

/// Spec, API: `encode` writes the encoding into the front of `out` and returns its length.
/// Whatever `out` held before, the encoding comes out the same, and (as `src/lib.rs`
/// documents) the bytes after it are left alone.
#[test]
fn encode_writes_only_the_front_of_out() {
    for &(n, bytes) in VECTORS {
        for fill in [0x00, 0xA5, 0xFF] {
            let mut out = [fill; 9];
            let len = encode(n, &mut out);
            assert_eq!(len, bytes.len(), "encode({n:#X}) over {fill:#04X}");
            assert_eq!(&out[..len], bytes, "encode({n:#X}) over {fill:#04X}");
            assert!(
                out[len..].iter().all(|&b| b == fill),
                "encode({n:#X}) wrote past its length: {out:02X?}"
            );
        }
    }
}

// ---- Decode ----

/// Spec, Decode: the hand-computed vectors give back their value and their full length.
#[test]
fn decode_reads_the_hand_computed_vectors() {
    for &(n, bytes) in VECTORS {
        assert_eq!(decode(bytes), Ok((n, bytes.len())), "decode({bytes:02X?})");
    }
}

/// Spec, Decode: empty input is `Truncated`.
#[test]
fn decode_of_empty_input_is_truncated() {
    assert_eq!(decode(&[]), Err(DecodeError::Truncated));
}

/// Spec, Decode: input too short for the form its first byte announces is `Truncated`: every
/// proper prefix of every multi-byte form, including prefixes of non-canonical encodings
/// (shortness is what gets reported, whatever the bytes present hold).
#[test]
fn decode_rejects_input_shorter_than_its_form_as_truncated() {
    // Bitcoin Core, src/test/serialize_tests.cpp, test case `truncated_compact_size`.
    let bitcoin_core: [&[u8]; 4] = [
        &[0xFD],
        &[0xFD, 0x01],
        &[0xFE, 0x01, 0x00, 0x00],
        &[0xFF, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
    ];
    for bytes in bitcoin_core {
        assert_eq!(decode(bytes), Err(DecodeError::Truncated), "decode({bytes:02X?})");
    }

    let full_forms = VECTORS.iter().map(|&(_, bytes)| bytes).chain(NON_CANONICAL.iter().copied());
    for full in full_forms {
        for len in 1..full.len() {
            let prefix = &full[..len];
            assert_eq!(decode(prefix), Err(DecodeError::Truncated), "decode({prefix:02X?})");
        }
    }
}

/// Spec, Decode: a value that a shorter form could have encoded is `NonCanonical`.
#[test]
fn decode_rejects_non_minimal_encodings_as_non_canonical() {
    for &bytes in NON_CANONICAL {
        assert_eq!(decode(bytes), Err(DecodeError::NonCanonical), "decode({bytes:02X?})");
    }
}

/// Spec, Decode: bytes after the encoded value are ignored, whatever they are, for accepted
/// and rejected encodings alike; the count consumed covers the encoding only.
#[test]
fn decode_ignores_bytes_after_the_encoding() {
    let trailers: [&[u8]; 5] = [
        &[0x00],
        &[0xFD],
        &[0xFF; 8],
        &[0xFD, 0xFD, 0x00],
        &[0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE, 0xF0, 0x11, 0x22],
    ];
    for trailer in trailers {
        for b in 0..0xFD_u8 {
            let input = [&[b][..], trailer].concat();
            assert_eq!(decode(&input), Ok((u64::from(b), 1)), "decode({input:02X?})");
        }
        for &(n, bytes) in VECTORS {
            let input = [bytes, trailer].concat();
            assert_eq!(decode(&input), Ok((n, bytes.len())), "decode({input:02X?})");
        }
        for &bytes in NON_CANONICAL {
            let input = [bytes, trailer].concat();
            assert_eq!(decode(&input), Err(DecodeError::NonCanonical), "decode({input:02X?})");
        }
    }
}

/// Spec, Decode: for every `n`, decoding the encoding of `n` gives back `n` and the encoding's
/// length (here for every swept `n`).
#[test]
fn decode_of_encode_gives_back_n_and_the_length() {
    for n in sweep() {
        let bytes = enc(n);
        assert_eq!(decode(&bytes), Ok((n, bytes.len())), "decode(encode({n:#X}))");
    }
}

/// Decoding back-to-back encodings, stepping by each consumed count, gives back every value in
/// order and stops exactly at the end of the input.
#[test]
fn decode_steps_through_back_to_back_encodings() {
    let values = [0xFD, 7, u64::MAX, 0x1_0000, 0xFC, 0xFFFF_FFFF, 0x1_0000_0000, 0xFFFF, 0];
    let stream: Vec<u8> = values.iter().flat_map(|&n| enc(n)).collect();
    let mut rest = stream.as_slice();
    for n in values {
        let step = decode(rest);
        assert_eq!(step, Ok((n, enc(n).len())), "decode({rest:02X?})");
        if let Ok((_, consumed)) = step {
            rest = &rest[consumed..];
        }
    }
    assert!(rest.is_empty(), "left over: {rest:02X?}");
}

/// Spec, Decode: the 3-byte form accepts exactly 0xFD..=0xFFFF (every 2-byte payload is tried),
/// and the same two payload bytes are too short for the 5- and 9-byte forms.
#[test]
fn decode_of_the_three_byte_form_accepts_exactly_0xfd_to_0xffff() {
    for v in 0..=u16::MAX {
        let [lo, hi] = v.to_le_bytes();
        let expected = if v < 0xFD {
            Err(DecodeError::NonCanonical)
        } else {
            Ok((u64::from(v), 3))
        };
        assert_eq!(decode(&[0xFD, lo, hi]), expected, "decode(FD {lo:02X} {hi:02X})");
        assert_eq!(decode(&[0xFE, lo, hi]), Err(DecodeError::Truncated));
        assert_eq!(decode(&[0xFF, lo, hi]), Err(DecodeError::Truncated));
    }
}

/// Spec, Decode: the 5-byte form accepts exactly 0x1_0000..=0xFFFF_FFFF. Every low half is
/// tried under high halves that set each of the two high bytes in turn.
#[test]
fn decode_of_the_five_byte_form_accepts_exactly_0x1_0000_to_0xffff_ffff() {
    for high in [0x0000_u32, 0x0001, 0x0080, 0x0100, 0xFFFF] {
        for low in 0..=0xFFFF_u32 {
            let v = (high << 16) | low;
            let [b0, b1, b2, b3] = v.to_le_bytes();
            let expected = if v < 0x1_0000 {
                Err(DecodeError::NonCanonical)
            } else {
                Ok((u64::from(v), 5))
            };
            assert_eq!(decode(&[0xFE, b0, b1, b2, b3]), expected, "decode(FE, {v:#X})");
        }
    }
}

/// Spec, Decode: the 9-byte form accepts exactly the values above 0xFFFF_FFFF. Every payload
/// made of the bytes 0x00, 0x01 and 0xFF is tried (3^8 of them), so each byte position counts
/// both alone and together with the others.
#[test]
fn decode_of_the_nine_byte_form_accepts_exactly_values_above_0xffff_ffff() {
    for code in 0..3_u32.pow(8) {
        let mut input: Vec<u8> = vec![0xFF];
        let mut v = 0_u64;
        let mut digits = code;
        for i in 0..8 {
            let b: u8 = [0x00, 0x01, 0xFF][(digits % 3) as usize];
            digits /= 3;
            input.push(b);
            v |= u64::from(b) << (8 * i);
        }
        let expected = if v > 0xFFFF_FFFF {
            Ok((v, 9))
        } else {
            Err(DecodeError::NonCanonical)
        };
        assert_eq!(decode(&input), expected, "decode({input:02X?})");
    }
}

/// Spec, Decode, on every input of at most two bytes: each 1-byte value alone and before any
/// byte, and every too-short start of the longer forms.
#[test]
fn decode_matches_the_spec_on_every_input_of_up_to_two_bytes() {
    check_decode(&[]);
    for b0 in 0..=u8::MAX {
        check_decode(&[b0]);
        for b1 in 0..=u8::MAX {
            check_decode(&[b0, b1]);
        }
    }
}

/// One `n` of the exhaustive test below (`n < 2^32`): `encode` writes the spec's bytes and
/// `decode` gives `n` back; `n` written in the 5-byte form is accepted exactly from 0x1_0000;
/// `n` written in the 9-byte form is never accepted, and `n << 32` written there is, unless
/// `n` is 0.
fn check_value_below_2_pow_32(n: u64) {
    let le = (n as u32).to_le_bytes();
    let (first, width) = if n < 0xFD {
        (le[0], 0)
    } else if n <= 0xFFFF {
        (0xFD, 2)
    } else {
        (0xFE, 4)
    };
    let mut out = [0; 9];
    let len = encode(n, &mut out);
    assert!(
        len == 1 + width && out[0] == first && out[1..len] == le[..width],
        "encode({n:#X}) wrote {out:02X?}, length {len}"
    );
    assert_eq!(decode(&out[..len]), Ok((n, len)), "decode(encode({n:#X}))");

    let five = [0xFE, le[0], le[1], le[2], le[3]];
    let expected = if n < 0x1_0000 {
        Err(DecodeError::NonCanonical)
    } else {
        Ok((n, 5))
    };
    assert_eq!(decode(&five), expected, "decode({five:02X?})");

    let nine_low = [0xFF, le[0], le[1], le[2], le[3], 0, 0, 0, 0];
    assert_eq!(decode(&nine_low), Err(DecodeError::NonCanonical), "decode({nine_low:02X?})");
    let nine_high = [0xFF, 0, 0, 0, 0, le[0], le[1], le[2], le[3]];
    let expected = if n == 0 {
        Err(DecodeError::NonCanonical)
    } else {
        Ok((n << 32, 9))
    };
    assert_eq!(decode(&nine_high), expected, "decode({nine_high:02X?})");
}

/// Spec, Encode and Decode, exhaustively for every `n` below 2^32 (all of the 1-, 3- and
/// 5-byte forms, every payload of the 5-byte form, and 2^33 inputs of the 9-byte form); see
/// `check_value_below_2_pow_32`. About 4.3 billion values take minutes even in a release
/// build, so this test is opt-in: `cargo test --release -- --ignored`.
#[test]
#[ignore = "exhaustive over 2^32 values; run with `cargo test --release -- --ignored`"]
fn exhaustive_over_every_value_below_2_pow_32() {
    let threads = std::thread::available_parallelism().map_or(1, |n| n.get()) as u64;
    let total = 1_u64 << 32;
    let chunk = total.div_ceil(threads);
    std::thread::scope(|scope| {
        for t in 0..threads {
            let (start, end) = (t * chunk, ((t + 1) * chunk).min(total));
            scope.spawn(move || (start..end).for_each(check_value_below_2_pow_32));
        }
    });
}

/// Spec, Decode, on untrusted bytes: 200 000 pseudo-random inputs of 0 to 12 bytes. The first
/// byte is mostly one of the three prefixes and later bytes are mostly 0x00 or 0xFF, so short,
/// non-canonical and trailing-byte cases all come up often.
#[test]
fn decode_matches_the_spec_on_random_untrusted_bytes() {
    let mut rng = SplitMix64(0xC0FFEE);
    for _ in 0..200_000 {
        let len = (rng.next_u64() % 13) as usize;
        let input: Vec<u8> = (0..len)
            .map(|i| {
                let r = rng.next_u64();
                let any = (r >> 8) as u8;
                match (i, r % 4) {
                    (0, 0) => any,
                    (0, k) => 0xFC + k as u8,
                    (_, 0 | 1) => 0x00,
                    (_, 2) => 0xFF,
                    _ => any,
                }
            })
            .collect();
        check_decode(&input);
    }
}
