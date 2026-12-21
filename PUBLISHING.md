# How this bundle was made from the experiment's working files

Everything here was copied from the experiment record, the work area, and the in-house Rattle
documents the coders were allowed to read. Most files are byte-identical to the files that were used.
The only changes are the ones listed below: path and name substitutions, one section removed, two keys
dropped, and the three code diffs. Nothing was reworded.

## Where each part comes from

| bundle path | source | how |
|---|---|---|
| `README.md` | experiment record `REPORT.md` (final) | byte-identical |
| `PROTOCOL.md`, `specs/`, `results/FROZEN.txt`, `results/DEVIATIONS.md`, `results/FRESH-CACHE.md` | experiment record | byte-identical |
| `results/fresh-cache/` | evidence for `results/FRESH-CACHE.md`: the cold-cache gate reruns in the work area `scratch/coldgate/` | `coldgate.log` and the six `<run>.gate.out` copied; each `<run>/.gate/build.log` renamed to `<run>.build.log`. Byte-identical, except R3 in the six `.gate.out` files |
| `LICENSE` | `LICENSE` of the sibling `rattle-toolchain` repo (MITNC-1.0) | byte-identical |
| `harness/` | work area `template/` | byte-identical |
| `oracle/` | work area `private/` | byte-identical, minus `__pycache__/` and `vectors/T1.txt`, `T2.txt`, `T3.txt` (see below) |
| `scoring/` | work area `scoring/` plus `scratch/check_mutant_locations.py` | byte-identical, except `cost.py`, `score_rust.py`, `score_rattle.py` (code diffs below) and two docs (substitutions below); `.tiktoken-cache/` and `__pycache__/` left out |
| `scores/` | work area `scores/` | `R-*.json`, `V-*.json`, `V-*.m7.rt` byte-identical; `cost.json` and `cost.md` changed as listed below |
| `runs/<run-id>/` | work area `runs/<run-id>/` | byte-identical. R runs: `SPEC.md Cargo.toml Cargo.lock src/ tests/ gate.sh`. V runs: `SPEC.md MODULE.bazel .bazelrc .bazelversion lib/ driver/`. Build output (`target/`, `bazel-*`, `.gate/`, `out/`, `MODULE.bazel.lock`) and the harness copies inside V runs (`rattle`, `copy-driver`, `.gitignore`, which are the same as `harness/rattle/`) are left out |
| `reports/` | final messages of every coder, reviewer and scorer agent | byte-identical, except the substitutions below |
| `coder-context/` | the three in-house documents every Rattle (V) coder brief allowed (deviation D2), the versions the coders read | see "Coder context" below |

In the work area, the hidden oracle lived in `private/` and the templates in `template/`. In this
bundle they are `oracle/` and `harness/`. The reports and scripts still use the old names.

## Test vectors

`oracle/vectors/` holds only `MANIFEST.json`. `T1.txt`, `T2.txt` and `T3.txt` (5.3 MB) are generated
deterministically:

    cd oracle && python3 gen_vectors.py      # writes vectors/T1.txt T2.txt T3.txt and MANIFEST.json

I checked this before publishing. I regenerated the vectors into a temporary copy of `oracle/`.
All three `.txt` files matched the SHA-256 in `MANIFEST.json` and in `results/FROZEN.txt`
(T1 `a6a65313…`, T2 `fbc00837…`, T3 `eb21e238…`), and they were byte-identical to the copies that
were used for scoring. The regenerated `MANIFEST.json` was byte-identical to the one in this bundle.
With those regenerated vectors in place, every line of `results/FROZEN.txt` verifies against this
bundle (54 of 54 OK), and `python3 oracle/selftest.py` prints `SELFTEST OK`.

## Text substitutions

All substitutions are mechanical. Each rule was applied in the order below, to the files listed with
it. Some hidden values are shown here as placeholders. `$HOME` is the publisher's home directory.
`<hub>` is the name of the private workspace directory that holds the Rattle playbook, and
`<harness-dotdir>` is the agent harness's dot-directory. Each rule's replacement is the text that
now appears in the files.

