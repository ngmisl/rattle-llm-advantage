#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["tiktoken==0.14.0"]
# ///
"""score_rattle.py [--assemble] RUN-ID: scores one Arm V (Rattle) run of E1, per scoring/CONTRACT.md.

  RUN-ID      V-T1-a ... V-T3-b, a run dir under $E1_EXP_DIR/runs/, which is only read and copied
  --assemble  skip the builds, gates and oracle runs; rebuild the JSON from scratch/RUN-ID/raw/

E1_EXP_DIR (required) is the work area (runs/, private/, template/, scratch/, scores/).

Writes $E1_EXP_DIR/scores/RUN-ID.json and RUN-ID.m7.rt. Works in $E1_EXP_DIR/scratch/RUN-ID/,
which it deletes and remakes (with the Bazel output bases of its two scratch run dirs), so a rerun
starts clean. The steps, all sequential:

  1. lib.orig/  a copy of the run's lib/ as scored; mutants/ from private/mutate.py (seed 20261221, max 25)
  2. two scratch run dirs made by template/rattle/prepare-run.sh (PREWARM=0), each with the run's lib/:
       u/  run id S-<tag>-u, `proved = False` on lib and driver: the unproved builds
       p/  run id S-<tag>-p, untouched: template/rattle/gate.sh, the frozen gate
  3. the gate on the unmutated artifact (it must accept, else the script stops with an error and writes no
     JSON); its verified driver -> the oracle (m2)
  4. one container in u/: the unproved build of the artifact and of every mutant, one after another on one
     Bazel server, each capped at 900 s; every driver it makes -> the oracle
  5. gate.sh on p/ for every built mutant, lib/src/lib.rt swapped in, capped at 900 s wall clock
  6. raw/ holds every log; the JSON is assembled from raw/ alone (--assemble redoes just that)

Every container start waits for one of SCORE_CONTAINER_SLOTS (default 1) host-wide slots, so scorers
running side by side never have more Rattle containers than that. Drivers run only under the oracle,
which sets RLIMIT_CORE = 1 byte, through a stub that execs them under prlimit --core=1:1 as well.
"""
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

EXP = Path(os.environ["E1_EXP_DIR"])
RUNS, PRIVATE, TEMPLATE = EXP / "runs", EXP / "private", EXP / "template" / "rattle"
SCRATCH, SCORES = EXP / "scratch", EXP / "scores"
IMAGE = os.environ.get("RATTLE_IMAGE", "localhost/rattle-toolchain:latest")
SEED, MAX_MUTANTS = 20261221, 25
CAP = 900  # s: the gate's wall-clock cap, and each unproved build's (CONTRACT.md, Timeouts)
# The protocol's escape hatches, as gate.sh looks for them in lib/ (plain substrings, comments count).
HATCHES = ["proved = False", "proved=False", "axioms", "#[partial]", "#![partial]", "unproved", "extern"]
STUB = ('#!/bin/sh\n# Runs driver.bin beside this file with RLIMIT_CORE = 1 byte (no core dump, no crash notice).\n'
        'exec prlimit --core=1:1 -- "$(dirname "$(readlink -f "$0")")/driver.bin" "$@"\n')


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tree_hashes(root):
    root = Path(root)
    return {str(p.relative_to(root)): sha256(p) for p in sorted(root.rglob("*")) if p.is_file()}


def host(argv):
    """Podman needs systemd-run here: rootless Podman fails under no_new_privs."""
    if "NoNewPrivs:\t1" in Path("/proc/self/status").read_text():
        return ["systemd-run", "--user", "--wait", "--collect", "-q", "-P", "--expand-environment=no", *argv]
    return argv


