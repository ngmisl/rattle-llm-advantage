# Arm V (Rattle) harness: notes from E1

Built and measured on 2026-12-21 on the experiment box (4 cores / 8 threads, 31 GiB), with the image
`localhost/rattle-toolchain:latest` (Rattle 3237c1496bb7, Bazel 9.3.1). No task solution was written:
the template's API bodies are `todo!()`, and the plumbing copies in `/tmp/harness-rattle/` are not
part of the template.

## Layout

```
template/rattle/
  prepare-run.sh    makes and pre-warms one run dir
  rattle            per-run command runner, copied into each run dir (frozen)
  copy-driver       builds the run's driver and puts a runnable stub on the host (frozen)
  run-driver.sh     runs any Rattle binary with core dumps off
  stop-run.sh       stops a run's container
  gate.sh           the mechanical gate
  T1/ T2/ T3/       one Bazel module per task
    MODULE.bazel, .bazelrc, .bazelversion, .gitignore   frozen
    lib/BUILD.bazel        rattle_library(name = "t1" | "t2" | "t3"), deps std (coder may edit, see the gate)
    lib/src/lib.rt         the frozen API with todo!() bodies (coder-owned)
    lib/specs/ lib/proofs/ empty (coder-owned)
    driver/BUILD.bazel     rattle_binary(name = "driver", deps //lib:tN and std) (frozen)
    driver/src/main.rt     the protocol driver, #![dialect(Rust)] (frozen)
```

The crates are `t1`, `t2`, `t3`, as in the Rust arm, so proofs import `Rattle.t1.crate.needs` and so
on. Each `lib.rt` starts with `#![targets("x86_64-linux")]`, so goals need to hold for a 64-bit
`usize` only. The untouched template is a passing proved build (no contracts, so nothing to prove
but safety), and the gate refuses it because no API fn is `#[total]` with an `ensures`.

## Making a run dir

```
template/rattle/prepare-run.sh RUN-ID T1|T2|T3 [DEST]     # DEST defaults to ~/Work/rattle-exp/runs/RUN-ID
```

It copies `TASK/` plus `rattle` and `copy-driver` into DEST and appends to `DEST/.bazelrc`:

```
startup --output_base=/root/.cache/bazel-runs/RUN-ID
build --disk_cache=/root/.cache/bazel-disk
common --repository_cache=/root/.cache/bazel-repo
```

Then it pre-warms: in a fresh output base (it deletes any old `bazel-runs/RUN-ID` first) it runs
`bazel build //... //lib:tN.dev` on the untouched template, logging to `DEST.prewarm.log` beside the
run dir. Exit 0 made and pre-warmed, 1 DEST exists, 2 usage, 3 pre-warm failed. `PREWARM=0` skips
the pre-warm. Run ids must be unique; they name the output base and the container.

Pre-warm cost (measured, below): 31 to 42 s with the shared disk cache warm, against 666 s for the
same library checks with no cache (RattleLab measured 919-1323 s). The shared disk cache makes it
cheap, so pre-warms can run in parallel, at most 3 Rattle builds at once. Only the very first build
on an empty `rattle-cache` pays the cold check; after that every fresh output base gets it from the
disk cache, which is warm now.

## What the coder runs (from the run dir)

```
./rattle bazel build //...                 # the full proved build; done when it exits 0
./rattle bazel run //lib:t1.dev            # recheck the lib as you edit (t2, t3 in T2, T3); add -- --only PREFIX
./rattle bazel build //... 2>&1 | grep -E '^error|^    goal'     # just the open goals
./copy-driver                              # build the proved driver, then run ./out/driver
printf 'enc 5\n' | ./out/driver
```

- **Open goals.** A failing build or `.dev` prints, per function, `error: \`f\` has goals that its
  tactic doesn't prove`, the known facts, each `goal NAME, line N : ⟦...⟧ where result = ...`, and the
  text to paste into `proofs/` to answer it. Example from `measure-T3` with a false `ensures`:
  `goal returns, line 18 : ⟦result ≡ 9⟧ where result = 8`. `.dev` gives no verdict; only
  `bazel build` does. Upstream skills: `/opt/rattle/skills/rattle/SKILL.md` and `/opt/rattle/skills/antt/SKILL.md`.
