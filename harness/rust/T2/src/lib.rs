// Coder: implement the API below. Do not change signatures. Tests go in this file under #[cfg(test)] or in tests/.

//! T2: Wallet amount arithmetic. Spec: the owner spec T2-amounts.md.

pub const MAX_MONEY: u64 = 2_100_000_000_000_000;

pub enum FeeError {
    InvalidAmount,
    Overspend,
}

pub fn sum(amounts: &[u64]) -> Option<u64> {
    todo!()
}

pub fn fee(inputs: &[u64], outputs: &[u64]) -> Result<u64, FeeError> {
    todo!()
}

pub fn transfer(from: u64, to: u64, amount: u64) -> Option<(u64, u64)> {
    todo!()
}