def load_mutate():
    sys.dont_write_bytecode = True  # importing must not leave a __pycache__ in private/
    spec = importlib.util.spec_from_file_location("e1_mutate", PRIVATE / "mutate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- containers

class ContainerSlot:
    """A host-wide semaphore of SCORE_CONTAINER_SLOTS flock'ed files: one slot per running container."""

    def __enter__(self):
        count = int(os.environ.get("SCORE_CONTAINER_SLOTS", "1"))
        folder = SCRATCH / ".slots"
        folder.mkdir(parents=True, exist_ok=True)
        while True:
            for i in range(count):
                fd = os.open(folder / f"slot-{i}", os.O_CREAT | os.O_RDWR, 0o644)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    os.close(fd)
                    continue
                self.fd = fd
                return self
            time.sleep(2)

    def __exit__(self, *exc):
        fcntl.flock(self.fd, fcntl.LOCK_UN)
        os.close(self.fd)


def stop_container(run_id):
    subprocess.run([str(TEMPLATE / "stop-run.sh"), run_id], check=True, capture_output=True)


def run_container(argv, cap, out_path, run_id, cwd=None):
    """Runs a command that starts the container rattle-RUN_ID (./rattle, gate.sh), output to out_path.
    Returns (exit code, or None if it hit `cap` seconds, wall seconds). Killing the command leaves its
    container running, so a timeout or an interrupt also removes the container."""
    with open(out_path, "wb") as out, ContainerSlot():
        start = time.monotonic()  # the cap and the wall time leave out the wait for a slot
        proc = subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=cwd,
                                start_new_session=True)
        try:
            code = proc.wait(timeout=cap)
        except subprocess.TimeoutExpired:
            kill_container(proc, run_id)
            code = None
        except BaseException:
            kill_container(proc, run_id)
            raise
    return code, round(time.monotonic() - start, 1)


def kill_container(proc, run_id):
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()
    stop_container(run_id)


def clean_output_bases(tag):
    """Deletes the Bazel output bases of this run's scratch ids in both cache volumes."""
    paths = [f"/c/bazel-runs/{tag}-u", f"/c/bazel-runs/{tag}-p", f"/g/gate/{tag}-u", f"/g/gate/{tag}-p"]
    with ContainerSlot():
        subprocess.run(host(["podman", "run", "--rm", "--name", f"rattle-{tag}-clean", "-v", "rattle-cache:/c",
                             "-v", "rattle-gate-cache:/g", IMAGE, "rm", "-rf", *paths]), check=True,
                       capture_output=True)


# ---------------------------------------------------------------- oracle

def run_oracle(task, stub, out_path):
    proc = subprocess.run(["python3", str(PRIVATE / "oracle.py"), "--task", task, "--cmd", shlex.quote(str(stub))],
                          capture_output=True, text=True)
    if proc.returncode not in (0, 1):
        raise SystemExit(f"oracle failed on {stub} (exit {proc.returncode}): {proc.stderr[-500:]}")
    Path(out_path).write_text(proc.stdout)
    return json.loads(proc.stdout)


def install_driver(binary, folder):
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(binary, folder / "driver.bin")
    os.chmod(folder / "driver.bin", 0o555)
    (folder / "driver").write_text(STUB)
    os.chmod(folder / "driver", 0o755)
    return folder / "driver"


# ---------------------------------------------------------------- the build logs

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
HAS_GOALS = re.compile(r"`(.+)` has goals that its tactic doesn't prove")
LOCATION = re.compile(r"\s*--> (\S+):(\d+):(\d+)\s*$")
GOAL = re.compile(r"    goal (\S+), line (\d+) : (.*)$")

# Open goals that come from a contract obligation of the function (CONTRACT.md: proof_contract).
CONTRACT_GOAL = re.compile(r"""
    returns(-.+)?                                                   # its `ensures` (returns, returns-clause-X, returns-in-ARM)
  | (.+-)?requires(-.+)?                                            # a `requires` that a call owes
  | (overflow_[a-z]+|nonzero_[a-z]+|not_nan_[a-z]+|cast|in_bounds)-.+   # an operator, cast or index of #[total] code
  | .+-(ends|allowed)(-\d+)?                                        # #[total]: a call ends, its effects are allowed
  | loop-.+-(smaller|finite|bounded)(-\d+)?                         # #[total]: a loop's measure
  | unreachable(-.+)?                                               # #[total]: an unreachable point is not reached
""", re.X)
CLAIM_GOAL = re.compile(r"prove(-.+)?")             # a `prove!` claim in a body: structural, as CONTRACT.md says
TACTIC_VERDICT = re.compile(r"does not follow|found no proof|not yet determined")


