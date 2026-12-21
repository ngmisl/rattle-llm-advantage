//! Tests of `t2` against SPEC.md, through the public API only.
//!
//! The clause tests pin each sentence of the spec at and around its boundaries, including inputs
//! on which naive u64 arithmetic overflows or wraps. Test builds check for overflow, so an
//! implementation that overflows fails here with a panic instead of returning a wrapped value.
//!
//! The model tests compare all three functions with a literal transcription of the spec in u128
//! arithmetic, which cannot overflow on these inputs: exhaustively over boundary values, then on
//! pseudo-random inputs from a fixed seed.

use t2::{FeeError, MAX_MONEY, fee, sum, transfer};

use FeeOutcome::{Fee, InvalidAmount, Overspend};

const M: u64 = MAX_MONEY;

/// A comparable copy of `fee`'s result: the frozen `FeeError` declaration derives no traits.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum FeeOutcome {
    Fee(u64),
    InvalidAmount,
    Overspend,
}

fn fee_of(inputs: &[u64], outputs: &[u64]) -> FeeOutcome {
    match fee(inputs, outputs) {
        Ok(n) => Fee(n),
        Err(FeeError::InvalidAmount) => InvalidAmount,
        Err(FeeError::Overspend) => Overspend,
    }
}

#[test]
fn max_money_is_21_million_btc_in_satoshis() {
    assert_eq!(MAX_MONEY, 21_000_000 * 100_000_000);
}

mod sum_clauses {
    use super::*;

    #[test]
    fn the_empty_list_sums_to_zero() {
        assert_eq!(sum(&[]), Some(0));
    }

    #[test]
    fn valid_amounts_sum_to_their_total() {
        assert_eq!(sum(&[0]), Some(0));
        assert_eq!(sum(&[7]), Some(7));
        assert_eq!(sum(&[1, 2, 3]), Some(6));
        assert_eq!(sum(&[0, 0, 0]), Some(0));
        assert_eq!(sum(&[1; 1000]), Some(1000));
        // 21 amounts of one million BTC.
        assert_eq!(sum(&[100_000_000_000_000; 21]), Some(M));
    }

    #[test]
    fn a_single_amount_is_valid_up_to_max_money() {
        assert_eq!(sum(&[M - 1]), Some(M - 1));
        assert_eq!(sum(&[M]), Some(M));
        assert_eq!(sum(&[M + 1]), None);
        assert_eq!(sum(&[u64::MAX]), None);
    }

    #[test]
    fn the_total_may_reach_but_not_exceed_max_money() {
        assert_eq!(sum(&[M - 1, 1]), Some(M));
        assert_eq!(sum(&[M / 2, M / 2]), Some(M));
        assert_eq!(sum(&[M, 0, 0]), Some(M));
        assert_eq!(sum(&[M, 1]), None);
        assert_eq!(sum(&[1, M]), None);
        assert_eq!(sum(&[M / 2, M / 2 + 1]), None);
        assert_eq!(sum(&[M, M]), None);
        assert_eq!(sum(&[100_000_000_000_000; 22]), None);
    }

    #[test]
    fn any_invalid_amount_makes_the_sum_none() {
        assert_eq!(sum(&[M + 1, 0]), None);
        assert_eq!(sum(&[0, M + 1]), None);
        assert_eq!(sum(&[1, 2, M + 1, 3]), None);
        assert_eq!(sum(&[0, u64::MAX, 0]), None);
    }

    #[test]
    fn totals_that_wrap_around_u64_are_none() {
        // Under wrapping u64 arithmetic each of these totals a small, valid-looking amount.
        assert_eq!(sum(&[u64::MAX, 1]), None); // wraps to 0
        assert_eq!(sum(&[u64::MAX, 6]), None); // wraps to 5
        assert_eq!(sum(&[1 << 63, 1 << 63]), None); // wraps to 0
        assert_eq!(sum(&[M, u64::MAX - M + 1]), None); // wraps to 0
        assert_eq!(sum(&[u64::MAX, u64::MAX, 2]), None); // wraps to 0
        // Every amount is valid, yet the total wraps to 1_755_926_290_448_384, below MAX_MONEY.
        assert_eq!(sum(&[M; 8785]), None);
    }

