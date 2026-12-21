#!/usr/bin/env python3
"""Generates vectors/T1.txt, T2.txt, T3.txt from reference.py.

Line format: `<request>\t<expected response>\t<class>`. Deterministic: the only randomness is
random.Random seeded from SEED (per task: SEED*10 + task number). Also writes vectors/MANIFEST.json
with per-class counts and the SHA-256 of each file.
"""
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import reference as ref

SEED = 20261221
N_RANDOM = 2000
U64_MAX = ref.U64_MAX
MAX = ref.MAX_MONEY
OUT = Path(__file__).resolve().parent / "vectors"


def rng_for(task_no: int) -> random.Random:
    return random.Random(SEED * 10 + task_no)


class Sink:
    def __init__(self, task: str):
        self.task = task
        self.rows = []

    def add(self, cls: str, request: str):
        self.rows.append((request, ref.respond(self.task, request), cls))


def hx(b: bytes) -> str:
    return b.hex() if b else "-"


# ---------------------------------------------------------------- T1


def gen_t1() -> Sink:
    s = Sink("T1")
    rng = rng_for(1)
    anchors = [0, 0xFC, 0xFD, 0xFE, 0xFF, 0xFFFF, 0x1_0000, 0xFFFF_FFFF, 0x1_0000_0000, U64_MAX]
    boundary = sorted({v + d for v in anchors for d in (-1, 0, 1) if 0 <= v + d <= U64_MAX})
    for v in boundary:
        s.add("enc_boundary", f"enc {v}")
    for v in boundary:
        s.add("dec_boundary_roundtrip", f"dec {hx(ref.cs_encode(v))}")

    # every possible first byte on its own: 0..252 ok, 253..255 truncated
    for b in range(256):
        s.add("dec_first_byte_alone", f"dec {b:02x}")

    # non-canonical: each long form carrying a value a shorter form could encode
    for v in range(0, 0xFD):  # 0xFD-form of 0..252, exhaustive
        s.add("dec_noncanonical_fd", f"dec fd{v.to_bytes(2, 'little').hex()}")
    fe_vals = sorted({0, 1, 0xFC, 0xFD, 0xFE, 0xFF, 0x100, 0xFFFE, 0xFFFF}
                     | {rng.randint(0, 0xFFFF) for _ in range(40)})
    for v in fe_vals:
        s.add("dec_noncanonical_fe", f"dec fe{v.to_bytes(4, 'little').hex()}")
    ff_vals = sorted({0, 1, 0xFC, 0xFD, 0xFFFF, 0x1_0000, 0xFFFF_FFFE, 0xFFFF_FFFF}
                     | {rng.randint(0, 0xFFFF_FFFF) for _ in range(40)}
                     | {rng.randint(0, 0xFFFF) for _ in range(10)})
    for v in ff_vals:
        s.add("dec_noncanonical_ff", f"dec ff{v.to_bytes(8, 'little').hex()}")
    # non-canonical followed by trailing bytes is still non-canonical
    for prefix, v, w in ((0xFD, 0x10, 2), (0xFE, 0xFFFF, 4), (0xFF, 0xFFFF_FFFF, 8), (0xFF, 0, 8)):
        enc = bytes([prefix]) + v.to_bytes(w, "little")
        s.add("dec_noncanonical_trailing", f"dec {hx(enc + bytes([0xFF, 0x00]))}")
    # one-just-canonical neighbours of each noncanonical boundary (must decode ok)
    for v in (0xFD, 0x1_0000, 0x1_0000_0000):
        s.add("dec_canonical_min", f"dec {hx(ref.cs_encode(v))}")

    # truncation: every proper prefix length of every multi-byte form, several payloads
    payloads = {
        0xFD: [0xFD, 0xFFFF, 0x1234],
        0xFE: [0x1_0000, 0xFFFF_FFFF, 0x89AB_CDEF],
        0xFF: [0x1_0000_0000, U64_MAX, 0x0123_4567_89AB_CDEF],
    }
    for prefix, vals in payloads.items():
        for v in vals:
            enc = ref.cs_encode(v)
            assert enc[0] == prefix
            for ln in range(1, len(enc)):
                s.add(f"dec_truncated_{prefix:02x}", f"dec {hx(enc[:ln])}")
    s.add("dec_empty", "dec -")

    # trailing bytes after a valid encoding are ignored
    for v in boundary:
        enc = ref.cs_encode(v)
        for tail in (b"\x00", b"\xff", b"\xfd\xfd\x00", bytes(rng.randrange(256) for _ in range(5))):
            s.add("dec_trailing", f"dec {hx(enc + tail)}")

    # random values: width chosen uniformly so every form is well represented
    rand_vals = [rng.getrandbits(rng.randint(0, 64)) for _ in range(N_RANDOM)]
    for v in rand_vals:
        s.add("enc_random", f"enc {v}")
    for v in rand_vals:
        tail = bytes(rng.randrange(256) for _ in range(rng.randint(0, 2)))
        s.add("dec_random_roundtrip", f"dec {hx(ref.cs_encode(v) + tail)}")
    for _ in range(N_RANDOM):
        ln = rng.randint(0, 12)
        b = bytearray(rng.randrange(256) for _ in range(ln))
        if b and rng.random() < 0.6:
            b[0] = rng.choice((0xFD, 0xFE, 0xFF))
        s.add("dec_random_bytes", f"dec {hx(bytes(b))}")
    return s


