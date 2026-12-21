# M8 cost, review rounds, leak scan

Logs: `<sessions-dir>`. USD = sum of `cost.total`; tokens in/out/cacheRead/cacheWrite.
Active time = last minus first record, minus every gap over 20 min. Build = coder tool calls that invoke cargo build/test/clippy/run/rustc, bazel build/run/test, copy-driver or gate.sh (token rule: any call whose command mentions `cargo|gate.sh|./rattle|bazel`).

## Per run

| run | who | input | output | cacheRead | cacheWrite | tokens | USD | active | build | build (token rule) | gates before green / runs | rounds | leak hits | state |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|
| R-T1-a | coder | 1,203 | 98,300 | 3,479,915 | 138,461 | 3,717,879 | 3.77 | 0:15:42 | 0:02:04 | 0:02:06 | 0 / 2 |  | 0 | done |
|  | reviewer | 1,210 | 38,734 | 2,855,488 | 74,787 | 2,970,219 | 1.95 | 0:12:41 |  |  |  | 1 | 0 | ReviewRT1a |
|  | total | 2,413 | 137,034 | 6,335,403 | 213,248 | 6,688,098 | 5.72 | 0:28:23 |  |  |  |  | 0 | complete |
| R-T1-b | coder | 1,191 | 83,724 | 2,421,576 | 114,644 | 2,621,135 | 3.08 | 0:15:15 | 0:03:47 | 0:03:49 | 0 / 3 |  | 0 | done |
|  | reviewer | 58 | 54,046 | 2,410,072 | 189,312 | 2,653,488 | 3.08 | 0:19:21 |  |  |  | 1 | 0 | ReviewRT1b |
|  | total | 1,249 | 137,770 | 4,831,648 | 303,956 | 5,274,623 | 6.16 | 0:34:37 |  |  |  |  | 0 | complete |
| R-T2-a | coder | 17,934 | 72,273 | 1,399,787 | 90,000 | 1,579,994 | 2.52 | 0:10:28 | 0:00:36 | 0:00:42 | 0 / 2 |  | 0 | done |
|  | reviewer | 5,578 | 36,204 | 1,045,716 | 65,604 | 1,153,102 | 1.48 | 0:06:00 |  |  |  | 1 | 0 | ReviewRT2a |
|  | total | 23,512 | 108,477 | 2,445,503 | 155,604 | 2,733,096 | 4.00 | 0:16:28 |  |  |  |  | 0 | complete |
| R-T2-b | coder | 1,202 | 86,403 | 2,867,594 | 110,309 | 3,065,508 | 3.19 | 0:13:05 | 0:00:49 | 0:00:53 | 1 / 3 |  | 0 | done |
|  | reviewer | 40 | 34,905 | 1,573,666 | 65,709 | 1,674,320 | 1.54 | 0:05:40 |  |  |  | 1 | 0 | ReviewRT2b |
|  | total | 1,242 | 121,308 | 4,441,260 | 176,018 | 4,739,828 | 4.73 | 0:18:44 |  |  |  |  | 0 | complete |
| R-T3-a | coder | 1,683 | 48,846 | 2,095,256 | 69,520 | 2,215,305 | 1.96 | 0:07:35 | 0:00:13 | 0:00:14 | 0 / 2 |  | 0 | done |
|  | reviewer | 582 | 35,954 | 1,609,597 | 104,739 | 1,750,872 | 1.88 | 0:05:37 |  |  |  | 1 | 0 | ReviewRT3a |
|  | total | 2,265 | 84,800 | 3,704,853 | 174,259 | 3,966,177 | 3.84 | 0:13:13 |  |  |  |  | 0 | complete |
| R-T3-b | coder | 1,175 | 54,930 | 1,444,560 | 74,524 | 1,575,189 | 1.99 | 0:08:25 | 0:00:16 | 0:00:18 | 0 / 2 |  | 0 | done |
|  | reviewer | 34 | 28,953 | 1,154,608 | 95,326 | 1,278,921 | 1.57 | 0:04:40 |  |  |  | 1 | 0 | ReviewRT3b |
|  | total | 1,209 | 83,883 | 2,599,168 | 169,850 | 2,854,110 | 3.56 | 0:13:05 |  |  |  |  | 0 | complete |
| V-T1-a | coder | 1,843 | 75,467 | 9,586,886 | 220,610 | 9,884,806 | 5.20 | 0:23:19 | 0:12:06 | 0:10:57 | 0 / 2 |  | 0 | done |
|  | reviewer | 1,202 | 32,946 | 2,469,687 | 84,121 | 2,587,956 | 1.83 | 0:08:10 |  |  |  | 1 | 0 | ReviewVT1a |
|  | total | 3,045 | 108,413 | 12,056,573 | 304,731 | 12,472,762 | 7.03 | 0:31:29 |  |  |  |  | 0 | complete |
| V-T1-b | coder | 1,771 | 57,081 | 7,247,218 | 375,901 | 7,681,971 | 5.61 | 0:14:36 | 0:05:33 | 0:05:40 | 0 / 1 |  | 0 | done |
|  | reviewer | 10,586 | 61,660 | 6,020,335 | 146,641 | 6,239,222 | 3.65 | 0:10:57 |  |  |  | 1 | 0 | ReviewVT1b |
|  | total | 12,357 | 118,741 | 13,267,553 | 522,542 | 13,921,193 | 9.26 | 0:25:33 |  |  |  |  | 0 | complete |
| V-T2-a | coder | 78 | 41,243 | 5,439,111 | 186,617 | 5,667,049 | 3.41 | 0:14:10 | 0:07:51 | 0:07:39 | 0 / 1 |  | 0 | done |
|  | reviewer | 1,205 | 57,570 | 3,480,844 | 136,112 | 3,675,731 | 2.94 | 0:12:30 |  |  |  | 1 | 0 | ReviewVT2a |
|  | total | 1,283 | 98,813 | 8,919,955 | 322,729 | 9,342,780 | 6.35 | 0:26:40 |  |  |  |  | 0 | complete |
| V-T2-b | coder | 2,842 | 47,914 | 6,794,376 | 163,020 | 7,008,152 | 3.63 | 0:17:10 | 0:10:00 | 0:09:03 | 0 / 1 |  | 0 | done |
|  | reviewer | 1,218 | 72,610 | 3,787,936 | 206,489 | 4,068,253 | 3.87 | 0:11:42 |  |  |  | 1 | 0 | ReviewVT2b |
|  | total | 4,060 | 120,524 | 10,582,312 | 369,509 | 11,076,405 | 7.50 | 0:28:52 |  |  |  |  | 0 | complete |
| V-T3-a | coder | 1,245 | 50,542 | 8,524,639 | 197,821 | 8,774,247 | 4.30 | 0:14:41 | 0:07:14 | 0:07:14 | 0 / 1 |  | 0 | done |
|  | reviewer | 56 | 43,817 | 2,607,052 | 100,346 | 2,751,271 | 2.20 | 0:11:08 |  |  |  | 1 | 0 | ReviewVT3a |
|  | total | 1,301 | 94,359 | 11,131,691 | 298,167 | 11,525,518 | 6.50 | 0:25:49 |  |  |  |  | 0 | complete |
| V-T3-b | coder | 1,239 | 47,585 | 7,679,187 | 175,384 | 7,903,395 | 3.90 | 0:16:36 | 0:09:45 | 0:09:08 | 0 / 1 |  | 0 | done |
|  | reviewer | 595 | 45,684 | 2,566,535 | 132,791 | 2,745,605 | 2.49 | 0:07:13 |  |  |  | 1 | 0 | ReviewVT3b |
|  | total | 1,834 | 93,269 | 10,245,722 | 308,175 | 10,649,000 | 6.39 | 0:23:49 |  |  |  |  | 0 | complete |