    #[test]
    fn long_lists_do_not_overflow() {
        // Accumulating either whole list in a u64 overflows.
        assert_eq!(sum(&[M; 10_000]), None);
        assert_eq!(sum(&[u64::MAX; 10_000]), None);
    }
}

mod fee_clauses {
    use super::*;

    #[test]
    fn the_fee_is_the_inputs_total_minus_the_outputs_total() {
        assert_eq!(fee_of(&[10], &[3]), Fee(7));
        assert_eq!(fee_of(&[5, 5], &[2, 3, 1]), Fee(4));
        assert_eq!(fee_of(&[7], &[]), Fee(7));
        assert_eq!(fee_of(&[M], &[]), Fee(M));
        assert_eq!(fee_of(&[M - 1, 1], &[1]), Fee(M - 1));
        assert_eq!(fee_of(&[M / 2, M / 2], &[M - 1]), Fee(1));
    }

    #[test]
    fn equal_totals_give_a_zero_fee() {
        assert_eq!(fee_of(&[], &[]), Fee(0));
        assert_eq!(fee_of(&[0], &[]), Fee(0));
        assert_eq!(fee_of(&[], &[0, 0]), Fee(0));
        assert_eq!(fee_of(&[10], &[10]), Fee(0));
        assert_eq!(fee_of(&[4, 6], &[3, 7]), Fee(0));
        assert_eq!(fee_of(&[M], &[M]), Fee(0));
    }

    #[test]
    fn outputs_above_the_inputs_overspend() {
        assert_eq!(fee_of(&[10], &[11]), Overspend);
        assert_eq!(fee_of(&[], &[1]), Overspend);
        assert_eq!(fee_of(&[1, 2], &[2, 2]), Overspend);
        assert_eq!(fee_of(&[M - 1], &[M]), Overspend);
        assert_eq!(fee_of(&[0], &[M]), Overspend);
    }

    #[test]
    fn an_invalid_amount_in_either_list_is_invalid() {
        assert_eq!(fee_of(&[M + 1], &[]), InvalidAmount);
        assert_eq!(fee_of(&[M + 1], &[0]), InvalidAmount);
        assert_eq!(fee_of(&[u64::MAX], &[1]), InvalidAmount);
        assert_eq!(fee_of(&[M], &[0, M + 1]), InvalidAmount);
        assert_eq!(fee_of(&[M], &[u64::MAX]), InvalidAmount);
    }

    #[test]
    fn a_list_total_above_max_money_is_invalid() {
        // Every amount here is valid; only a list's total is too large.
        assert_eq!(fee_of(&[M, 1], &[]), InvalidAmount);
        assert_eq!(fee_of(&[M, 1], &[1]), InvalidAmount); // the difference would be MAX_MONEY
        assert_eq!(fee_of(&[M / 2 + 1, M / 2], &[M]), InvalidAmount); // the difference would be 1
        assert_eq!(fee_of(&[M], &[M, 1]), InvalidAmount);
        assert_eq!(fee_of(&[1], &[M, M]), InvalidAmount);
    }

    #[test]
    fn an_invalid_amount_takes_precedence_over_overspend() {
        // In each of these the outputs also total more than the inputs.
        assert_eq!(fee_of(&[], &[M + 1]), InvalidAmount);
        assert_eq!(fee_of(&[5], &[M, 1]), InvalidAmount);
        assert_eq!(fee_of(&[M + 1], &[M + 2]), InvalidAmount);
        assert_eq!(fee_of(&[u64::MAX], &[u64::MAX, 1]), InvalidAmount);
    }

    #[test]
    fn totals_that_wrap_around_u64_are_invalid() {
        // Under wrapping u64 arithmetic each of these yields a plausible fee.
        assert_eq!(fee_of(&[u64::MAX, 2], &[]), InvalidAmount); // inputs wrap to 1
        assert_eq!(fee_of(&[5], &[u64::MAX, 2]), InvalidAmount); // outputs wrap to 1
        assert_eq!(fee_of(&[1 << 63, 1 << 63], &[]), InvalidAmount); // inputs wrap to 0
        assert_eq!(fee_of(&[M; 8785], &[]), InvalidAmount); // inputs wrap below MAX_MONEY
        assert_eq!(fee_of(&[M; 10_000], &[]), InvalidAmount);
        assert_eq!(fee_of(&[], &[M; 10_000]), InvalidAmount);
    }
}