| rule | replaced | with | applied in (count) |
|---|---|---|---|
| R1 | `$HOME/<harness-dotdir>/agent/sessions/-Work-<hub>/<session id>` (the session-log directory, absolute) | `<sessions-dir>` | `scores/cost.md` (1) |
| R2 | `~/<harness-dotdir>/agent/sessions/-Work-<hub>/<session id>` (the same directory, `~`-relative) | `<sessions-dir>` | `reports/ScoreCost.md` (1), `scoring/README-cost.md` (1) |
| R3 | `$HOME/Work/rattle-exp/` (the work area, absolute) | `./` | `reports/CoderVT1a.md` (2), `CoderVT1b.md` (2), `CoderVT2a.md` (3), `CoderVT2b.md` (3), `CoderVT3a.md` (3), `CoderVT3b.md` (3), `ReviewVT2b.md` (2); `results/fresh-cache/V-T1-a.gate.out`, `V-T1-b.gate.out`, `V-T2-a.gate.out`, `V-T2-b.gate.out`, `V-T3-a.gate.out`, `V-T3-b.gate.out` (3 each) |
| R4 | `~/Work/<hub>/rattle/` | `<rattle-playbook>/` | `reports/ScoreCost.md` (1), `scores/cost.json` (7), `scoring/CONTRACT.md` (1) |
| R5 | `<hub>/rattle/` (no leading `~/Work/`) | `<rattle-playbook>/` | `reports/ScoreCost.md` (1), `scoring/README-cost.md` (2) |
| R6 | `~/Work/<hub>/rattle` at the end of a path (no trailing `/`) | `<rattle-playbook>` | `scores/cost.json` (1) |

The brief also allowed absolute `private/` → `oracle/`, `template/` → `harness/`, and the bare home
directory → `~`. None of those occurred after R1-R6. Paths in the form `~/Work/rattle-exp/...`, and
the relative `private/` and `template/`, were not changed. They name the work-area layout and are
not identifying.

In the reports, R3 turns paths into `./runs/<run-id>/...`, which are correct relative to this bundle's
root. For gate-run paths such as `./runs/V-T1-a/.gate/build.log`, the `.gate/` directory itself is
not published. In `results/fresh-cache/*.gate.out`, R3 gives `./scratch/coldgate/<run>/...`, which
is a work-area path. The build log it names is published as
`results/fresh-cache/<run>.build.log`. The rest of `scratch/` is not published.

R5 also hits `scoring/README-cost.md` line 46, a `grep -cE` example that documents the leak scan's
fixed pattern. That line is now documentation only. The actual pattern is a required argument of
`cost.py` (see below).

## Coder context

The V coder briefs allowed three in-house sources (deviation D2 in `results/DEVIATIONS.md`). These
are the versions the coders read. All nine source files are byte-identical to the private workspace
repo's freeze commit of 2026-12-21 16:12:07 CET, before the first coder started at 16:14:57 CET, and
none of them has changed since. The only differences are the five substitutions C1-C4 below. They are
not covered by `results/FROZEN.txt`.

| bundle path | source (inside `<rattle-playbook>/`) | how |
|---|---|---|
| `coder-context/PLAYBOOK.md` | `PLAYBOOK.md` | substitutions C1-C4 below |
| `coder-context/reference/upstream-brief.md` | `reference/upstream-brief.md` | byte-identical |
| `coder-context/lab/max/` | `lab/max/` | byte-identical sources only: `.bazelrc`, `.bazelversion`, `BUILD.bazel`, `MODULE.bazel`, `src/lib.rt`, `specs/Lib.antt`, `proofs/Lib.antt`. `MODULE.bazel.lock` and the `bazel-*` output links are left out |

These substitutions were applied to `coder-context/PLAYBOOK.md` only. Placeholders are as defined
under "Text substitutions" above. C3 and C4 are case-insensitive.

