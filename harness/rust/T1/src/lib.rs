// Coder: implement the API below. Do not change signatures. Tests go in this file under #[cfg(test)] or in tests/.

//! T1: CompactSize integers. Spec: the owner spec T1-compactsize.md.

pub enum DecodeError {
    Truncated,
    NonCanonical,
}

/// Writes the encoding of `n` into the front of `out`, returns its length (1, 3, 5 or 9).
pub fn encode(n: u64, out: &mut [u8; 9]) -> usize {
    todo!()
}

/// Decodes one CompactSize from the front of `input`.
pub fn decode(input: &[u8]) -> Result<(u64, usize), DecodeError> {
    todo!()
}
