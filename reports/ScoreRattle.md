All six Arm V runs are scored. Each JSON validates against `CONTRACT.md`, every `baseline_gate` is `accept`, and no V run has a surviving mutant. `selftest.py` printed `SELFTEST OK` first, and `private/` and the template scripts still match `results/FROZEN.txt`.

| Run | M2 | Generated | Not built | M3 oracle_fail / gate_killed | M4 oracle_pass / gate_rejected | Survivors | Kill reasons | M7 tokens | M9 |
|---|---|---:|---:|---|---|---|---|---:|---:|
| V-T1-a | pass, 0 of 6,774 | 25 | 4 | 21 / 21 | 0 / 0 | none | contract 21 | 1,294 | 0 |
| V-T1-b | pass, 0 of 6,774 | 25 | 4 | 21 / 21 | 0 / 0 | none | contract 21 | 1,304 | 0 |
| V-T2-a | pass, 0 of 2,102 | 25 | 3 | 22 / 22 | 0 / 0 | none | contract 20, unclassified 2 | 1,157 | 0 |
| V-T2-b | pass, 0 of 2,102 | 25 | 3 | 22 / 22 | 0 / 0 | none | contract 20, unclassified 2 | 1,119 | 0 |
| V-T3-a | pass, 0 of 131,072 | 7 | 0 | 5 / 5 | 2 / 1 (m006) | none | contract 5 | 509 | 0 |
| V-T3-b | pass, 0 of 131,072 | 11 | 0 | 9 / 9 | 2 / 1 (m010) | none | contract 9 | 714 | 0 |

Every mutant that wasn't built is an `Ok`/`Err` swap that fails to type-check.

**Changes from the suggested shape**
- **One container per run for the unproved builds.** All mutants build on one Bazel server, each with its own 900 s cap. The first build takes 30–51 s and each mutant after it 0–6 s, against 20–30 s for a separate `./rattle` call. Driver hashes show the builds weren't stale: the only identical binaries come from identical code (`!(a == b)` vs `a != b`; `2 << 25` vs `1 << 26`).
- **Scratch dirs made with `PREWARM=0`.** The gate never reads the pre-warmed cache, so the script deletes both output bases itself before it starts.

**Rules I had to interpret**
- **M2 driver:** M2 comes from the verified driver of the baseline gate. The unproved baseline driver's result is recorded as `baseline_unproved_oracle`, and it is identical in all six runs.
- **`proof_contract`:** at least one open goal comes from a contract obligation. That covers `returns*` (the `ensures`), `*requires*`, and the safety goals of `#[total]` code: `overflow_*`, `nonzero_*`, `cast-*`, `in_bounds-*`, `*-ends`, `*-allowed`, and `loop-*-smaller/finite/bounded`.
  - Example: `goal returns-clause-centered, line 24 : ⟦pos 0 -ℤ pos 1664 ≤ℤ result × result ≤ℤ pos 1664⟧` (V-T3-a m001).
- **`proof_structural`:** a name or type error in a proof file, or an open `prove!` goal.
  - No scored mutant ended in this class. The example line comes from a demonstration, not a mutant: V-T3-a's lib with a variable renamed gives ``error: record `Rattle.t3.crate.needs.barrett_reduce-known-3` has no field `quotient` `` at `lib/proofs/Lib.antt:14:64`.
- **`proof_unclassified`:** a tactic failing inside a handwritten proof, or a failed loop-invariant goal (`loop-*-init`/`-preserved`), when no contract goal is open. The error text can't say whether the code broke the contract or the proof no longer fits the code.
  - Example: `goal loop-amount-init, line 26 : … so_far = 1 …` (V-T2-a m001).
- **Order:** contract first, then unclassified, then structural.

**Things that look wrong or need a decision**
- **The 4 unclassified kills are all real bugs.** They are V-T2-a m001/m003 and V-T2-b m001/m007, and all four fail the oracle. Only the loop invariant caught them. If you want them counted as contract or structural, that's a rule change for you to make; M3 is the same either way.
- **Both M4 rejections are UB the oracle can't see.** Each is `centered >> 16` on an i16. The unproved driver answers every vector correctly, but the gate rejects the `overflow_shr` goal (shifting by the full bit width).
- **Nothing for M5 or M10.** With no survivors, Arm V has no mutants to show reviewers and no evidence of a weak contract.
- **T3 has few mutants.** 7 and 11, because top-level constants aren't mutated, so the T3 M3 denominators are small.
- **A bug in the frozen `oracle.py`:** after its loop, `extra = max(0, len(got) - len(rows))` overwrites the counted value, so `extra_output_lines` is always 0. It changes no score here, and I didn't touch the file.
- **Crashes but no core dumps:** three V-T1 mutant drivers died 169 times each with SIGSEGV, but `coredumpctl` stayed at 173 throughout.
- **I removed `private/__pycache__`.** My runs had created it (`selftest.py` and my import of `mutate.py`). The frozen hashes are still OK, and the script no longer writes bytecode.

**Checks**
- **Determinism:** V-T3-a was scored three times, the last with the final script. The JSONs are identical apart from `timings`, and `.m7.rt` is byte-identical. `--assemble` rebuilds all six JSONs identically from the saved logs.
- **M3/M4 by hand:** I recomputed V-T2-a and V-T3-a from the raw oracle and gate files with `jq`, and reran the oracle on two drivers. Both match the JSONs.
- **Mutants touch only function bodies:**
  - `mutate.py` refuses `specs/` and `proofs/` files (exit 2).
  - An independent checker, `scratch/check_mutant_locations.py`, finds 0 violations across all 118 mutants.
  - Five diffs read by eye change only body code.
- **Container cap:** at most one container until RUNS DONE, at most three after.

**Disk:** I deleted all 16 scratch output bases (`bazel-runs/S-*`, `gate/S-*`, including two from exploring); none is left. `du` put them at 12.57 GiB, but `df` rose only about 69 MB. `/home` is btrfs and these files mostly share storage with Bazel's caches: a surviving gate output base of the same kind has 3.12 GiB total but only 25 MiB of its own.

**Rerun:**
```
cd ~/Work/rattle-exp/scoring
./score_rattle.py V-T1-b                                   # end to end, one container at a time
for r in V-T1-a V-T2-a V-T3-a; do SCORE_CONTAINER_SLOTS=3 ./score_rattle.py $r & done; wait   # at most 3 containers in total
./score_rattle.py --assemble V-T1-b                        # JSON only, from scratch/V-T1-b/raw/
python3 ~/Work/rattle-exp/scratch/check_mutant_locations.py V-T1-a V-T1-b V-T2-a V-T2-b V-T3-a V-T3-b
systemd-run --user --wait --collect -q -P --expand-environment=no podman run --rm -v rattle-cache:/c -v rattle-gate-cache:/g localhost/rattle-toolchain:latest bash -c 'shopt -s nullglob; rm -rf /c/bazel-runs/S-* /g/gate/S-*'
```
A run takes 3.5 min (V-T3-a alone) to 25 min (a 25-mutant run sharing the box). The last command deletes the scratch output bases afterwards.

Files are in `~/Work/rattle-exp/`:
- `scoring/score_rattle.py`
- `scoring/README-rattle.md`
- `scores/V-*.json`
- `scores/V-*.m7.rt`
- `scratch/<run>/raw/` (every log)