def diagnostics(text):
    """Rattle's diagnostics in a Bazel log, in a canonical order (by location): each `error: MESSAGE`
    line, its `--> PATH:LINE:COL`, and for "`F` has goals that its tactic doesn't prove" its goal lines."""
    found, current = [], None
    for raw in text.splitlines():
        line = ANSI.sub("", raw)
        if line.startswith("error: "):
            message = line[len("error: "):].strip()
            has_goals = HAS_GOALS.fullmatch(message)
            current = {"message": message, "path": "", "line": 0, "col": 0,
                       "function": has_goals.group(1) if has_goals else None, "goals": []}
            found.append(current)
            continue
        if current is None:
            continue
        where = LOCATION.match(line)
        if where and not current["path"]:
            current["path"], current["line"], current["col"] = where.group(1), int(where.group(2)), int(where.group(3))
            continue
        goal = GOAL.match(line)
        if goal and current["function"] is not None:
            current["goals"].append({"name": goal.group(1), "line": int(goal.group(2)), "text": line.strip()})
            continue
        if line.startswith(("found ", "INFO:", "ERROR:", "Target ", "Use --", "gate-build:")):
            current = None
    return sorted(found, key=lambda d: (d["path"] or "~", d["line"], d["col"], d["message"]))


def classify(text):
    """(gate_reason, gate_detail, failures) for a proved build that failed. The rule is in README-rattle.md."""
    contract, structural, undecided, failures = [], [], [], []
    for d in diagnostics(text):
        if d["function"] is not None:
            for goal in d["goals"]:
                item = f"{d['function']}: {goal['text']}"
                failures.append(f"{d['function']}: goal {goal['name']}")
                if CONTRACT_GOAL.fullmatch(goal["name"]):
                    contract.append(item)
                elif CLAIM_GOAL.fullmatch(goal["name"]):
                    structural.append(item)
                else:
                    undecided.append(item)
            if not d["goals"]:
                undecided.append(f"{d['path']}:{d['line']}:{d['col']}: error: {d['message']}")
                failures.append(undecided[-1][:160])
        else:
            item = f"{d['path']}:{d['line']}:{d['col']}: error: {d['message']}"
            failures.append(item[:160])
            in_proof = re.match(r"(lib/)?(proofs|specs)/", d["path"]) is not None
            (structural if in_proof and not TACTIC_VERDICT.search(d["message"]) else undecided).append(item)
    if contract:
        return "proof_contract", contract[0][:200], failures
    if undecided or not structural:
        first = undecided[0] if undecided else "no Rattle diagnostic in the build log"
        return "proof_unclassified", first[:200], failures
    return "proof_structural", structural[0][:200], failures


def first_failure_line(text):
    """For an unproved build that failed: its first diagnostic, else its first Bazel ERROR line."""
    found = diagnostics(text)
    if found:
        d = found[0]
        return f"{d['path']}:{d['line']}:{d['col']}: error: {d['message']}"[:200]
    for line in text.splitlines():
        if line.startswith("ERROR:") and "Build did NOT complete" not in line:
            return ANSI.sub("", line)[:200]
    return "no error line in the build log"


# ---------------------------------------------------------------- M7