- **One command at a time per run dir.** Every `./rattle` call is a fresh container named
  `rattle-RUN-ID` with a fresh Bazel server, so a second call while one runs fails at once with
  `the container name "rattle-RUN-ID" is already in use` (exit 125). Chain commands in one call
  instead: `./rattle bash -c 'bazel build //... && bazel run //lib:t1.dev'`. A container left behind
  by a killed call is removed with `template/rattle/stop-run.sh RUN-ID`.
- **Each call costs a server start plus analysis** of the ~8,300 targets of Rattle's module: 9 s for a
  no-op build on a quiet box, 25 to 35 s while a cold build ran beside it. The `.dev` loop is 10 to
  13 s per run.
- Clauses may name the parameter `from` (T2's `transfer`): `ensures { (from ≡ from) × ... }` passed a
  `.dev` trial, so no `«from»` marks are needed.
- `bazel-bin/driver/driver` is the last build that passed, so go by the exit status; `copy-driver`
  deletes `out/driver*` before it builds and copies only after the build exits 0.
- Don't use the toolchain's global `rattle` for run dirs: its containers have random names, and the
  `~/.local/bin/rattle` wrapper calls systemd-run without `--expand-environment=no`.

## Running a driver: core dumps are off, mechanically

A Rattle panic aborts with SIGILL. The kernel pipes that to systemd-coredump (`core_pattern` is
`|/usr/lib/systemd/systemd-coredump ...`), which journals the crash and stores a core, and
`omarchy-crash-watch` turns every such journal entry into a desktop notice. The kernel skips the
pipe when RLIMIT_CORE is exactly 1 byte (its log: `RLIMIT_CORE is set to 1, aborting core`). Bash's
`ulimit -S -c 1` is not that: it set 512 bytes here (`/proc/self/limits`), and with it
systemd-coredump still journaled `terminated abnormally without generating a coredump`
(Storage: none), which the desktop announces. `prlimit --core=1:1` and podman's `--ulimit core=1:1`
both set 1 byte (checked in `/proc/self/limits`).

So every path that runs a driver sets 1 byte:

- `./out/driver` and `RUN-DIR/.gate/driver` are stubs: `exec prlimit --core=1:1 -- .../driver.bin "$@"`.
  Invoke the stub, never `driver.bin`.
- `run-driver.sh BINARY [ARGS]` is the same for any other Rattle binary.
- `./rattle` and the gate start their containers with `--ulimit core=1:1`, so anything run inside,
  such as `bazel run //driver:driver`, has it too.

Proof, once, with a deliberately panicking plumbing driver (`barrett_reduce` panics on 12345) behind
the `copy-driver` stub: `coredumpctl list --no-pager | wc -l` was 174 before and 174 after;
`printf 'br 1\ncanon -1\nbr 12345\nbr 2\n' | ./out/panics/driver` printed `1` and `3328`, exited 132,
and the kernel logged `coredump: 281163(driver.bin): RLIMIT_CORE is set to 1, aborting core`.

## Containers, output bases and systemd-run

1. **Output bases.** The toolchain mounts every run dir at `/work`, so Bazel's default output base is
   `_bazel_root/1e0bb3bee2d09d2e4ad3523530d3b40c` (= md5("/work")) for all of them. Each run's
   `.bazelrc` sets its own. Proof: run concurrently with a cold build in `plumb-T3`, `bazel info
   output_base` gave `/root/.cache/bazel-runs/plumb-T1` and `/root/.cache/bazel-runs/plumb-T2`, and
   their builds (containers `rattle-plumb-T1` and `rattle-plumb-T2`, seen side by side in `podman ps`)
   finished in 24.9 s and 27.9 s with no `Another command is running` line. The cold build's server ran
   with `-Djava.util.logging.config.file=/root/.cache/bazel-runs/plumb-T3/javalog.properties`, and a
   run dir's `bazel-bin` link points to `/root/.cache/bazel-runs/RUN-ID/execroot/...`.
2. **systemd-run expands `${VAR}` and `$$`** in its arguments unless given `--expand-environment=no`.
   Measured: `bash -c 'x=inner; echo "braced=${x} pid=$$ list=${#x}"'` printed `braced= pid=$ list=`
   by default and `braced=inner pid=273150 list=5` with the flag. Every systemd-run call in these
   scripts passes it.
3. **Killing systemd-run leaves the container running.** Measured: after killing the systemd-run of
   `./rattle bash -c 'sleep 600'`, `podman ps` still showed `rattle-measure-T1 Up 9 seconds`.
   Every container of a run is named `rattle-RUN-ID` (`./rattle`, `copy-driver`, `prepare-run.sh`'s
   pre-warm and `gate.sh`), and `stop-run.sh RUN-ID` runs `podman rm -f --time 0 rattle-RUN-ID` through
   systemd-run (1 s; `--time 0` because bash as PID 1 ignores SIGTERM, which cost 10 s otherwise).
   It exits 0 when there is nothing to stop.

## The gate

```
template/rattle/gate.sh RUN-DIR
```

(a) Static checks first, all reported, each with its line:
- frozen files equal the template: `MODULE.bazel`, `.bazelversion`, `.bazelrc` (template plus the
  prepare-run block for this run id), `rattle`, `copy-driver`, every file of `driver/`, and no extra
  file in `driver/`;
- no Bazel file (`BUILD`, `BUILD.bazel`, `*.bzl`, `REPO.bazel`, `WORKSPACE*`, `.bazelignore`) besides
  `lib/BUILD.bazel` and `driver/BUILD.bazel`; `lib/BUILD.bazel` may only `load` from
  `@rattle//bazel:rules.bzl` and call `rattle_library`/`rattle_test`, without the attributes `proved`,
  `unproved`, `unproved_tests`, `axioms`, `cc_deps`, `rust_deps`, `logic`, `proves_on_build`,
  `needs_type_depth`;
- no escape hatch anywhere in `lib/`: `proved = False`, `proved=False`, `axioms`, `#[partial]`,
  `#![partial]`, `unproved`, `extern` (plain substring match, so a comment counts too);
- `lib/src/lib.rt`: each API fn is there once, with the frozen signature; each is `#[total]` (or the
  crate root starts with `#![total]`) and has an `ensures` and no `requires` (comments are stripped
  first, so an `ensures` in a comment doesn't count); the constants and the enums with their
  variants are as frozen. So the API fns have to stay in `lib.rt`; helpers may go anywhere.

Tested: the untouched templates are refused for the missing `#[total]` and `ensures` (4, 6 and 4
problems); a copy with `proved = False` is refused on that line; a copy with 13 planted problems
(changed signature, `requires`, `ensures` only in a comment, `#[partial]`, `extern "C"`, `axioms`, a
`load` from `//evil`, a `genrule`, an `evil/` package with a `.bzl`, an edited driver and `.bazelrc`)
got all 13 reported, and its crate-wide `#![total]` counted as total; a changed `MAX_MONEY` and an
added enum variant were refused.

(b) `bazel build //...` in the image, in a container `rattle-RUN-ID` with `--ulimit core=1:1`, with
the gate's own flags (`--noworkspace_rc --nohome_rc --nosystem_rc`, `--lockfile_mode=off`,
`--keep_going`, no convenience links), output base `/root/.cache/gate/RUN-ID`, and caches in the
podman volume `rattle-gate-cache`. Coders never mount that volume. Each coder container can write
anything in `rattle-cache`, including the disk cache that would answer a proof step, so the gate
doesn't read it. `GATE_VOLUME=rattle-cache` uses the shared volume anyway (faster the first time).

(c) Prints the build's exit code, every output line that mentions an axiom, and the first error
lines; after a pass it copies the verified driver to `RUN-DIR/.gate/driver.bin` beside the stub
`RUN-DIR/.gate/driver`. The log is `RUN-DIR/.gate/build.log`.

Exit: 0 pass, 1 refused by (a), 2 usage, 3 build failed, 4 a container `rattle-RUN-ID` is running
(measured: a second `gate.sh` on a run whose gate was running exited 4).
The first gate on an empty `rattle-gate-cache` took 1181 s; it is warm now, and later gates took 28
to 49 s.
`GATE_STATIC_ONLY=1` stops after (a); `GATE_BUILD_ANYWAY=1` builds after a refusal for the record
(exit stays 1). Don't edit `gate.sh` while a gate runs: bash reads the script as it goes.

## Plumbing check (`/tmp/harness-rattle/T1..T3`, not in the template)

Each module was copied with `prepare-run.sh`, given a simple correct lib, and built unproved
(`proved = False` on the lib and the driver, see deviation 6), then the driver was copied out with
`copy-driver` and fed the protocol lines on the host. The answers follow the Rust arm's driver
(`template/rust/T*/src/main.rs`), with `badreq` for a malformed request; T1's `badlen <len>` (for an
`encode` that returns more than 9) is in the code but wasn't exercised.

