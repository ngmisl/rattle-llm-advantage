// Coder: implement the API below. Do not change signatures. Tests go in this file under #[cfg(test)] or in tests/.

//! T1: CompactSize integers. Spec: the owner spec T1-compactsize.md.
//!
//! Bitcoin's CompactSize encoding of a `u64`: values below `0xFD` take one byte; larger values
//! take a marker byte (`0xFD`, `0xFE` or `0xFF`) followed by the value as 2, 4 or 8 little-endian
//! bytes. [`encode`] always writes the shortest form and [`decode`] accepts only that form, so
//! every value has exactly one accepted encoding.

#![forbid(unsafe_code)]

/// Why [`decode`] rejected its input.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DecodeError {
    /// The input is empty, or shorter than the form its first byte announces.
    Truncated,
    /// A shorter form could have encoded the value; only the minimal encoding is accepted.
    NonCanonical,
}

/// Writes the encoding of `n` into the front of `out`, returns its length (1, 3, 5 or 9).
///
/// Only `out[..len]` is written; the rest of `out` is left as it was.
///
/// ```
/// let mut out = [0u8; 9];
/// assert_eq!(t1::encode(0xFC, &mut out), 1);
/// assert_eq!(out[..1], [0xFC]);
/// assert_eq!(t1::encode(0x1234, &mut out), 3);
/// assert_eq!(out[..3], [0xFD, 0x34, 0x12]);
/// ```
pub fn encode(n: u64, out: &mut [u8; 9]) -> usize {
    let [b0, b1, b2, b3, b4, b5, b6, b7] = n.to_le_bytes();
    match n {
        0..=0xFC => {
            out[0] = b0;
            1
        }
        0xFD..=0xFFFF => {
            out[..3].copy_from_slice(&[0xFD, b0, b1]);
            3
        }
        0x1_0000..=0xFFFF_FFFF => {
            out[..5].copy_from_slice(&[0xFE, b0, b1, b2, b3]);
            5
        }
        0x1_0000_0000..=u64::MAX => {
            *out = [0xFF, b0, b1, b2, b3, b4, b5, b6, b7];
            9
        }
    }
}

/// Decodes one CompactSize from the front of `input`.
///
/// Returns the value and the number of bytes it occupies (1, 3, 5 or 9); bytes after it are
/// ignored. Fails with [`DecodeError::Truncated`] if `input` is empty or shorter than the form its
/// first byte announces, and with [`DecodeError::NonCanonical`] if a shorter form could have
/// encoded the value.
///
/// ```
/// use t1::{DecodeError, decode};
/// assert_eq!(decode(&[0xFD, 0x34, 0x12, 0xAA]), Ok((0x1234, 3)));
/// assert_eq!(decode(&[0xFD, 0x34]), Err(DecodeError::Truncated));
/// assert_eq!(decode(&[0xFD, 0x10, 0x00]), Err(DecodeError::NonCanonical));
/// ```
pub fn decode(input: &[u8]) -> Result<(u64, usize), DecodeError> {
    // For a multi-byte form: the value, the form's length, and the smallest value that needs it.
    let (value, len, min) = match *input {
        [] => return Err(DecodeError::Truncated),
        [b @ 0..=0xFC, ..] => return Ok((u64::from(b), 1)),
        [0xFD, b0, b1, ..] => (u64::from(u16::from_le_bytes([b0, b1])), 3, 0xFD),
        [0xFE, b0, b1, b2, b3, ..] => {
            (u64::from(u32::from_le_bytes([b0, b1, b2, b3])), 5, 0x1_0000)
        }
        [0xFF, b0, b1, b2, b3, b4, b5, b6, b7, ..] => (
            u64::from_le_bytes([b0, b1, b2, b3, b4, b5, b6, b7]),
            9,
            0x1_0000_0000,
        ),
        // The first byte announces a longer form than `input` holds.
        [0xFD..=0xFF, ..] => return Err(DecodeError::Truncated),
    };
    if value < min {
        return Err(DecodeError::NonCanonical);
    }
    Ok((value, len))
}
