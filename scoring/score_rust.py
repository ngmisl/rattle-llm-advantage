#!/usr/bin/env python3
"""Score one Arm R (Rust) run of experiment E1 end to end: M2, M3/M4 mutants, M7, M9.

    E1_EXP_DIR=<work area> E1_FROZEN_TXT=<path to results/FROZEN.txt> \
        python3 $E1_EXP_DIR/scoring/score_rust.py <run-id>        e.g. R-T1-a

E1_EXP_DIR is the work area (runs/, private/, template/, scratch/, scores/, scoring/); both variables are
required.

Rules: $E1_EXP_DIR/scoring/CONTRACT.md (file format, open rules) under the frozen
<rattle-playbook>/experiments/2026-12-21-llm-advantage/PROTOCOL.md. README-rust.md next to this
file says how it was run and which rules it had to interpret.

Reads the run dir only (never writes, builds or runs cargo in it). Works in
$E1_EXP_DIR/scratch/<run-id>/ (wiped at start). Writes $E1_EXP_DIR/scores/<run-id>.json.
Every process it starts (cargo, rustc, test binaries, the oracle and its drivers) inherits
RLIMIT_CORE = (1, 1), so a crash writes no core dump and fires no desktop crash notification.

Exit 0: scored. 3: a frozen input differs from FROZEN.txt or the run changed a frozen file.
4: the unmutated artifact does not build or fails its own gate (nothing written: every kill would be
meaningless). 5: a harness invariant broke (nothing written).
"""
import hashlib
import json
import os
import re
import resource
import shlex
import shutil
import signal
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

EXP = Path(os.environ["E1_EXP_DIR"])
RUNS = EXP / "runs"
PRIVATE = EXP / "private"
ORACLE = PRIVATE / "oracle.py"
MUTATE = PRIVATE / "mutate.py"
TEMPLATE = EXP / "template" / "rust"
GATE = TEMPLATE / "gate.sh"
SCRATCH = EXP / "scratch"
SCORES = EXP / "scores"
SCORING = Path(__file__).resolve().parent
M7_HELPER = SCORING / "m7_rust.py"
TIKTOKEN_CACHE = SCORING / ".tiktoken-cache"
FROZEN_TXT = Path(os.environ["E1_FROZEN_TXT"])

SEED = 20261221
MAX_MUTANTS = 25
GATE_CAP_S = 600   # CONTRACT.md "Timeouts": R gate wall-clock cap
BUILD_CAP_S = 900  # CONTRACT.md "Timeouts": a build past this is built=false
HARNESS_CAP_S = 900  # outer guard on oracle.py / mutate.py / M7; the oracle's own driver budget is 120 s
DETAIL_MAX = 200
TIKTOKEN_PIN = "tiktoken==0.14.0"
RUN_RE = re.compile(r"^R-(T[123])-([a-z])$")


class HarnessError(Exception):
    """A scoring invariant broke; the run is not scored."""


class StopRun(Exception):
    """A protocol stop condition (frozen-file mismatch, baseline not accepted)."""

    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code = code


def log(run_id: str, msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')} {run_id}] {msg}", file=sys.stderr, flush=True)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(Path(p).read_bytes())


def clip(s):
    if s is None:
        return None
    s = " ".join(s.split())
    return s if len(s) <= DETAIL_MAX else s[: DETAIL_MAX - 3] + "..."


def no_core_dumps():
    """Child pre-exec hook. RLIMIT_CORE = 1 byte is inherited by every descendant. kernel.core_pattern
    pipes to systemd-coredump, and for a pipe the kernel honours only the value 1 ("aborting core"),
    so nothing is journaled and omarchy-crash-watch stays quiet (private/README.md, "No core dumps")."""
    resource.setrlimit(resource.RLIMIT_CORE, (1, 1))


@dataclass
class Proc:
    rc: int
    out: str
    err: str
    timed_out: bool
    secs: float


def run(argv, *, cap: float, cwd=None, env=None, logbase: Path | None = None) -> Proc:
    """Runs argv in its own process group; on the wall-clock cap the whole group is killed."""
    t0 = time.monotonic()
    p = subprocess.Popen([str(a) for a in argv], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=no_core_dumps,
                         start_new_session=True)
    timed_out = False
    try:
        out, err = p.communicate(timeout=cap)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, err = p.communicate()
    r = Proc(p.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), timed_out,
             round(time.monotonic() - t0, 3))
    if logbase is not None:
        logbase.parent.mkdir(parents=True, exist_ok=True)
        head = f"$ {shlex.join(str(a) for a in argv)}\n# rc={r.rc} timed_out={r.timed_out} secs={r.secs}\n"
        logbase.with_name(logbase.name + ".out").write_text(head + r.out)
        logbase.with_name(logbase.name + ".err").write_text(head + r.err)
    return r


