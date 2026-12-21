#!/usr/bin/env python3
"""Hidden oracle: pipes a task's vector requests to a driver binary and compares responses exactly.

    oracle.py --task T1|T2|T3 --cmd '<binary path> [args]' [--vectors DIR] [--timeout 120]
              [--no-restart] [--max-restarts 1000]

All requests go to ONE process on stdin (then stdin is closed); stdout is read until EOF. Response
line i is compared byte-for-byte (after stripping only the '\n' terminator) with expected line i.
If the process dies abnormally (non-zero exit or signal) before answering everything, the first
unanswered request is failed as the one it died on and a fresh process gets the requests after it
(Rattle aborts with SIGILL on panic where the Rust driver answers `panic`; this keeps one crash =
one failed vector in both arms). A hang (the 120 s budget covers all restarts), a clean exit with
missing answers, --no-restart, or the restart cap fails every remaining request, with the reason.
Prints a JSON summary; exit 0 only when every request was answered correctly and the binary printed
no extra lines.
"""
import argparse
import hashlib
import json
import resource
import shlex
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_SHOWN = 20
SHOW_CHARS = 200


def load_vectors(path: Path):
    rows = []
    for ln in path.read_text().splitlines():
        req, exp, cls = ln.split("\t")
        rows.append((req, exp, cls))
    return rows


def clip(s: str) -> str:
    return s if len(s) <= SHOW_CHARS else s[:SHOW_CHARS] + f"...(+{len(s) - SHOW_CHARS} chars)"


def no_core_dumps():
    """Runs in the child before exec; RLIMIT_CORE survives exec, so a driver that aborts (Rattle
    panics are SIGILL) writes no core dump and fires no desktop crash notifier.

    The value is 1, not 0, on purpose: kernel.core_pattern here pipes to systemd-coredump, and the
    kernel does not apply RLIMIT_CORE to a pipe except for the value 1, which it treats as "abort the
    core" before systemd-coredump runs (kernel log: "RLIMIT_CORE is set to 1, aborting core"). With
    0, systemd-coredump would still be started and would journal the crash, which is what the
    desktop notifier watches. Measured 2026-12-21: a SIGILL child under (1, 1) left
    `coredumpctl list` unchanged (171 -> 171)."""
    resource.setrlimit(resource.RLIMIT_CORE, (1, 1))


def run_once(argv, stdin: bytes, timeout: float):
    """One driver process. Returns (responses, stderr, exit_code, abnormal_reason, timed_out)."""
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                preexec_fn=no_core_dumps)
    except OSError as e:
        return [], b"", None, f"could not start: {e}", True
    timed_out = False
    try:
        stdout, stderr = proc.communicate(stdin, timeout=max(timeout, 0.001))
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        timed_out = True
    code = proc.returncode
    reason = None
    if timed_out:
        reason = "timeout (killed)"
    elif code != 0:
        reason = f"exited with code {code}" + (f" (signal {-code})" if code < 0 else "")
    text = stdout.decode("utf-8", errors="replace")
    lines = text.split("\n")
    # the last element is "" after a final newline, or a partial line cut off by a crash/kill:
    # neither is a response
    lines.pop()
    return lines, stderr, code, reason, timed_out


def run(task: str, cmd: str, vectors_dir: Path, timeout: float, restart: bool = True,
        max_restarts: int = 1000) -> dict:
    """`timeout` is the budget for the whole run, restarts included. With `restart`, a driver that
    dies abnormally (non-zero exit or signal, e.g. Rattle's SIGILL abort on panic) has the request
    after its last answer blamed as failed, and is restarted on the requests after that, so one
    crash costs one vector in both arms. A hang (timeout) is never restarted."""
    rows = load_vectors(vectors_dir / f"{task}.txt")
    argv = shlex.split(cmd)
    t0 = time.monotonic()
    deadline = t0 + timeout
    got = [None] * len(rows)
    why_missing = [None] * len(rows)
    crashes = []
    extra = 0
    exit_code = None
    reason = None
    stderr = b""
    pos = 0
    while pos < len(rows):
        seg = rows[pos:]
        lines, stderr, exit_code, reason, fatal = run_once(
            argv, "".join(r[0] + "\n" for r in seg).encode(), deadline - time.monotonic())
        if fatal and reason and reason.startswith("timeout"):
            reason = f"timeout: {timeout:g}s budget exhausted (killed)"
        k = min(len(lines), len(seg))
        got[pos:pos + k] = lines[:k]
        extra += max(0, len(lines) - len(seg))
        if k == len(seg):
            break
        if fatal or reason is None or not restart or len(crashes) >= max_restarts:
            cause = reason or "stdout closed early with exit 0"
            if reason and not fatal and restart and len(crashes) >= max_restarts:
                cause += f"; restart cap {max_restarts} reached"
            for i in range(pos + k, len(rows)):
                why_missing[i] = f"no response ({cause})"
            break
        why_missing[pos + k] = f"driver died on this request ({reason})"
        crashes.append({"line": pos + k + 1, "reason": reason})
        pos = pos + k + 1
    wall = time.monotonic() - t0

    failures_by_class = Counter()
    first = []
    failed = 0
    for i, (req, exp, cls) in enumerate(rows):
        if got[i] is not None:
            if got[i] == exp:
                continue
            why = "mismatch"
            actual = got[i]
        else:
            why = why_missing[i] or "no response"
            actual = None
        failed += 1
        failures_by_class[cls] += 1
        if len(first) < MAX_SHOWN:
            first.append({"line": i + 1, "class": cls, "request": clip(req), "expected": exp,
                          "got": None if actual is None else clip(actual), "why": why})
    extra = max(0, len(got) - len(rows))
    summary = {
        "task": task,
        "cmd": cmd,
        "total": len(rows),
        "failed": failed,
        "passed": len(rows) - failed,
        "failures_by_class": dict(sorted(failures_by_class.items())),
        "first_failures": first,
        "extra_output_lines": extra,
        "restarts": len(crashes),
        "crashes": crashes[:MAX_SHOWN],
        "exit_code": exit_code,
        "abnormal": reason,
        "stderr_tail": stderr.decode("utf-8", errors="replace")[-1000:] or None,
        "wall_seconds": round(wall, 3),
        "vectors_sha256": hashlib.sha256((vectors_dir / f"{task}.txt").read_bytes()).hexdigest(),
    }
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", choices=["T1", "T2", "T3"], required=True)
    ap.add_argument("--cmd", required=True, help="driver command line (split with shlex, no shell)")
    ap.add_argument("--vectors", type=Path, default=HERE / "vectors")
    ap.add_argument("--timeout", type=float, default=120.0, help="budget for the whole run, restarts included")
    ap.add_argument("--no-restart", action="store_true", help="a crash fails every remaining request")
    ap.add_argument("--max-restarts", type=int, default=1000)
    a = ap.parse_args()
    s = run(a.task, a.cmd, a.vectors, a.timeout, restart=not a.no_restart, max_restarts=a.max_restarts)
    print(json.dumps(s, indent=2))
    return 0 if s["failed"] == 0 and s["extra_output_lines"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
