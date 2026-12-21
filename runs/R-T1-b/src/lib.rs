//! T1: CompactSize integers, Bitcoin's variable-length encoding of a `u64`.
//!
//! Spec: the owner spec `SPEC.md` (T1-compactsize). A value is encoded in the shortest of
//! four forms, and that minimal encoding is the only one [`decode`] accepts:
//!
//! | Value                          | Bytes                                     |
//! |--------------------------------|-------------------------------------------|
//! | `n < 0xFD`                     | 1 byte: `n`                               |
//! | `0xFD <= n <= 0xFFFF`          | `0xFD`, then `n` as 2 bytes little-endian |
//! | `0x1_0000 <= n <= 0xFFFF_FFFF` | `0xFE`, then `n` as 4 bytes little-endian |
//! | `n > 0xFFFF_FFFF`              | `0xFF`, then `n` as 8 bytes little-endian |
//!
//! Neither function has a precondition: every input is legal, and neither panics.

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
/// Only `out[..len]` is written; the rest of `out` keeps its previous contents.
///
/// ```
/// let mut out = [0; 9];
/// let len = t1::encode(0x1234, &mut out);
/// assert_eq!(&out[..len], &[0xFD, 0x34, 0x12]);
/// ```
pub fn encode(n: u64, out: &mut [u8; 9]) -> usize {
    let le = n.to_le_bytes();
    // First byte of the shortest form for `n`, and how many low-order bytes of `n` follow it
    // (the 1-byte form is `n` itself, with nothing after it).
    let (first, width) = match n {
        0..=0xFC => (le[0], 0),
        0xFD..=0xFFFF => (0xFD, 2),
        0x1_0000..=0xFFFF_FFFF => (0xFE, 4),
        0x1_0000_0000..=u64::MAX => (0xFF, 8),
    };
    let len = 1 + width;
    out[0] = first;
    out[1..len].copy_from_slice(&le[..width]);
    len
}

/// Decodes one CompactSize from the front of `input`.
///
/// Returns the value and the number of bytes consumed (1, 3, 5 or 9). Bytes after the
/// encoded value are ignored.
///
/// # Errors
///
/// - [`DecodeError::Truncated`] if `input` is empty or shorter than the form its first byte
///   announces.
/// - [`DecodeError::NonCanonical`] if a shorter form could have encoded the value.
///
/// ```
/// use t1::{DecodeError, decode};
///
/// assert_eq!(decode(&[0xFD, 0x34, 0x12, 0xAA]), Ok((0x1234, 3)));
/// assert_eq!(decode(&[0xFD, 0x10, 0x00]), Err(DecodeError::NonCanonical));
/// assert_eq!(decode(&[0xFE, 0x00, 0x00, 0x01]), Err(DecodeError::Truncated));
/// ```
pub fn decode(input: &[u8]) -> Result<(u64, usize), DecodeError> {
    let Some((&first, rest)) = input.split_first() else {
        return Err(DecodeError::Truncated);
    };
    // Payload width the first byte announces, and the smallest value that needs this form.
    let (width, min): (usize, u64) = match first {
        0xFD => (2, 0xFD),
        0xFE => (4, 0x1_0000),
        0xFF => (8, 0x1_0000_0000),
        small => return Ok((u64::from(small), 1)),
    };
    let payload = rest.get(..width).ok_or(DecodeError::Truncated)?;
    let mut le = [0; 8];
    le[..width].copy_from_slice(payload);
    let n = u64::from_le_bytes(le);
    if n < min {
        return Err(DecodeError::NonCanonical);
    }
    Ok((n, 1 + width))
}
