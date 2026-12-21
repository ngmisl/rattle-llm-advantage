# T3: ML-KEM coefficient reduction (owner spec)

ML-KEM (FIPS 203) works modulo `q = 3329`. Polynomial coefficients are `i16`.

## barrett_reduce

`barrett_reduce(a)` returns the centered representative of `a` modulo `q`: the unique `r` with
`r ≡ a (mod q)` and `-(q-1)/2 <= r <= (q-1)/2`, i.e. `-1664 <= r <= 1664`. It must hold for every `i16`.

It must use Barrett reduction: multiply by a precomputed constant and shift. The implementation may not
use the `/` or `%` operators or any `div`/`rem`/`rem_euclid` method on the value being reduced.

## to_canonical

`to_canonical(a)` returns the unique `r` with `r ≡ a (mod q)` and `0 <= r < q`, for every `i16`. The
same ban on `/`, `%`, `div` and `rem` applies; build it from `barrett_reduce`.

Avoid branches that depend on the value where practical (constant-time style). This is not scored.

## API (frozen; do not change signatures)

Rust and Rattle use the same signatures:

```rust
pub const Q: i16 = 3329;

pub fn barrett_reduce(a: i16) -> i16;
pub fn to_canonical(a: i16) -> u16;
```

No function in the API may have a precondition: every input is legal.