```
T1: enc 18446744073709551615 -> ffffffffffffffffff     dec fd1000 -> err noncanonical
    dec fe -> err truncated                              dec - -> err truncated
T2: sum - -> ok 0      fee 5,6 3 -> ok 8      xfer 10 0 11 -> none
T3: br -32768 -> 522   canon 32767 -> 2806
```

More lines checked the same way: T1 all four encoding widths and their boundaries, upper-case hex,
trailing bytes ignored, `fd10` truncated, `enc -1`, `enc 2^64`, odd or non-hex input -> `badreq`;
T2 `MAX_MONEY` and `MAX_MONEY+1` in each operation, `u64::MAX` in a list, `1,,2`, `1,` and wrong
arity -> `badreq`; T3 `br 3329 -> 0`, `br 1665 -> -1664`, `br -1665 -> 1664`, `canon -1 -> 3328`,
`br 32767 -> -523`, `br +7 -> 7`, `br 32768 -> badreq`. Long lines: a 149 KB `sum` of 8,785 valid
amounts totalling 2^64+5 -> `none`, the same as `fee <it> 1` -> `err invalid`, and 300 KB lines of
150,000 amounts -> `ok 150000`, in 31 ms and 12 MB.

Proved end to end in T3: `#[total] pub fn barrett_reduce(a: i16) -> i16 ensures { result ≡ a }` and
`#[total] pub fn to_canonical(a: i16) -> u16 ensures { result ≡ 7 }` with only
`pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic` in `proofs/Lib.antt` built with the
proved driver (exit 0, no axiom line), and the copied `driver.verdict` answered `br -32768 -> -32768`,
`canon 32767 -> 7`. So a proved plain-Rattle library links into the proved Rust-dialect driver, with
slices, a `&mut [u8; 9]`, enums and tuples across the crate boundary.