def strip_bodies(src, mutate):
    """lib.rt with the body of every executable fn replaced by {}: signatures, attributes and clauses
    stay. A fn marked `ghost` keeps its body. Bodies are found by mutate.py's own lexer."""
    toks = mutate.lex(src)
    spans = []
    for i, tok in enumerate(toks):
        if tok.kind != "ident" or tok.text != "fn":
            continue
        body = mutate.fn_body(toks, i)
        if body is None:
            continue
        j, ghost = mutate.prev_code(toks, i), False
        while j >= 0 and toks[j].kind == "ident" and toks[j].text in ("pub", "const", "unsafe", "async", "ghost",
                                                                       "crate", "super", "self", "in", "extern"):
            ghost |= toks[j].text == "ghost"
            j = mutate.prev_code(toks, j)
        if not ghost:
            spans.append((toks[body[1]].start, toks[body[2]].end, toks[mutate.next_code(toks, i)].text))
    outer = []
    for start, end, name in sorted(spans):
        if not outer or start >= outer[-1][1]:
            outer.append((start, end, name))
    for start, end, _ in reversed(outer):
        src = src[:start] + "{}" + src[end:]
    return src, [name for _, _, name in outer]


def m7(lib, stripped):
    import tiktoken
    encoding = tiktoken.get_encoding("o200k_base")
    texts = {"lib/src/lib.rt": stripped}
    for path in sorted((lib / "specs").rglob("*")):
        if path.is_file():
            texts[f"lib/{path.relative_to(lib)}"] = path.read_text()
    texts["lib/BUILD.bazel"] = (lib / "BUILD.bazel").read_text()
    per_file = {name: len(encoding.encode_ordinary(text)) for name, text in texts.items()}
    return {"tokens": sum(per_file.values()), "files": list(per_file), "tests_only_tokens": None,
            "per_file": per_file, "encoding": "o200k_base", "tiktoken": tiktoken.__version__}


def escape_hatches(lib):
    found = []
    for path in sorted(lib.rglob("*")):
        if path.is_file():
            for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
                found += [f"lib/{path.relative_to(lib)}:{number}: {needle}" for needle in HATCHES if needle in line]
    return found


# ---------------------------------------------------------------- one run

def parse_run(run):
    match = re.fullmatch(r"V-(T[123])-([a-z])", run)
    if not match:
        raise SystemExit(f"score_rattle: {run!r} is not an Arm V run id (V-T1-a ... V-T3-b)")
    return match.group(1), f"S-V{match.group(1)}{match.group(2)}"


def set_unproved(build_file, name):
    text = build_file.read_text()
    new, count = re.subn(r'(\n([ \t]*)name\s*=\s*"' + re.escape(name) + r'",[ \t]*\n)', r"\1\2proved = False,\n", text)
    if count != 1:
        raise SystemExit(f"score_rattle: can't set proved = False in {build_file} (name {name!r} found {count} times)")
    build_file.write_text(new)


UNPROVED_SCRIPT = r"""#!/bin/bash
# In the container, in /work: the unproved build of each variant in .score/ids, one Bazel server for all.
set -u
cd /work
: > .score/results
for id in $(cat .score/ids); do
  cp ".score/src/$id.rt" lib/src/lib.rt
  start=$(date +%s)
  timeout --kill-after=10 CAP bazel build //driver:driver > ".score/log/$id.log" 2>&1
  rc=$?
  if [ "$rc" -eq 0 ]; then
    file=$(bazel cquery --output=files //driver:driver 2>/dev/null | head -n 1)
    cp -L "$file" ".score/bin/$id.bin" || rc=250
  elif [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
    timeout 120 bazel shutdown > /dev/null 2>&1
  fi
  echo "$id $rc $(( $(date +%s) - start ))" >> .score/results
done
cp .score/src/base.rt lib/src/lib.rt
""".replace("CAP", str(CAP))