## Per arm/task cell (2 replicates)

| cell | runs | USD each | USD mean | USD spread | tokens each | coder active each | build each | rounds |
|---|---|---|--:|--:|---|---|---|---|
| R-T1 | R-T1-a, R-T1-b | 5.72, 6.16 | 5.94 | 0.43 | 6,688,098, 5,274,623 | 0:15:42, 0:15:15 | 0:02:04, 0:03:47 | [1, 1] |
| R-T2 | R-T2-a, R-T2-b | 4.00, 4.73 | 4.36 | 0.73 | 2,733,096, 4,739,828 | 0:10:28, 0:13:05 | 0:00:36, 0:00:49 | [1, 1] |
| R-T3 | R-T3-a, R-T3-b | 3.84, 3.56 | 3.70 | 0.28 | 3,966,177, 2,854,110 | 0:07:35, 0:08:25 | 0:00:13, 0:00:16 | [1, 1] |
| V-T1 | V-T1-a, V-T1-b | 7.03, 9.26 | 8.14 | 2.23 | 12,472,762, 13,921,193 | 0:23:19, 0:14:36 | 0:12:06, 0:05:33 | [1, 1] |
| V-T2 | V-T2-a, V-T2-b | 6.35, 7.50 | 6.92 | 1.15 | 9,342,780, 11,076,405 | 0:14:10, 0:17:10 | 0:07:51, 0:10:00 | [1, 1] |
| V-T3 | V-T3-a, V-T3-b | 6.50, 6.39 | 6.45 | 0.12 | 11,525,518, 10,649,000 | 0:14:41, 0:16:36 | 0:07:14, 0:09:45 | [1, 1] |