| rule | replaced | with | where |
|---|---|---|---|
| C1 | `~/Work/<hub>/rattle/` | `<rattle-playbook>/` | line 24 (1) |
| C2 | `$HOME` expanded to an absolute path, in measured output (`` printed `pid=$ x=$HOME` ``) | `<home>` | line 111 (1) |
| C3 | the private workspace name (any case) | `<hub>` | line 355 (1), in prose: "edit these public repos from `<hub>`" |
| C4 | the name of the private knowledge database (any case) | `<knowledge-db>` | lines 401 and 414 (1 each), in prose |

The source `PLAYBOOK.md` had SHA-256 `32d4002cdf421a013a77145cf88ed0a608236d0458d3c8b1da70d245f07d278b`
when it was copied. The published copy has
`c14c1976402c89e5a70ff0a27054d81976d08896e874bb3095bd592a3f0676b3`. No other line differs.

## Removed content (removal, not rewording)

- `scores/cost.json`: the top-level keys `setup` and `sessions_dir` were removed. `setup` was the cost
  of unrelated session work: harness building, docs, the advisor, the main session and scoring.
  `sessions_dir` was a host path. The rest was re-serialised exactly as `cost.py` writes it
  (`json.dumps(…, indent=1, ensure_ascii=False) + "\n"`). Before dropping the keys, I checked that
  re-serialising the original reproduced it byte for byte. R4 and R6 were then applied.
- `scores/cost.md`: lines 138-166 were removed. That is the blank separator line and the whole section
  `## Setup cost (not experiment cost)` through the end of the file, the same data as the dropped
  `setup` key. Lines 1-137 are unchanged, except R1 on line 3.

## Code changes

Only `cost.py`, `score_rust.py` and `score_rattle.py` were changed. Each hard-coded host path became a
required CLI argument (`cost.py`) or a required environment variable (`score_*.py`) with no default.
The docstrings that named those paths were updated to match. Nothing else changed.
`m7_rust.py`, `check_mutants_rust.py` and `check_mutant_locations.py` are byte-identical. They still
assume the work area at `~/Work/rattle-exp`.

SHA-256 of the scripts as they were used, and as published:

| file | as used | as published |
|---|---|---|
| `scoring/cost.py` | `8d7733c21387480c68d63f93b554294cfc47932009c9d943edab51dd83a28d97` | `f51acae958deb5e153ba99c4b1977c552c4ffa7d133a8528b7522dde37430992` |
| `scoring/score_rust.py` | `fb94dfd4c451e1859f22ae607d80ba681d9e82d24a9cb816379b401b176dfedb` (= `scorer_sha256` in `scores/R-*.json`) | `0cedcb67cfb273405f144719ae3d3f207908c6d0e0e5a7570cd38a677aab02ce` |
| `scoring/score_rattle.py` | `a61d29c798feed600ff02d4b8c60e5a2bcd618255419e84e32c3f994c38a41dc` | `c7163e33b0282ec05fe993178a9ddaad92901ee736a6fb89ce0200602986108e` |

`m7_helper_sha256` in `scores/R-*.json` (`7d3a0c02…`) matches the published `scoring/m7_rust.py`.

Checks of the changes:

- `cost.py`: on the same session logs, the original script and the published script were run with
  the experiment's values (`--record-pattern '<hub>/rattle/experiments'`,
  `--sessions-pattern '\.<harness-dotdir>/agent/sessions'`). They wrote byte-identical `cost.json`
  and `cost.md`. The appended entries keep their original position and rule names.
- `score_rust.py`, `score_rattle.py`: with `E1_EXP_DIR` and `E1_FROZEN_TXT` set to the old
  locations, every path constant equals its old value.

In the diff below, removed (`-`) lines that held a hidden value show the same placeholders as the
table above. Those lines are therefore not byte-exact. The SHA-256 values above identify the
original files.

