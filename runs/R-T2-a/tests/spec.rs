//! Tests of the T2 spec (SPEC.md), through the public API only.
//!
//! - Hand-computed cases pin each clause of the spec and each boundary it names.
//! - `model` transcribes the spec in `u128` arithmetic, where no total built here can overflow.
//!   The library must agree with it on every short combination of boundary amounts, and on
//!   seeded pseudo-random inputs aimed at the boundaries.
//!
//! `cargo test` builds with overflow checks on, so an overflow inside the library fails a test
//! with a panic instead of wrapping silently.

use t2::{FeeError, MAX_MONEY, fee, sum, transfer};

const M: u64 = MAX_MONEY;

// sum -----------------------------------------------------------------------------------------

#[test]
fn sum_of_the_empty_list_is_zero() {
    assert_eq!(sum(&[]), Some(0));
}

#[test]
fn sum_totals_valid_amounts_up_to_max_money() {
    assert_eq!(sum(&[0]), Some(0));
    assert_eq!(sum(&[7]), Some(7));
    assert_eq!(sum(&[1, 2, 3]), Some(6));
    assert_eq!(sum(&[0, 0, 0, 0]), Some(0));
    assert_eq!(sum(&[1; 1000]), Some(1000));
    assert_eq!(sum(&[M]), Some(M));
    assert_eq!(sum(&[M - 1, 1]), Some(M));
    assert_eq!(sum(&[0, M, 0]), Some(M));
    assert_eq!(sum(&[700_000_000_000_000; 3]), Some(M));
}

#[test]
fn sum_is_none_when_an_amount_is_invalid() {
    assert_eq!(sum(&[M + 1]), None);
    assert_eq!(sum(&[u64::MAX]), None);
    assert_eq!(sum(&[M + 1, 0]), None);
    assert_eq!(sum(&[0, M + 1]), None);
    assert_eq!(sum(&[1, 2, u64::MAX, 3]), None);
}

#[test]
fn sum_is_none_when_the_total_exceeds_max_money() {
    assert_eq!(sum(&[M, 1]), None);
    assert_eq!(sum(&[1, M]), None);
    assert_eq!(sum(&[M, 0, 0, 1]), None);
    assert_eq!(sum(&[M, M]), None);
    assert_eq!(sum(&[M / 2 + 1, M / 2]), None);
    assert_eq!(
        sum(&[700_000_000_000_001, 700_000_000_000_000, 700_000_000_000_000]),
        None
    );
}

#[test]
fn sum_does_not_wrap() {
    // Each of these totals is 0 or 1 modulo 2^64.
    assert_eq!(sum(&[u64::MAX, 1]), None);
    assert_eq!(sum(&[u64::MAX, 2]), None);
    assert_eq!(sum(&[1 << 63, 1 << 63]), None);
    assert_eq!(sum(&[u64::MAX - M, M + 1]), None);
    assert_eq!(sum(&[u64::MAX - M, M, 1]), None);
}

#[test]
fn sum_does_not_wrap_on_a_long_list_of_valid_amounts() {
    // 8785 copies of MAX_MONEY total just over 2^64, so the wrapped total looks valid.
    let list = vec![M; 8785];
    let wrapped = list.iter().fold(0u64, |total, &a| total.wrapping_add(a));
    assert!(wrapped <= M, "the wrapped total {wrapped} should look valid");
    assert_eq!(sum(&list), None);
}

// fee -----------------------------------------------------------------------------------------

#[test]
fn fee_is_the_inputs_total_minus_the_outputs_total() {
    assert_eq!(fee(&[], &[]), Ok(0));
    assert_eq!(fee(&[10], &[]), Ok(10));
    assert_eq!(fee(&[10], &[3]), Ok(7));
    assert_eq!(fee(&[10], &[10]), Ok(0));
    assert_eq!(fee(&[6, 4], &[3, 2, 1]), Ok(4));
    assert_eq!(fee(&[M], &[]), Ok(M));
    assert_eq!(fee(&[M], &[M]), Ok(0));
    assert_eq!(fee(&[M], &[M - 1]), Ok(1));
    assert_eq!(fee(&[M - 1, 1], &[1, M - 1]), Ok(0));
}

