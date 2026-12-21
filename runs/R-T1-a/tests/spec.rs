//! Conformance tests for SPEC.md (T1: CompactSize), through the public API only.
//!
//! None of the evidence depends on how `src/lib.rs` is written:
//! - known-answer vectors: the spec's table and example, Bitcoin Core's `noncanonical`,
//!   `truncated_compact_size` and `compactsize` tests (`src/test/serialize_tests.cpp`), and
//!   rust-bitcoin 0.32's `serialize_varint_test` and `deserialize_nonminimal_vec`
//!   (`bitcoin/src/consensus/encode.rs`);
//! - a second model of the spec written here (`model_len`, `model_encode`, `model_decode`),
//!   itself checked against those vectors, compared with the library on every input of up to
//!   three bytes and on longer structured and pseudo-random inputs;
//! - the properties the spec states: decoding an encoding gives back the value and the encoding's
//!   length, bytes after the value are ignored, every proper prefix of an encoding is truncated,
//!   a value written in a longer form than its shortest is non-canonical, and decode accepts
//!   exactly the bytes encode writes.
//!
//! The spec's "no precondition" rule is exercised throughout: every input above, including the
//! empty one and `u64::MAX`, must come back without a panic (tests build with overflow checks).

use t1::DecodeError::{NonCanonical, Truncated};
use t1::{DecodeError, decode, encode};

/// What `decode` returns.
type Decoded = Result<(u64, usize), DecodeError>;

/// `(n, encoding of n)`: both ends of every row of the spec's table, plus rust-bitcoin's
/// `serialize_varint_test` vectors (10, 0xFFF, 0x0F0F_0F0F and 0xF0F0_F0F0_F0E0).
const ENCODINGS: &[(u64, &[u8])] = &[
    // n < 0xFD: 1 byte, n.
    (0, &[0x00]),
    (1, &[0x01]),
    (10, &[0x0A]),
    (0xFC, &[0xFC]),
    // 0xFD <= n <= 0xFFFF: 0xFD, then n as 2 bytes little-endian.
    (0xFD, &[0xFD, 0xFD, 0x00]),
    (0xFE, &[0xFD, 0xFE, 0x00]),
    (0xFF, &[0xFD, 0xFF, 0x00]),
    (0x100, &[0xFD, 0x00, 0x01]),
    (0xFFF, &[0xFD, 0xFF, 0x0F]),
    (0x1234, &[0xFD, 0x34, 0x12]),
    (0xFFFF, &[0xFD, 0xFF, 0xFF]),
    // 0x1_0000 <= n <= 0xFFFF_FFFF: 0xFE, then n as 4 bytes little-endian.
    (0x1_0000, &[0xFE, 0x00, 0x00, 0x01, 0x00]),
    (0x0F0F_0F0F, &[0xFE, 0x0F, 0x0F, 0x0F, 0x0F]),
    (0x1234_5678, &[0xFE, 0x78, 0x56, 0x34, 0x12]),
    (0xFFFF_FFFF, &[0xFE, 0xFF, 0xFF, 0xFF, 0xFF]),
    // n > 0xFFFF_FFFF: 0xFF, then n as 8 bytes little-endian.
    (
        0x1_0000_0000,
        &[0xFF, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00],
    ),
    (
        0xF0F0_F0F0_F0E0,
        &[0xFF, 0xE0, 0xF0, 0xF0, 0xF0, 0xF0, 0xF0, 0x00, 0x00],
    ),
    (
        0x0123_4567_89AB_CDEF,
        &[0xFF, 0xEF, 0xCD, 0xAB, 0x89, 0x67, 0x45, 0x23, 0x01],
    ),
    (u64::MAX, &[0xFF; 9]),
];