```diff
--- a/scoring/cost.py
+++ b/scoring/cost.py
@@ -1,8 +1,12 @@
 #!/usr/bin/env python3
 """M8 cost, review rounds and transcript leak scan for the 2026-12-21 llm-advantage experiment.
 
-Usage:  python3 cost.py [--sessions DIR] [--out DIR]
+Usage:  python3 cost.py --sessions DIR --out DIR --record-pattern REGEX --sessions-pattern REGEX
 
+  --record-pattern    the brief's fixed leak pattern for the experiment record path (rule hit;
+                      the pattern text is also the rule name)
+  --sessions-pattern  the auxiliary leak pattern for the session-log root ("omp sessions dir")
+
 Reads the omp session logs (one JSON record per line) of every coder `Coder<R|V><T1|T2|T3><a|b>`,
 every reviewer `Review<...>[r<N>]`, and, for the setup total, every other agent file in DIR plus
 the main session file DIR + ".jsonl". Writes <out>/cost.json and <out>/cost.md. Deterministic for
@@ -25,8 +29,6 @@
 from datetime import datetime, timedelta, timezone
 from pathlib import Path
 
-SESSIONS = Path.home() / "<sessions-dir, relative to $HOME>"
-OUT = Path.home() / "Work/rattle-exp/scores"
 GAP_LIMIT_S = 20 * 60
 CET = timezone(timedelta(hours=1))
 
@@ -40,7 +42,7 @@
     ("rattle-exp/private", re.compile(r"rattle-exp/private")),
     ("rattle-exp/scores", re.compile(r"rattle-exp/scores")),
     ("rattle-exp/scratch", re.compile(r"rattle-exp/scratch")),
-    ("<hub>/rattle/experiments", re.compile(r"<hub>/rattle/experiments")),
+    # main() appends the experiment-record pattern from --record-pattern
 ]
 OTHER_RUN_RE = re.compile(r"(bazel-)?runs/(" + RUN_ID_RE + r")")
 AUX = [
@@ -49,7 +51,7 @@
     ("oracle/mutate/selftest/FROZEN names", re.compile(r"oracle\.py|mutate\.py|selftest\.py|FROZEN\.txt|DEVIATIONS\.md")),
     ("whole runs/ or bazel-runs/ dir (listing or glob)", None),  # built per agent
     ("transcript URIs", re.compile(r"(history|session|agent)://")),
-    ("omp sessions dir", re.compile(r"<sessions-root-pattern>")),
+    # main() appends ("omp sessions dir", --sessions-pattern)
 ]
 
 # ---------------------------------------------------------------------------------------------
@@ -330,9 +332,13 @@
 # ---------------------------------------------------------------------------------------------
 def main() -> None:
     ap = argparse.ArgumentParser()
-    ap.add_argument("--sessions", type=Path, default=SESSIONS)
-    ap.add_argument("--out", type=Path, default=OUT)
+    ap.add_argument("--sessions", type=Path, required=True)
+    ap.add_argument("--out", type=Path, required=True)
+    ap.add_argument("--record-pattern", required=True)
+    ap.add_argument("--sessions-pattern", required=True)
     a = ap.parse_args()
+    LEAK_FIXED.append((a.record_pattern, re.compile(a.record_pattern)))
+    AUX.append(("omp sessions dir", re.compile(a.sessions_pattern)))
     sdir: Path = a.sessions
 
     runs: dict[str, dict] = {}
--- a/scoring/score_rust.py
+++ b/scoring/score_rust.py
@@ -1,14 +1,18 @@
 #!/usr/bin/env python3
 """Score one Arm R (Rust) run of experiment E1 end to end: M2, M3/M4 mutants, M7, M9.
 
-    python3 ~/Work/rattle-exp/scoring/score_rust.py <run-id>        e.g. R-T1-a
+    E1_EXP_DIR=<work area> E1_FROZEN_TXT=<path to results/FROZEN.txt> \
+        python3 $E1_EXP_DIR/scoring/score_rust.py <run-id>        e.g. R-T1-a
 
-Rules: ~/Work/rattle-exp/scoring/CONTRACT.md (file format, open rules) under the frozen
-~/Work/<hub>/rattle/experiments/2026-12-21-llm-advantage/PROTOCOL.md. README-rust.md next to this
+E1_EXP_DIR is the work area (runs/, private/, template/, scratch/, scores/, scoring/); both variables are
+required.
+
+Rules: $E1_EXP_DIR/scoring/CONTRACT.md (file format, open rules) under the frozen
+<rattle-playbook>/experiments/2026-12-21-llm-advantage/PROTOCOL.md. README-rust.md next to this
 file says how it was run and which rules it had to interpret.
 
 Reads the run dir only (never writes, builds or runs cargo in it). Works in
-~/Work/rattle-exp/scratch/<run-id>/ (wiped at start). Writes ~/Work/rattle-exp/scores/<run-id>.json.
+$E1_EXP_DIR/scratch/<run-id>/ (wiped at start). Writes $E1_EXP_DIR/scores/<run-id>.json.
 Every process it starts (cargo, rustc, test binaries, the oracle and its drivers) inherits
 RLIMIT_CORE = (1, 1), so a crash writes no core dump and fires no desktop crash notification.
 
@@ -31,8 +35,7 @@
 from dataclasses import dataclass
 from pathlib import Path
 
-HOME = Path.home()
-EXP = HOME / "Work" / "rattle-exp"
+EXP = Path(os.environ["E1_EXP_DIR"])
 RUNS = EXP / "runs"
 PRIVATE = EXP / "private"
 ORACLE = PRIVATE / "oracle.py"
@@ -44,8 +47,7 @@
 SCORING = Path(__file__).resolve().parent
 M7_HELPER = SCORING / "m7_rust.py"
 TIKTOKEN_CACHE = SCORING / ".tiktoken-cache"
-FROZEN_TXT = (HOME / "Work" / "<hub>" / "rattle" / "experiments" / "2026-12-21-llm-advantage" / "results"
-              / "FROZEN.txt")
+FROZEN_TXT = Path(os.environ["E1_FROZEN_TXT"])
 
 SEED = 20261221
 MAX_MUTANTS = 25
--- a/scoring/score_rattle.py
+++ b/scoring/score_rattle.py
@@ -5,10 +5,12 @@
 # ///
 """score_rattle.py [--assemble] RUN-ID: scores one Arm V (Rattle) run of E1, per scoring/CONTRACT.md.
 
-  RUN-ID      V-T1-a ... V-T3-b, a run dir under ~/Work/rattle-exp/runs/, which is only read and copied
+  RUN-ID      V-T1-a ... V-T3-b, a run dir under $E1_EXP_DIR/runs/, which is only read and copied
   --assemble  skip the builds, gates and oracle runs; rebuild the JSON from scratch/RUN-ID/raw/
 
-Writes ~/Work/rattle-exp/scores/RUN-ID.json and RUN-ID.m7.rt. Works in ~/Work/rattle-exp/scratch/RUN-ID/,
+E1_EXP_DIR (required) is the work area (runs/, private/, template/, scratch/, scores/).
+
+Writes $E1_EXP_DIR/scores/RUN-ID.json and RUN-ID.m7.rt. Works in $E1_EXP_DIR/scratch/RUN-ID/,
 which it deletes and remakes (with the Bazel output bases of its two scratch run dirs), so a rerun
 starts clean. The steps, all sequential:
 
@@ -41,7 +43,7 @@
 import time
 from pathlib import Path
 
-EXP = Path.home() / "Work" / "rattle-exp"
+EXP = Path(os.environ["E1_EXP_DIR"])
 RUNS, PRIVATE, TEMPLATE = EXP / "runs", EXP / "private", EXP / "template" / "rattle"
 SCRATCH, SCORES = EXP / "scratch", EXP / "scores"
 IMAGE = os.environ.get("RATTLE_IMAGE", "localhost/rattle-toolchain:latest")
```

## Leak gate

Before the commit, a case-insensitive `rg --hidden` over every file in the bundle returned zero hits.
It searched for these terms:

- the private organisation, product and person names that appear in the workspace;
- the home-directory prefix and the agent harness's dot-directory;
- Nostr key prefixes, GitHub and AWS token prefixes, and PEM private-key headers;
- every e-mail address except GitHub `noreply` ones.

The list itself is not published, because it consists of the names it hides.

One term was changed from the brief: the API-key prefix is matched only at a word boundary
(`\bs[k]-`). The plain substring matched ordinary words such as `disk-cache` and
`task-completion`, including in the frozen `harness/rattle/HARNESS-NOTES.md`, which cannot be
edited.
