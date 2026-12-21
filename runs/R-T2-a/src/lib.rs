//! T2: Wallet amount arithmetic. Spec: the owner spec T2-amounts.md.
//!
//! Amounts are satoshis in `u64`. An amount is *valid* when it is at most [`MAX_MONEY`]. Every
//! function accepts every input (none has a precondition), and none overflows or wraps.

/// The largest valid amount: 21 million BTC, in satoshis.
pub const MAX_MONEY: u64 = 2_100_000_000_000_000;

/// Why [`fee`] has no answer.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FeeError {
    /// An amount in the inputs or the outputs is invalid, or one of the two lists totals more
    /// than [`MAX_MONEY`].
    InvalidAmount,
    /// The outputs total more than the inputs.
    Overspend,
}

// Two valid amounts add up to at most `2 * MAX_MONEY`, which fits in a `u64`: the plain
// additions below rely on this.
const _: () = assert!(MAX_MONEY <= u64::MAX / 2);

/// Whether `amount` is a valid amount, that is at most [`MAX_MONEY`].
fn is_valid(amount: u64) -> bool {
    amount <= MAX_MONEY
}

/// The total of `amounts`, or `None` when an amount is invalid or the total exceeds
/// [`MAX_MONEY`]. The empty list sums to 0.
///
/// ```
/// use t2::{MAX_MONEY, sum};
///
/// assert_eq!(sum(&[]), Some(0));
/// assert_eq!(sum(&[1, 2, 3]), Some(6));
/// assert_eq!(sum(&[MAX_MONEY - 1, 1]), Some(MAX_MONEY));
/// assert_eq!(sum(&[MAX_MONEY, 1]), None);
/// assert_eq!(sum(&[u64::MAX, 1]), None);
/// ```
pub fn sum(amounts: &[u64]) -> Option<u64> {
    let mut total: u64 = 0;
    for &amount in amounts {
        if !is_valid(amount) {
            return None;
        }
        // `total` and `amount` are both valid here, so this cannot overflow.
        total += amount;
        // Amounts are never negative, so a running total above MAX_MONEY means the final one
        // is above it too.
        if total > MAX_MONEY {
            return None;
        }
    }
    Some(total)
}

/// The fee of a transaction: the inputs' total minus the outputs' total.
///
/// # Errors
///
/// [`FeeError::InvalidAmount`] when an amount in either list is invalid or either list totals
/// more than [`MAX_MONEY`]. Otherwise [`FeeError::Overspend`] when the outputs total more than
/// the inputs.
///
/// ```
/// use t2::{FeeError, MAX_MONEY, fee};
///
/// assert_eq!(fee(&[10], &[3, 4]), Ok(3));
/// assert_eq!(fee(&[10], &[11]), Err(FeeError::Overspend));
/// assert_eq!(fee(&[10], &[MAX_MONEY + 1]), Err(FeeError::InvalidAmount));
/// ```
pub fn fee(inputs: &[u64], outputs: &[u64]) -> Result<u64, FeeError> {
    // `sum` is `None` exactly when its list holds an invalid amount or totals more than
    // MAX_MONEY.
    let (Some(total_in), Some(total_out)) = (sum(inputs), sum(outputs)) else {
        return Err(FeeError::InvalidAmount);
    };
    // `checked_sub` is `None` exactly when the outputs total more than the inputs.
    total_in.checked_sub(total_out).ok_or(FeeError::Overspend)
}

/// Moves `amount` from the balance `from` to the balance `to`, and returns the new balances
/// `(from - amount, to + amount)`. Their total is unchanged.
///
/// `None` when `amount > from`, when `from`, `to` or `amount` is invalid, or when `to + amount`
/// exceeds [`MAX_MONEY`].
///
/// ```
/// use t2::{MAX_MONEY, transfer};
///
/// assert_eq!(transfer(10, 5, 3), Some((7, 8)));
/// assert_eq!(transfer(10, 5, 11), None);
/// assert_eq!(transfer(10, MAX_MONEY, 1), None);
/// ```
pub fn transfer(from: u64, to: u64, amount: u64) -> Option<(u64, u64)> {
    if amount > from || !is_valid(from) || !is_valid(to) || !is_valid(amount) {
        return None;
    }
    // `to` and `amount` are both valid here, so this cannot overflow.
    let new_to = to + amount;
    if new_to > MAX_MONEY {
        return None;
    }
    // `amount <= from` here, so this cannot underflow.
    Some((from - amount, new_to))
}