# ------------------------------------------------------------------ output classification

DIAG_HEAD = re.compile(r"^error(\[E\d{4}\])?: ")
NOT_A_DIAG = re.compile(r"^error: (could not compile|aborting due to|test failed|doctest failed|build failed"
                        r"|failed to|\d+ previous error)")
DIAG_LOC = re.compile(r"^\s*--> (.+?):(\d+):(\d+)\s*$")


def first_diagnostic(text: str):
    """The first compiler/clippy error of `text`: every `error...:` header (cargo's own summary lines
    excluded) with its `--> file:line:col`, deduplicated, ordered by (file, line, col, text) so that the
    order in which cargo's parallel rustc processes print does not matter. Falls back to the first line
    that starts with `error`."""
    lines = text.splitlines()
    found = set()
    for i, ln in enumerate(lines):
        if not DIAG_HEAD.match(ln) or NOT_A_DIAG.match(ln):
            continue
        loc = None
        for nxt in lines[i + 1:i + 4]:
            m = DIAG_LOC.match(nxt)
            if m:
                loc = (m[1], int(m[2]), int(m[3]))
                break
        found.add((loc is None, loc or ("", 0, 0), ln.strip()))
    if found:
        no_loc, loc, head = min(found)
        return head if no_loc else f"{head} --> {loc[0]}:{loc[1]}:{loc[2]}"
    for ln in lines:
        if ln.startswith("error"):
            return ln.strip()
    return None


def first_failing_test(log_text: str):
    """The first failing test of the first failing test binary: libtest prints the failed names
    sorted under the last `failures:` header before `test result: FAILED`. If the binary died
    instead (stack overflow, abort), the crash line."""
    lines = log_text.splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("test result: FAILED"):
            j = i - 1
            while j >= 0 and lines[j].strip() != "failures:":
                j -= 1
            names = [lines[k].strip() for k in range(j + 1, i) if lines[k].strip()]
            if j >= 0 and names:
                return names[0]
            break
    for pat in (r"has overflowed its stack", r"fatal runtime error", r"process didn't exit successfully"):
        for ln in lines:
            if re.search(pat, ln):
                return ln.strip()
    for ln in lines:
        if ln.startswith("error"):
            return ln.strip()
    return None


GATE_SUMMARY = re.compile(r"^gate: cargo test exit=(\d+), cargo clippy exit=(\d+)$", re.M)
GATE_COUNT = re.compile(r"^gate: tests passed=(\d+) required=(\d+)$", re.M)


def classify_gate(r: Proc) -> dict:
    """gate / gate_reason / gate_detail from one run of the frozen gate.sh (stdout = the cargo test log,
    which gate.sh pipes through tee, plus its `gate:` lines; stderr = clippy's diagnostics).
    Reason = the first failing check in gate.sh's own order: cargo test (compile_tests when cargo says
    `error: could not compile`, else test), then clippy, then the test minimum (testcount)."""
    if r.timed_out:
        return {"gate": "reject", "gate_reason": "timeout",
                "gate_detail": f"gate killed at the {GATE_CAP_S} s wall-clock cap", "gate_checks": None}
    m, n = GATE_SUMMARY.search(r.out), GATE_COUNT.search(r.out)
    if not (m and n):
        raise HarnessError(f"gate.sh exited {r.rc} without its summary lines")
    test_rc, clippy_rc, passed, required = int(m[1]), int(m[2]), int(n[1]), int(n[2])
    ok = test_rc == 0 and clippy_rc == 0 and passed >= required
    if ok != (r.rc == 0):
        raise HarnessError(f"gate.sh exit {r.rc} disagrees with its summary lines")
    checks = {"test_rc": test_rc, "clippy_rc": clippy_rc, "tests_passed": passed, "tests_required": required}
    if ok:
        return {"gate": "accept", "gate_reason": None, "gate_detail": None, "gate_checks": checks}
    test_log = r.out[: m.start()]
    if test_rc != 0:
        if re.search(r"^error: could not compile", test_log, re.M):
            reason, detail = "compile_tests", first_diagnostic(test_log)
        else:
            reason, detail = "test", first_failing_test(test_log)
    elif clippy_rc != 0:
        reason, detail = "clippy", first_diagnostic(r.err)
    else:
        reason, detail = "testcount", f"tests passed={passed} required={required}"
    return {"gate": "reject", "gate_reason": reason, "gate_detail": clip(detail), "gate_checks": checks}