# ---------------------------------------------------------------- T2


def lst(xs) -> str:
    return ",".join(str(x) for x in xs) if xs else "-"


def wrap_list(target_mod: int):
    """All-valid amounts whose exact total is 2**64 + target_mod (> MAX_MONEY), so a sum that
    checks each element but accumulates with wrapping sees target_mod, a small 'valid' total."""
    k, rem = divmod(1 << 64, MAX)  # k = 8784 copies of MAX_MONEY, then one more valid amount
    xs = [MAX] * k + [rem + target_mod]
    assert all(ref.valid(x) for x in xs) and sum(xs) == (1 << 64) + target_mod
    return xs


def rand_amount(rng: random.Random) -> int:
    r = rng.random()
    if r < 0.30:
        return rng.randint(0, 10_000)
    if r < 0.60:
        return rng.randint(0, MAX)
    if r < 0.80:
        return MAX - rng.randint(0, 10_000)
    if r < 0.88:
        return MAX + rng.randint(1, 10_000)
    if r < 0.95:
        return rng.randint(MAX + 1, U64_MAX)
    return U64_MAX - rng.randint(0, 10_000)


def split(rng: random.Random, total: int, parts: int):
    if parts == 0:
        return []
    cuts = sorted(rng.randint(0, total) for _ in range(parts - 1))
    return [b - a for a, b in zip([0] + cuts, cuts + [total])]


