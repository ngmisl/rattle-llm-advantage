// Coder: implement the API below. Do not change signatures. Tests go in this file under #[cfg(test)] or in tests/.

//! T2: Wallet amount arithmetic. Spec: the owner spec T2-amounts.md.
//!
//! Amounts are satoshis. An amount is valid when it is at most [`MAX_MONEY`]. Every function
//! accepts any input: none of them can overflow, wrap or panic.

/// 21 million BTC in satoshis: the largest valid amount.
pub const MAX_MONEY: u64 = 2_100_000_000_000_000;

/// Why [`fee`] has no result.
pub enum FeeError {
    /// An amount in the inputs or the outputs exceeds [`MAX_MONEY`], or either list's total does.
    InvalidAmount,
    /// The outputs' total exceeds the inputs' total.
    Overspend,
}

/// The total of `amounts`, or `None` when any amount is invalid or the total exceeds
/// [`MAX_MONEY`]. The empty list sums to 0.
///
/// ```
/// use t2::{MAX_MONEY, sum};
///
/// assert_eq!(sum(&[]), Some(0));
/// assert_eq!(sum(&[1, 2]), Some(3));
/// assert_eq!(sum(&[MAX_MONEY, 1]), None);
/// ```
pub fn sum(amounts: &[u64]) -> Option<u64> {
    amounts.iter().try_fold(0, |total: u64, &amount| {
        if amount > MAX_MONEY {
            return None;
        }
        // `total` is at most MAX_MONEY (checked on the previous step) and so is `amount`, so this
        // is at most 2 * MAX_MONEY, far below u64::MAX.
        let total = total + amount;
        // Amounts are never negative, so a running total above MAX_MONEY means the whole total is
        // above it too.
        (total <= MAX_MONEY).then_some(total)
    })
}

/// The inputs' total minus the outputs' total.
///
/// The error is [`FeeError::InvalidAmount`] when any amount in either list is invalid or either
/// list's total exceeds [`MAX_MONEY`]. Otherwise it is [`FeeError::Overspend`] when the outputs'
/// total exceeds the inputs' total.
///
/// ```
/// use t2::{FeeError, MAX_MONEY, fee};
///
/// assert!(matches!(fee(&[10, 5], &[12]), Ok(3)));
/// assert!(matches!(fee(&[10], &[11]), Err(FeeError::Overspend)));
/// assert!(matches!(fee(&[10], &[MAX_MONEY + 1]), Err(FeeError::InvalidAmount)));
/// ```
pub fn fee(inputs: &[u64], outputs: &[u64]) -> Result<u64, FeeError> {
    // `sum` is `None` exactly when its list holds an invalid amount or totals above MAX_MONEY.
    let total_in = sum(inputs).ok_or(FeeError::InvalidAmount)?;
    let total_out = sum(outputs).ok_or(FeeError::InvalidAmount)?;
    total_in.checked_sub(total_out).ok_or(FeeError::Overspend)
}

/// Moves `amount` from the balance `from` to the balance `to`, returning the new balances
/// `(from - amount, to + amount)`, whose total is that of `from` and `to`.
///
/// `None` when `amount > from`, when `from`, `to` or `amount` is invalid, or when
/// `to + amount > MAX_MONEY`.
///
/// ```
/// use t2::{MAX_MONEY, transfer};
///
/// assert_eq!(transfer(10, 5, 3), Some((7, 8)));
/// assert_eq!(transfer(3, 5, 4), None);
/// assert_eq!(transfer(10, MAX_MONEY, 1), None);
/// ```
pub fn transfer(from: u64, to: u64, amount: u64) -> Option<(u64, u64)> {
    if from > MAX_MONEY || to > MAX_MONEY || amount > MAX_MONEY || amount > from {
        return None;
    }
    // `to` and `amount` are both at most MAX_MONEY, so this is at most 2 * MAX_MONEY: no overflow.
    let new_to = to + amount;
    if new_to > MAX_MONEY {
        return None;
    }
    // `amount <= from`, so this cannot underflow.
    Some((from - amount, new_to))
}
