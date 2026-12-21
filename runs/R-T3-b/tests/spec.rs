//! Black-box tests of SPEC.md (T3, ML-KEM coefficient reduction) through the public API.
//!
//! Both functions take an `i16`, so each is checked on all 65 536 inputs against the spec's own
//! definition; `hand_computed_values` pins edge cases independently of that check. `cargo test`
//! builds with overflow checks on, so the sweeps also show that no input makes either function panic.

use t3::{barrett_reduce, to_canonical};

/// The spec's q, written out rather than imported so that the tests do not trust the crate's constant.
const SPEC_Q: i32 = 3329;
/// (q - 1) / 2: the centered range is [-SPEC_HALF, SPEC_HALF].
const SPEC_HALF: i32 = 1664;

#[test]
fn barrett_reduce_is_the_centered_representative_for_every_i16() {
    for a in i16::MIN..=i16::MAX {
        let r = i32::from(barrett_reduce(a));
        // The range holds exactly q consecutive integers, so range + congruence determine r uniquely.
        assert!(
            (-SPEC_HALF..=SPEC_HALF).contains(&r),
            "barrett_reduce({a}) = {r} is outside [-1664, 1664]"
        );
        assert_eq!(
            (i32::from(a) - r).rem_euclid(SPEC_Q),
            0,
            "barrett_reduce({a}) = {r} is not congruent to {a} mod q"
        );
    }
}

#[test]
fn to_canonical_is_the_least_nonnegative_residue_for_every_i16() {
    for a in i16::MIN..=i16::MAX {
        let r = i32::from(to_canonical(a));
        // [0, q) holds exactly q consecutive integers, so range + congruence determine r uniquely.
        assert!(
            (0..SPEC_Q).contains(&r),
            "to_canonical({a}) = {r} is outside [0, 3329)"
        );
        assert_eq!(
            (i32::from(a) - r).rem_euclid(SPEC_Q),
            0,
            "to_canonical({a}) = {r} is not congruent to {a} mod q"
        );
    }
}

/// Values worked out by hand: zero, both ends of the centered range, multiples of q, the rounding
/// boundaries k·q + 1664 / k·q + 1665 (where a Barrett quotient estimate is most fragile) at the largest
/// |k| that fits in i16, and the two i16 extremes.
#[test]
fn hand_computed_values() {
    // (a, barrett_reduce(a), to_canonical(a))
    let cases: &[(i16, i16, u16)] = &[
        (0, 0, 0),
        (1, 1, 1),
        (-1, -1, 3328),
        (1664, 1664, 1664),
        (1665, -1664, 1665),
        (-1664, -1664, 1665),
        (-1665, 1664, 1664),
        (3328, -1, 3328),
        (3329, 0, 0),
        (-3329, 0, 0),
        (3330, 1, 1),
        (4993, 1664, 1664),    // q + 1664
        (4994, -1664, 1665),   // q + 1665
        (29961, 0, 0),         // 9q
        (-29961, 0, 0),        // -9q
        (31625, 1664, 1664),   // 9q + 1664
        (31626, -1664, 1665),  // 9q + 1665
        (-31625, -1664, 1665), // -9q - 1664
        (-31626, 1664, 1664),  // -9q - 1665
        (32767, -523, 2806),   // i16::MAX = 9q + 2806
        (-32768, 522, 522),    // i16::MIN = -10q + 522
    ];
    for &(a, centered, canonical) in cases {
        assert_eq!(barrett_reduce(a), centered, "barrett_reduce({a})");
        assert_eq!(to_canonical(a), canonical, "to_canonical({a})");
    }
}