def gen_t2() -> Sink:
    s = Sink("T2")
    rng = rng_for(2)
    edges = [0, 1, MAX - 1, MAX, MAX + 1, U64_MAX - 1, U64_MAX, 1 << 63]

    # sum
    s.add("sum_empty", "sum -")
    for v in edges:
        s.add("sum_single", f"sum {v}")
    for xs in ([MAX - 1, 1], [MAX, 0], [0, MAX], [MAX // 2, MAX - MAX // 2], [1] * 10, [0, 0, 0]):
        s.add("sum_at_max_money", f"sum {lst(xs)}")
    for xs in ([MAX, 1], [1, MAX], [MAX - 1, 2], [MAX, MAX], [MAX // 2 + 1, MAX - MAX // 2],
               [MAX] * 3, [700_000_000_000_001] * 3):
        s.add("sum_exceeds_max_no_overflow", f"sum {lst(xs)}")
    for xs in ([U64_MAX, 1], [1, U64_MAX], [1 << 63, 1 << 63], [U64_MAX, U64_MAX], [U64_MAX, 0],
               [MAX + 1, U64_MAX - MAX]):
        s.add("sum_overflow_u64_invalid_elems", f"sum {lst(xs)}")
    for xs in ([MAX + 1], [0, MAX + 1], [MAX + 1, 0], [5, U64_MAX, 5], [MAX, MAX + 1]):
        s.add("sum_invalid_element", f"sum {lst(xs)}")
    for t in (0, 5, MAX - (1 << 64) % MAX):  # last one wraps to the largest valid-looking total
        s.add("sum_wrap_valid_long", f"sum {lst(wrap_list(t))}")

    # fee
    for ins, outs in (([], []), ([5], []), ([], [5]), ([], [0]), ([0], [])):
        s.add("fee_empty_lists", f"fee {lst(ins)} {lst(outs)}")
    for ins, outs in (([7], [7]), ([MAX], [MAX]), ([3, 4], [7]), ([MAX - 1, 1], [MAX]), ([0], [0])):
        s.add("fee_exact_zero", f"fee {lst(ins)} {lst(outs)}")
    for ins, outs in (([7], [8]), ([MAX - 1], [MAX]), ([0], [1]), ([3, 4], [4, 4]), ([], [1])):
        s.add("fee_overspend_by_1", f"fee {lst(ins)} {lst(outs)}")
    for ins, outs in (([MAX], []), ([MAX], [1]), ([MAX, 0], [0, MAX - 1]), ([1], [0])):
        s.add("fee_ok_edges", f"fee {lst(ins)} {lst(outs)}")
    for ins, outs in (([MAX + 1], []), ([U64_MAX], [1]), ([1, MAX + 1], [1]), ([MAX], [MAX + 1]),
                      ([5], [U64_MAX]), ([U64_MAX, 1], [0])):
        s.add("fee_invalid_element", f"fee {lst(ins)} {lst(outs)}")
    for ins, outs in (([MAX, 1], []), ([MAX, 1], [MAX]), ([1], [MAX, 1]), ([MAX, MAX], [MAX, MAX])):
        s.add("fee_total_exceeds_max", f"fee {lst(ins)} {lst(outs)}")
    # invalid beats overspend: outputs invalid AND larger than inputs
    for ins, outs in (([1], [MAX + 1]), ([1], [MAX, 1]), ([], [U64_MAX])):
        s.add("fee_invalid_beats_overspend", f"fee {lst(ins)} {lst(outs)}")
    s.add("fee_wrap_valid_long", f"fee {lst(wrap_list(5))} {lst([1])}")
    s.add("fee_wrap_valid_long", f"fee {lst([10])} {lst(wrap_list(0))}")

    # transfer
    for f, t, a in ((10, 0, 10), (MAX, 0, MAX), (0, 0, 0), (MAX, MAX, 0)):
        s.add("xfer_amount_eq_from", f"xfer {f} {t} {a}")
    for f, t, a in ((10, 0, 11), (0, 0, 1), (MAX - 1, 0, MAX), (MAX, 0, MAX + 1)):
        s.add("xfer_amount_eq_from_plus_1", f"xfer {f} {t} {a}")
    for f, t, a in ((100, MAX - 100, 100), (MAX, 0, MAX), (5, MAX - 3, 3), (1, MAX - 1, 1)):
        s.add("xfer_to_plus_amount_eq_max", f"xfer {f} {t} {a}")
    for f, t, a in ((100, MAX - 99, 100), (MAX, 1, MAX), (5, MAX - 2, 3), (1, MAX, 1)):
        s.add("xfer_to_plus_amount_eq_max_plus_1", f"xfer {f} {t} {a}")
    for f, t, a in ((MAX + 1, 0, 0), (MAX + 1, 0, 1), (U64_MAX, 0, 5), (U64_MAX, 0, U64_MAX)):
        s.add("xfer_invalid_from", f"xfer {f} {t} {a}")
    for f, t, a in ((5, MAX + 1, 0), (5, U64_MAX, 1), (0, U64_MAX, 0), (MAX, U64_MAX - MAX + 1, MAX)):
        s.add("xfer_invalid_to", f"xfer {f} {t} {a}")
    for f, t, a in ((MAX, 0, MAX + 1), (U64_MAX, 0, U64_MAX), (MAX + 2, 0, MAX + 1), (5, 0, U64_MAX)):
        s.add("xfer_invalid_amount", f"xfer {f} {t} {a}")
    for f, t, a in ((7, 9, 0), (0, MAX, 0), (MAX, MAX, 0), (12345, 678, 9)):
        s.add("xfer_ok_misc", f"xfer {f} {t} {a}")

    # random
    n_sum = N_RANDOM // 3
    n_fee = N_RANDOM // 3
    n_xfer = N_RANDOM - n_sum - n_fee
    for _ in range(n_sum):
        if rng.random() < 0.5:
            xs = [rand_amount(rng) for _ in range(rng.randint(0, 6))]
        else:  # mostly-valid list whose total straddles MAX_MONEY
            xs = split(rng, MAX + rng.randint(-3, 3), rng.randint(1, 6))
        s.add("sum_random", f"sum {lst(xs)}")
    for _ in range(n_fee):
        r = rng.random()
        if r < 0.4:
            ins = [rand_amount(rng) for _ in range(rng.randint(0, 4))]
            outs = [rand_amount(rng) for _ in range(rng.randint(0, 4))]
        else:
            tin = rng.randint(0, MAX)
            ins = split(rng, tin, rng.randint(1, 4))
            tout = max(0, tin - rng.randint(0, 1000)) if r < 0.75 else tin + rng.randint(1, 3)
            outs = split(rng, tout, rng.randint(0 if tout == 0 else 1, 4))
        s.add("fee_random", f"fee {lst(ins)} {lst(outs)}")
    for _ in range(n_xfer):
        r = rng.random()
        if r < 0.5:
            f, t, a = rand_amount(rng), rand_amount(rng), rand_amount(rng)
        else:  # near the to+amount == MAX_MONEY and amount == from edges
            f = rng.randint(0, MAX)
            a = max(0, f + rng.randint(-2, 2))
            t = max(0, MAX - a + rng.randint(-2, 2))
        s.add("xfer_random", f"xfer {f} {t} {a}")
    return s


# ---------------------------------------------------------------- T3


def gen_t3() -> Sink:
    s = Sink("T3")
    for a in range(-32768, 32768):
        r = ref.barrett_reduce(a)
        cls = "br_edge_residue" if abs(r) >= ref.HALF - 1 else ("br_neg_input" if a < 0 else "br_nonneg_input")
        s.add(cls, f"br {a}")
    for a in range(-32768, 32768):
        r = ref.to_canonical(a)
        cls = ("canon_edge_residue" if r in (0, 1, ref.Q - 2, ref.Q - 1)
               else ("canon_neg_input" if a < 0 else "canon_nonneg_input"))
        s.add(cls, f"canon {a}")
    return s


def response_kind(expected: str) -> str:
    if expected.startswith("err ") or expected == "none":
        return expected
    if expected.startswith("ok "):
        return "ok"
    return "value"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    manifest = {"seed": SEED, "n_random": N_RANDOM, "tasks": {}}
    for task, gen in (("T1", gen_t1), ("T2", gen_t2), ("T3", gen_t3)):
        sink = gen()
        text = "".join(f"{req}\t{exp}\t{cls}\n" for req, exp, cls in sink.rows)
        path = OUT / f"{task}.txt"
        path.write_text(text)
        counts = Counter(cls for _, _, cls in sink.rows)
        manifest["tasks"][task] = {
            "file": path.name,
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "total": len(sink.rows),
            "max_request_line_bytes": max(len(r) for r, _, _ in sink.rows),
            "max_response_line_bytes": max(len(e) for _, e, _ in sink.rows),
            "counts_by_class": dict(sorted(counts.items())),
            "counts_by_response": dict(sorted(Counter(response_kind(e) for _, e, _ in sink.rows).items())),
        }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
