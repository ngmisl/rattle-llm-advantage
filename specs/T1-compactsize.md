# T1: CompactSize integers (owner spec)

Bitcoin's CompactSize encoding of an unsigned 64-bit integer. Wallets parse it from untrusted bytes.

## Encode

`n` is encoded in the shortest of four forms:

| Value | Bytes |
|---|---|
| `n < 0xFD` | 1 byte: `n` |
| `0xFD <= n <= 0xFFFF` | `0xFD`, then `n` as 2 bytes little-endian |
| `0x1_0000 <= n <= 0xFFFF_FFFF` | `0xFE`, then `n` as 4 bytes little-endian |
| `n > 0xFFFF_FFFF` | `0xFF`, then `n` as 8 bytes little-endian |

## Decode

Read one CompactSize from the start of `input` and return the value and the number of bytes consumed.
Bytes after the encoded value are ignored.

- `input` too short for the form its first byte announces, or empty: error `Truncated`.
- A value that a shorter form could have encoded (for example `0xFD 0x10 0x00`, which is 16): error
  `NonCanonical`. Only the minimal encoding is accepted.

For every `n`, decoding the encoding of `n` gives back `n` and the encoding's length.

## API (frozen; do not change signatures)

Rust and Rattle use the same signatures:

```rust
pub enum DecodeError { Truncated, NonCanonical }

/// Writes the encoding of `n` into the front of `out`, returns its length (1, 3, 5 or 9).
pub fn encode(n: u64, out: &mut [u8; 9]) -> usize;

/// Decodes one CompactSize from the front of `input`.
pub fn decode(input: &[u8]) -> Result<(u64, usize), DecodeError>;
```

No function in the API may have a precondition: every input is legal.