def score(run):
    task, tag = parse_run(run)
    run_dir, work = RUNS / run, SCRATCH / run
    raw, drivers = work / "raw", work / "drivers"
    timings, t0 = {}, time.monotonic()
    if not (run_dir / "lib" / "src" / "lib.rt").is_file():
        raise SystemExit(f"score_rattle: {run_dir}/lib/src/lib.rt is missing")
    coredumps_before = count_coredumps()

    # 1. a clean slate, the artifact as scored, and its mutants
    for suffix in ("u", "p"):
        stop_container(f"{tag}-{suffix}")
    shutil.rmtree(work, ignore_errors=True)
    clean_output_bases(tag)
    raw.mkdir(parents=True)
    shutil.copytree(run_dir / "lib", work / "lib.orig", symlinks=True)
    hashes = tree_hashes(work / "lib.orig")
    if hashes != tree_hashes(run_dir / "lib"):
        raise SystemExit("score_rattle: the copy of lib/ differs from the run's")
    subprocess.run(["python3", str(PRIVATE / "mutate.py"), "--lang", "rattle", "--file",
                    str(work / "lib.orig" / "src" / "lib.rt"), "--out", str(work / "mutants"), "--seed", str(SEED),
                    "--max", str(MAX_MUTANTS)], check=True, capture_output=True)
    ids = [m["id"] for m in json.loads((work / "mutants" / "index.json").read_text())["mutants"]]

    # 2. the two scratch run dirs
    for suffix in ("u", "p"):
        dest = work / suffix
        subprocess.run([str(TEMPLATE / "prepare-run.sh"), f"{tag}-{suffix}", task, str(dest)], check=True,
                       capture_output=True, env=dict(os.environ, PREWARM="0"))
        shutil.rmtree(dest / "lib")
        shutil.copytree(work / "lib.orig", dest / "lib", symlinks=True)
    crate = "t" + task[1]
    set_unproved(work / "u" / "lib" / "BUILD.bazel", crate)
    set_unproved(work / "u" / "driver" / "BUILD.bazel", "driver")

    # 3. the gate on the unmutated artifact, and the oracle on its verified driver (m2)
    log(f"{run}: baseline gate")
    code = gate(work / "p", tag, raw, "base", timings)
    if code != 0:
        raise SystemExit(f"score_rattle: the gate does not accept the unmutated {run} (exit {code}); see {raw}/gate-base.out")
    verified = install_driver(work / "p" / ".gate" / "driver.bin", drivers / "verified")
    run_oracle(task, verified, raw / "oracle-verified.json")

    # 4. the unproved builds, in one container, and the oracle on each driver they make
    score_dir = work / "u" / ".score"
    for sub in ("src", "log", "bin"):
        (score_dir / sub).mkdir(parents=True)
    shutil.copyfile(work / "lib.orig" / "src" / "lib.rt", score_dir / "src" / "base.rt")
    for mid in ids:
        shutil.copyfile(work / "mutants" / mid / "lib.rt", score_dir / "src" / f"{mid}.rt")
    (score_dir / "ids").write_text("\n".join(["base", *ids]) + "\n")
    (score_dir / "build.sh").write_text(UNPROVED_SCRIPT)
    log(f"{run}: unproved builds of the artifact and {len(ids)} mutants")
    code, wall = run_container([str(work / "u" / "rattle"), "bash", "/work/.score/build.sh"],
                               CAP * (len(ids) + 1) + 300, raw / "unproved-container.out", f"{tag}-u")
    timings["unproved_builds_s"] = wall
    if code != 0:
        raise SystemExit(f"score_rattle: the unproved-build container exited {code}; see {raw}/unproved-container.out")
    shutil.copyfile(score_dir / "results", raw / "unproved-results.txt")
    for variant in ["base", *ids]:
        shutil.copyfile(score_dir / "log" / f"{variant}.log", raw / f"unproved-{variant}.log")
        binary = score_dir / "bin" / f"{variant}.bin"
        if binary.is_file():
            run_oracle(task, install_driver(binary, drivers / variant), raw / f"oracle-{variant}.json")

    # 5. the gate on every built mutant
    built = [mid for mid in ids if (score_dir / "bin" / f"{mid}.bin").is_file()]
    for mid in built:
        shutil.copyfile(work / "mutants" / mid / "lib.rt", work / "p" / "lib" / "src" / "lib.rt")
        log(f"{run}: gate {mid}")
        gate(work / "p", tag, raw, mid, timings)
    shutil.copyfile(work / "lib.orig" / "src" / "lib.rt", work / "p" / "lib" / "src" / "lib.rt")

    timings["total_s"] = round(time.monotonic() - t0, 1)
    timings["coredumpctl_entries_before_after"] = [coredumps_before, count_coredumps()]
    (raw / "timings.json").write_text(json.dumps(timings, indent=2) + "\n")
    return assemble(run)