#[test]
fn fee_is_overspend_when_the_outputs_total_exceeds_the_inputs_total() {
    assert_eq!(fee(&[], &[1]), Err(FeeError::Overspend));
    assert_eq!(fee(&[10], &[11]), Err(FeeError::Overspend));
    assert_eq!(fee(&[5, 5], &[3, 3, 5]), Err(FeeError::Overspend));
    assert_eq!(fee(&[M - 1], &[M]), Err(FeeError::Overspend));
    assert_eq!(fee(&[0], &[M]), Err(FeeError::Overspend));
}

#[test]
fn fee_is_invalid_amount_when_an_amount_is_invalid() {
    assert_eq!(fee(&[M + 1], &[]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[M + 1], &[1]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[1, u64::MAX], &[1]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[10], &[0, M + 1]), Err(FeeError::InvalidAmount));
    // Equal invalid amounts on both sides still do not make a zero fee.
    assert_eq!(fee(&[M + 1], &[M + 1]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[u64::MAX], &[u64::MAX]), Err(FeeError::InvalidAmount));
}

#[test]
fn fee_is_invalid_amount_when_a_total_exceeds_max_money() {
    assert_eq!(fee(&[M, 1], &[]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[M, 1], &[1]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[M, 1], &[M, 1]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[1], &[M, M]), Err(FeeError::InvalidAmount));
}

#[test]
fn fee_reports_invalid_amount_before_overspend() {
    // The outputs total more than the inputs in each case, but an amount or a total is invalid.
    assert_eq!(fee(&[1], &[M + 1]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[], &[u64::MAX]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[M + 1], &[M + 2]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[], &[M, 1]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[M], &[M, 1]), Err(FeeError::InvalidAmount));
}

#[test]
fn fee_does_not_wrap() {
    // The inputs total 2^64 and the outputs 2^64 + 5: modulo 2^64 both look valid.
    assert_eq!(fee(&[u64::MAX, 1], &[]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[5], &[u64::MAX, 6]), Err(FeeError::InvalidAmount));
    assert_eq!(
        fee(&[1 << 63, 1 << 63], &[1 << 63, 1 << 63]),
        Err(FeeError::InvalidAmount)
    );
    // Valid amounts only, with a total that wraps to a valid-looking one.
    let list = vec![M; 8785];
    assert_eq!(fee(&list, &[]), Err(FeeError::InvalidAmount));
    assert_eq!(fee(&[M], &list), Err(FeeError::InvalidAmount));
}

// transfer ------------------------------------------------------------------------------------

#[test]
fn transfer_moves_the_amount_between_the_balances() {
    assert_eq!(transfer(10, 5, 3), Some((7, 8)));
    assert_eq!(transfer(10, 5, 0), Some((10, 5)));
    assert_eq!(transfer(10, 5, 10), Some((0, 15)));
    assert_eq!(transfer(0, 0, 0), Some((0, 0)));
    assert_eq!(transfer(0, M, 0), Some((0, M)));
    assert_eq!(transfer(M, 0, M), Some((0, M)));
    assert_eq!(transfer(M, 0, 1), Some((M - 1, 1)));
    assert_eq!(transfer(5, M - 1, 1), Some((4, M)));
}

#[test]
fn transfer_is_none_when_the_amount_exceeds_the_source_balance() {
    assert_eq!(transfer(10, 5, 11), None);
    assert_eq!(transfer(0, 0, 1), None);
    assert_eq!(transfer(M - 1, 0, M), None);
}

#[test]
fn transfer_is_none_when_a_balance_or_the_amount_is_invalid() {
    // `from` invalid: no other clause of the spec rules these out.
    assert_eq!(transfer(M + 1, 0, 0), None);
    assert_eq!(transfer(M + 1, 0, 1), None);
    assert_eq!(transfer(u64::MAX, 0, M), None);
    // `to` invalid.
    assert_eq!(transfer(5, M + 1, 0), None);
    assert_eq!(transfer(5, u64::MAX, 0), None);
    // `amount` invalid.
    assert_eq!(transfer(M, 0, M + 1), None);
    assert_eq!(transfer(u64::MAX, 0, M + 1), None);
    assert_eq!(transfer(u64::MAX, 0, u64::MAX), None);
}