# ------------------------------------------------------------------ steps

class Ctx:
    def __init__(self, run_id: str):
        m = RUN_RE.match(run_id)
        if not m:
            raise SystemExit(f"usage: score_rust.py R-T<1|2|3>-<replicate>  (got {run_id!r})")
        self.run_id, self.task = run_id, m[1]
        self.src = RUNS / run_id
        self.work = SCRATCH / run_id
        self.pkg = self.work / "pkg"
        self.target = self.work / "target"
        self.mutdir = self.work / "mutants"
        self.logs = self.work / "logs"
        self.lib = self.pkg / "src" / "lib.rs"
        env = {k: v for k, v in os.environ.items()
               if not (k.startswith("CARGO_") and not k.startswith(("CARGO_HOME", "CARGO_TERM_")))
               and k not in ("RUSTFLAGS", "RUSTDOCFLAGS", "RUSTC", "RUSTDOC", "RUSTC_WRAPPER",
                             "RUSTC_WORKSPACE_WRAPPER", "RUSTC_BOOTSTRAP")}
        env["CARGO_TARGET_DIR"] = str(self.target)  # one target dir per artifact: incremental rebuilds
        env["CARGO_TERM_COLOR"] = "never"
        self.env = env
        self.timings: dict = {}


def frozen_hashes() -> dict:
    out = {}
    for ln in FROZEN_TXT.read_text().splitlines():
        m = re.match(r"^([0-9a-f]{64})  (\S+)$", ln)
        if m:
            out[m[2]] = m[1]
    return out


def check_frozen(ctx: Ctx) -> dict:
    fz = frozen_hashes()
    want = {
        ORACLE: fz["./oracle.py"], MUTATE: fz["./mutate.py"],
        PRIVATE / "vectors" / f"{ctx.task}.txt": fz[f"./vectors/{ctx.task}.txt"],
        GATE: fz["rust/gate.sh"],
        TEMPLATE / ctx.task / "Cargo.toml": fz[f"rust/{ctx.task}/Cargo.toml"],
        TEMPLATE / ctx.task / "src" / "main.rs": fz[f"rust/{ctx.task}/src/main.rs"],
    }
    bad = [str(p) for p, h in want.items() if sha256_file(p) != h]
    if bad:
        raise StopRun(3, f"differs from FROZEN.txt: {bad}")
    same = {f: sha256_file(ctx.src / f) == sha256_file(TEMPLATE / ctx.task / f) for f in ("Cargo.toml", "src/main.rs")}
    if not all(same.values()):
        raise StopRun(3, f"run changed a frozen file: {same}")
    rustc = subprocess.run(["rustc", "--version"], capture_output=True, text=True, check=True).stdout.strip()
    frozen_rust = next(ln.split(": ", 1)[1] for ln in FROZEN_TXT.read_text().splitlines() if ln.startswith("rust: "))
    if rustc != frozen_rust:
        raise StopRun(3, f"toolchain {rustc!r} is not the frozen {frozen_rust!r}")
    cargo = subprocess.run(["cargo", "--version"], capture_output=True, text=True, check=True).stdout.strip()
    clippy = subprocess.run(["cargo", "clippy", "--version"], capture_output=True, text=True, check=True).stdout.strip()
    return {
        "oracle_sha256": want[ORACLE], "mutate_sha256": want[MUTATE],
        "vectors_sha256": want[PRIVATE / "vectors" / f"{ctx.task}.txt"],
        "gate_sha256": want[GATE], "frozen_cargo_toml_and_main_rs_match": True,
        "run_gate_sh_matches_template": sha256_file(ctx.src / "gate.sh") == fz["rust/gate.sh"],
        "rustc": rustc, "cargo": cargo, "clippy": clippy,
    }