/// `(input, decode result)`: the spec's example and rules, Bitcoin Core's `noncanonical` and
/// `truncated_compact_size` vectors, and rust-bitcoin's `deserialize_nonminimal_vec` vectors.
const DECODINGS: &[(&[u8], Decoded)] = &[
    // Empty, or shorter than the form the first byte announces.
    (&[], Err(Truncated)),
    (&[0xFD], Err(Truncated)),
    (&[0xFD, 0x01], Err(Truncated)),
    (&[0xFE], Err(Truncated)),
    (&[0xFE, 0x01, 0x00, 0x00], Err(Truncated)),
    (&[0xFF], Err(Truncated)),
    (
        &[0xFF, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
        Err(Truncated),
    ),
    (&[0xFF; 8], Err(Truncated)),
    // The spec's example: 16 written in the 3-byte form.
    (&[0xFD, 0x10, 0x00], Err(NonCanonical)),
    // Values a shorter form could have encoded, up to the top of each shorter range.
    (&[0xFD, 0x00, 0x00], Err(NonCanonical)),
    (&[0xFD, 0xFC, 0x00], Err(NonCanonical)),
    (&[0xFE, 0x00, 0x00, 0x00, 0x00], Err(NonCanonical)),
    (&[0xFE, 0xFF, 0x00, 0x00, 0x00], Err(NonCanonical)),
    (&[0xFE, 0xFF, 0xFF, 0x00, 0x00], Err(NonCanonical)),
    (
        &[0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
        Err(NonCanonical),
    ),
    (
        &[0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
        Err(NonCanonical),
    ),
    (
        &[0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00],
        Err(NonCanonical),
    ),
    (
        &[0xFF, 0xFF, 0xFF, 0xFF, 0x01, 0x00, 0x00, 0x00, 0x00],
        Err(NonCanonical),
    ),
    (
        &[0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00],
        Err(NonCanonical),
    ),
    // Each form at the bottom and the top of its range.
    (&[0x00], Ok((0, 1))),
    (&[0xFC], Ok((0xFC, 1))),
    (&[0xFD, 0xFD, 0x00], Ok((0xFD, 3))),
    (&[0xFD, 0xFF, 0xFF], Ok((0xFFFF, 3))),
    (&[0xFE, 0x00, 0x00, 0x01, 0x00], Ok((0x1_0000, 5))),
    (&[0xFE, 0xFF, 0xFF, 0xFF, 0xFF], Ok((0xFFFF_FFFF, 5))),
    (
        &[0xFF, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00],
        Ok((0x1_0000_0000, 9)),
    ),
    (&[0xFF; 9], Ok((u64::MAX, 9))),
    // Bytes after the value are ignored, whatever they are, and do not change the verdict.
    (&[0x05, 0xFF], Ok((5, 1))),
    (&[0xFC, 0xFD], Ok((0xFC, 1))),
    (&[0xFD, 0x34, 0x12, 0xFF, 0xFF], Ok((0x1234, 3))),
    (&[0xFE, 0x78, 0x56, 0x34, 0x12, 0x00], Ok((0x1234_5678, 5))),
    (&[0xFF; 12], Ok((u64::MAX, 9))),
    (&[0xFD, 0x10, 0x00, 0xFF, 0xFF], Err(NonCanonical)),
];

/// Length of the shortest form for `n`, read off the spec's table.
fn model_len(n: u64) -> usize {
    if n < 0xFD {
        1
    } else if n <= 0xFFFF {
        3
    } else if n <= 0xFFFF_FFFF {
        5
    } else {
        9
    }
}

/// The spec's encoding of `n`: the form's marker byte (none for the 1-byte form), then the low
/// bytes of `n`, least significant first.
fn model_encode(n: u64) -> Vec<u8> {
    let (marker, width) = match model_len(n) {
        1 => (None, 1),
        3 => (Some(0xFD), 2),
        5 => (Some(0xFE), 4),
        _ => (Some(0xFF), 8),
    };
    let mut bytes: Vec<u8> = marker.into_iter().collect();
    for i in 0..width {
        bytes.push((n >> (8 * i)) as u8);
    }
    bytes
}

/// The spec's decode rules.
fn model_decode(input: &[u8]) -> Decoded {
    let Some(&first) = input.first() else {
        return Err(Truncated);
    };
    // Total length of the form the first byte announces.
    let len = match first {
        0xFD => 3,
        0xFE => 5,
        0xFF => 9,
        _ => 1,
    };
    if input.len() < len {
        return Err(Truncated);
    }
    if len == 1 {
        return Ok((u64::from(first), 1));
    }
    // Little-endian: the last payload byte is the most significant.
    let value = input[1..len]
        .iter()
        .rev()
        .fold(0, |acc, &b| acc * 256 + u64::from(b));
    if model_len(value) < len {
        return Err(NonCanonical);
    }
    Ok((value, len))
}

/// The library's encoding of `n`, after checking the length it returned is one the spec allows.
fn enc(n: u64) -> Vec<u8> {
    let mut out = [0; 9];
    let len = encode(n, &mut out);
    assert!(
        matches!(len, 1 | 3 | 5 | 9),
        "encode({n:#x}) returned length {len}"
    );
    out[..len].to_vec()
}

/// Checks `decode(input)` against the model, and that anything decode accepts is byte for byte
/// what `encode` writes for that value, so no other byte string decodes successfully.
fn check_decode(input: &[u8]) {
    let got = decode(input);
    assert_eq!(got, model_decode(input), "decode({input:02X?})");
    if let Ok((value, len)) = got {
        let mut out = [0; 9];
        let written = encode(value, &mut out);
        assert_eq!(
            out[..written],
            input[..len],
            "decode accepted {input:02X?} as {value:#x}, which encode writes differently"
        );
    }
}

/// SplitMix64: a tiny deterministic generator, so every run tests the same inputs.
struct SplitMix64(u64);

impl SplitMix64 {
    fn next_u64(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }
}

/// Values to test: all of `0..=0x2_0000` (every value of the 1- and 3-byte forms and the start of
/// the 5-byte form), 300 either side of every edge of the table, 2^k - 1, 2^k and 2^k + 1 for
/// every k, a single non-zero byte at every position, and 1000 pseudo-random values of every bit
/// length from 1 to 64.
fn sample_values() -> Vec<u64> {
    let mut values: Vec<u64> = (0..=0x2_0000).collect();
    for edge in [
        0xFC,
        0xFD,
        0xFFFF,
        0x1_0000,
        0xFFFF_FFFF,
        0x1_0000_0000,
        u64::MAX,
    ] {
        for d in 0..=300 {
            values.push(edge.saturating_sub(d));
            values.push(edge.saturating_add(d));
        }
    }
    for k in 0..64 {
        let p = 1u64 << k;
        values.extend([p - 1, p, p + 1]);
    }
    for pos in 0..8 {
        for byte in 1..=u8::MAX {
            values.push(u64::from(byte) << (8 * pos));
        }
    }
    let mut rng = SplitMix64(0x7431_5EED);
    for bits in 1..=64u32 {
        for _ in 0..1000 {
            values.push((rng.next_u64() >> (64 - bits)) | (1 << (bits - 1)));
        }
    }
    values
}

#[test]
fn encode_writes_the_known_encodings() {
    for &(n, bytes) in ENCODINGS {
        assert_eq!(enc(n), bytes, "encode({n:#x})");
        assert_eq!(model_encode(n), bytes, "model_encode({n:#x})");
    }
}

#[test]
fn encode_uses_the_shortest_form() {
    for n in sample_values() {
        assert_eq!(enc(n), model_encode(n), "encode({n:#x})");
    }
}

#[test]
fn encode_writes_only_the_front_of_out_whatever_it_held() {
    for n in sample_values() {
        let want = model_encode(n);
        for fill in [0x00, 0x5A, 0xFF] {
            let mut out = [fill; 9];
            let len = encode(n, &mut out);
            assert_eq!(out[..len], want[..], "encode({n:#x}) into [{fill:#04x}; 9]");
            assert!(
                out[len..].iter().all(|&b| b == fill),
                "encode({n:#x}) wrote past its length: {out:02X?}"
            );
        }
    }
}

#[test]
fn decode_gives_the_known_results() {
    for &(input, want) in DECODINGS {
        assert_eq!(decode(input), want, "decode({input:02X?})");
        assert_eq!(model_decode(input), want, "model_decode({input:02X?})");
    }
    for &(n, bytes) in ENCODINGS {
        assert_eq!(decode(bytes), Ok((n, bytes.len())), "decode({bytes:02X?})");
    }
}

#[test]
fn decode_inverts_encode() {
    for n in sample_values() {
        let bytes = enc(n);
        assert_eq!(
            decode(&bytes),
            Ok((n, bytes.len())),
            "decode(encode({n:#x}))"
        );
    }
}

#[test]
fn decode_ignores_bytes_after_the_value() {
    let tails: [&[u8]; 6] = [
        &[0x00],
        &[0xFF],
        &[0xFD],
        &[0xFD, 0x10, 0x00],
        &[0xFE, 0x00, 0x00, 0x01, 0x00],
        &[0xAA; 16],
    ];
    for n in sample_values() {
        let bytes = enc(n);
        for tail in tails {
            let input = [&bytes[..], tail].concat();
            assert_eq!(decode(&input), Ok((n, bytes.len())), "decode({input:02X?})");
        }
    }
}

#[test]
fn decode_reports_every_proper_prefix_of_an_encoding_as_truncated() {
    for n in sample_values() {
        let bytes = enc(n);
        for cut in 0..bytes.len() {
            let prefix = &bytes[..cut];
            assert_eq!(decode(prefix), Err(Truncated), "decode({prefix:02X?})");
        }
    }
}

#[test]
fn decode_rejects_a_value_written_in_a_longer_form_than_its_shortest() {
    // Every sampled value, written in each multi-byte form that can hold it.
    for n in sample_values() {
        for (marker, width, max) in [
            (0xFD, 2, 0xFFFF),
            (0xFE, 4, 0xFFFF_FFFF),
            (0xFF, 8, u64::MAX),
        ] {
            if n > max {
                continue;
            }
            let input = [&[marker][..], &n.to_le_bytes()[..width]].concat();
            let want = if model_len(n) < input.len() {
                Err(NonCanonical)
            } else {
                Ok((n, input.len()))
            };
            assert_eq!(decode(&input), want, "decode({input:02X?})");
        }
    }
}

#[test]
fn decode_agrees_with_the_model_on_every_input_of_up_to_three_bytes() {
    check_decode(&[]);
    for b0 in 0..=u8::MAX {
        check_decode(&[b0]);
        for b1 in 0..=u8::MAX {
            check_decode(&[b0, b1]);
            for b2 in 0..=u8::MAX {
                check_decode(&[b0, b1, b2]);
            }
        }
    }
}

#[test]
fn decode_agrees_with_the_model_on_longer_inputs() {
    // Runs of every byte value, at every length up to 16.
    for byte in 0..=u8::MAX {
        for len in 0..=16 {
            check_decode(&vec![byte; len]);
        }
    }
    // Pseudo-random inputs of up to 12 bytes. Half start with a multi-byte marker and about half
    // of the other bytes are zero, so truncated and non-canonical inputs are common.
    let mut rng = SplitMix64(0xDEC0_DE00);
    for _ in 0..300_000 {
        let r = rng.next_u64();
        let len = (r % 13) as usize;
        let mut input: Vec<u8> = (0..len)
            .map(|_| {
                let r = rng.next_u64();
                if r.is_multiple_of(2) {
                    0
                } else {
                    (r >> 8) as u8
                }
            })
            .collect();
        if let Some(first) = input.first_mut()
            && (r >> 8).is_multiple_of(2)
        {
            *first = [0xFD, 0xFE, 0xFF][((r >> 16) % 3) as usize];
        }
        check_decode(&input);
    }
}

#[test]
fn concatenated_encodings_decode_in_order() {
    // As Bitcoin Core's `compactsize` test: 2^k - 1 then 2^k, back to back, here for every k < 64,
    // read back by stepping over the length each decode reports.
    let values: Vec<u64> = (0..64)
        .flat_map(|k| [(1u64 << k) - 1, 1u64 << k])
        .chain([u64::MAX])
        .collect();
    let stream: Vec<u8> = values.iter().flat_map(|&n| enc(n)).collect();
    let mut rest = &stream[..];
    for &n in &values {
        let (value, len) = decode(rest).unwrap_or_else(|e| panic!("decoding {n:#x}: {e:?}"));
        assert_eq!(value, n);
        rest = &rest[len..];
    }
    assert!(rest.is_empty(), "{} bytes left over", rest.len());
}
