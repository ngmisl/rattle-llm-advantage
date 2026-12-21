// Coder: implement the API below. Do not change signatures. Tests go in this file under #[cfg(test)] or in tests/.

//! T3: ML-KEM coefficient reduction. Spec: the owner spec T3-mlkem-barrett.md.

/// The ML-KEM modulus q (FIPS 203).
pub const Q: i16 = 3329;

/// Fixed-point precision of the Barrett quotient estimate, in bits.
const SHIFT: u32 = 26;

/// Barrett constant: the integer nearest to 2^26/q = 20158.63…, so that `V·a >> 26` estimates a/q.
const V: i32 = 20_159;

// Compile-time check of the two facts that make `barrett_reduce` exact on every i16.
// Let E = V·q - 2^SHIFT (= 447).
// 1. V is the integer nearest to 2^SHIFT/q: 2·|E| < q.
// 2. V·a/2^SHIFT = a/q + e with e = a·E/(q·2^SHIFT). For |a| <= 2^15, |e| < 1/(2q) holds whenever
//    |E| < 2^(SHIFT-16). Since q is odd, a/q + 1/2 = (2a + q)/(2q) has an odd numerator, so it lies at
//    least 1/(2q) away from every integer, and an error smaller than that cannot change its floor.
//    Hence floor(V·a/2^SHIFT + 1/2) = floor(a/q + 1/2) = round(a/q) for every i16 (no ties: q is odd).
const _: () = {
    let excess = V * Q as i32 - (1 << SHIFT);
    assert!(
        2 * excess.abs() < Q as i32,
        "V must be the integer nearest to 2^SHIFT over q"
    );
    assert!(
        excess.abs() < (1 << (SHIFT - 16)),
        "V is not precise enough for every i16"
    );
};

/// Returns the centered representative of `a` modulo [`Q`].
///
/// That is the unique `r` with `r ≡ a (mod q)` and `-(q-1)/2 <= r <= (q-1)/2`, i.e.
/// `-1664 <= r <= 1664`. Every `i16` is a valid input and the function never panics.
///
/// This is Barrett reduction: the quotient `t = round(a/q)` is computed as `(V·a + 2^25) >> 26` with
/// the precomputed constant `V = 20159`, which is exact on all of `i16` (see the compile-time check
/// next to `V`), and then `r = a - t·q`. The arithmetic is done in `i32`, where `|V·a| < 2^30`, so
/// nothing can overflow, and no branch depends on `a`.
///
/// ```
/// use t3::barrett_reduce;
///
/// assert_eq!(barrett_reduce(1664), 1664);
/// assert_eq!(barrett_reduce(1665), -1664);
/// assert_eq!(barrett_reduce(i16::MIN), 522);
/// ```
#[inline]
#[must_use]
pub fn barrett_reduce(a: i16) -> i16 {
    let a = i32::from(a);
    let t = (V * a + (1 << (SHIFT - 1))) >> SHIFT;
    // |a - t·q| <= 1664, so narrowing to i16 is exact.
    (a - t * i32::from(Q)) as i16
}

/// Returns the canonical representative of `a` modulo [`Q`].
///
/// That is the unique `r` with `r ≡ a (mod q)` and `0 <= r < q`. Every `i16` is a valid input and
/// the function never panics.
///
/// Built from [`barrett_reduce`]: a negative centered representative is lifted by `q`. The lift is
/// selected with the sign mask of `r` (all ones exactly when `r < 0`) rather than a branch.
///
/// ```
/// use t3::to_canonical;
///
/// assert_eq!(to_canonical(-1), 3328);
/// assert_eq!(to_canonical(3329), 0);
/// assert_eq!(to_canonical(i16::MAX), 2806);
/// ```
#[inline]
#[must_use]
pub fn to_canonical(a: i16) -> u16 {
    // Widened to i32 so that the sum below provably cannot overflow: with overflow checks on (as in
    // the release profile) an i16 sum would compile to an overflow-check branch on the value.
    let r = i32::from(barrett_reduce(a));
    // `r >> 31` is all ones exactly when r < 0, so q is added only to a negative r. The sum is in
    // [0, q), so the cast to u16 is exact.
    (r + ((r >> 31) & i32::from(Q))) as u16
}