def prepare(ctx: Ctx) -> bytes:
    if ctx.work.exists():
        shutil.rmtree(ctx.work)
    ctx.work.mkdir(parents=True)
    root = ctx.src.resolve()
    shutil.copytree(ctx.src, ctx.pkg, symlinks=True,
                    ignore=lambda d, names: {"target"} & set(names) if Path(d).resolve() == root else set())
    orig = ctx.lib.read_bytes()
    if orig != (ctx.src / "src" / "lib.rs").read_bytes():
        raise HarnessError("scratch copy of src/lib.rs differs from the run's")
    (ctx.work / "orig").mkdir()
    (ctx.work / "orig" / "lib.rs").write_bytes(orig)
    meta = tomllib.loads((ctx.pkg / "Cargo.toml").read_text())
    name = meta["package"]["name"]
    if name != ctx.task.lower():
        raise HarnessError(f"package {name!r} does not match task {ctx.task}")
    bins = meta.get("bin", [])
    if len(bins) > 1:
        raise HarnessError("more than one [[bin]] target")
    ctx.bin = bins[0]["name"] if bins else name
    ctx.crate = name.replace("-", "_")
    return orig


def put_lib(ctx: Ctx, data: bytes) -> None:
    """Writes lib.rs with a fresh mtime (never a preserved one): cargo's freshness check compares
    source mtimes with the last build's start, so this is what forces the rebuild."""
    ctx.lib.write_bytes(data)
    os.utime(ctx.lib)
    if sha256_file(ctx.lib) != sha256_bytes(data):
        raise HarnessError("lib.rs swap did not take")


def build_release(ctx: Ctx, tag: str):
    """`cargo build --release` (-v only so the log shows rustc ran on src/lib.rs). Returns
    (built, build_detail, secs)."""
    binp = ctx.target / "release" / ctx.bin
    if binp.exists() or binp.is_symlink():
        binp.unlink()  # a binary present after the build was linked by this build
    r = run(["cargo", "build", "--release", "-v"], cwd=ctx.pkg, env=ctx.env, cap=BUILD_CAP_S,
            logbase=ctx.logs / f"{tag}.build")
    if r.timed_out:
        return False, f"cargo build --release killed at the {BUILD_CAP_S} s cap", r.secs
    if r.rc != 0:
        return False, clip(first_diagnostic(r.err) or f"cargo build --release exited {r.rc}"), r.secs
    if not binp.is_file():
        raise HarnessError(f"{tag}: build succeeded but {binp} is missing")
    lib_rustc = re.compile(r"Running `[^`]*--crate-name " + re.escape(ctx.crate) + r" [^`]*src/lib\.rs")
    if not lib_rustc.search(r.err):
        raise HarnessError(f"{tag}: cargo did not recompile src/lib.rs (stale artifact risk)")
    return True, None, r.secs


def run_oracle(ctx: Ctx, tag: str, prov: dict) -> tuple[dict, float]:
    binp = ctx.target / "release" / ctx.bin
    r = run(["python3", ORACLE, "--task", ctx.task, "--cmd", shlex.join([str(binp)])], cap=HARNESS_CAP_S,
            logbase=ctx.logs / f"{tag}.oracle")
    if r.timed_out or r.rc not in (0, 1):
        raise HarnessError(f"{tag}: oracle.py rc={r.rc} timed_out={r.timed_out}: {r.err[-500:]}")
    s = json.loads(r.out)
    if s["vectors_sha256"] != prov["vectors_sha256"] or s["task"] != ctx.task:
        raise HarnessError(f"{tag}: oracle ran on unexpected vectors")
    if (r.rc == 0) != (s["failed"] == 0 and s["extra_output_lines"] == 0):
        raise HarnessError(f"{tag}: oracle exit code disagrees with its summary")
    return s, r.secs


