#!/usr/bin/env python3
"""Independent reference implementation of T1-T3, written from the owner specs only.

Python ints are unbounded, so every overflow question is answered by comparing exact integers;
nothing here can wrap. T3 computes the expected residues with Python's `%`, not with a Barrett
formula, so it cannot share a rounding bug with any implementation under test.

Also a driver: `reference.py --serve T1|T2|T3` speaks the frozen stdin/stdout protocol.
"""
import argparse
import sys

U64_MAX = (1 << 64) - 1

# ---------------------------------------------------------------- T1 CompactSize

TRUNCATED = "Truncated"
NON_CANONICAL = "NonCanonical"

# first byte -> (payload length, smallest value this form may carry)
_FORMS = {0xFD: (2, 0xFD), 0xFE: (4, 0x1_0000), 0xFF: (8, 0x1_0000_0000)}


def cs_encode(n: int) -> bytes:
    if not 0 <= n <= U64_MAX:
        raise ValueError("n out of u64 range")
    if n < 0xFD:
        return bytes([n])
    if n <= 0xFFFF:
        return b"\xfd" + n.to_bytes(2, "little")
    if n <= 0xFFFF_FFFF:
        return b"\xfe" + n.to_bytes(4, "little")
    return b"\xff" + n.to_bytes(8, "little")


def cs_decode(data: bytes):
    """Returns (value, consumed) or the error name."""
    if not data:
        return TRUNCATED
    first = data[0]
    if first < 0xFD:
        return (first, 1)
    width, minimum = _FORMS[first]
    if len(data) < 1 + width:
        return TRUNCATED
    value = int.from_bytes(data[1 : 1 + width], "little")
    if value < minimum:
        return NON_CANONICAL
    return (value, 1 + width)


# ---------------------------------------------------------------- T2 amounts

MAX_MONEY = 2_100_000_000_000_000
INVALID_AMOUNT = "InvalidAmount"
OVERSPEND = "Overspend"


def valid(a: int) -> bool:
    return 0 <= a <= MAX_MONEY


def amt_sum(amounts):
    if not all(valid(a) for a in amounts):
        return None
    total = sum(amounts)
    return total if total <= MAX_MONEY else None


def amt_fee(inputs, outputs):
    tin, tout = amt_sum(inputs), amt_sum(outputs)
    if tin is None or tout is None:
        return INVALID_AMOUNT
    if tout > tin:
        return OVERSPEND
    return tin - tout


def amt_transfer(frm: int, to: int, amount: int):
    if not (valid(frm) and valid(to) and valid(amount)):
        return None
    if amount > frm or to + amount > MAX_MONEY:
        return None
    return (frm - amount, to + amount)


# ---------------------------------------------------------------- T3 ML-KEM

Q = 3329
HALF = (Q - 1) // 2  # 1664


def barrett_reduce(a: int) -> int:
    """Centered representative: r ≡ a (mod q), -1664 <= r <= 1664."""
    return (a + HALF) % Q - HALF


def to_canonical(a: int) -> int:
    """r ≡ a (mod q), 0 <= r < q."""
    return a % Q


# ---------------------------------------------------------------- protocol


def _list(tok: str):
    return [] if tok == "-" else [int(x) for x in tok.split(",")]


def _hex(b: bytes) -> str:
    return b.hex()


def respond(task: str, line: str) -> str:
    parts = line.split(" ")
    cmd = parts[0]
    if task == "T1":
        if cmd == "enc":
            return _hex(cs_encode(int(parts[1])))
        if cmd == "dec":
            data = b"" if parts[1] == "-" else bytes.fromhex(parts[1])
            r = cs_decode(data)
            if r == TRUNCATED:
                return "err truncated"
            if r == NON_CANONICAL:
                return "err noncanonical"
            return f"ok {r[0]} {r[1]}"
    elif task == "T2":
        if cmd == "sum":
            r = amt_sum(_list(parts[1]))
            return "none" if r is None else f"ok {r}"
        if cmd == "fee":
            r = amt_fee(_list(parts[1]), _list(parts[2]))
            if r == INVALID_AMOUNT:
                return "err invalid"
            if r == OVERSPEND:
                return "err overspend"
            return f"ok {r}"
        if cmd == "xfer":
            r = amt_transfer(int(parts[1]), int(parts[2]), int(parts[3]))
            return "none" if r is None else f"ok {r[0]} {r[1]}"
    elif task == "T3":
        if cmd == "br":
            return str(barrett_reduce(int(parts[1])))
        if cmd == "canon":
            return str(to_canonical(int(parts[1])))
    raise ValueError(f"bad request for {task}: {line!r}")


def serve(task: str, respond_fn=respond) -> None:
    out = sys.stdout
    for raw in sys.stdin:
        line = raw.rstrip("\n")
        out.write(respond_fn(task, line) + "\n")
    out.flush()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serve", choices=["T1", "T2", "T3"], required=True)
    serve(ap.parse_args().serve)


if __name__ == "__main__":
    main()
