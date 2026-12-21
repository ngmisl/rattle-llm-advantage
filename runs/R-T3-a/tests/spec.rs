//! Spec tests for T3 (SPEC.md), through the public API only.
//!
//! Each API function takes one `i16`, so every "for every i16" clause is checked exhaustively,
//! on all 65536 inputs. `cargo test` builds with overflow checks on, so an overflowing
//! intermediate panics and fails the test: the spec allows no preconditions, so every input
//! must return normally.
//!
//! The congruence check uses `rem_euclid`; the spec bans it only in the implementation.

use t3::{Q, barrett_reduce, to_canonical};

/// q, restated from the spec so the checks do not depend on the implementation's `Q`.
const SPEC_Q: i32 = 3329;

/// (q - 1) ÷ 2: a centered representative lies in [-1664, 1664].
const HALF_Q: i32 = 1664;

fn congruent_mod_q(x: i32, y: i32) -> bool {
    (x - y).rem_euclid(SPEC_Q) == 0
}

#[test]
fn barrett_reduce_is_the_centered_representative_for_every_i16() {
    for a in i16::MIN..=i16::MAX {
        let r = i32::from(barrett_reduce(a));
        assert!(
            (-HALF_Q..=HALF_Q).contains(&r),
            "barrett_reduce({a}) = {r} is outside [-1664, 1664]"
        );
        assert!(
            congruent_mod_q(r, i32::from(a)),
            "barrett_reduce({a}) = {r} is not congruent to {a} mod q"
        );
    }
}

#[test]
fn to_canonical_is_the_canonical_representative_for_every_i16() {
    for a in i16::MIN..=i16::MAX {
        let r = i32::from(to_canonical(a));
        assert!(
            (0..SPEC_Q).contains(&r),
            "to_canonical({a}) = {r} is outside [0, 3328]"
        );
        assert!(
            congruent_mod_q(r, i32::from(a)),
            "to_canonical({a}) = {r} is not congruent to {a} mod q"
        );
    }
}

/// Hand-computed answers, independent of the congruence check above: the i16 extremes, both
/// sides of the boundary where the centered representative changes sign (k·q + 1664 and
/// k·q + 1665), including at the largest |a| where that happens (k = ±9), which is where
/// Barrett's quotient estimate has the least slack; and multiples of q.
#[test]
fn known_answers() {
    assert_eq!(i32::from(Q), SPEC_Q);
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
        (4993, 1664, 1664),   // q + 1664
        (4994, -1664, 1665),  // q + 1665
        (29961, 0, 0),        // 9q, the largest multiple of q in i16
        (-29961, 0, 0),       // -9q
        (31625, 1664, 1664),  // 9q + 1664
        (31626, -1664, 1665), // 9q + 1665
        (-31625, -1664, 1665),
        (-31626, 1664, 1664),
        (32766, -524, 2805),
        (i16::MAX, -523, 2806), // 32767 = 10q - 523
        (-32767, 523, 523),
        (i16::MIN, 522, 522), // -32768 = -10q + 522
    ];
    for &(a, centered, canonical) in cases {
        assert_eq!(barrett_reduce(a), centered, "barrett_reduce({a})");
        assert_eq!(to_canonical(a), canonical, "to_canonical({a})");
    }
}