def run_gate(ctx: Ctx, tag: str) -> tuple[dict, float]:
    r = run(["bash", GATE, ctx.pkg], env=ctx.env, cap=GATE_CAP_S, logbase=ctx.logs / f"{tag}.gate")
    return classify_gate(r), r.secs


def run_mutate(ctx: Ctx) -> dict:
    r = run(["python3", MUTATE, "--lang", "rust", "--file", ctx.lib, "--out", ctx.mutdir, "--seed", SEED,
             "--max", MAX_MUTANTS], cap=HARNESS_CAP_S, logbase=ctx.logs / "mutate")
    if r.rc != 0 or r.timed_out:
        raise HarnessError(f"mutate.py rc={r.rc}: {r.err[-500:]}")
    return json.loads((ctx.mutdir / "index.json").read_text())


def run_m7(ctx: Ctx) -> tuple[dict, float]:
    env = dict(os.environ, TIKTOKEN_CACHE_DIR=str(TIKTOKEN_CACHE))
    r = run(["uv", "run", "--quiet", "--no-project", "--with", TIKTOKEN_PIN, "python3", M7_HELPER, ctx.pkg],
            cwd=SCORING, env=env, cap=HARNESS_CAP_S, logbase=ctx.logs / "m7")
    if r.rc != 0 or r.timed_out:
        raise HarnessError(f"M7 helper rc={r.rc}: {r.err[-500:]}")
    return json.loads(r.out), r.secs


# ------------------------------------------------------------------ main