#[test]
fn transfer_is_none_when_the_destination_would_exceed_max_money() {
    assert_eq!(transfer(1, M, 1), None);
    assert_eq!(transfer(10, M - 5, 6), None);
    assert_eq!(transfer(M, 1, M), None);
    assert_eq!(transfer(M, M, 1), None);
}

#[test]
fn transfer_does_not_overflow() {
    // `to + amount` is at least 2^64 in each case.
    assert_eq!(transfer(1, u64::MAX, 1), None);
    assert_eq!(transfer(u64::MAX, 1 << 63, 1 << 63), None);
    assert_eq!(transfer(u64::MAX, u64::MAX, u64::MAX), None);
}

#[test]
fn transfer_places_no_bound_on_the_two_balances_together() {
    // The spec bounds `to + amount` only: `from + to` may exceed MAX_MONEY, and stays unchanged.
    assert_eq!(transfer(M, M, 0), Some((M, M)));
    assert_eq!(transfer(M, 1, M - 1), Some((1, M)));
}

// The spec as a reference model, and the library compared with it ----------------------------

/// The spec transcribed in `u128`: the lists here hold far fewer than 2^64 amounts, so their
/// exact totals fit.
mod model {
    use t2::{FeeError, MAX_MONEY};

    pub fn valid(amount: u64) -> bool {
        amount <= MAX_MONEY
    }

    pub fn total(amounts: &[u64]) -> u128 {
        amounts.iter().map(|&a| u128::from(a)).sum()
    }

    pub fn sum(amounts: &[u64]) -> Option<u64> {
        if amounts.iter().all(|&a| valid(a)) && total(amounts) <= u128::from(MAX_MONEY) {
            Some(u64::try_from(total(amounts)).unwrap())
        } else {
            None
        }
    }

    pub fn fee(inputs: &[u64], outputs: &[u64]) -> Result<u64, FeeError> {
        let invalid =
            |list: &[u64]| list.iter().any(|&a| !valid(a)) || total(list) > u128::from(MAX_MONEY);
        if invalid(inputs) || invalid(outputs) {
            Err(FeeError::InvalidAmount)
        } else if total(outputs) > total(inputs) {
            Err(FeeError::Overspend)
        } else {
            Ok(u64::try_from(total(inputs) - total(outputs)).unwrap())
        }
    }

    pub fn transfer(from: u64, to: u64, amount: u64) -> Option<(u64, u64)> {
        if amount > from
            || !valid(from)
            || !valid(to)
            || !valid(amount)
            || u128::from(to) + u128::from(amount) > u128::from(MAX_MONEY)
        {
            None
        } else {
            Some((from - amount, to + amount))
        }
    }
}

/// Amounts at and next to each boundary of the spec, and amounts whose sums wrap a `u64` back
/// into the valid range: `u64::MAX + 1`, `2^63 + 2^63` and `(u64::MAX - M) + (M + 1)` all wrap
/// to 0.
const EDGES: [u64; 17] = [
    0,
    1,
    2,
    M / 2 - 1,
    M / 2,
    M / 2 + 1,
    M - 2,
    M - 1,
    M,
    M + 1,
    M + 2,
    2 * M,
    u64::MAX - M,
    1 << 63,
    u64::MAX - 2,
    u64::MAX - 1,
    u64::MAX,
];

/// Every list of at most `max_len` amounts drawn from `EDGES`, the empty list included.
fn edge_lists(max_len: usize) -> Vec<Vec<u64>> {
    let mut all = vec![Vec::new()];
    let mut longest = vec![Vec::new()];
    for _ in 0..max_len {
        longest = longest
            .iter()
            .flat_map(|list| {
                EDGES.iter().map(move |&amount| {
                    let mut longer = list.clone();
                    longer.push(amount);
                    longer
                })
            })
            .collect();
        all.extend(longest.iter().cloned());
    }
    all
}

