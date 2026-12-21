# T2: Wallet amount arithmetic (owner spec)

Amounts are satoshis in `u64`. `MAX_MONEY = 2_100_000_000_000_000` (21 million BTC). An amount is valid
when `0 <= amount <= MAX_MONEY`. Nothing here may overflow or wrap, for any input.

## sum

`sum(amounts)` is the total of `amounts` when every amount is valid and the total is at most
`MAX_MONEY`; otherwise it is "none". The empty list sums to 0.

## fee

`fee(inputs, outputs)`:

- If any amount in either list is invalid, or either list's total exceeds `MAX_MONEY`: error `InvalidAmount`.
- Else if the outputs' total exceeds the inputs' total: error `Overspend`.
- Else: the inputs' total minus the outputs' total.

## transfer

`transfer(from, to, amount)` moves `amount` from one balance to another. It is "none" when
`amount > from`, or when `from`, `to` or `amount` is invalid, or when `to + amount > MAX_MONEY`.
Otherwise it returns `(from - amount, to + amount)`, so the total of the two balances is unchanged.

## API (frozen; do not change signatures)

Rust and Rattle use the same signatures:

```rust
pub const MAX_MONEY: u64 = 2_100_000_000_000_000;

pub enum FeeError { InvalidAmount, Overspend }

pub fn sum(amounts: &[u64]) -> Option<u64>;
pub fn fee(inputs: &[u64], outputs: &[u64]) -> Result<u64, FeeError>;
pub fn transfer(from: u64, to: u64, amount: u64) -> Option<(u64, u64)>;
```

No function in the API may have a precondition: every input is legal.
