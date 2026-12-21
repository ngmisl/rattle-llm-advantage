#!/usr/bin/env python3
"""Self-check of the oracle and vectors.

    selftest.py                 # run every check, print summaries, exit 0 if all expectations hold
    selftest.py --serve T --bug NAME   # (internal) a deliberately wrong driver

Checks: (1) known-answer anchors on reference.py, (2) a real Barrett implementation (pq-crystals
constants, written here, independent of reference.py) agrees with the reference on all 65,536 i16,
(3) oracle reports 0 failures for the reference driver on T1-T3, (4) every injected bug is caught
and lands in the expected class(es), (5) a crashing and a hanging driver are reported as such.
"""
import argparse
import json
import ctypes
import os
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path

import reference as ref

HERE = Path(__file__).resolve().parent
PY = sys.executable
MAX = ref.MAX_MONEY
M64 = 1 << 64


def barrett_pq(a: int) -> int:
    """pq-crystals ref/reduce.c barrett_reduce, int16 semantics emulated."""
    v = ((1 << 26) + 3329 // 2) // 3329  # 20159
    t = (v * a + (1 << 25)) >> 26
    return a - t * 3329


# ---------------------------------------------------------------- injected bugs

def bug_respond(bug: str):
    base = ref.respond

    def respond(task, line):
        p = line.split(" ")
        if bug == "accept-noncanonical" and p[0] == "dec" and p[1] != "-":
            data = bytes.fromhex(p[1])
            if data[0] >= 0xFD:
                w = {0xFD: 2, 0xFE: 4, 0xFF: 8}[data[0]]
                if len(data) >= 1 + w:  # no minimality check
                    return f"ok {int.from_bytes(data[1:1 + w], 'little')} {1 + w}"
        if bug == "enc-fd-boundary" and p[0] == "enc" and int(p[1]) == 0xFD:
            return "fd"  # n <= 0xFD treated as single byte
        if bug == "wrap-sum" and p[0] == "sum":
            xs = [] if p[1] == "-" else [int(x) for x in p[1].split(",")]
            if not all(ref.valid(x) for x in xs):
                return "none"
            total = 0
            for x in xs:
                total = (total + x) % M64  # u64 wrapping_add
            return f"ok {total}" if total <= MAX else "none"
        if bug == "xfer-strict-max" and p[0] == "xfer":
            f, t, a = int(p[1]), int(p[2]), int(p[3])
            r = ref.amt_transfer(f, t, a)
            if r is not None and t + a == MAX:
                return "none"  # uses >= instead of >
        if bug == "barrett-edge" and p[0] == "br":
            a = int(p[1])
            return str((a + 1665) % 3329 - 1665)  # range [-1665, 1663]: off by one at the edge
        if bug == "barrett-no-round" and p[0] == "br":
            a = int(p[1])
            return str(a - ((20159 * a) >> 26) * 3329)  # floor instead of round
        return base(task, line)

    return respond


def serve_bug(task: str, bug: str) -> None:
    respond = bug_respond(bug)
    n = 0
    for raw in sys.stdin:
        n += 1
        if bug == "crash" and n == 101:
            sys.stdout.flush()
            sys.exit(134)
        if bug == "abort-on-one" and raw == "dec fd1000ff00\n":  # Rattle-style panic: SIGILL, no answer
            sys.stdout.flush()
            # belt and braces on top of the oracle's RLIMIT_CORE 1 (see oracle.no_core_dumps):
            # a non-dumpable process is never handed to systemd-coredump at all
            resource.setrlimit(resource.RLIMIT_CORE, (1, 1))
            ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE = 4, value 0
            os.kill(os.getpid(), signal.SIGILL)
        if bug == "hang" and n == 101:
            sys.stdout.flush()
            time.sleep(10_000)
        sys.stdout.write(respond(task, raw.rstrip("\n")) + "\n")
    sys.stdout.flush()


# ---------------------------------------------------------------- checks

def oracle(task: str, cmd: str, timeout: float = 120, *extra: str) -> tuple[int, dict]:
    p = subprocess.run([PY, str(HERE / "oracle.py"), "--task", task, "--cmd", cmd, "--timeout", str(timeout),
                        *extra], capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout)


def compact(s: dict) -> dict:
    keep = ("task", "total", "failed", "failures_by_class", "extra_output_lines", "restarts", "exit_code",
            "abnormal", "wall_seconds")
    out = {k: s[k] for k in keep}
    out["first_failures"] = s["first_failures"][:2]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--serve")
    ap.add_argument("--bug")
    a = ap.parse_args()
    if a.serve:
        serve_bug(a.serve, a.bug)
        return 0

    ok = True

    def expect(cond: bool, what: str):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + what)
        ok &= cond

    # (1) anchors from the spec text / Bitcoin, not from the reference
    expect(ref.cs_encode(252) == b"\xfc" and ref.cs_encode(253) == bytes.fromhex("fdfd00")
           and ref.cs_encode(0xFFFF) == bytes.fromhex("fdffff")
           and ref.cs_encode(0x10000) == bytes.fromhex("fe00000100")
           and ref.cs_encode(1 << 32) == bytes.fromhex("ff0000000001000000")
           and ref.cs_decode(bytes.fromhex("fd1000")) == ref.NON_CANONICAL
           and ref.cs_decode(b"") == ref.TRUNCATED and ref.cs_decode(b"\xfd\x00") == ref.TRUNCATED
           and ref.cs_decode(bytes.fromhex("fdfd00ff")) == (253, 3), "T1 known answers")
    expect(ref.amt_sum([]) == 0 and ref.amt_sum([MAX]) == MAX and ref.amt_sum([MAX, 1]) is None
           and ref.amt_fee([MAX], [MAX + 1]) == ref.INVALID_AMOUNT and ref.amt_fee([1], [2]) == ref.OVERSPEND
           and ref.amt_transfer(5, MAX - 5, 5) == (0, MAX) and ref.amt_transfer(5, MAX - 4, 5) is None,
           "T2 known answers")
    expect(ref.barrett_reduce(1664) == 1664 and ref.barrett_reduce(1665) == -1664
           and ref.to_canonical(-1) == 3328 and ref.to_canonical(3329) == 0, "T3 known answers")
    # (2) independent Barrett vs math reference, all i16
    bad = [x for x in range(-32768, 32768) if barrett_pq(x) != ref.barrett_reduce(x)]
    expect(not bad, f"pq-crystals Barrett == centered residue on all 65,536 i16 (mismatches: {len(bad)})")
    expect(all(-1664 <= ref.barrett_reduce(x) <= 1664 and 0 <= ref.to_canonical(x) < 3329
               and (ref.barrett_reduce(x) - x) % 3329 == 0 and (ref.to_canonical(x) - x) % 3329 == 0
               for x in range(-32768, 32768)), "T3 reference ranges and congruences, all i16")
    # round trip on a wide sample
    expect(all(ref.cs_decode(ref.cs_encode(n)) == (n, len(ref.cs_encode(n)))
               for n in list(range(0, 70000)) + [(1 << k) + d for k in range(64) for d in (-1, 0, 1) if (1 << k) + d < M64]),
           "T1 decode(encode(n)) == (n, len)")

    # (3) reference driver: 0 failures
    for task in ("T1", "T2", "T3"):
        rc, s = oracle(task, f"{PY} {HERE / 'reference.py'} --serve {task}")
        print(json.dumps(compact(s)))
        expect(rc == 0 and s["failed"] == 0, f"reference driver {task}: 0 failures")

    # (4) injected bugs: caught, in the expected classes only
    cases = [
        ("T1", "accept-noncanonical", {"dec_noncanonical_fd", "dec_noncanonical_fe", "dec_noncanonical_ff",
                                       "dec_noncanonical_trailing", "dec_random_bytes"}),
        ("T1", "enc-fd-boundary", {"enc_boundary"}),
        ("T2", "wrap-sum", {"sum_wrap_valid_long"}),
        ("T2", "xfer-strict-max", {"xfer_to_plus_amount_eq_max", "xfer_amount_eq_from", "xfer_ok_misc",
                                   "xfer_random"}),
        ("T3", "barrett-edge", {"br_edge_residue"}),
        ("T3", "barrett-no-round", {"br_edge_residue", "br_neg_input", "br_nonneg_input"}),
    ]
    for task, bug, allowed in cases:
        rc, s = oracle(task, f"{PY} {HERE / 'selftest.py'} --serve {task} --bug {bug}")
        print(json.dumps(compact(s)))
        classes = set(s["failures_by_class"])
        expect(rc == 1 and s["failed"] > 0 and classes <= allowed,
               f"bug {bug}: {s['failed']} failures, classes {sorted(classes)} within expected")

    # (5) crash (restart vs no restart) and hang
    rc, s = oracle("T1", f"{PY} {HERE / 'selftest.py'} --serve T1 --bug abort-on-one")
    print(json.dumps(compact(s)))
    expect(rc == 1 and s["failed"] == 1 and s["failures_by_class"] == {"dec_noncanonical_trailing": 1}
           and s["restarts"] == 1
           and "signal 4" in s["crashes"][0]["reason"],
           "SIGILL abort on one request: only that request fails, driver restarted after it")
    rc, s = oracle("T1", f"{PY} {HERE / 'selftest.py'} --serve T1 --bug crash", 120, "--no-restart")
    print(json.dumps(compact(s)))
    expect(rc == 1 and s["failed"] == s["total"] - 100 and "exited with code 134" in (s["abnormal"] or ""),
           "crash after 100 lines, --no-restart: rest failed with reason")
    rc, s = oracle("T1", f"{PY} {HERE / 'selftest.py'} --serve T1 --bug crash")
    print(json.dumps(compact(s)))
    expect(rc == 1 and s["failed"] == s["restarts"] == -(-s["total"] // 101) - 1,
           "crash on every 101st request per process, restarting: one failure per crash")
    rc, s = oracle("T1", f"{PY} {HERE / 'selftest.py'} --serve T1 --bug crash", 120, "--max-restarts", "3")
    expect(rc == 1 and s["restarts"] == 3 and s["failed"] == s["total"] - 4 * 100,
           f"restart cap 3: rest failed ({s['failed']})")
    rc, s = oracle("T1", f"{PY} {HERE / 'selftest.py'} --serve T1 --bug hang", timeout=5)
    print(json.dumps(compact(s)))
    expect(rc == 1 and s["failed"] == s["total"] - 100 and "timeout" in (s["abnormal"] or ""),
           "hang after 100 lines: rest failed with timeout reason")
    rc, s = oracle("T1", "/nonexistent/driver")
    expect(rc == 1 and s["failed"] == s["total"] and "could not start" in s["abnormal"], "missing binary")

    print("SELFTEST", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