def score(run_id: str) -> dict:
    t_start = time.monotonic()
    ctx = Ctx(run_id)
    if not (ctx.src / "Cargo.toml").is_file():
        raise SystemExit(f"no run dir {ctx.src}")
    prov = check_frozen(ctx)
    orig = prepare(ctx)
    artifact_sha = sha256_bytes(orig)
    timings: dict = {"mutants": {}}

    # M2 and the baseline gate, on the unmutated artifact in the scratch copy
    log(run_id, "baseline build")
    built, detail, b_s = build_release(ctx, "baseline")
    if not built:
        raise StopRun(4, f"unmutated artifact does not build: {detail}")
    m2_raw, o_s = run_oracle(ctx, "baseline", prov)
    m2 = {"pass": m2_raw["failed"] == 0, "failed": m2_raw["failed"], "total": m2_raw["total"],
          "by_class": m2_raw["failures_by_class"], "crashes": m2_raw["restarts"]}
    if m2_raw["failed"]:
        m2["first_failures"] = m2_raw["first_failures"]
    log(run_id, f"M2 failed={m2['failed']}/{m2['total']}; baseline gate")
    base_gate, g_s = run_gate(ctx, "baseline")
    timings["baseline"] = {"build_s": b_s, "oracle_s": o_s, "gate_s": g_s}
    if base_gate["gate"] != "accept":
        raise StopRun(4, f"unmutated artifact fails its gate: {base_gate}")

    # mutants (mutate.py reads the pristine scratch copy, before any swap)
    index = run_mutate(ctx)
    if index["source_sha256"] != artifact_sha or index["seed"] != SEED or index["max"] != MAX_MUTANTS:
        raise HarnessError("mutate.py index does not describe the scored artifact")
    mutants = []
    for row in index["mutants"]:
        mid = row["id"]
        meta = json.loads((ctx.mutdir / mid / "mutant.json").read_text())
        put_lib(ctx, (ctx.mutdir / mid / "lib.rs").read_bytes())
        e = {"id": mid, "operator": meta["operator"], "line": meta["line"], "change": meta["change"],
             "built": False, "oracle": None, "oracle_failed": None, "oracle_classes": None,
             "gate": None, "gate_reason": None, "gate_detail": None,
             "col": meta["col"], "before": meta["before"], "after": meta["after"],
             "build_detail": None, "oracle_crashes": None, "gate_checks": None}
        tm = {}
        built, detail, tm["build_s"] = build_release(ctx, mid)
        e["built"], e["build_detail"] = built, detail
        if built:
            o, tm["oracle_s"] = run_oracle(ctx, mid, prov)
            e["oracle"] = "pass" if o["failed"] == 0 else "fail"
            e["oracle_failed"], e["oracle_classes"], e["oracle_crashes"] = (
                o["failed"], o["failures_by_class"], o["restarts"])
            g, tm["gate_s"] = run_gate(ctx, mid)
            e.update(g)
        put_lib(ctx, orig)  # restore
        timings["mutants"][mid] = tm
        mutants.append(e)
        log(run_id, f"{mid} {e['operator']:<18} L{e['line']:<4} built={e['built']} oracle={e['oracle']}"
                    f"({e['oracle_failed']}) gate={e['gate']}/{e['gate_reason']}")

    # the restored artifact must score exactly as before (proves the restore and the rebuilds)
    built, detail, r_s = build_release(ctx, "recheck")
    recheck, ro_s = run_oracle(ctx, "recheck", prov) if built else (None, 0.0)
    if not built or recheck["failed"] != m2["failed"] or recheck["failures_by_class"] != m2["by_class"]:
        raise HarnessError("the restored artifact does not reproduce M2")
    if sha256_file(ctx.lib) != artifact_sha or sha256_file(ctx.src / "src" / "lib.rs") != artifact_sha:
        raise HarnessError("lib.rs changed during scoring")
    timings["recheck"] = {"build_s": r_s, "oracle_s": ro_s}

    m7, timings["m7_s"] = run_m7(ctx)

    built_m = [e for e in mutants if e["built"]]
    ofail = [e for e in built_m if e["oracle"] == "fail"]
    opass = [e for e in built_m if e["oracle"] == "pass"]

    def reasons(es):
        out = {}
        for e in es:
            if e["gate"] == "reject":
                out[e["gate_reason"]] = out.get(e["gate_reason"], 0) + 1
        return dict(sorted(out.items()))

    summary = {
        "generated": len(mutants),
        "not_built": len(mutants) - len(built_m),
        "m3": {"oracle_fail": len(ofail), "gate_killed": sum(e["gate"] == "reject" for e in ofail)},
        "m4": {"oracle_pass": len(opass), "gate_rejected": sum(e["gate"] == "reject" for e in opass)},
        "survivors": [e["id"] for e in ofail if e["gate"] == "accept"],
        "reject_reasons": {"m3": reasons(ofail), "m4": reasons(opass)},
    }
    timings["total_s"] = round(time.monotonic() - t_start, 3)
    return {
        "run": run_id, "arm": "R", "task": ctx.task,
        "artifact_sha256": artifact_sha,
        "m2": m2,
        "m9_escape_hatches": 0,
        "baseline_gate": base_gate["gate"],
        "baseline_gate_checks": base_gate["gate_checks"],
        "mutants": mutants,
        "summary": summary,
        "m7": m7,
        "provenance": {
            "scorer_sha256": sha256_file(Path(__file__)), "m7_helper_sha256": sha256_file(M7_HELPER),
            "mutate": {"seed": index["seed"], "max": index["max"], "tool_sha256": index["tool_sha256"],
                       "source_sha256": index["source_sha256"],
                       "candidates_by_operator": index["candidates_by_operator"]},
            "gate_cap_s": GATE_CAP_S, "build_cap_s": BUILD_CAP_S, "bin": ctx.bin,
            **prov,
        },
        "timings": timings,
    }


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    run_id = sys.argv[1]
    try:
        result = score(run_id)
    except StopRun as e:
        log(run_id, f"STOP: {e}")
        return e.code
    except HarnessError as e:
        log(run_id, f"HARNESS ERROR: {e}")
        return 5
    SCORES.mkdir(parents=True, exist_ok=True)
    out = SCORES / f"{run_id}.json"
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(out)
    s = result["summary"]
    log(run_id, f"wrote {out}: M2 pass={result['m2']['pass']} failed={result['m2']['failed']}; "
                f"generated={s['generated']} not_built={s['not_built']} M3={s['m3']} M4={s['m4']} "
                f"survivors={s['survivors']} M7={result['m7']['tokens']}/{result['m7']['tests_only_tokens']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