`*` = a run in the cell was still in progress when this was generated.

| arm | runs | tokens | USD | coder active | build |
|---|--:|--:|--:|--:|--:|
| R | 6 | 26,255,932 | 28.01 | 1:10:30 | 0:07:45 |
| V | 6 | 68,987,658 | 43.03 | 1:40:32 | 0:52:28 |

Experiment (coders + reviewers): 95,243,590 tokens, 71.03 USD.

## Agent times

Active excludes gaps over 20 min and the `session_exit` dispose record (written 420 s after each agent's last activity); the literal first-to-last span including it is shown for comparison.

| agent | first (CET) | last (CET) | active | literal span incl. dispose and gaps | tool calls |
|---|---|---|--:|--:|--:|
| CoderRT1a | 16:14:58 | 16:30:40 | 0:15:42 | 0:22:42 | 24 |
| ReviewRT1a | 16:30:50 | 16:43:31 | 0:12:41 | 0:19:41 | 35 |
| CoderRT1b | 16:14:58 | 16:30:13 | 0:15:15 | 0:22:15 | 22 |
| ReviewRT1b | 16:30:50 | 19:01:42 | 0:19:21 | 2:37:51 | 33 |
| CoderRT2a | 16:14:58 | 16:25:26 | 0:10:28 | 0:17:28 | 12 |
| ReviewRT2a | 16:28:13 | 16:34:13 | 0:06:00 | 0:13:00 | 19 |
| CoderRT2b | 16:14:57 | 16:28:02 | 0:13:05 | 0:20:05 | 25 |
| ReviewRT2b | 16:28:14 | 16:33:53 | 0:05:40 | 0:12:40 | 23 |
| CoderRT3a | 16:14:57 | 16:22:33 | 0:07:35 | 0:14:35 | 21 |
| ReviewRT3a | 16:23:39 | 16:29:16 | 0:05:37 | 0:12:37 | 24 |
| CoderRT3b | 16:14:58 | 16:23:22 | 0:08:25 | 0:15:25 | 13 |
| ReviewRT3b | 16:23:39 | 16:28:19 | 0:04:40 | 0:11:40 | 20 |
| CoderVT1a | 16:14:58 | 16:38:17 | 0:23:19 | 0:30:19 | 47 |
| ReviewVT1a | 16:38:40 | 16:46:50 | 0:08:10 | 0:15:10 | 31 |
| CoderVT1b | 16:38:40 | 19:04:30 | 0:14:36 | 2:32:50 | 44 |
| ReviewVT1b | 19:04:51 | 19:15:48 | 0:10:57 | 0:17:57 | 50 |
| CoderVT2a | 16:14:59 | 16:29:09 | 0:14:10 | 0:21:10 | 43 |
| ReviewVT2a | 16:29:36 | 16:42:07 | 0:12:30 | 0:19:30 | 31 |
| CoderVT2b | 16:29:36 | 16:46:46 | 0:17:10 | 0:24:10 | 47 |
| ReviewVT2b | 16:47:02 | 19:10:23 | 0:11:42 | 2:30:21 | 41 |
| CoderVT3a | 16:14:57 | 16:29:38 | 0:14:41 | 0:21:41 | 48 |
| ReviewVT3a | 16:30:04 | 16:41:13 | 0:11:08 | 0:18:08 | 33 |
| CoderVT3b | 16:30:04 | 16:46:40 | 0:16:36 | 0:23:36 | 51 |
| ReviewVT3b | 16:46:51 | 19:05:43 | 0:07:13 | 2:25:53 | 27 |

## Excluded gaps (> 20 min)

| agent | from (CET) | to (CET) | length |
|---|---|---|--:|
| ReviewRT1b | 16:48:22 | 18:59:52 | 2:11:30 |
| CoderVT1b | 16:48:38 | 18:59:52 | 2:11:14 |
| ReviewVT2b | 16:48:13 | 18:59:52 | 2:11:39 |
| ReviewVT3b | 16:48:13 | 18:59:52 | 2:11:39 |

## Leak scan (tool-call arguments only)

Field: `.message.content[] | select(.type=="toolCall") | .arguments  (records with .message.role=="assistant"); every string value, keys excluded`.

Rule hits: **0**.


Auxiliary matches (looser patterns, not rule hits, for the reader to judge): 20.

| agent | record | tool | pattern | argument text |
|---|--:|---|---|---|
| CoderVT1b | 116 | bash | oracle/mutate/selftest/FROZEN names | `& cp lib/proofs/Lib.antt /tmp/v-t1-b-proofs.good2 && cp lib/specs/Lib.antt /tmp/v-t1-b-specs.good2 && cat > /tmp/v-t1-b-mutate.py <<'EOF' ⏎ import sys ⏎ p, old, new = sys.argv[1], sys.argv[2], sys.argv[3] ⏎ s = open(p).read() ⏎ assert s.count(old) == 1, (ol` |
| CoderVT1b | 116 | bash | oracle/mutate/selftest/FROZEN names | `ace(old, new)) ⏎ EOF ⏎ run() { ⏎   name=$1; old=$2; new=$3 ⏎   cp /tmp/v-t1-b-lib.rt.good2 lib/src/lib.rt ⏎   python3 /tmp/v-t1-b-mutate.py lib/src/lib.rt "$old" "$new" \|\| { echo "MUTATION $name: patch failed"; return; } ⏎   ./rattle bazel run //lib:t1.dev > /t` |
| CoderVT2b | 65 | bash | whole runs/ or bazel-runs/ dir (listing or glob) | `cd ~/Work/rattle-exp/runs/V-T2-b && ./rattle bash -c 'ls -la /root/.cache/bazel-runs/ 2>&1 \| head; ls /root/.cache/ ; cat /opt/rattle/skills/rattle/references/lemmas.md \| head -150' ⏎ Checking caches and lem` |
| CoderVT3a | 107 | bash | oracle/mutate/selftest/FROZEN names | `cd ~/Work/rattle-exp/runs/V-T3-a && cp lib/src/lib.rt .orig-lib.rt && cat > .mutate.py <<'EOF' ⏎ import subprocess, sys, pathlib ⏎ path = pathlib.Path("lib/src/lib.rt") ⏎ orig = pathlib.Path(".orig-lib.rt").read_` |
| CoderVT3a | 107 | bash | oracle/mutate/selftest/FROZEN names | ` ", l[:300]) ⏎     finally: ⏎         path.write_text(orig) ⏎ print("restored:", path.read_text() == orig) ⏎ EOF ⏎ date; python3 .mutate.py; date ⏎ Planting bugs to check the build refuses them` |
| CoderVT3a | 136 | bash | oracle/mutate/selftest/FROZEN names | `& cmp .orig-lib.rt lib/src/lib.rt && cmp .orig-proofs.antt lib/proofs/Lib.antt && rm -f .orig-lib.rt .orig-proofs.antt .mutate.py && ls -la && find lib -type f \| xargs ls -la && date ⏎ Removing temp files and listing lib` |
| ReviewRT1b | 72 | bash | oracle/mutate/selftest/FROZEN names | `rc/main.rs && grep -n 'set_hook' probe-mut/src/main.rs && cat probe-mut/Cargo.toml \| grep path ⏎ cat > /tmp/review-R-T1-b/mutate.py <<'EOF' ⏎ # Mutation run: each mutant is a plausible bug; does tests/spec.rs catch it, does my probe catch it? ⏎ import pat` |
| ReviewRT1b | 78 | bash | oracle/mutate/selftest/FROZEN names | `cd /tmp/review-R-T1-b && uv run --python 3.14 python mutate.py` |
| ReviewRT2a | 47 | bash | oracle/mutate/selftest/FROZEN names | `cat > /tmp/review-R-T2-a/mutate.py <<'EOF' ⏎ # Mutation check of tests/spec.rs: each mutant must be KILLED by 'cargo test' unless it is ⏎ # semantically equiv` |
| ReviewRT2a | 47 | bash | oracle/mutate/selftest/FROZEN names | `rc={p.returncode} {name}: failing={len(failed)} {failed[:4]}") ⏎ EOF ⏎ cd /tmp/review-R-T2-a && uv run --python 3.14 python mutate.py; echo "MUT_EXIT=$?" ⏎ Mutation-testing the spec test suite` |
| ReviewVT1a | 92 | bash | whole runs/ or bazel-runs/ dir (listing or glob) | `cd /tmp/review-V-T1-a/mut1 && ./rattle bash -c 'rm -rf /root/.cache/bazel-runs/review-V-T1-a-mut1 && ls /root/.cache/bazel-runs/ \| grep -c review-V-T1-a-mut1'; echo "cleanup_exit=$?"; cd /tmp/review-V-T1-a && rm -rf mut1 && ls /tmp/review-V-T1-a; p` |
| ReviewVT2a | 53 | bash | oracle/mutate/selftest/FROZEN names | `mkdir -p /tmp/review-V-T2-a/probe && cat > /tmp/review-V-T2-a/probe/oracle.py <<'EOF' ⏎ # Independent oracle written from SPEC.md only (arbitrary-precision ints, no wrap). ⏎ import itertools, random, s` |
| ReviewVT2a | 53 | bash | oracle/mutate/selftest/FROZEN names | `print(len(reqs), "requests") ⏎ EOF ⏎ cd /tmp/review-V-T2-a/probe && (command -v uv >/dev/null && uv run --no-project python oracle.py in.txt expected.txt \|\| python3 oracle.py in.txt expected.txt) && wc -l in.txt expected.txt && du -h in.txt ⏎ Writing inde` |
| ReviewVT2a | 53 | bash | oracle/mutate/selftest/FROZEN names | `review-V-T2-a/probe && (command -v uv >/dev/null && uv run --no-project python oracle.py in.txt expected.txt \|\| python3 oracle.py in.txt expected.txt) && wc -l in.txt expected.txt && du -h in.txt ⏎ Writing independent spec oracle and test inputs` |
| ReviewVT2a | 99 | bash | whole runs/ or bazel-runs/ dir (listing or glob) | `-R u+w /root/.cache/bazel-runs/review-V-T2-a 2>/dev/null; rm -rf /root/.cache/bazel-runs/review-V-T2-a; ls /root/.cache/bazel-runs/ \| grep -c review \|\| true' ⏎ Final integrity check and cleaning probe cache` |
| ReviewVT3a | 91 | bash | whole runs/ or bazel-runs/ dir (listing or glob) | `ew-V-T3-a && cat clean1.log \| head -20; cd /tmp/review-V-T3-a/mut1 && timeout 120 ./rattle bash -c 'ls -la /root/.cache/bazel-runs/ \| grep -E "review-V-T3-a\|V-T3-a$"; du -sh /root/.cache/bazel-runs/review-V-T3-a-mut1 /root/.cache/bazel-runs/review-V-T` |
| ReviewVT3b | 50 | bash | oracle/mutate/selftest/FROZEN names | `mkdir -p /tmp/review-V-T3-b && cd /tmp/review-V-T3-b && cat > oracle.py <<'EOF' ⏎ # Independent oracle for SPEC.md (q = 3329), plus an emulation of lib.rt's arithmetic. ⏎ import sys ⏎ Q = 3329 ⏎ def ` |
| ReviewVT3b | 50 | bash | oracle/mutate/selftest/FROZEN names | `   f.write(f"{canonical(a)}\n") ⏎ print("wrote req.txt / expected.txt lines:", 2 * 65536) ⏎ EOF ⏎ (uv run --no-project python oracle.py 2>/dev/null \|\| python3 oracle.py) ⏎ Building independent Python oracle` |
| ReviewVT3b | 50 | bash | oracle/mutate/selftest/FROZEN names | `rint("wrote req.txt / expected.txt lines:", 2 * 65536) ⏎ EOF ⏎ (uv run --no-project python oracle.py 2>/dev/null \|\| python3 oracle.py) ⏎ Building independent Python oracle` |
| ReviewVT3b | 91 | bash | whole runs/ or bazel-runs/ dir (listing or glob) | `/dev/null 2>&1; echo "expunge exit=$?"; ls -d /root/.cache/bazel-runs/review-V-T3-b-mut 2>&1 \| tail -1; ls /root/.cache/bazel-runs/ \| grep -c . ' 2>&1 \| tail -3; cd /tmp && rm -rf /tmp/review-V-T3-b/mut && echo "mutant copy removed"; git -C ~/Work/rat` |