## Measured times

Wall time from the host, including the container start; "Bazel" is Bazel's own `Elapsed time`.
Load average 2 to 15 (other agents' builds ran too).

| Build | Wall | Bazel | Actions |
|---|---|---|---|
| First build in a module with an empty `bazel-repo` (analysis only; stopped by the expected error below) | 469 s | 466 s | download of rules_rust's stable toolchain plus analysis of 8,215 targets |
| Unproved plumbing build T3 / T1 / T2 | 19 / 31 / 28 s | 16 / 27 / 23 s | 42; T1 and T2 got 22 from the disk cache |
| **Cold proved build**: logic, core and std checked with no cache (T3, tiny proved lib) | **666 s** | 665 s, critical path 657 s | 44 run |
| **Fresh run dir, empty output base, warm disk cache**, untouched T1 template | **38 s** | 37 s | 81: 57 disk-cache hits, 12 run (t1 and driver steps only) |
| `prepare-run.sh` pre-warm, fresh T2 run dir, warm disk cache | 42 s | | 86: 57 disk-cache hits, 12 run |
| `prepare-run.sh` pre-warm, fresh T1 run dir, with the final scripts | 31 s | | 86: 69 disk-cache hits, 0 run |
| Coder's first build after the pre-warm, no edit (T2) | 14 s | 12.5 s | 1 |
| Fresh run dir with the tiny proved T3 lib already in the disk cache | 22 s | 21 s | 81: 69 disk-cache hits, 0 run |
| Rebuild, no change | 9 s | 8.6 s | 1 |
| Rebuild after editing `lib.rt` (T3) | 22 s | 22 s, critical path 13 s | 12 run: lib contracts and theorems, driver theorem and verdict |
| `.dev`: first run / second / with an open goal | 13 / 10 / 10 s | | exit 0 / 0 / 1 |
| Full build with an open goal | 14 s | 13 s | exit 1 |
| **Gate, cold**: empty `rattle-gate-cache` (toolchain download, logic and library checks), tiny proved T3 | **1181 s** | | PASS |
| Gate, warm, same run again | 28 s | | PASS |
| Gate, warm cache, first gate of a run: open goal / after the fix | 34 / 49 s | | exit 3 / PASS |
| Gate refusing a hatch / the same with `GATE_BUILD_ANYWAY=1` | under 1 / 23 s | | exit 1 / exit 1, build exit 1 |

**The standard-library check is reused.** In every fresh output base after the cold build, the
steps of `@rattle//library/core`, `@rattle//library/std` and `@rattle//bazel:checked_logic` show
`0s disk-cache` and never `processwrapper-sandbox`; only the crate's own steps run.

## Deviations from the frozen API and protocol

No API signature was changed; every one compiles as written, across the crate boundary, including
`from` as a parameter name.

1. **No `panic` answer.** The Rust driver catches a library panic and answers `panic`. Rattle has no
   unwinding: a panic aborts the process with SIGILL (exit 132). Every earlier answer is already
   written (measured: two answers, then exit 132, nothing after). HiddenOracle's oracle fails the
   request the driver died on and restarts it on the next request. A proved build, where every API
   fn is `#[total]`, can't panic.
2. **Batch only.** The driver reads all of stdin before it answers, so it needs EOF first, and it
   has no line-length limit. Answers are then written one line at a time.
3. **Malformed input only.** The driver works on bytes, so non-UTF-8 input gets `badreq`, where the
   Rust driver's `lines()` panics. A last line without `\n` that ends in `\r` loses the `\r`; the
   words are the same, since both drivers split at ASCII whitespace.
4. **Enums are linear.** The spec's `pub enum DecodeError { Truncated, NonCanonical }` (and
   `FeeError`) is kept without derives, so in Rattle it can't be dropped. The driver consumes every
   variant with a full `match`, so it works whether or not the coder adds a derive (not a signature
   change; the gate checks the variants).