mod transfer_clauses {
    use super::*;

    #[test]
    fn the_amount_moves_from_one_balance_to_the_other() {
        assert_eq!(transfer(10, 5, 3), Some((7, 8)));
        assert_eq!(transfer(10, 5, 10), Some((0, 15)));
        assert_eq!(transfer(M, 0, 1), Some((M - 1, 1)));
        assert_eq!(transfer(M, 0, M), Some((0, M)));
    }

    #[test]
    fn a_zero_amount_leaves_valid_balances_unchanged() {
        assert_eq!(transfer(0, 0, 0), Some((0, 0)));
        assert_eq!(transfer(10, 5, 0), Some((10, 5)));
        // The spec bounds each balance, not their total.
        assert_eq!(transfer(M, M, 0), Some((M, M)));
    }

    #[test]
    fn an_amount_above_from_is_none() {
        assert_eq!(transfer(0, 0, 1), None);
        assert_eq!(transfer(10, 5, 11), None);
        assert_eq!(transfer(M - 1, 0, M), None);
    }

    #[test]
    fn an_invalid_from_is_none() {
        // Here `amount <= from` and `to + amount <= MAX_MONEY`: only `from` is wrong.
        assert_eq!(transfer(M + 1, 0, 0), None);
        assert_eq!(transfer(M + 1, 0, 1), None);
        assert_eq!(transfer(M + 1, M - 1, 1), None);
        assert_eq!(transfer(u64::MAX, 0, 5), None);
    }

    #[test]
    fn an_invalid_to_or_amount_is_none() {
        // An invalid `to` also breaks `to + amount <= MAX_MONEY`, and an invalid `amount` also
        // breaks `amount <= from` unless `from` is invalid too, so neither can fail alone.
        assert_eq!(transfer(10, M + 1, 0), None);
        assert_eq!(transfer(10, u64::MAX, 0), None);
        assert_eq!(transfer(M, 0, M + 1), None);
        assert_eq!(transfer(M + 1, 0, M + 1), None);
        assert_eq!(transfer(u64::MAX, 0, u64::MAX), None);
    }

    #[test]
    fn the_new_to_may_reach_but_not_exceed_max_money() {
        assert_eq!(transfer(5, M - 5, 5), Some((0, M)));
        assert_eq!(transfer(10, M, 0), Some((10, M)));
        assert_eq!(transfer(5, M - 4, 5), None);
        assert_eq!(transfer(10, M, 1), None);
        assert_eq!(transfer(M, 1, M), None);
        assert_eq!(transfer(M, M, M), None);
    }

    #[test]
    fn a_new_to_that_wraps_around_u64_is_none() {
        // Under wrapping u64 arithmetic `to + amount` is 0 or 1 here.
        assert_eq!(transfer(10, u64::MAX, 1), None);
        assert_eq!(transfer(10, u64::MAX, 2), None);
        assert_eq!(transfer(M, u64::MAX - M + 1, M), None);
        assert_eq!(transfer(u64::MAX, u64::MAX, u64::MAX), None);
    }
}

/// The spec transcribed literally, in u128 arithmetic so that no total or sum can overflow.
mod spec {
    use super::{Fee, FeeOutcome, InvalidAmount, Overspend};

    /// MAX_MONEY as written in the spec.
    const MAX: u128 = 2_100_000_000_000_000;

    fn valid(amount: u64) -> bool {
        u128::from(amount) <= MAX
    }

    fn total(amounts: &[u64]) -> u128 {
        amounts.iter().map(|&a| u128::from(a)).sum()
    }

    fn narrow(n: u128) -> u64 {
        u64::try_from(n).expect("the spec only returns amounts of at most MAX_MONEY")
    }

    pub fn sum(amounts: &[u64]) -> Option<u64> {
        if amounts.iter().all(|&a| valid(a)) && total(amounts) <= MAX {
            Some(narrow(total(amounts)))
        } else {
            None
        }
    }

