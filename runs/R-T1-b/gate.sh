#!/usr/bin/env bash
# Arm R mechanical gate. Usage: gate.sh <pkg-dir>
# Runs `cargo test --quiet` then `cargo clippy --all-targets --quiet -- -D warnings` in <pkg-dir>.
# Also requires cargo test to report at least K passed tests in total (summed over every
# `test result:` line: unit + integration + doc), K = number of API functions of the task.
# Prints both exit codes and the test count; exits 0 only if all three checks hold.
set -u
if [ $# -ne 1 ] || [ ! -f "$1/Cargo.toml" ]; then
  echo "usage: $0 <pkg-dir containing Cargo.toml>" >&2
  exit 2
fi
cd "$1" || exit 2

pkg=$(sed -n 's/^name *= *"\([^"]*\)".*/\1/p' Cargo.toml | head -n 1)
case "$pkg" in
  t1) required=2 ;;  # encode, decode
  t2) required=3 ;;  # sum, fee, transfer
  t3) required=2 ;;  # barrett_reduce, to_canonical
  *) echo "gate: unknown package name '$pkg' (expected t1, t2 or t3)" >&2; exit 2 ;;
esac

test_log=$(mktemp)
trap 'rm -f "$test_log"' EXIT
cargo test --quiet 2>&1 | tee "$test_log"
test_rc=${PIPESTATUS[0]}
passed=$(grep -o '^test result: [a-zA-Z]*\. [0-9]* passed' "$test_log" | awk '{s += $4} END {print s + 0}')

cargo clippy --all-targets --quiet -- -D warnings
clippy_rc=$?

echo "gate: cargo test exit=$test_rc, cargo clippy exit=$clippy_rc"
echo "gate: tests passed=$passed required=$required"
if [ "$test_rc" -ne 0 ] || [ "$clippy_rc" -ne 0 ] || [ "$passed" -lt "$required" ]; then
  echo "gate: FAIL"
  exit 1
fi
echo "gate: PASS"
exit 0