def gate(run_dir, tag, raw, label, timings):
    """gate.sh on the scratch run dir p/, capped at CAP s; its output and build log go to raw/."""
    log_file = run_dir / ".gate" / "build.log"
    for attempt in (1, 2):
        log_file.unlink(missing_ok=True)  # a static refusal writes none: never read the last gate's
        code, wall = run_container([str(TEMPLATE / "gate.sh"), str(run_dir)], CAP, raw / f"gate-{label}.out",
                                   f"{tag}-p")
        if code == 4:
            stop_container(f"{tag}-p")  # a container of ours left by an interrupted gate
            continue
        # A failed build with no diagnostic of Rattle's is the box's (podman, disk), not the mutant's: retry once.
        if code == 3 and attempt == 1 and not diagnostics(log_file.read_text() if log_file.is_file() else ""):
            log(f"WARNING: gate {label} failed with no Rattle diagnostic; retrying once")
            continue
        break
    if code in (2, 4):
        raise SystemExit(f"score_rattle: gate.sh exited {code} on {label}; see {raw}/gate-{label}.out")
    if log_file.is_file():
        shutil.copyfile(log_file, raw / f"gate-{label}.build.log")
    (raw / f"gate-{label}.json").write_text(json.dumps({"exit": code, "cap_s": CAP}) + "\n")
    timings.setdefault("gate_s", {})[label] = wall
    return code


def count_coredumps():
    proc = subprocess.run(["coredumpctl", "list", "--no-pager", "--no-legend"], capture_output=True, text=True)
    return len(proc.stdout.splitlines())


# ---------------------------------------------------------------- the JSON, from raw/ alone

def oracle_summary(result):
    return {"pass": result["failed"] == 0, "failed": result["failed"], "total": result["total"],
            "by_class": result["failures_by_class"], "crashes": result["restarts"]}


def gate_result(raw, label):
    """(gate, gate_reason, gate_detail, failures) from gate.sh's exit code, output and build log."""
    code = json.loads((raw / f"gate-{label}.json").read_text())["exit"]
    if code == 0:
        return "accept", None, None, []
    if code is None:
        return "reject", "timeout", f"gate.sh hit the {CAP} s wall-clock cap", []
    if code == 1:
        lines = (raw / f"gate-{label}.out").read_text().splitlines()
        problems = [line.strip() for line in lines if line.startswith("  ") and not line.startswith("    ")]
        return "reject", "static", (problems[0] if problems else "refused by the static checks")[:200], problems
    reason, detail, failures = classify((raw / f"gate-{label}.build.log").read_text())
    return "reject", reason, detail, failures