    pub fn fee(inputs: &[u64], outputs: &[u64]) -> FeeOutcome {
        let any_invalid = inputs.iter().chain(outputs).any(|&a| !valid(a));
        let (total_in, total_out) = (total(inputs), total(outputs));
        if any_invalid || total_in > MAX || total_out > MAX {
            InvalidAmount
        } else if total_out > total_in {
            Overspend
        } else {
            Fee(narrow(total_in - total_out))
        }
    }

    pub fn transfer(from: u64, to: u64, amount: u64) -> Option<(u64, u64)> {
        let (f, t, a) = (u128::from(from), u128::from(to), u128::from(amount));
        if a > f || !valid(from) || !valid(to) || !valid(amount) || t + a > MAX {
            None
        } else {
            Some((narrow(f - a), narrow(t + a)))
        }
    }
}

mod against_the_spec_model {
    use super::*;

    /// Amounts at and around every boundary in the spec, and amounts whose u64 sums overflow or
    /// wrap around.
    const EDGES: [u64; 16] = [
        0,
        1,
        2,
        M / 2,
        M / 2 + 1,
        M - 1,
        M,
        M + 1,
        M + 2,
        2 * M,
        u64::MAX - M,
        u64::MAX - M + 1,
        (1 << 63) - 1,
        1 << 63,
        u64::MAX - 1,
        u64::MAX,
    ];

    /// Every list of at most `max_len` amounts from EDGES.
    fn edge_lists(max_len: usize) -> Vec<Vec<u64>> {
        let mut all = vec![Vec::new()];
        let mut layer: Vec<Vec<u64>> = vec![Vec::new()];
        for _ in 0..max_len {
            layer = layer
                .iter()
                .flat_map(|list| {
                    EDGES.iter().map(move |&a| {
                        let mut longer = list.clone();
                        longer.push(a);
                        longer
                    })
                })
                .collect();
            all.extend_from_slice(&layer);
        }
        all
    }

    /// The new balances keep the old balances' total.
    fn assert_conserved(from: u64, to: u64, new_from: u64, new_to: u64) {
        assert_eq!(
            u128::from(new_from) + u128::from(new_to),
            u128::from(from) + u128::from(to),
            "transfer({from}, {to}, _) = ({new_from}, {new_to})"
        );
    }

    #[derive(Debug, Default)]
    struct FeeTally {
        fee: usize,
        invalid: usize,
        overspend: usize,
    }

    impl FeeTally {
        fn add(&mut self, outcome: FeeOutcome) {
            match outcome {
                Fee(_) => self.fee += 1,
                InvalidAmount => self.invalid += 1,
                Overspend => self.overspend += 1,
            }
        }

        fn each_at_least(&self, n: usize) -> bool {
            self.fee >= n && self.invalid >= n && self.overspend >= n
        }
    }

    #[test]
    fn sum_matches_on_every_list_of_up_to_three_boundary_amounts() {
        let (mut some, mut none) = (0, 0);
        for list in edge_lists(3) {
            let got = sum(&list);
            assert_eq!(got, spec::sum(&list), "sum({list:?})");
            if got.is_some() { some += 1 } else { none += 1 }
        }
        assert!(some >= 100 && none >= 100, "{some} Some, {none} None");
    }

    #[test]
    fn fee_matches_on_every_pair_of_lists_of_up_to_two_boundary_amounts() {
        let lists = edge_lists(2);
        let mut tally = FeeTally::default();
        for inputs in &lists {
            for outputs in &lists {
                let got = fee_of(inputs, outputs);
                assert_eq!(
                    got,
                    spec::fee(inputs, outputs),
                    "fee({inputs:?}, {outputs:?})"
                );
                tally.add(got);
            }
        }
        assert!(tally.each_at_least(100), "{tally:?}");
    }

    #[test]
    fn transfer_matches_on_every_triple_of_boundary_amounts() {
        let (mut some, mut none) = (0, 0);
        for from in EDGES {
            for to in EDGES {
                for amount in EDGES {
                    let got = transfer(from, to, amount);
                    assert_eq!(
                        got,
                        spec::transfer(from, to, amount),
                        "transfer({from}, {to}, {amount})"
                    );
                    match got {
                        Some((new_from, new_to)) => {
                            assert_conserved(from, to, new_from, new_to);
                            some += 1;
                        }
                        None => none += 1,
                    }
                }
            }
        }
        assert!(some >= 100 && none >= 100, "{some} Some, {none} None");
    }