5. **Template lines beyond the spec:** `#![targets("x86_64-linux")]`, doc comments and `todo!()`
   bodies in `lib.rt`.
6. **Unproved builds need two edits.** For mutants or other unproved runs, `proved = False` on the
   lib alone fails at analysis:
   `Error in fail: a proved crate can't depend on @@//lib:t3, which isn't proved`.
   Set it on both `lib/BUILD.bazel` and `driver/BUILD.bazel`, in a scratch copy only (the gate refuses
   both). Such builds take 12 to 31 s.
7. **The gate's volume.** The gate mounts the run dir as the coder builds do, but its cache volume is
   `rattle-gate-cache`, not `rattle-cache` (see The gate).

## Known limits

- Coder containers share `rattle-cache`, so a coder can read `/root/.cache/bazel-runs/OTHER-RUN`
  (another run's compiled crate and proofs) and write the shared disk cache. The gate doesn't trust
  that cache; transcript scans should also look for `bazel-runs/` and `bazel-disk`.
- The `.dev` state and Bazel's caches live in the run's output base, so a reused run id starts clean
  only through `prepare-run.sh`, which deletes the old output base.
- Each Bazel command pays a server start and analysis, because the container, and with it the
  server, ends after each command.
- Disk: a run's output base took 1.3 to 3.3 GB and a gate's about 3.7 GB; the shared disk cache is
  7.0 GB and the repository cache 1.4 GB, and `rattle-gate-cache` holds the same two again. The
  host had 216 GB free.
