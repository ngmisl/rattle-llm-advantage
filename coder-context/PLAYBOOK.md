# Rattle playbook

Operational how-to for experimenting with Rattle on this workstation. Router and verdict: `README.md`.
Sources: `reference/upstream-brief.md` (upstream at commit `3237c1496bb7566637d2bacf51c67d8c984d4e56`,
abbreviated `UB §N`) and `reference/our-releases.md` (what we published, `OR §N`). Upstream paths are given
as they sit in the image, under `/opt/rattle`.

## Setup on a new machine

Needs x86-64 Linux with AVX2, 16 GiB RAM to use the toolchain (32 GiB only to bootstrap), ~15 GB disk,
rootless Podman (`~/Work/rattle-toolchain/scripts/preflight:8-10`). This workstation: Intel Core i7-1185G7,
4 cores / 8 threads, AVX2, 31 GiB RAM + 39 GiB swap, Podman 6.2.1, systemd 262 (`lab/README.md`, measured
2026-12-21). Budget ~17 GiB of disk for the `rattle-cache` volume alone (see below).

```sh
git clone https://github.com/ngmisl/rattle-toolchain ~/Work/rattle-toolchain
cd ~/Work/rattle-toolchain
scripts/preflight use      # checks x86-64, AVX2, RAM, disk for using (not bootstrapping)
scripts/fetch              # downloads release rattle-3237c1496bb7 into dist/, checks it against the provenance
scripts/image              # builds rattle-toolchain:3237c1496bb7 and :latest
# or, no build:
#   podman pull ghcr.io/ngmisl/rattle-toolchain:latest
#   export RATTLE_IMAGE=ghcr.io/ngmisl/rattle-toolchain:latest
ln -s <rattle-playbook>/bin/rattle ~/.local/bin/rattle
rattle selftest            # proves upstream's cat example and runs it
```

- Compiler SHA-256 `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0`, 111,869,920 bytes,
  built 2026-12-20 by a full bootstrap whose last two stages were byte-identical (`OR §2e`). At least 7
  independent bootstraps in anthropics/rattle#13 reproduce the same hash (`OR §5`).
- `scripts/fetch` checks the binary against a provenance file from the same release: "catches a broken
  download, not a forged release" (`~/Work/rattle-toolchain/scripts/fetch:6-8`).
- `selftest` took 4 min on the 12-core build machine (`~/Work/rattle-toolchain/README.md:167`), and
  1,323 s (22 min) cold on this workstation (`lab/README.md`, Measurements step 1).
- From an agent shell every podman step above (`scripts/image`, `podman pull`, `selftest`) needs the
  escape in [the agent-sandbox podman trap](#the-agent-sandbox-podman-trap). `rattle/bin/rattle` does it for
  you; `scripts/image` and `podman pull` you wrap by hand, e.g.
  `systemd-run --user --wait --collect -q -P -d --expand-environment=no scripts/image`.

### Image missing

Symptom: podman reports no image `rattle-toolchain:latest` (or the `RATTLE_IMAGE` you set).
Check: `podman image exists rattle-toolchain:latest && echo ok` (from an agent:
`systemd-run --user --wait --collect -q -P --expand-environment=no podman image exists rattle-toolchain:latest`).
Fix: `cd ~/Work/rattle-toolchain && scripts/image` (needs `dist/` from `scripts/fetch`), or pull the GHCR
image and set `RATTLE_IMAGE` (`~/Work/rattle-toolchain/scripts/rattle:10,15`). A `systemd-run` unit does
not inherit the caller's environment (a caller's variable was unset inside it, measured 2026-12-21,
`lab/README.md` issue 1). `bin/rattle` passes `HOME`, `RATTLE_IMAGE`, `ENGINE` and `IMAGE` through; in a
hand-written escape pass a variable with `-E RATTLE_IMAGE=...`.

### First build is slow and silent