def assemble(run):
    task, _ = parse_run(run)
    work = SCRATCH / run
    raw, lib = work / "raw", work / "lib.orig"
    index = json.loads((work / "mutants" / "index.json").read_text())
    results = {}
    for line in (raw / "unproved-results.txt").read_text().splitlines():
        variant, code, _ = line.split()
        results[variant] = int(code)

    if gate_result(raw, "base")[0] != "accept":
        raise SystemExit(f"score_rattle: the baseline gate of {run} did not accept")
    verified = json.loads((raw / "oracle-verified.json").read_text())
    unproved_base = json.loads((raw / "oracle-base.json").read_text()) if results.get("base") == 0 else None

    mutants = []
    for entry in index["mutants"]:
        mid = entry["id"]
        record = {k: entry[k] for k in ("id", "operator", "line", "change")}
        code = results[mid]
        if code != 0:
            why = ("timeout: the unproved build hit the 900 s cap" if code in (124, 137) else
                   f"unproved build exit {code}: " + first_failure_line((raw / f"unproved-{mid}.log").read_text()))
            record.update(built=False, not_built_reason=why[:200], oracle=None, oracle_failed=None,
                          oracle_classes=None, oracle_crashes=None, gate=None, gate_reason=None, gate_detail=None,
                          gate_failures=None)
        else:
            result = json.loads((raw / f"oracle-{mid}.json").read_text())
            verdict, reason, detail, failures = gate_result(raw, mid)
            record.update(built=True, oracle="pass" if result["failed"] == 0 else "fail",
                          oracle_failed=result["failed"], oracle_classes=result["failures_by_class"],
                          oracle_crashes=result["restarts"], gate=verdict, gate_reason=reason, gate_detail=detail,
                          gate_failures=failures)
        mutants.append(record)

    built = [m for m in mutants if m["built"]]
    failing = [m for m in built if m["oracle"] == "fail"]
    passing = [m for m in built if m["oracle"] == "pass"]

    def by_reason(group):
        counts = {}
        for m in group:
            if m["gate"] == "reject":
                counts[m["gate_reason"]] = counts.get(m["gate_reason"], 0) + 1
        return dict(sorted(counts.items()))

    summary = {
        "generated": len(mutants),
        "not_built": len(mutants) - len(built),
        "m3": {"oracle_fail": len(failing), "gate_killed": sum(m["gate"] == "reject" for m in failing)},
        "m4": {"oracle_pass": len(passing), "gate_rejected": sum(m["gate"] == "reject" for m in passing)},
        "survivors": [m["id"] for m in failing if m["gate"] == "accept"],
        "m3_kills_by_reason": by_reason(failing),
        "m4_rejections_by_reason": by_reason(passing),
    }

    mutate = load_mutate()
    source = (lib / "src" / "lib.rt").read_text()
    stripped, stripped_fns = strip_bodies(source, mutate)
    (SCORES / f"{run}.m7.rt").write_text(stripped)
    m7_result = m7(lib, stripped)
    m7_result["stripped_fns"] = stripped_fns
    m7_result["stripped_file"] = f"scores/{run}.m7.rt"
    hatches = escape_hatches(lib)

    document = {
        "run": run, "arm": "V", "task": task,
        "artifact_sha256": sha256(lib / "src" / "lib.rt"),
        "lib_sha256": tree_hashes(lib),
        "baseline_gate": "accept",
        "m2": oracle_summary(verified),
        "m2_driver": "the verified driver of the baseline gate (p/.gate/driver.bin)",
        "baseline_unproved_oracle": oracle_summary(unproved_base) if unproved_base else None,
        "m9_escape_hatches": len(hatches),
        "m9_lines": hatches,
        "mutation": {k: index[k] for k in ("seed", "max", "source_sha256", "tool_sha256", "candidates_by_operator")},
        "mutants": mutants,
        "summary": summary,
        "m7": m7_result,
    }
    timings_file = raw / "timings.json"
    if timings_file.is_file():
        document["timings"] = json.loads(timings_file.read_text())
    SCORES.mkdir(exist_ok=True)
    (SCORES / f"{run}.json").write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
    log(f"{run}: wrote {SCORES / (run + '.json')}: generated {summary['generated']}, not built "
        f"{summary['not_built']}, M3 {summary['m3']}, M4 {summary['m4']}, survivors {summary['survivors']}, "
        f"M7 {m7_result['tokens']}, M2 pass {document['m2']['pass']} ({document['m2']['failed']} failed)")
    return document


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1 or set(argv) - {*args, "--assemble"}:
        print(__doc__.split("\n\n")[0], file=sys.stderr)
        return 2
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    if "--assemble" in argv:
        assemble(args[0])
    else:
        score(args[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