#[test]
fn sum_matches_the_spec_on_every_list_of_up_to_three_boundary_amounts() {
    let lists = edge_lists(3);
    assert_eq!(lists.len(), 1 + 17 + 17 * 17 + 17 * 17 * 17);
    for list in &lists {
        assert_eq!(sum(list), model::sum(list), "sum({list:?})");
    }
}

#[test]
fn fee_matches_the_spec_on_every_pair_of_lists_of_up_to_two_boundary_amounts() {
    let lists = edge_lists(2);
    for inputs in &lists {
        for outputs in &lists {
            assert_eq!(
                fee(inputs, outputs),
                model::fee(inputs, outputs),
                "fee({inputs:?}, {outputs:?})"
            );
        }
    }
}

#[test]
fn transfer_matches_the_spec_on_every_triple_of_boundary_amounts() {
    for from in EDGES {
        for to in EDGES {
            for amount in EDGES {
                assert_eq!(
                    transfer(from, to, amount),
                    model::transfer(from, to, amount),
                    "transfer({from}, {to}, {amount})"
                );
            }
        }
    }
}

const RANDOM_CASES: usize = 100_000;

/// SplitMix64, seeded, so a failing case reproduces exactly.
struct Rng(u64);

impl Rng {
    fn next_u64(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    /// A value in `0..=max` (the modulo bias does not matter here).
    fn up_to(&mut self, max: u64) -> u64 {
        match max.checked_add(1) {
            Some(bound) => self.next_u64() % bound,
            None => self.next_u64(),
        }
    }

    fn index(&mut self, len: usize) -> usize {
        usize::try_from(self.up_to(u64::try_from(len).unwrap() - 1)).unwrap()
    }

    /// An amount, mostly at or next to a boundary of the spec.
    fn amount(&mut self) -> u64 {
        match self.up_to(5) {
            0 => EDGES[self.index(EDGES.len())],
            1 => self.up_to(100),
            2 => M - self.up_to(100),
            3 => M + 1 + self.up_to(100),
            4 => self.up_to(M),
            _ => self.next_u64(),
        }
    }

    /// Up to six amounts drawn independently.
    fn list(&mut self) -> Vec<u64> {
        (0..self.up_to(6)).map(|_| self.amount()).collect()
    }

    /// A list total: 0, 1, MAX_MONEY - 1, MAX_MONEY, MAX_MONEY + 1 or any valid total.
    fn total(&mut self) -> u64 {
        const AT_BOUNDARIES: [u64; 5] = [0, 1, M - 1, M, M + 1];
        match self.up_to(1) {
            0 => AT_BOUNDARIES[self.index(AT_BOUNDARIES.len())],
            _ => self.up_to(M),
        }
    }

    /// One to four amounts that add up to exactly `total`.
    fn split(&mut self, total: u64) -> Vec<u64> {
        let mut cuts: Vec<u64> = (0..self.up_to(3)).map(|_| self.up_to(total)).collect();
        cuts.push(0);
        cuts.push(total);
        cuts.sort_unstable();
        cuts.windows(2).map(|pair| pair[1] - pair[0]).collect()
    }

    /// One time in three, inserts an arbitrary amount (often invalid) anywhere in `list`.
    fn maybe_insert(&mut self, list: &mut Vec<u64>) {
        if self.up_to(2) == 0 {
            let at = self.index(list.len() + 1);
            let amount = self.amount();
            list.insert(at, amount);
        }
    }
}

#[test]
fn sum_matches_the_spec_on_random_lists() {
    let mut rng = Rng(1);
    let (mut at_max, mut just_over_max, mut wraps_to_valid) = (0, 0, 0);
    for _ in 0..RANDOM_CASES {
        let mut list = if rng.up_to(1) == 0 {
            rng.list()
        } else {
            let total = rng.total();
            rng.split(total)
        };
        rng.maybe_insert(&mut list);
        let expected = model::sum(&list);
        assert_eq!(sum(&list), expected, "sum({list:?})");

        let exact = model::total(&list);
        at_max += usize::from(expected == Some(M));
        just_over_max += usize::from(
            exact == u128::from(M) + 1 && list.iter().all(|&a| model::valid(a)),
        );
        wraps_to_valid +=
            usize::from(exact > u128::from(u64::MAX) && exact % (1 << 64) <= u128::from(M));
    }
    // The cases reached the boundaries they aim at.
    assert!(at_max > 0, "no total of exactly MAX_MONEY");
    assert!(just_over_max > 0, "no valid amounts totalling MAX_MONEY + 1");
    assert!(wraps_to_valid > 0, "no total that wraps to a valid-looking one");
}

#[test]
fn fee_matches_the_spec_on_random_lists() {
    let mut rng = Rng(2);
    let (mut balanced, mut over_by_one, mut invalid_and_over) = (0, 0, 0);
    for _ in 0..RANDOM_CASES {
        let total_in = rng.total();
        let total_out = match rng.up_to(3) {
            0 => total_in,
            1 => total_in + 1,
            2 => total_in.saturating_sub(1),
            _ => rng.total(),
        };
        let mut inputs = rng.split(total_in);
        let mut outputs = rng.split(total_out);
        rng.maybe_insert(&mut inputs);
        rng.maybe_insert(&mut outputs);
        let expected = model::fee(&inputs, &outputs);
        assert_eq!(
            fee(&inputs, &outputs),
            expected,
            "fee({inputs:?}, {outputs:?})"
        );

        let (exact_in, exact_out) = (model::total(&inputs), model::total(&outputs));
        balanced += usize::from(expected == Ok(0) && exact_in > 0);
        over_by_one +=
            usize::from(expected == Err(FeeError::Overspend) && exact_out == exact_in + 1);
        invalid_and_over +=
            usize::from(expected == Err(FeeError::InvalidAmount) && exact_out > exact_in);
    }
    // The cases reached the boundaries they aim at.
    assert!(balanced > 0, "no zero fee between non-zero totals");
    assert!(over_by_one > 0, "no overspend by exactly 1");
    assert!(invalid_and_over > 0, "no invalid amount alongside an overspend");
}

#[test]
fn transfer_matches_the_spec_on_random_balances() {
    let mut rng = Rng(3);
    let (mut fills_to_max, mut just_over_max, mut moves_all, mut only_from_invalid) = (0, 0, 0, 0);
    for _ in 0..RANDOM_CASES {
        let from = rng.amount();
        let amount = match rng.up_to(3) {
            0 => from,
            1 => from.wrapping_add(1),
            2 => from.wrapping_sub(1),
            _ => rng.amount(),
        };
        let to = match rng.up_to(3) {
            0 => M.wrapping_sub(amount),
            1 => M.wrapping_sub(amount).wrapping_add(1),
            _ => rng.amount(),
        };
        let got = transfer(from, to, amount);
        assert_eq!(
            got,
            model::transfer(from, to, amount),
            "transfer({from}, {to}, {amount})"
        );
        if let Some((new_from, new_to)) = got {
            // The spec's own consequence: the total of the two balances is unchanged.
            assert_eq!(
                u128::from(new_from) + u128::from(new_to),
                u128::from(from) + u128::from(to),
                "transfer({from}, {to}, {amount})"
            );
        }

        let destination = u128::from(to) + u128::from(amount);
        let others_fine = amount <= from && model::valid(to) && model::valid(amount);
        fills_to_max += usize::from(got.is_some() && destination == u128::from(M));
        just_over_max += usize::from(
            others_fine && model::valid(from) && destination == u128::from(M) + 1,
        );
        moves_all += usize::from(got.is_some() && amount == from && amount > 0);
        only_from_invalid += usize::from(
            others_fine && !model::valid(from) && destination <= u128::from(M),
        );
    }
    // The cases reached the boundaries they aim at.
    assert!(fills_to_max > 0, "no transfer filling `to` to exactly MAX_MONEY");
    assert!(just_over_max > 0, "no transfer pushing `to` to MAX_MONEY + 1");
    assert!(moves_all > 0, "no transfer of the whole `from` balance");
    assert!(only_from_invalid > 0, "no transfer barred only by an invalid `from`");
}
