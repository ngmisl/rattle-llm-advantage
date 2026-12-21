//! T3: ML-KEM coefficient reduction modulo `q = 3329` (FIPS 203).
//!
//! Both functions are total: every `i16` is a legal input, and neither function can panic or
//! overflow (all intermediate arithmetic is in `i32`, where it provably fits). Neither uses
//! division or remainder, and neither branches on its input: [`barrett_reduce`] is Barrett
//! reduction (multiply by a precomputed constant, then shift), and [`to_canonical`] is built
//! from it with a sign mask.

/// The ML-KEM modulus `q`.
pub const Q: i16 = 3329;

/// Barrett shift: the quotient estimate is `(a * V + 2^25) >> 26`.
const SHIFT: u32 = 26;

/// Barrett constant: `2^26 ÷ q`, rounded to the nearest integer.
const V: i32 = 20159;

// Why the quotient estimate is exact for every i16 `a` (the asserts below check the numbers).
// Let x = a ÷ q and x' = a·V ÷ 2^26, both exact rationals, and e = |V·q - 2^26| = 447. Then
//     |x' - x| = |a|·e ÷ (q·2^26) <= 2^15·e ÷ (q·2^26) < 1 ÷ (2q),   because e < 2^10.
// Since q is odd, x is never within 1 ÷ (2q) of a half-integer, so x and x' lie strictly inside
// the same rounding interval: round(x') = round(x) = t, and r = a - t·q has |r| <= (q - 1) ÷ 2.
// `(a·V + 2^25) >> 26` is floor(x' + one half) = round(x'), since `>>` on i32 rounds toward
// minus infinity. Overflow: |a·V| + 2^25 <= 2^15·20159 + 2^25 < 2^31, and |t| <= 10.
const _: () = {
    let e = (V * Q as i32 - (1 << SHIFT)).abs();
    // V is 2^26 ÷ q rounded to the nearest integer.
    assert!(2 * e < Q as i32);
    // Slack for every i16 input: 2^16·e < 2^26.
    assert!(e < 1 << (SHIFT - 16));
    // a·V + 2^25 fits in i32 for every i16 input.
    assert!((V as i64) * (1 << 15) + (1 << (SHIFT - 1)) <= i32::MAX as i64);
};

/// Returns the centered representative of `a` modulo [`Q`]: the unique `r` with
/// `r ≡ a (mod q)` and `-1664 <= r <= 1664`. Defined for every `i16`.
///
/// ```
/// use t3::barrett_reduce;
/// assert_eq!(barrett_reduce(1664), 1664);
/// assert_eq!(barrett_reduce(1665), -1664);
/// assert_eq!(barrett_reduce(i16::MAX), -523);
/// assert_eq!(barrett_reduce(i16::MIN), 522);
/// ```
pub fn barrett_reduce(a: i16) -> i16 {
    let a = i32::from(a);
    // t = round(a ÷ q), computed as round(a·V ÷ 2^26); exact for every i16 (see above).
    let t = (a * V + (1 << (SHIFT - 1))) >> SHIFT;
    let r = a - t * i32::from(Q);
    // |r| <= 1664, so the narrowing is lossless.
    r as i16
}

/// Returns the canonical representative of `a` modulo [`Q`]: the unique `r` with
/// `r ≡ a (mod q)` and `0 <= r < q`. Defined for every `i16`.
///
/// ```
/// use t3::to_canonical;
/// assert_eq!(to_canonical(-1), 3328);
/// assert_eq!(to_canonical(i16::MAX), 2806);
/// assert_eq!(to_canonical(i16::MIN), 522);
/// ```
pub fn to_canonical(a: i16) -> u16 {
    let r = i32::from(barrett_reduce(a));
    // `r >> 31` is all ones when r < 0 and zero otherwise, so this adds q exactly when r is
    // negative, without a branch. The result lies in [0, q - 1]. Working in i32 also lets the
    // compiler see that the addition cannot overflow, so the overflow-checked build has no
    // check branch here either.
    let r = r + ((r >> 31) & i32::from(Q));
    // 0 <= r < q, so the narrowing is lossless.
    r as u16
}