    /// SplitMix64 from a fixed seed, so every run checks the same cases.
    struct Rng(u64);

    impl Rng {
        fn next_u64(&mut self) -> u64 {
            self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
            let mut z = self.0;
            z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
            z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
            z ^ (z >> 31)
        }

        /// A value in `0..=max`.
        fn at_most(&mut self, max: u64) -> u64 {
            match max.checked_add(1) {
                Some(bound) => self.next_u64() % bound,
                None => self.next_u64(),
            }
        }

        /// `n - 1`, `n` or `n + 1`, saturating at the ends of u64.
        fn around(&mut self, n: u64) -> u64 {
            match self.next_u64() % 3 {
                0 => n.saturating_sub(1),
                1 => n,
                _ => n.saturating_add(1),
            }
        }

        /// A mix of boundary values, small amounts, valid amounts and arbitrary u64s.
        fn amount(&mut self) -> u64 {
            match self.next_u64() % 5 {
                0 => EDGES[(self.next_u64() % EDGES.len() as u64) as usize],
                1 => self.at_most(1_000),
                2 => self.at_most(M / 4),
                3 => self.at_most(M),
                _ => self.next_u64(),
            }
        }

        fn list(&mut self) -> Vec<u64> {
            let len = self.next_u64() % 7;
            (0..len).map(|_| self.amount()).collect()
        }

        /// Two outputs whose total is within 1 of `inputs`' total (or of u64::MAX, when that
        /// total does not fit): the Fee/Overspend boundary at arbitrary magnitudes.
        fn outputs_near(&mut self, inputs: &[u64]) -> Vec<u64> {
            let total = inputs
                .iter()
                .try_fold(0u64, |t, &a| t.checked_add(a))
                .unwrap_or(u64::MAX);
            let out_total = self.around(total);
            let first = self.at_most(out_total);
            vec![first, out_total - first]
        }
    }

    const CASES: usize = 100_000;

    #[test]
    fn sum_matches_on_random_lists() {
        let mut rng = Rng(1);
        let (mut some, mut none) = (0, 0);
        for _ in 0..CASES {
            let list = rng.list();
            let got = sum(&list);
            assert_eq!(got, spec::sum(&list), "sum({list:?})");
            if got.is_some() { some += 1 } else { none += 1 }
        }
        assert!(
            some >= CASES / 20 && none >= CASES / 20,
            "{some} Some, {none} None"
        );
    }

    #[test]
    fn fee_matches_on_random_lists() {
        let mut rng = Rng(2);
        let mut tally = FeeTally::default();
        for _ in 0..CASES {
            let inputs = rng.list();
            let outputs = if rng.next_u64().is_multiple_of(2) {
                rng.list()
            } else {
                rng.outputs_near(&inputs)
            };
            let got = fee_of(&inputs, &outputs);
            assert_eq!(
                got,
                spec::fee(&inputs, &outputs),
                "fee({inputs:?}, {outputs:?})"
            );
            tally.add(got);
        }
        assert!(tally.each_at_least(CASES / 20), "{tally:?}");
    }

    #[test]
    fn transfer_matches_on_random_balances() {
        let mut rng = Rng(3);
        let (mut some, mut none) = (0, 0);
        for _ in 0..CASES {
            let (from, to) = (rng.amount(), rng.amount());
            // Bias `amount` towards the boundaries `amount <= from` and `to + amount <= MAX_MONEY`.
            let amount = match rng.next_u64() % 4 {
                0 => rng.amount(),
                1 => rng.at_most(from),
                2 => rng.around(from),
                _ => rng.around(M.saturating_sub(to)),
            };
            let got = transfer(from, to, amount);
            assert_eq!(
                got,
                spec::transfer(from, to, amount),
                "transfer({from}, {to}, {amount})"
            );
            match got {
                Some((new_from, new_to)) => {
                    assert_conserved(from, to, new_from, new_to);
                    some += 1;
                }
                None => none += 1,
            }
        }
        assert!(
            some >= CASES / 20 && none >= CASES / 20,
            "{some} Some, {none} None"
        );
    }
}