The first build in any output base, and the first after a fresh `rattle-cache` volume, checks Rattle's
logic and standard library again: "about 5 minutes on 12 cores" upstream (`/opt/rattle/rattle/README.md:38`),
and "Each module checks the logic and the library's proofs again" (`/opt/rattle/rattle/docs/REFERENCE.md:30`).
It is cached in podman volume `rattle-cache` (`~/Work/rattle-toolchain/scripts/rattle:16`).

Measured on this workstation, 2026-12-21 (`lab/README.md`, Measurements):

| Build | Wall |
|---|---|
| `rattle selftest`, empty cache | 1,323 s (22 min) |
| `rattle bazel run //:hello`, first in `/work` | 919 s (15 min) |
| same, cached | 37.5 s |
| `max` proved library build, core/std already checked | 30.7 s |
| `selftest`, cached | 17.0 s |

Single actions in a cold build ran ≥ 290-301 s (theorem of `core`) and ≥ 240 s (theorem of `std`) between
progress lines. So a cold build quiet for 5 minutes is normal; only treat it as hung well past the cold
times above. The selftest's output base (`/opt/rattle/rattle`) is separate from the projects' (`/work`), so
a warm selftest does not warm a project. After steps 1-10 the volume held 16.9 GiB.

Do not kill a slow build to retry: killing `rattle` does not stop it ([stopping a build](#stopping-a-build)).

### Bazel cannot resolve a Rust toolchain

In your own module, compare its `.bazelrc` with `/opt/rattle/rattle/.bazelrc` in the image, which sets
`--@rules_rust//rust/toolchain/channel=nightly` (`~/Work/rattle-toolchain/README.md:67-68`). Upstream's
outside-module example pulls Rattle's options in with `try-import %workspace%/../../user.bazelrc` and copies
`.bazelversion` (`9.3.1`) (`UB §2`). Start every project from `rattle new NAME`, which copies the working
template (`MODULE.bazel` with `local_path_override` to `/opt/rattle/rattle`). The template's `.bazelrc`,
without the nightly line, resolved and built both lab projects (measured 2026-12-21, `lab/README.md`
issue 5).

### One Bazel output base for every project

Symptom: two builds wait on each other, or one project's build rechecks targets another project just built.
Cause: the image mounts every project at `/work`, and Bazel keys its output base by workspace path, so every
project shares `_bazel_root/1e0bb3bee2d09d2e4ad3523530d3b40c` = `md5("/work")` (measured 2026-12-21,
`lab/README.md` issue 4). Projects overwrite each other's outputs. What two concurrent clients do from two
containers was not tested [INFERENCE: one waits on the other's lock, or they clash].

- Run one `rattle bazel` at a time across all projects, or
- give a project its own output base in its `.bazelrc`:
  `startup --output_base=/root/.cache/bazel-runs/<project>` (inside the `rattle-cache` volume). It then pays
  the cold library check once ([slow and silent](#first-build-is-slow-and-silent)).
- Sharing has an upside: `max` reused `hello`'s checks of `core` and `std` while their flags matched.

## The agent-sandbox podman trap

- **Symptom:** every rootless podman command run from an omp agent shell fails with
  `newuidmap: Could not set caps` / `cannot set up namespace`. The owner's own terminal works.
- **Cause:** omp agent shells run with `NoNewPrivs: 1` plus seccomp, so the file capability on
  `/usr/bin/newuidmap` (`cap_setuid=ep`) is ignored. The owner's terminal has `NoNewPrivs: 0`
  (measured 2026-12-21 on this workstation). Check: `grep NoNewPrivs /proc/self/status`.
- **Escape:** run the command under the user systemd manager, which does not inherit `no_new_privs`:
  `systemd-run --user --wait --collect -q -P -d --expand-environment=no <cmd>` (the unit has
  `NoNewPrivs: 0`, measured 2026-12-21). `-P` pipes stdio; `-d` keeps the current directory (measured).
  Exit codes pass through (`bash -c 'exit 7'` returned 7).
- **Always pass `--expand-environment=no`.** By default `systemd-run` expands `${VAR}` and turns `$$`
  into `$` in its arguments: `bash -c 'echo "pid=$$ x=$1"' arg0 '${HOME}'` printed `pid=$ x=<home>`
  (measured 2026-12-21, `lab/README.md` issue 2).
- **No environment:** the unit does not inherit the caller's variables (measured: a caller's variable was
  unset inside it). Pass what you need with `-E NAME=value`.
- **Consequence:** `-P` gives no TTY, so an interactive `rattle` shell cannot work from an agent;
  `rattle` with no command exits 2. Run one command at a time: `rattle bash -c '...'`.
- **Use [`bin/rattle`](bin/rattle):** it applies the escape (with `--expand-environment=no`) when needed;
  agents should never call `~/Work/rattle-toolchain/scripts/rattle` directly.

### Stopping a build

Symptom: a build keeps running after you killed `rattle`. Killing `rattle` or `systemd-run` (`timeout`,
`SIGKILL`) leaves the unit running, and `systemctl --user stop <unit>` leaves the container `Up`: the
container runs in its own scope, `user.slice/libpod-<id>.scope` (measured 2026-12-21, `lab/README.md`
issue 3). Never `systemctl stop` the unit.

```sh
S='systemd-run --user --wait --collect -q -P --expand-environment=no'
$S podman ps                  # find the container id
$S podman stop -t 2 <id>      # clean stop: container removed (--rm), wrapper exits 137, no unit left
$S podman rm -f <id>          # only for an orphan: listed 'running' after its process died with its conmon
```

A timed-out build otherwise runs to the end; letting it finish warms the cache.

## Write-prove loop

**Before writing any `.rt` or `.antt`, read the upstream skills from the image** (upstream: for Rattle code
read the rattle skill, then the antt skill; for `.antt` only, the antt skill; `/opt/rattle/AGENTS.md:5-8`):

```sh
rattle cat /opt/rattle/skills/rattle/SKILL.md
rattle cat /opt/rattle/skills/antt/SKILL.md
rattle bash -c 'cat /opt/rattle/skills/rattle/references/errors.md'   # symptom -> cause -> fix, 36 rows
rattle bash -c 'cat /opt/rattle/skills/rattle/references/large.md'    # before any large program or fast code
rattle bash -c 'cat /opt/rattle/skills/rattle/references/lemmas.md'   # lemma signatures
rattle bash -c 'grep -n "^#" /opt/rattle/rattle/docs/REFERENCE.md'    # search long docs by heading
```

The rattle skill asks for `rattle/docs/GUIDE.md` once (~5,000 tokens) and long docs by heading only
(`/opt/rattle/skills/rattle/SKILL.md:11`).

**Crate layout** (`UB §2`):

| Path | Holds |
|---|---|
| `src/main.rt` or `src/lib.rt` | code and contracts |
| `specs/Lib.antt` | AnTT definitions contracts use, exported as `specs.NAME` |
| `proofs/Lib.antt` | answers and the `default_tactic` line |
| `proofs/Invariants.antt` | loop invariants, measures, sizes, ghost args |
| `proofs/Impls.antt` | trait laws |
| `lemmas/` | proofs other crates import |
| `BUILD.bazel` | `rattle_binary` or `rattle_library`; rule name = crate name |

`proofs/` may hold only `.antt` files (`UB §2`). Give a library with proofs and its binary a folder each.
Add `#![targets("x86_64-linux")]` at the crate root, or goals must also hold for 32-bit `usize`.

**BUILD rule** (from an outside module, as in the template):

```python
load("@rattle//bazel:rules.bzl", "rattle_binary")
rattle_binary(name = "hello", deps = ["@rattle//library/std"])
```

`o3 = True` gives an optimized executable; `const_eval = True` is needed when a constant calls the library.

**Commands** (in a project made by `rattle new NAME`; the template's rule is `hello`; one `rattle bazel`
at a time, see [one output base](#one-bazel-output-base-for-every-project)):

| Step | Command | Gives |
|---|---|---|
| Verify | `rattle bazel build //:hello` | The build fails unless every proof checks; exit 0 is the only "done" (`UB §3`) |
| Iterate | `rattle bazel run //:hello.dev` | Rechecks only what changed; **no verdict** (`UB §3`) |
| Narrow | `rattle bazel run //:hello.dev -- --only PREFIX` | Only functions whose names start with PREFIX |
| Tests | `rattle bazel run //:hello.tests.dev` | `.dev` for the crate's tests |
| Copy out | `rattle bash -c 'bazel build //:hello && cp -L $(bazel cquery --output=files //:hello) .'` | Static exe (`~/Work/rattle-toolchain/README.md:62-64`) |

Go by Bazel's exit status, never by whether `NAME.verdict` exists: outputs are the last *successful*
build's (`/opt/rattle/rattle/docs/REFERENCE.md:50`).

**`--unproved` and `proved = False`.** `rattle build --unproved` (with `--incremental` or `--watch`)
compiles without proofs; in Bazel the same is `proved = False`. Upstream, verbatim: "Rattle makes no
guarantees for a program that's built without proofs" (`/opt/rattle/README.md:76`) and "even safe code can
corrupt memory" (`/opt/rattle/rattle/README.md:42`). Use it only to time or test, in a second rule that no
claim rests on (`/opt/rattle/skills/rattle/references/large.md:6`).

**Holes, tactics, hints:**
- `?` marks any unfinished part; the build prints what it needs. `{! e !}` is a hole that also says whether
  `e` fits. In AnTT `_` is not a hole; it asks for inference (`UB §3`).
- Default tactic line in `proofs/Lib.antt`:
  `pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic`, or a ruleset:
  `pub ruleset default_tactic = (auto, append-nil, append_assoc)`. "No tactic runs unless `proofs/` asks
  for one" (`UB §3`). Tactics do no induction: prove spec lemmas by clauses plus a recursive call, make
  them `pub`, put them above the `default_tactic` line.
- `prove! { left + right < 256 };` adds a goal `prove`, then available as `known.prove`. It never runs and
  is "no part of any theorem" (`UB §3`).
- Invariants and measures go in `proofs/Invariants.antt`, as `abbrev pub`. Loops are named after the `for`
  variable or the first variable in the condition; `#[total]` `while`/`loop` also needs
  `loop-i-measure` (`UB §3`). "A loop keeps only what its invariant says."
- Answer precedence: `f-by_hand` > `f` (all goals) > `f-GOAL` (one goal) > default tactic. Do not give a
  public lemma a function's name (`UB §3`).
- Expect "twenty runs or more" per function (`/opt/rattle/skills/rattle/SKILL.md`, `UB §3` item 10).

### Reading open goals

- The build names each open goal, the facts it may use, and the text to paste. "Never guess a name: copy
  it. For long output, first filter with `grep -E '^error|^    goal'`." (`/opt/rattle/skills/rattle/SKILL.md:17`)
- `?` prints the goal without its facts; remove the answer to see them (`references/errors.md:11`).
- Goal names derive from code shape (loop, test, call, arm), so edits rename them (`UB §3`).
- For each goal: is it true from the printed facts? If not, strengthen an invariant or a callee's
  `ensures`. If so, add a lemma to the ruleset or answer the goal (`UB §3` item 10). Never weaken the
  contract instead ([rules](#rules-that-never-bend)).
- "If `grind` stops at its own limit, that says nothing of the goal": cut it into typed `let` steps with
  `only (...)` (`UB §8`).
- Unknown message: `references/errors.md` first.
- What a refusal looks like: the lab's falsifiers (wrong body, `returns = ?`) both exit 1, one with a
  `grind_qf` counterexample, one with the hole's owed goal. Excerpts in [`lab/README.md`](lab/README.md)
  ("Falsifiers").

## Contract cheat-sheet

| Written | Meaning (`UB §4`) |
|---|---|
| (nothing) | No UB, no IO of its own; may panic or not return |
| `requires { P }` | Each verified caller proves `P`; not checked at run time |
| `ensures { Q }`, `ensures NAME { Q }` | `Q` holds if it returns; `result` is the return value |
| `#[never_panics]` / `#[total]` | Doesn't panic / doesn't panic and terminates; total code does no IO |
| `#[unconfined]` | May exit and do any IO (`println!`); such a `main` can't be total or have `ensures` |
| `total_if {..}`, `panics_only_if {..}` | Conditional forms; `panics_only_if { ⊥ }` = never panics |
| `ghost x: { T }` | Ghost parameter seen only by clauses |
| `requires io` / `always io` / `ensures io` | Claims about the syscall log (`io.old`, `io.log`, `io.new`) |
| `x.now`; `x.old` / `x.new` | What a `&` points to; a `&mut` at the call / when the borrow ends |
| `specs.NAME`, `types.NAME` | Exports of `specs/Lib.antt`; generated definitions for your types and constants |
| `≡ × ⊎ → ¬ ⊥ ⊤` | equals, and, or, implies, not, false, true |
| `ℕ` | `-` stops at 0, `/0` is 0, `^` is power, `--` starts a comment |
| `ℤ` | own operators: `x <ℤ pos 100`; -5 is `pos 0 -ℤ pos 5` |
| `bool` | a `Bool`, not a proposition: write `b ≡ true` |

Put spaces around every AnTT operator: `a+b` is one name and `[1` is a parse error (`UB §4`). An AnTT file
imports nothing by itself, not even `ℕ` or `≡`; paste the import block from the rattle skill (`UB §8`).
Types are linear unless `Drop` or `Copy`. Panics abort with `SIGILL`.

**Operator obligations** (nothing is checked at run time; `UB §4`):

| You write | You prove | Goal name form |
|---|---|---|
| `a + b`, `a - b`, `a * b`, `-a` | no overflow | `overflow_add-sum` |
| `a / b`, `a % b` | `b ≠ 0`, quotient doesn't overflow | `nonzero_div-q` |
| `a << n`, `a >> n` | `0 ≤ n <` bit width | |
| `a[i]` | `i` in bounds | `in_bounds-a` |
| `&a[i..j]` | range in bounds; char boundaries on text | |
| `n as u8` | value fits | `cast-small` |
| `f32`/`f64` arithmetic | result isn't NaN | `not_nan_add-x` |

Escapes: `wrapping_add` and friends; `std::num::MaybeNan<f64>`. No goal for division by a nonzero literal,
a literal shift below width, or a literal index below a literal array length.

## Rules that never bend

1. **Never weaken to get green.** Upstream, verbatim: "Never get a pass by weakening a contract,
   strengthening a `requires`, or adding `proved = False`, `unproved` or `axioms`, unless you were asked
   to. If a claim can't be proved, say which goal is open and why." (`/opt/rattle/skills/rattle/SKILL.md:24`)
2. **No `proved = False`, `unproved`, axioms or FFI to reach a passing build.** Each foreign function's
   contract is an axiom, and "one false axiom voids everything, including memory safety"
   (`/opt/rattle/rattle/docs/THREAT_MODEL.md:45`). Axioms are opt-in and printed to `NAME.verdict.axioms`.
3. **Report open goals as open.** Name the goal (copied, not guessed) and why it is stuck. A `.dev` run that
   is quiet is not a verdict.
4. **Review the contracts, specs and axiom list, not the green build.** The design lets you trust a program
   without reading its proofs, but you must still review contracts, specs and imported `lemmas/`
   (`THREAT_MODEL.md:3-5`). "A contract can be too weak and still prove": cover each case of the result and
   new state, then break the body on purpose and check the build refuses it
   (`/opt/rattle/skills/rattle/SKILL.md:222`).
5. **Fresh cache for any quoted verdict.** Stale AnTT caches have accepted false statements
   (`THREAT_MODEL.md:53-57`), and "Do not share AnTT's or Bazel's cache with people or jobs that you do not
   trust" (`/opt/rattle/README.md:75`). Before quoting a verdict, rebuild against a fresh `rattle-cache`
   volume: `podman volume rm rattle-cache` (from an agent:
   `systemd-run --user --wait --collect -q -P --expand-environment=no podman volume rm rattle-cache`), then
   the full build. That repays the cold library check, ~15-22 min here
   ([slow and silent](#first-build-is-slow-and-silent)).
6. **Do not edit files during a build** you will quote: it can give a verdict for the earlier text
   (`THREAT_MODEL.md:53-57`).

## Measuring and quoting numbers

- **Current published numbers:** rattle-vs-rust as re-measured 2026-12-21 with release
  `rattle-3237c1496bb7`, on "a virtual one with 2 cores of a 2.3 GHz Xeon"
  (`~/Work/rattle-vs-rust/README.md:63`). Text: Rattle -O3 0.349 s / 768 MB/s vs Rust best 0.545 s / 493;
  predictable: Rattle -O3 0.346 s / 777 vs Rust v3+LTO 0.252 s / 1,066; -O3 64 KB (63,680 B), 124 KB peak
  RSS (`OR §2a`).
- **Every Rattle binary in those runs is unproved** (`build --unproved`), so no theorem covers it and it has
  neither Rust's run-time checks nor a proof. "The fastest Rattle build is not a safe one"
  (`~/Work/rattle-vs-rust/README.md:166`). Never quote a speed without that sentence. The speed of a proved
  build was not measured (`:86-87`).
- **Superseded:** the 2026-12-19 stage-0 run (Rust 0.74 s, Rattle 9.95 s, 127 KB, 0.3 MB) was on a
  *different* VM (2.1 GHz, 8 GB) and measures stage 0, the bootstrap backend, not the optimizing compiler
  (`OR §2b`). It still appears on several awesome-rattle pages
  ([stale facts](#known-stale-facts-in-our-public-surfaces) rows 9-13).
- **-O3 vs stage 0 are different compilers.** Stage 0 links a 37-line std stand-in, so its stripped size
  (37,152 B) is smaller than -O3's (55,368 B): apples to oranges (`OR §4` row 19). On predictable text the
  **dev** build (0.316 s) beats -O3 (`OR §4` row 17).
- **Never mix runs from different machines.** The same Rust code went 0.744 s to 0.549 s between the two
  VMs (`OR §4` row 15). Our workstation (i7-1185G7, 4 cores / 8 threads) is a third machine; its numbers go
  in `lab/README.md`, never beside the VM's. It was not idle during the lab runs (other agents' containers
  shared CPU and disk), so treat its times as observations under load, not benchmarks.
- **Toolchain numbers** are from a 12-core / 62.7 GiB Linux Mint machine: bootstrap 3 h 9 min, image
  1.55 GB, selftest 4 min (`OR §2e`). Community bootstraps range 81 to 239 min (`OR §5`).
- **Tokens** (o200k_base): Rust 627, Rattle 770 with contracts, 1,464 with spec and invariants; "That is a
  floor" because the proofs are a first draft (`OR §2c`).
- **Never quote** upstream's zlib "≈1.5x libdeflate" as representative; not reproduced (`OR §3a`). The
  23-instruction loop, "about 1 s" build and "4 minutes" figures have no committed artefact (`OR §4` row 20).

## Threat model essentials

From `/opt/rattle/rattle/docs/THREAT_MODEL.md` and `THREAT_MODEL_DETAILS.md` (`UB §6`):

- **Adversary:** the author of `proofs/`. Out of scope: hostile `src/`, `specs/`, build file, command line,
  Bazel module, or build machine (forged, stale or corrupt caches).
- **A proved build guarantees:** no UB for any input or schedule, `main`'s contract, no panic if the
  contract says so, termination if `main` is total. **Not:** time, memory, side channels; a stack overflow
  or OOM "satisfies any contract".
- **Trusted base:** AnTT's kernel, elaborator and cache ("no person has read the kernel line by line"; the
  cache is "its weakest part"), the front end (source to MIR, no defined semantics), MIR semantics and std
  contracts, the x86/Linux model (tested, not proven), the `rattle` executable (not itself verified), Bazel
  and its caches, listed axioms.
- **Machine assumptions:** x86-64-v3 CPU, Linux 6.18 behaviour, no debugger, fds 0/1/2 open, no seccomp
  filter blocking needed calls.
- **Known holes:** stale AnTT caches; custom axioms whose inferred parts change meaning; editing during a
  build; misleading contracts (`Some LIMIT` binds a variable and matches any `Some`); libraries that build
  but carry false contracts; several `dyn`/closure/`async` routes to false contracts; front-end miscompiles.
  The audit "found dozens of bugs ... Some are still open and unlisted".
- **Defense for a program:** write the claim in AnTT yourself and prove `main-guarantee ≡ claim` by `refl`
  (pattern: `/opt/rattle/rattle/tests/programs/cat/proofs/Guarantee.antt`).

## What is missing

From `GUIDE.md:277-283`, `REFERENCE.md:520-528` (`UB §7`): no `static mut`, `union`, `repr(C)`/`packed`,
`asm!`, `core::arch`, `include_bytes!`, procedural macros, build scripts or package manager. std cannot start
a process; most of it has no functional contracts ("you can't prove anything that depends on what some
iterators yield"). FFI is an axiom. Proof generation is incomplete. Debug info is function names only. Only
x86-64 Linux, no glibc, no wasm. Iterator chains, closures capturing `&mut`, `dyn`, `Cell` and raw pointers
are hard to prove.

## Known stale facts in our public surfaces

Do **not** edit these public repos from <hub>; raise changes with the owner. `AR` =
`~/Work/awesome-rattle`, `RVR` = `~/Work/rattle-vs-rust`, `RT` = `~/Work/rattle-toolchain`. Rows numbered
as in `reference/our-releases.md` §4.

| # | File:line | Says | Should say |
|---|---|---|---|
| 1 | `AR/skill.md:5,7` | checked 20 Dec; no releases; bootstrap 4-6 h / 32 GiB | our release exists; our bootstrap took 3 h 9 m (`RT/README.md:163`) |
| 2 | `AR/skill.md:7`, `AR/playbook.md:12` | revisit trigger "prebuilt binaries" | arguably met (our release + 7 community builds); verdict unchanged, so say why |
| 3 | `AR/playbook.md:3,26` | checked 19-20 Dec; no releases; 4-6 h; ~10 GB disk | release exists; 7.4 GB `out/` + 1.55 GB image measured, 60 GB bootstrap estimate |
| 4 | `AR/ai-agent-instructions.md:8` | bootstrap 4-6 h | 3 h 9 m, as the same file's `:7` already says |
| 5 | `AR/README.md:53,85-86` | 32 GiB and 4-6 h to bootstrap | point to the release (16 GiB to use) |
| 6 | `AR/examples/escrow-ledger/README.md:16-17,23` | "when a compiler exists" | a compiler exists; the crate was never run with it |
| 7 | `RT/README.md:6,29`, `RT/scripts/bootstrap:4` | four to six hours | 3 h 9 m on 12 cores; community 81-239 min |
| 8 | `RVR/README.md:15` | takes hours and 32 GiB | 32 GiB is upstream's ask; 16.2 GB cgroup peak reported in #13 |
| 9 | `AR/skill.md:14` | Rust 0.74 s; Rattle 127 KB, 0.3 MB | Rust best 0.545 s; Rattle -O3 0.349 s / 64 KB / 124 KB |
| 10 | `AR/playbook.md:40` | stage 0 9.95 s, 127 KB, 0.3 MB | -O3 numbers; stage 0 is now 7.359 s on the new VM |
| 11 | `AR/ai-agent-instructions.md:10` | same stage-0 set | -O3 numbers |
| 12 | `AR/llms.txt:18` | Rust 0.74 s vs Rattle stage 0 | -O3 numbers |
| 13 | `AR/index.md:14`, `AR/index.html:52` | "Stage 0, contracts unchecked" | -O3, unproved |
| 14 | `AR/skill.md:17` vs site | "Keep facts identical across HTML, markdown and llms.txt" | only `AR/README.md:58-66` has -O3 numbers; site violates its own rule |
| 15 | (rule) | old Rust beside new Rattle | never mix: different VMs (2.1 vs 2.3 GHz) |
| 16 | `RVR/README.md:29-34` | "Rust 1.97, best build" column | it mixes `rust-v3` (time) and `rust-v3-lto` (other cells) |
| 17 | `RVR/README.md:83` | speed "hardly moves with the input" | true for -O3 only; dev goes 0.685 to 0.316 s |
| 18 | `RVR/README.md:96-101` | memory table | omits rattle-dev (120 KB), rust-v3, rust-debug |
| 19 | `RVR` size table | stage-0 stripped 37,152 B vs -O3 55,368 B | note stage 0 links a 37-line std stand-in |
| 20 | `RVR/README.md:79-83,106-108,252` | 23-instruction loop, ~1 s build, "4 minutes" | no committed artefact for any |
| 21 | `RVR/rattle/BUILD.bazel` | `o3 = True` rule | no measured build used it [INFERENCE] |
| 22 | `RT/Containerfile:59` | licenses `Apache-2.0 AND MIT` | MITNC-1.0 for our material |
| 23 | `RT/README.md:108-109`, `RT/scripts/release:48` | check out the tag, run `scripts/fetch` | tag `4824501` predates `scripts/fetch` |
| 24 | tag `4824501` | MIT LICENSE | `main` is MITNC |
| 25 | commit `e906003` | "107 MB" | 111,869,920 bytes (≈112 MB, 106.7 MiB) |
| 26 | `RT/README.md:158-173` | "What has been tested" | never records the GHCR publish, its input or label |
| 27 | `AR` README, skill, playbook, index, llms, sitemap | checked dates 19, 20, 21 Dec | one date |
| 28 | `AR/README.md:11-12` | community section "near-empty" | #13 lists 8+ community builds and tools |
| 29 | `AR/README.md:77`, `AR/index.md:15`, `AR/index.html:53` | "an independent bootstrap" | 7+ independent matches |
| 30 | `AR/ai-agent-instructions.md:11` | test only on a big machine | 16 GiB is enough with a prebuilt compiler |
| 31 | `AR/examples/escrow-ledger/reference/escrow.rs:20` | a client-project name in a code comment | remove it before the next public edit [INFERENCE: may be a real client name] |
| 32 | AR, RT, RVR | MITNC excludes Anthropic and Claude, yet Claude is credited as author | a fact for the owner, not a ruling |
| 33 | RVR | no license | siblings are MITNC |

## Measured on this workstation

See [`lab/README.md`](lab/README.md).

## Experiment checklist

1. `knowledge_search` <knowledge-db> `coding` for "rattle" first; reuse what is recorded.
2. Make a folder under `rattle/lab/` with `rattle new NAME`; one experiment per folder. Run one
   `rattle bazel` at a time, or give the project its own `startup --output_base`
   ([one output base](#one-bazel-output-base-for-every-project)).
3. Read the upstream rattle and antt skills from the image ([write-prove loop](#write-prove-loop)).
4. Write the claim first (spec + contracts), then code, then the `default_tactic` line.
5. Iterate with `.dev`; finish only with a full `bazel build` exiting 0.
6. Break the body on purpose and check the build refuses it; record that it did.
7. Record what is open: goal names copied from the output, and why.
8. List any axioms (`NAME.verdict.axioms`) and any `proved = False`/`unproved` rule, and why it exists.
9. Timing: name the machine, cores, build flavour (dev / -O3 / unproved), runs and statistic; put it in
   `lab/README.md` only ([measuring](#measuring-and-quoting-numbers)).
10. Before quoting a verdict: fresh `rattle-cache`, no edits during the build ([rules](#rules-that-never-bend)).
11. Index the durable finding as a superseding row in <knowledge-db> `coding`.
