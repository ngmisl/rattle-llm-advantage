> Source: working brief compiled 2026-12-21 from a sparse clone of github.com/anthropics/rattle (Apache-2.0, Copyright 2026 Anthropic PBC).
> Pinned commit: `3237c1496bb7566637d2bacf51c67d8c984d4e56` (== upstream `main` on 2026-12-21); in the image at `/opt/rattle`.
> Date: 2026-12-21. Quoted upstream code keeps its Apache-2.0 headers verbatim.

# Upstream Rattle at the pinned commit — working brief

Pinned commit: `3237c1496bb7566637d2bacf51c67d8c984d4e56` of `github.com/anthropics/rattle`. All paths below are repo-relative at that commit (read from a sparse clone checked out at it). The commit-pinned raw URL for each is `https://raw.githubusercontent.com/anthropics/rattle/3237c1496bb7566637d2bacf51c67d8c984d4e56/<path>`. In our image the repo is at `/opt/rattle`, so `<path>` is `/opt/rattle/<path>` (`~/Work/rattle-toolchain/Containerfile:23-26` fetches exactly `$RATTLE_COMMIT` into `/opt/rattle` and checks `rev-parse HEAD`; `:38` sets `WORKDIR /opt/rattle/rattle`; `:54` puts the compiler at `/opt/rattle/rattle/build/rattle`).

Citations use the form `path:line`. Anything I did not observe directly is marked [INFERENCE].

---

## 1. What Rattle and AnTT are; status and warnings

- **Rattle:** "a Rust-like, dependently-typed language" whose goals are correctness, fast compilation and fast binaries (`README.md:8-12`). Functions carry `requires`/`ensures` contracts written in AnTT. Contracts are lifted to proof obligations over MIR. MIR is lowered to an x86 Linux executable by verified backends. The front end (source → MIR) is trusted, because "the surface language does not currently have defined semantics" (`README.md:38`).
- **AnTT:** "the dependent type theory and proof assistant in which contracts and proofs are written" (`README.md:21`). It is a Cartesian cubical type theory with Agda-like syntax (`antt/docs/primer.md:3`, `skills/antt/SKILL.md:9`). There are no tactic scripts: "`rw`, `simp`, `omega` and `grind` are terms that stand where a proof is expected" (`skills/antt/SKILL.md:9`).
- **Status (verbatim):** "Research preview. Not maintained and not accepting contributions." (`README.md:3`)
- **Warning (verbatim):** "Rattle is not security audited, so it should not be used for deployment or verification of untrusted or malicious code." (`README.md:6`)
- **Verbatim:** "AnTT and Rattle both have known holes, and there may be more. Please do not use either for production use cases." (`README.md:72`)
- **Verbatim:** "Rattle makes no guarantees for a program that's built without proofs." (`README.md:76`) Also `rattle/README.md:42`: "even safe code can corrupt memory."
- **Verbatim:** "The scripts under `tools` and `tests` folders are for trusted input only." (`README.md:77`) And: "The tests run unverified programs, so we recommend running them in a sandbox." (`rattle/README.md:66`)
- **Verbatim:** "A check does not defend against hostile build files or forged caches. Do not share AnTT's or Bazel's cache with people or jobs that you do not trust." (`README.md:75`)
- **Platform:** x86-64 Linux only, and the language and standard library are incomplete (`rattle/README.md:25`).
- **Requirements:** x86-64 Linux with AVX2, 16 GiB RAM, ~10 GB disk, network, gcc, and Bazelisk installed as `bazel`. Bootstrapping additionally needs rustup and 32 GiB, and takes 4–6 h on 12 cores (`rattle/README.md:31`, `:55`).
- **First build:** checks the logic and the standard library, "about 5 minutes on 12 cores" (`rattle/README.md:38`).
- **Bootstrap pipeline:**
  1. Cargo builds AnTT.
  2. AnTT runs a small Rattle compiler written in AnTT.
  3. That compiler self-hosts, with two O3 builds that must match byte for byte (`rattle/README.md:15-19`).
  4. The final `rattle` executable "is not verified, since it statically links AnTT and we build it without checking proofs" (`rattle/README.md:21`).
- **`AGENTS.md:10`:** "The compiler has to be built from source first, which takes hours. Check for `rattle/build/rattle` before you start that." Our image ships that file (`Containerfile:54-55`).
- **Smoke commands (run from `rattle/`)** (`rattle/README.md:33-36`):
  ```sh
  echo hello | bazel run //tests/programs/cat   # prove a program that copies its input, and run it
  bazel test //tests/runner/stack:stack_test    # run a crate's #[test] functions
  ```
- **Full test commands** (`rattle/README.md:68-71`). They take about 90 and 45 minutes on 12 cores, and need 32 GiB RAM and 100 GB disk.
  ```sh
  bazel test --define checked=off //...
  bazel test //compiler:proved //compiler:verdicts
  ```
- **Building the `antt` binary inside the Rattle Bazel module:** `bazel build @antt_src//:antt` (`rattle/docs/REFERENCE.md:126`).

## 2. Crate layout and BUILD rules

**Layout** (`rattle/docs/GUIDE.md:11-17`, `rattle/docs/REFERENCE.md:11-17`):

| Path | Contents |
|---|---|
| `src/` | Code and contracts in `.rt` files. `.rs` is allowed for code without contracts. The root is `src/main.rt` or `src/lib.rt` (`GUIDE.md:28`). |
| `specs/` | AnTT definitions that contracts use. `specs/Lib.antt` exports `specs.NAME`. |
| `proofs/` | AnTT proofs: `Lib.antt` holds the answers and `default_tactic`, `Invariants.antt` holds loop invariants, measures, sizes and ghost args, `Impls.antt` holds trait laws. |
| `lemmas/` | Proofs other crates may import. They are modules below `specs/Lemmas.antt` and become `Rattle.CRATE.specs.Lemmas.NAME` (`REFERENCE.md:16`). |
| `BUILD.bazel` | A `rattle_library` or `rattle_binary` rule. |

**Layout rules:**
- A folder `NAME` under `specs/`, `proofs/` or `lemmas/` needs a sibling `NAME.antt` with `pub mod` lines. `proofs/Invariants.antt` takes no such line (`REFERENCE.md:34`).
- Bazel refuses a crate whose `proofs/` holds any non-`.antt` file, or a nested package (`THREAT_MODEL_DETAILS.md:91`).
- The rule name is the crate name. It must be an identifier and not a keyword (`REFERENCE.md:28`). The crate name is the target name "up to the first dot", so a second rule over the same source is named like `NAME.o3` (`REFERENCE.md:32`).
- By default every rule in a package takes that package's `src/`, `specs/` and `proofs/`, "so give a library with proofs and its binary a folder each" (`REFERENCE.md:28`).

**Rule usage:**
- Load with `load("@rattle//bazel:rules.bzl", "rattle_binary")` from an outside module (`GUIDE.md:20`). Inside the upstream repo the label is `//bazel:rules.bzl` (see `rattle/tests/programs/separate/a/BUILD.bazel`).
- Typical: `rattle_binary(name = "program", deps = ["@rattle//library/std"])` (`GUIDE.md:22-25`).
- `Vec` and `Box` come with `std` (`skills/rattle/SKILL.md:28`).

**Attributes** (`REFERENCE.md:60-77`; the rest are in `rattle/bazel/rules.bzl`, `rattle/bazel/proofs.bzl`):

| Attribute | Meaning |
|---|---|
| `deps`, `test_deps` | Crates it names; crates that only its tests name. |
| `o3 = True` | Release build (default is dev). `GUIDE.md:30`: "`o3 = True` in a binary's rule gives you an optimized executable". |
| `whole_program = True` | With `o3`, optimizes all crates as one (`REFERENCE.md:32`, `:64`). |
| `profile`, `fuel`, `stack_size`, `processor` | PGO file; dev-build optimize budget (`fuel = 0` inlines nothing, `REFERENCE.md:527`); stack size; which processor's `asm fn`s run their code. |
| `const_eval = True` | Needed if a constant/static calls the library (e.g. `AtomicUsize::new(0)`, `size_of`) or for `thread_local!` (`GUIDE.md:28`, `REFERENCE.md:46`, `:69`). |
| `crate_edition`, `crate_features`, `crate_env`, `debug_assertions` | For `.rs` files. |
| `proved = False` | Skips its proofs and its deps' proofs. "a proved crate can't depend on it" and "nothing is guaranteed, even of safe code" (`REFERENCE.md:48`, `:71`). |
| `unproved = [modules]` | Modules the theorem leaves out. "A program that needs the rest at run time gets no verdict" (`REFERENCE.md:72`). |
| `unproved_tests` | Test modules not proved (`REFERENCE.md:54`). |
| `axioms = [...]` | Axioms its specs and proofs may use, e.g. `rattle_library(name = "shapes", axioms = ["Prim.Axiom.lem", "Prim.Axiom.ac"])` (`GUIDE.md:189-191`). |
| `logic` | A `rattle_logic`, if specs/proofs import other AnTT libraries (`REFERENCE.md:38`, `:74`). |
| `sliced`, `large`, `proof_megabytes`, `threads` | Scaling knobs for large crates. |
| `table_space` | Address space for generic tables (default 256 MiB, `REFERENCE.md:446`). |
| `needs_type_depth` | Proof holds from this type depth up (`REFERENCE.md:448`). |

**Axioms:**
- `lem` is only for propositions and `ac` only for sets. Every crate above, and its `rattle_test`, must list the same axioms. The verdict prints them and writes `NAME.verdict.axioms` (`REFERENCE.md:391-393`).
- "A crate can't declare its own" axioms; it may use axioms from an AnTT library via `rattle_logic` (`REFERENCE.md:395`, `GUIDE.md:193`).

**Outputs:**
- `NAME.verdict` is the verified executable, and `bazel-bin/PACKAGE/NAME` is a copy.
- Both are the last *successful* build's, so "go by Bazel's exit status, and not by whether they exist" (`REFERENCE.md:50`).

**Targets:** `#![targets("x86_64-linux")]` at the crate root. Without it, "its goals have to hold for a 32-bit `usize` too" (`REFERENCE.md:44`, `skills/rattle/SKILL.md:36`).

**Using Rattle from your own Bazel module** (`rattle/tests/outside/`, all files read):
- `MODULE.bazel`:
  ```
  bazel_dep(name = "rattle")
  local_path_override(
      module_name = "rattle",
      path = "../..",  # .bazelrc has this path too.
  )
  ```
  Its docstring: "`bazel build --nobuild :program` in this folder checks that it can." The path names the `rattle/` folder (`skills/rattle/SKILL.md:9`). In our image that is `/opt/rattle/rattle`.
- `.bazelrc`: `try-import %workspace%/../../user.bazelrc` ("This takes your options for Rattle's folder.")
- `.bazelversion`: `9.3.1`. `REFERENCE.md:30`: "Copy `.bazelversion` there".
- `.gitignore`: `/bazel-*`, `/MODULE.bazel.lock`
- `BUILD.bazel`: `load("@rattle//bazel:rules.bzl", "rattle_binary")` + `rattle_binary(name = "program", deps = ["@rattle//library/std"])`
- `src/main.rt`: `fn main() {}`
- Flags from outside are written `--@rattle//bazel:max_type_depth` (`REFERENCE.md:30`).
- "Each module checks the logic and the library's proofs again" (`REFERENCE.md:30`), so the first outside build pays the ~5 min logic/library check again [INFERENCE: same cost as `rattle/README.md:38`].

## 3. The dev loop: exact commands

1. **Full build = verification.** `bazel build //PKG:NAME` proves the whole crate. "The build fails unless every proof checks", and a passing build prints nothing about proofs except axioms (`GUIDE.md:30`). "You are done when `bazel build` exits with 0" (`skills/rattle/SKILL.md:20`). A build reproves the whole edited crate after any edit (`REFERENCE.md:42`).
2. **Incremental checking:** `bazel run //PACKAGE:NAME.dev`. It "only rechecks what changed", and `-- --only PREFIX` narrows it to functions whose names start with PREFIX. "It gives no verdict." Tests are checked with `NAME.tests.dev` (`GUIDE.md:32`, `REFERENCE.md:42`). `.dev` "stands for the primer's `antt check --allow-holes`" (`REFERENCE.md:318`), and its step limit can't be raised (`skills/antt/SKILL.md:37`). Example: `bazel run //PKG:NAME.dev -- --only find`.
3. **Unproved builds:**
   - `rattle build --unproved` works without Bazel. With `--incremental` it rebuilds each time you press Enter; with `--watch` it rebuilds when a file changes. It patches the executable in place (`REFERENCE.md:52`, `GUIDE.md:33`).
   - Caveats (`REFERENCE.md:52`): the session needs a definition of each `extern "Rattle"` fn even if unreached, and you must restart after changing a trait that has `str`/`[T]` impls.
   - Exact example (`rattle/README.md:45-50`):
     ```sh
     bazel build --output_groups=code //library/{core,os,access,heap,global,alloc,std}
     build/rattle build --unproved --crate-name bank --output build/bank \
         --library-crates core,os,access,heap,global,alloc,std \
         $(for c in core os access heap global alloc std; do echo $c=bazel-bin/library/$c/$c.rti; done) \
         bank=tests/first_programs/bank/src/main.rt,core,std
     build/bank
     ```
   - In Bazel, use `proved = False` (plus `o3 = True`, `whole_program = True` for timing). `skills/rattle/references/large.md:6` recommends a second `rattle_binary` for this.
4. **How open goals are printed:**
   - "The output names each open goal, the facts that it may use, and the text to paste. Never guess a name: copy it. For long output, first filter with `grep -E '^error|^    goal'`." (`skills/rattle/SKILL.md:17`)
   - The compiler "prints each open goal with what it knows, and then declarations to paste for the invariants and the first answer" (`rattle/compiler/proving/derivation/README.md:35`).
   - A wrong field such as `known.zzz` lists all the fields; `record { zzz = tt }` lists a record's fields; importing `f-zzz` lists names that begin alike (`skills/rattle/SKILL.md:173-174`).
   - "`?` prints the goal without its facts, so remove the answer to see them" (`skills/rattle/references/errors.md:11`).
   - Goal names are derived from code shape (loop/test/call/arm names). Edits rename them (`derivation/README.md:78-140`, `errors.md:11`).
5. **Holes:** write `?` for any unfinished part and the build prints what it needs. A probe `{! e !}` is a hole that also says whether `e` fits (`REFERENCE.md:318`, `GUIDE.md:165`). In AnTT, `_` is *not* a hole; it asks for inference (`skills/antt/SKILL.md:146`).
6. **Default tactic line (in `proofs/Lib.antt`):**
   - `pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic` (`GUIDE.md:168`), or as a ruleset: `pub ruleset default_tactic = (auto, append-nil, append_assoc)` (`skills/rattle/SKILL.md:132`).
   - "No tactic runs unless `proofs/` asks for one." (`derivation/README.md:61`)
   - "`default_tactic` is a `ruleset`. The tactic calls `grind_qf`, and then `grind` with that set." `auto` has lemmas on signed integers, lengths and the bounds of `&`, `|`, `^`. Add `with_powers` for `1 << bits`. `m-default_tactic` covers only functions whose names start with `m` (`derivation/README.md:76`).
7. **Answer precedence** (`derivation/README.md:63-70`): `pub f-by_hand : goals.f` (whole proof by hand) > `pub f {𝓁} : f-needs {𝓁}` (all goals) > `pub f-GOAL {𝓁} : f-GOAL-goal {𝓁}` (one goal) > default tactic. Do not give a public lemma a function's name, because answers are found by name (`derivation/README.md:74`, `skills/rattle/SKILL.md:175`).
8. **`prove!`:**
   - `prove! { left + right < 256 };` in the body adds a goal `prove`, and later goals get it as `known.prove`. It never runs and is not part of the contract (`GUIDE.md:171-179`, `REFERENCE.md:320-328`).
   - It may use `args.a` (the value on entry) (`REFERENCE.md:328`).
   - Threat model: it is "a hint for the generated proof, and no part of any theorem" (`THREAT_MODEL_DETAILS.md:254`).
9. **Loop invariants and measures** go in `proofs/Invariants.antt` (`GUIDE.md:181`, `REFERENCE.md:330`). Header and shape (`REFERENCE.md:365-378`):
   ```antt
   from RattleGenerated.Prelude use ThisTarget
   mod invariants ⦃this_target : ThisTarget⦄ where

   from Rattle.spikes.crate.given use count_above-given
   ...
   abbrev pub count_above {𝓁} : count_above-given {𝓁, _}
   count_above = record {
     loop-x = λ now. (now.count + above now.limit now.x-iterator ≡ above now.limit now.readings.now) × (now.count + length now.x-iterator ≤ length now.readings.now);
   }
   ```
   Naming and access rules:
   - Loops are named after the `for` variable or the first variable in the condition; `'scan: while` gives `scan` (`skills/rattle/SKILL.md:160`).
   - In `for x in xs`, `now.x-iterator` is what is left. Over `a..b` you get `now.i` and `now.i-end` (`SKILL.md:161`).
   - In `#[total]` code, `while`/`loop` also needs `loop-i-measure = λ now. length now.items - now.i;`; a `for` usually doesn't (`SKILL.md:118`, `:162`).
   - A `&` variable is `now.xs.now` in an invariant but `now.xs` in a measure. A `&mut` is `now.v.old` (current), with `now.args.v.old` on entry (`SKILL.md:163`).
   - "A loop keeps only what its invariant says" (`SKILL.md:164`).
   - A total recursive `f` needs `abbrev pub f-size` (`REFERENCE.md:332`).
   - Invariants must be `abbrev pub` (`errors.md:40`).
   - Generic functions: `abbrev pub f {𝓁} : (g : _) → f-given {𝓁, _} g` (`SKILL.md:167`).
   - Ghost arguments of calls are also given there, e.g. `below-ghosts = record { limit = 5 }` (`REFERENCE.md:189`, `:334`).
10. **Recommended agent loop** (`skills/rattle/SKILL.md:15-24`):
    1. Write spec, code and contracts, plus the default-tactic line.
    2. Run `.dev` after each edit.
    3. Give every loop its invariant first.
    4. For each remaining goal, ask whether it is true from the printed facts. If not, strengthen an invariant or a callee's `ensures`. If so, add a lemma to the ruleset or answer the goal.
    5. "expect twenty runs or more". Tactics do no induction, so prove spec lemmas by clauses plus a recursive call and add them to `default_tactic` (`SKILL.md:177-183`).

## 4. Contract syntax cheat-sheet

**Clauses and marks** (`GUIDE.md:88-95`, `REFERENCE.md:128-135`, `:186-197`):

| Written | Meaning |
|---|---|
| (nothing) | No UB, no IO of its own; may panic or not return. |
| `requires { P }` | Each verified caller proves `P`. Not checked at run time. |
| `ensures { Q }` / `ensures NAME { Q }` | `Q` holds if it returns. An unnamed first clause is `.ensures.value` with goal `returns`; a named one is `.ensures.NAME` with goal `returns-clause-NAME`. |
| `#[never_panics]` | Doesn't panic. |
| `#[total]` | Doesn't panic and terminates (if no thread is starved). Total code does no IO. |
| `#[unconfined]` | May exit and do any IO (`println!`). Such a `main` can't be total or have an `ensures` (`GUIDE.md:97`). |
| `#![total]`, `#![never_panics]`, `#[partial]` | Crate default; per-fn opt-out (`GUIDE.md:97`). |
| `total_if { .. }`, `panics_only_if { .. }` | Conditional forms; `panics_only_if { ⊥ }` = never panics (`REFERENCE.md:143`, `:190-191`). |
| `ghost limit: { ℕ }` | Ghost parameter seen only by clauses (`REFERENCE.md:189`). |
| `requires io` / `always io` / `ensures io` | Clauses about the system-call log: `io.old`, `io.log`, `io.new` (`REFERENCE.md:193-195`). |
| `requires*`, `ensures*` | Raw ownership; proof by hand (`REFERENCE.md:196`). |
| `spec { .. }` | A limit on what a call does (`REFERENCE.md:197`). |
| `canceled { .. }` | On `async fn`: holds if dropped before ready (`REFERENCE.md:192`). |
| `ghost f: { P }` field + `impl Model` | Type invariant and model (`GUIDE.md:114-139`). |

**What a clause sees:**
- **References:** `x.now` is what a `&` points to; for a `&mut`, `x.old` is the value at the call and `x.new` the value when the borrow ends (`GUIDE.md:99`, `REFERENCE.md:153`).
- **`result`:** the return value in `ensures` (`GUIDE.md:66`).
- **`specs.NAME`:** whatever `specs/Lib.antt` exports. `pub mod File` does *not* give `specs.File.name`; use `pub from File use *` or `pub use Rattle.CRATE.specs.File as file` (`REFERENCE.md:176`).
- **`types.NAME`:** compiler-generated AnTT definitions for your types and constants, e.g. `types.LIMIT`. In a module it is `types.m-NAME` (`GUIDE.md:68`, `errors.md:32`).
- **Prelude:** `RattleGenerated.Prelude` (`rattle/logic/generated/src/Prelude.antt`). Its `ℕ` is `Prim.Native.Nat`'s and its `length` is `native.List`'s, not `std.Nat`/`std.List`'s (`REFERENCE.md:126`, `:174`).
- **Imports in `.rt`:** `ghost { from std.List use map };`. A clause can't write a whole path like `std.List.map` (`REFERENCE.md:109`, `:172`). A `ghost` block can't import a library-named thing without `as` (`REFERENCE.md:178`).

**Notation and types:**
- **Operators:** `≡` equality, `×` and, `⊎` or, `→` implies (`GUIDE.md:71`). Also `≢`, `¬`, `⊥`, `⊤`, `tt`.
- **`ℕ`:** unsigned ints; `-` stops at 0, `/0` is 0, `^` is power, `--` starts a comment (`THREAT_MODEL_DETAILS.md:119`).
- **`ℤ`:** signed ints with their own operators: `x <ℤ pos 100`, `x +ℤ pos 1`; -5 is `pos 0 -ℤ pos 5` (`REFERENCE.md:113`).
- **`bool`:** is `Bool`, not a proposition. Write `b ≡ true` or `result ≡ ltb a 3` (`SKILL.md:146`).
- **Collections:** `Vec<T>` and `[T; N]` are `List T`. `xs[i]` gives `get_elem? xs i ≡ Some v`, and a write gives `set xs i v` (`SKILL.md:147`).
- **Floats:** `f64` is `Float`; the default tactic knows no float laws (`SKILL.md:148`).
- **Shapes:** tuples are flat, `.0 .1 .2`; `Box<T>` is just `T` (`SKILL.md:152-153`).
- **Bit ops on `u32`:** `bit_and a b`, `x * 2 ^ k % 2 ^ 32`, `x / 2 ^ k`, `2 ^ 32 - 1 - x` (`SKILL.md:155`).
- **AnTT syntax:**
  - Application without parens: `f a b`; `length xs.now`.
  - "Put spaces around every operator" (`SKILL.md:156`): `a+b` is one name, and `[1` is a parse error (`skills/antt/SKILL.md:147`). Lists are written `[ x ]`.
  - `λ x. e`; `elim e [ p ↦ a | q ↦ b ]`.
  - A multi-line clause has to start below its `{` (`REFERENCE.md:149`).
- **Reserved words** need `«data»`-style marks as parameter names (`REFERENCE.md:111`).

**Operator obligations.** Nothing below is checked at run time (`GUIDE.md:199-211`, `REFERENCE.md:401-413`):

| You write | You prove | Goal name form (`derivation/README.md:44`) |
|---|---|---|
| `a + b`, `a - b`, `a * b`, `-a` | no overflow | `overflow_add-sum` etc. |
| `a / b`, `a % b` | `b ≠ 0` and quotient doesn't overflow | `nonzero_div-q` |
| `a << n`, `a >> n` | `0 ≤ n <` bit width | |
| `a[i]` | `i` in bounds | `in_bounds-a` |
| `&a[i..j]` | range in bounds; on text, on char boundaries | |
| `n as u8` | fits (a `usize` may be 32-bit without `#![targets("x86_64-linux")]`) | `cast-small` |
| `f32`/`f64` arithmetic | result isn't NaN | `not_nan_add-x` |

**Escapes and exemptions:**
- Wrap with `wrapping_add` and friends. Use `std::num::MaybeNan<f64>` to allow NaN. Only operators and `f64::sqrt` rule out NaN, so `mul_add`, `hypot`, iterator `sum` and a generic `Add` can still yield NaN (`REFERENCE.md:411-413`).
- No goal for: unsigned division by a nonzero literal, a literal shift < width, or a literal index < a literal array length (`derivation/README.md:46`).
- `Simd` operators need no proof; lanes wrap or may be NaN (`GUIDE.md:262`).
- In the Rust dialect, operators are checked at run time and panic, so they leave no goal (`rattle/tests/dialect/README.md:3`, table at `:39-65`).

**Linearity:** types are linear unless `Drop` or `Copy`. Write `#[derive(Drop)]`, `T: Drop`, `impl Fn(u8) + Drop`, `Box<dyn S + Drop>` (`GUIDE.md:213-232`, `SKILL.md:214`).

**Panics:** abort with `SIGILL`, with no unwinding. A stack overflow is `SIGTRAP` (`GUIDE.md:236`).

**`core` contract notation table** (`rattle/library/core/README.md:15-56`):
- `x.now`, `x.old`/`x.new`.
- `total_if`/`panics_only_if`; `spec defaults`; `this-call.lock_limit`; `AreAlive stages this-call`; `partial_triple`/`total_triple`; `acquiring`/`releasing`.
- `requires io`/`ensures io` ("`main`'s `ensures io` has just `io.log`").
- `always io`, with std's two forms: `Own` (function opens no file) and `Kept`.
- For unsafe code: `requires*`/`ensures*`, `spec rows`, `x-model`/`x-mir`, `T-name`/`Self-mir`, `T-decode ends`, `lifetime-a`, `D-is_total`. `impl Owns` has `Value`/`decode`/`definition`, plus `agrees`, `is_elastic`.

## 5. The `max` example, verbatim (`rattle/tests/programs/separate/a/`)

These are byte-for-byte copies. Each file ends with a single trailing newline (checked with `tail -c1`). The crate name is `a`, from the rule name, and `proofs/Lib.antt` hard-codes `Rattle.a.…`. If you rename the crate, change those imports. The BUILD file uses the in-repo label `//bazel:rules.bzl`; from an outside module use `@rattle//bazel:rules.bzl` (see §2). The crate also contains `best`, `Tally` and `ready`, and `proofs/Lib.antt` answers all of them.

Sizes from the tree: BUILD.bazel 149 B, src/lib.rt 1323 B, specs/Lib.antt 222 B, proofs/Lib.antt 1090 B.

### `rattle/tests/programs/separate/a/BUILD.bazel`
```
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

load("//bazel:rules.bzl", "rattle_library")

rattle_library(
    name = "a",
)
```

### `rattle/tests/programs/separate/a/src/lib.rt`
```rattle
// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The bottom crate. `best` calls back into crates that don't exist yet.

use core::marker::Model;

pub trait Score {
    ghost value: { Self → ℕ };

    fn score(&self) -> u8
        ensures { result ≡ value self.now };
}

pub fn best<T: Score>(x: &T, y: &T) -> u8
    ensures { result ≡ specs.larger (T-Score.value x.now) (T-Score.value y.now) }
    total_if { T-Score.score-total_if this-call x × T-Score.score-total_if this-call y }
    panics_only_if { T-Score.score-allows this-call x panic ⊎ T-Score.score-allows this-call y panic }
{
    max(x.score(), y.score())
}

#[inline]
#[total]
pub fn max(x: u8, y: u8) -> u8
    ensures { result ≡ specs.larger x y }
{
    if x < y { y } else { x }
}

#[derive(Drop)]
#[total]
pub struct Tally {
    count: u8,
}

impl Model for Tally {
    ghost Value = { ℕ };
    ghost Tally = { λ count. count };
}

impl Tally {
    #[total]
    pub fn new(count: u8) -> Tally
        ensures { result ≡ count }
    {
        Tally { count }
    }

    #[total]
    pub fn count(&self) -> u8
        ensures { result ≡ self.now }
    {
        self.count
    }
}

#[total]
pub async fn ready(x: u8) -> u8
    ensures { result ≡ x }
{
    pause().await;
    x
}

#[total]
async fn pause() {}
```

### `rattle/tests/programs/separate/a/specs/Lib.antt`
```antt
-- Copyright 2026 Anthropic PBC
-- SPDX-License-Identifier: Apache-2.0

from Prim.Native.Nat use ℕ
from native.Bool use ltb
from std.Bool use cond

abbrev pub larger : ℕ → ℕ → ℕ
larger x y = cond (ltb x y) y x
```

### `rattle/tests/programs/separate/a/proofs/Lib.antt`
```antt
-- Copyright 2026 Anthropic PBC
-- SPDX-License-Identifier: Apache-2.0

from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

use Rattle.a.crate.needs as needs
from Rattle.a.contracts use pause-future-Hidden
from std.Logic use inl, inr
from std.Path use refl

pub best {𝓁} : (generics : _) → needs.best-needs {𝓁} generics
best _ = record {
  score-ends = λ _ both. both.0;
  score-allowed = λ _. inl;
  score-2-ends = λ _ both. both.1;
  score-2-allowed = λ _. inr;
  returns = λ known. grind_qf;
}

pub max {𝓁} : needs.max-needs {𝓁}
max = record { returns = λ known. elim known.if-x-y.branch [ inl way ↦ grind_qf | inr way ↦ grind_qf ] }

pub impl-Tally-new {𝓁} : needs.impl-Tally-new-needs {𝓁}
impl-Tally-new = record { returns = λ _. refl }

pub impl-Tally-count {𝓁} : needs.impl-Tally-count-needs {𝓁}
impl-Tally-count = record { returns = λ known. grind_qf }

pub ready {𝓁} : ⦃hidden : pause-future-Hidden {𝓁}⦄ → needs.ready-needs {𝓁}
ready = record { returns = λ _. record { lower = refl } }
```

How the GUIDE explains `max`'s proof (`GUIDE.md:160-163`):
- `needs.max-needs` is a generated record with one field per goal.
- `λ known. ..` receives the facts; `known.if-x-y.branch` says which way the `if` went.
- `elim` is like `match`, and `grind_qf` closes each arm.
- The first two lines are boilerplate. The name after `mod` is `proofs` in `Lib.antt`, and `a` is the crate name.

The sibling crates `separate/b` and `separate/c` depend on `a`. `c` is the copy-from example for total recursive types with `Drop` sizes (`skills/rattle/SKILL.md:166`). `separate/BUILD.bazel` only defines a `pausing_rattle` genrule used by `study.sh`.

**Lab reproduction:** copy the four files into a package of an outside module. Change the `load` label to `@rattle//bazel:rules.bzl`. Keep the rule name `a` or rename the `Rattle.a` imports. Then run `bazel build //PKG:a` and `bazel run //PKG:a.dev` [INFERENCE: not executed here].

## 6. Threat model (condensed, complete list of headings and holes)

Sources: `rattle/docs/THREAT_MODEL.md` (summary, 7683 B) and `rattle/docs/THREAT_MODEL_DETAILS.md` (78844 B).

**Design goal.** You can trust a program without reading its proofs, "even if their author is careless or looking for a shortcut". Proofs can't contain holes or add axioms, and specs can't depend on `proofs/`. You must still review contracts, specs and any imported `lemmas/` (`THREAT_MODEL.md:3-5`). The adversary is the author of `proofs/` (`DETAILS.md:89-91`).

**Out of scope** (`DETAILS.md:95-99`):
- hostile `src/`, `specs/`, build file or command line, including a dependency's macros;
- a hostile Bazel module ("can make any claim pass");
- the build machine (forged, stale or corrupt caches, FS races).

**What a proved build guarantees** (`THREAT_MODEL.md:9-17`, `DETAILS.md:10-17`). Each run has no UB for any input or schedule, meets `main`'s contract, doesn't panic if the contract says so, and terminates if `main` is total and no thread is starved. Limits on that:
- **Resource exhaustion:** stack, heap, threads and generic tables can still run out. "the backend's theorem allows a stack overflow at any call", so a program that overflows immediately "satisfies any contract" (`THREAT_MODEL.md:15`). A body that always OOMs meets any `ensures`, even `#[total]` (`DETAILS.md:25-32`).
- **Heap safety comes from library contracts:** heap overflow, use-after-free and double-free are ruled out by the library contracts (`core`, `alloc`, `heap`, `global`, `std`), not by MIR UB (`DETAILS.md:19`).
- **Not claimed:** time, memory, side channels. IO contracts describe syscalls, not disk contents (`THREAT_MODEL.md:17`).

**Trusted base** (`THREAT_MODEL.md:21-29`; full table `DETAILS.md:204-234`):
- AnTT's kernel, elaborator and cache. These are new, and "no person has read the kernel line by line".
- The front end: lowering to MIR and reading contracts.
- The definitions: MIR semantics, program logic, theorem statements, std contracts.
- The x86/Linux model: tested, not proven.
- The driver.
- The `rattle` executable, its bootstrap, and the AnTT and musl it links.
- Bazel, its rules, caches and SHA-256, plus prechecked proofs if `--define checked=take`.
- Listed axioms.
- With `asm fn`: `logic/assembly`'s instruction semantics.
- Linux syscall description.
- The borrow checker and the proof generator are *not* trusted, because AnTT checks their output (`THREAT_MODEL.md:29`).

**Machine assumptions** (`THREAT_MODEL.md:33-41`, `DETAILS.md:236-248`):
- an x86-64-v3 CPU covered by the model (Intel from Haswell/Gracemont, AMD from Zen; no SEV/TDX);
- a kernel that behaves as Linux 6.18 intends;
- no debugger, and no other process modifying memory;
- no special files (e.g. `/proc/self/mem`), even via symlink;
- fds 0/1/2 open at startup;
- rlimits leave room, and no seccomp filter blocks needed calls;
- only certain signals;
- the model misses some rare executions, and the AnTT copy of the Lean model is assumed equivalent.

**Foreign code (FFI):**
- Each foreign function's contract becomes an axiom, and one false axiom voids everything, including memory safety. They are printed and written to `NAME.verdict.axioms` (`THREAT_MODEL.md:45`).
- A safe import with no clause is assumed safe at any arguments. Aliases can make an axiom assume more than it reads (e.g. `type u32 = Nine`).
- Verification goes down to MIR only, so the linker, libc and shims are trusted (`DETAILS.md:67-79`).
- A program that foreign code calls needs `proved = False` (`GUIDE.md:280`).

**Axioms in proofs:**
- Opt-in only. LEM and AC are believed consistent with AnTT but not proven; the usual cubical model refutes LEM (`DETAILS.md:81-87`).
- Rattle's own logic, library and compiler use none (`THREAT_MODEL.md:49`).

**Known holes, summary list** (`THREAT_MODEL.md:53-57`):
1. **Stale AnTT caches.** AnTT has accepted false statements from stale files, and this has been used to verify a false contract by running prover steps by hand. After changing a library, delete old files and every `.cache`, then rebuild. None are known under Bazel.
2. **Custom axioms.** Inferred parts of your own axiom (tactic, instance, implicit, `unfold`) can change meaning with library order. This verified a false contract even under Bazel. Write them out explicitly.
3. **Editing during a build** can give a verdict for the earlier text. Delete outputs and caches, then rebuild.
4. **Misleading contracts.** Example: `Some LIMIT` binds a variable and matches any `Some`.
5. **Unlinked libraries.** A library that builds can still have a false contract. Rely on it only from a verified program.

**Known holes, full list** (`DETAILS.md:266-283`):
- a library that builds may still have a false contract (foreign, `extern "Rattle"`, `unproved` modules);
- false contracts via a `dyn` whose impl sets a ghost member;
- false contracts via a library closure or `async` block;
- false contracts via a plain function, through a `dyn`/fn-pointer in a bound's binding;
- false contracts via a `dyn` whose trait's contracts quantify over hidden values;
- empty theorems under bounds that source meets but the logic doesn't (`Send`/`Sync`);
- bounds or `dyn` asking more than an honest impl gives;
- by-hand drop passing a `may_dangle` value to a fn pointer or `dyn`;
- front-end miscompiles;
- `.rs` verdicts are about Rattle's layouts;
- named impls reaching the dialect's maps/sets;
- two impls of an `unsafe trait`;
- misleading contracts;
- stale proofs in a copied tree outside Bazel (`--untracked`);
- the `typing` step not enforced outside Bazel;
- a stale `.axioms` file;
- O3 bytes varying when two types share a hash;
- the compiler can hang, OOM or panic inside AnTT.

**Contracts that mislead** (`DETAILS.md:110-203`, highlights):
- Pattern names bind variables (`Some LIMIT`, `Some Color::Red` behind a reference, `Some 1u8`, `Some -1`, `x∷[]`, `n+1`).
- `--` starts a comment, `-` truncates at 0, `/0` = 0.
- `types.LIMIT` tracks code edits.
- Clauses see nothing inside `Cell`/`Mutex`/atomics etc. (so `result ≡ a` holds of two cells).
- An existential over a struct ignores its invariant.
- `.new` in a precondition can make a contract empty.
- An impossible `requires` proves anything.
- `prove!` is not part of any theorem.
- Defense: for a program, write the claim in AnTT yourself and prove `main-guarantee ≡ claim` by `refl` (pattern in `rattle/tests/programs/cat/proofs/Guarantee.antt`, `rattle/tests/programs/allowing/frugal/proofs/Guarantee.antt`) (`DETAILS.md:101-108`).
- Planting bugs to see proofs fail is recommended (`skills/rattle/SKILL.md:222`, `references/large.md:16`).

**What isn't claimed** (`DETAILS.md:250-262`):
- progress before OOM or stack overflow;
- other `cfg`/feature/edition/env choices;
- what `prove!` says;
- what a panic prints;
- wakeups for non-total programs;
- time or memory bounds, or leaks;
- setuid limits;
- hardening (no RELRO);
- side channels;
- secrecy of old bytes;
- final file contents.

**Known front-end bugs** (`DETAILS.md:285-375`):
- Method lookup can silently pick another method (see dialect README "Gotchas in lookup").
- Derived `partial_cmp` calls `cmp`.
- Derive bounds are too loose.
- Function-pointer equality is unreliable.
- `repr(transparent)` is not passed as its field.
- Untyped `f()?` is `()`.
- Safe code can corrupt memory in an unproved build (several `'static`/associated-type escapes).
- Unsafe code can use freed memory in unexpected ways (moving a field out of a `Box`, etc.).

**Testing record** (`THREAT_MODEL.md:67`, `DETAILS.md:377-400`):
- The front end was compared on ~26,000 generated programs, the backend was fuzzed against the MIR interpreter, and AI agents attacked the trait solver, contracts and prover.
- AnTT's kernel had "one morning" of attack. Its elaborator was written by AI agents in December 2026.
- AnTT's cache is "its weakest part": over half of its known false acceptances came through it.
- The audit "found dozens of bugs in the front end, foreign code support and contracts. Some are still open and unlisted" (`THREAT_MODEL.md:67`).

## 7. What is missing (language and library gaps)

From `GUIDE.md:277-283` and `REFERENCE.md:520-528`:
- **Language:** no `static mut`, `union`, `repr(packed)`, `repr(C)` or 128-bit `repr` on enums, `asm!`, `core::arch`, `include_bytes!`. No procedural macros, build scripts or package manager. `GlobalAlloc`, `read_volatile`, `#[link]`, `extern "system"` and statics in `extern` blocks are refused.
- **Standard library:** most usual types, but rarer methods are missing and it can't start a process. `String`, the maps, `VecDeque`, `Rc` and `Arc` take no allocator. `os::linux` lacks `mmap`, `mprotect`, `sigaltstack` and `io_uring`.
- **Library contracts:** the library is proven safe, but most of it has no functional contracts. "you can't prove anything that depends on what some iterators yield" (`GUIDE.md:279`). Many rarer methods have no contract (`skills/rattle/SKILL.md:210`).
- **Verified FFI:** a foreign contract is an axiom, and no theorem covers the executable.
- **Proof generation:** incomplete. Some safe code is unsupported (`rattle/compiler/proving/proof-terms/README.md#what-is-unsupported`), and some valid functions get "compiler bug: the proof generated .. doesn't check".
- **Generic types:** no compile-time check for oversized, too-deep or self-containing generic types; these abort at run time even when proved. Default `max_type_depth` is 128 (`GUIDE.md:242`).
- **Debug info:** function names only, with no line or unwind tables.
- **Very large crates:** one of 3,000 generated functions takes over half of AnTT's step limit, and `rattle` cannot raise it. AnTT's limit is 50,000,000 steps per declaration (`skills/antt/SKILL.md:235`).
- **Hard to prove:** raw pointers need hand proofs in separation logic (`rattle/docs/BY_HAND.md`). Iterator chains, closures capturing `&mut`, `dyn`, `Cell` and match guards are hard to prove (`skills/rattle/SKILL.md:216-217`).
- **Effects, limits and targets:** no stack/heap resource bounds, liveness or constant time. Only x86-64 Linux, no glibc (`README.md:81-90`).
- **Smaller restrictions:** listed in `REFERENCE.md:477-514` ("Other rules").

## 8. Upstream agent skills

The `skills/` tree at the pinned commit (GitHub tree API, `skills` subtree, not truncated):

| File | Bytes |
|---|---|
| `skills/rattle/SKILL.md` | 15928 |
| `skills/rattle/references/errors.md` | 11836 |
| `skills/rattle/references/large.md` | 3397 |
| `skills/rattle/references/lemmas.md` | 12692 |
| `skills/antt/SKILL.md` | 15793 |

There are no other files. In our image they are at `/opt/rattle/skills/rattle/SKILL.md`, `/opt/rattle/skills/rattle/references/{errors,large,lemmas}.md` and `/opt/rattle/skills/antt/SKILL.md`.

**Frontmatter, verbatim:**
- `skills/rattle/SKILL.md:2-4`: `name: rattle`; `description: Write, prove and speed up Rattle programs (.rt files, with specs/ and proofs/ in AnTT). Use for contracts, loop invariants, open goals, proof errors and fast code under a fixed spec.`; `license: Apache-2.0`
- `skills/antt/SKILL.md:2-4`: `name: antt`; `description: Write, check and fix definitions and proofs in AnTT, a cubical type theory with Agda-like syntax. Use for .antt files, antt-project.json, and AnTT errors or goals.`; `license: Apache-2.0`

The README says they "follow the Agent Skills format, so you can copy them into your tool's folder of skills" (`README.md:65`).

**When to load which** (`AGENTS.md:5-8`):
- For Rattle code, contracts or proofs (`.rt`, `specs/`, `proofs/`): read `skills/rattle/SKILL.md`, then the antt skill.
- For AnTT definitions or proofs (`.antt`): read `skills/antt/SKILL.md`.
- The rattle skill says to read `rattle/docs/GUIDE.md` once (~5,000 tokens), search long docs by heading, and not read them whole (`skills/rattle/SKILL.md:11`).
- Its reference files:
  - `errors.md`: for "A message that you don't understand". A symptom → cause → fix table of 36 rows.
  - `large.md`: for "A large program, or fast code under a simple spec … before you write code". A 12-step plan: settle the claim; run, test and time unproved (`proved = False`, `o3 = True`, `whole_program = True`); plain version first; keep heuristics out of the proof; lemmas that cite no goal; split crates at ~1,000 lines; speed order; O3 notes; float error budgets; `asm fn` last; plant bugs.
  - `lemmas.md`: signatures of lemmas in `native.List`, `Rattle.core.specs.Lemmas.Unsafe.Elements`, `Rattle.core.specs.Lemmas.Lists`, `std.List`, bits, floats (`skills/rattle/SKILL.md:241-248`).

**Key rules in the rattle skill:**
- **Never weaken (verbatim, `:24`):** "Never get a pass by weakening a contract, strengthening a `requires`, or adding `proved = False`, `unproved` or `axioms`, unless you were asked to. If a claim can't be proved, say which goal is open and why."
- **Verbatim, `:222`:** "A contract can be too weak and still prove. Cover each case of the result and the new state, then break the body on purpose and check that the build refuses it."
- **Done criterion:** done only when `bazel build` exits 0. `.dev` gives no verdict (`:20`).
- **Never guess goal names:** copy them (`:17`).
- **Imports:** an AnTT file imports nothing by itself, not even `ℕ`, `≡` or `<`. Paste the full import block from `:74-88` into every file (`:72`).
- **Spec definitions:** write `abbrev pub`, also for recursive definitions. A predicate's type ends in `Type 0` (`:90`).
- **Tactics:** they do no induction. Prove spec lemmas by clauses plus a recursive call, make them `pub`, and put them above the `default_tactic` line (`:177`).
- **When `grind` stops:** "If `grind` stops at its own limit, that says nothing of the goal". Cut it into typed `let` steps with `only (…)` (`:185`).
- **Rust habits that fail** (`:212-220`): linear types need `Drop`; operators are goals; iterators, closures and `dyn` are hard to prove; raw pointers need hand proofs; an impl can't add clauses; `println!` needs `#[unconfined]`; pattern names bind variables.
- **Copy-from table** (`:224-237`):
  - `cat` for IO claims;
  - `exprc` and `set` for recursive enums;
  - `slice` sources for sorting;
  - `quadratic/roots` for floats;
  - `counter`/`forks` for threads;
  - `orders`/`dialect/earliest` for trait laws;
  - `BY_HAND.md` for raw pointers;
  - the dialect README for existing Rust code.
- **Lemma search command** (`:206-208`, `:210`): `grep -RnE -A2 '^ *((abbrev|unfoldable) )?pub [^ ]*WORD' antt/lib/native/src antt/lib/src/List* rattle/library/*/specs rattle/logic/{floats,sep}/src/Proofs`. Search with `grep -R` or `rg -L` because many files are symlinks.

**Key rules in the antt skill:**
- **Standalone loop** (`:21-33`): `antt check --allow-holes FILE` while working, `antt check src` to finish. `antt info FILE:L:C`, `antt type`, `antt nf`, `antt fmt`.
- **Exit codes** (`:35`): 0 accepted, 1 refused, 2 wrong call, 3 limit. A `Parse`/`Layout` error voids the whole file, so fix it first.
- **Cache (verbatim, `:35`):** "The cache is trusted; for a verdict on someone else's text, add `--no-cache` and read `antt print --standalone FILE THEOREM`."
- **Definitions are shut** (`:117-125`): add `unfolding f` under the signature, or use `abbrev`. Outside its module, `f` can be opened only if `unfoldable pub`/`abbrev pub`.
- **Two kinds of ℕ** (`:127-138`): prefer native `Prim.Native.Nat`; `omega`/`grind` only do arithmetic on it. Write `suc n`, never `n + 1`, in indices and patterns.
- **Habits-to-drop table** (`:142-169`): `→` not `->`, `λ x. e`, `?name` holes, `◌+◌`, `Type 0`, `×`/`⊎`, `.0` first field, `cond c a b`, `axiom` only if listed.
- **Pitfalls:** a pattern name that is not an in-scope constructor binds a variable (`:173`); `search`/`grind` may invent data (`:177`).
- **Tactic table** (`:183-196`): `omega`, `grind`, `grind_qf`, `cc`, `rw`, `simp`, `search`, `hlevel`, `grw`, `first_of`. "Try `omega`, then `grind`, before a proof by hand" (`:198`).
- **Limits** (`:233-242`): `ResourceLimit` = 50,000,000 steps per declaration; mitigations listed there.
- **Inside a Rattle crate:** "there is no project file: `bazel run //PACKAGE:NAME.dev` stands for `antt check --allow-holes`, and the step limit can't be raised" (`:37`).

## 9. Image paths for every doc cited

| Doc | Upstream path | In our image |
|---|---|---|
| Top README | `README.md` | `/opt/rattle/README.md` |
| Agent entry | `AGENTS.md` (`CLAUDE.md` = `@AGENTS.md`) | `/opt/rattle/AGENTS.md` |
| Rattle README | `rattle/README.md` | `/opt/rattle/rattle/README.md` |
| Guide | `rattle/docs/GUIDE.md` | `/opt/rattle/rattle/docs/GUIDE.md` |
| Reference | `rattle/docs/REFERENCE.md` | `/opt/rattle/rattle/docs/REFERENCE.md` |
| Threat model | `rattle/docs/THREAT_MODEL.md` | `/opt/rattle/rattle/docs/THREAT_MODEL.md` |
| Threat model details | `rattle/docs/THREAT_MODEL_DETAILS.md` | `/opt/rattle/rattle/docs/THREAT_MODEL_DETAILS.md` |
| Proof by hand | `rattle/docs/BY_HAND.md` | `/opt/rattle/rattle/docs/BY_HAND.md` |
| Macros | `rattle/docs/MACROS.md` | `/opt/rattle/rattle/docs/MACROS.md` |
| AnTT primer | `antt/docs/primer.md` | `/opt/rattle/antt/docs/primer.md` |
| AnTT README | `antt/README.md` | `/opt/rattle/antt/README.md` |
| Rattle skill | `skills/rattle/SKILL.md` | `/opt/rattle/skills/rattle/SKILL.md` |
| Skill refs | `skills/rattle/references/*.md` | `/opt/rattle/skills/rattle/references/` |
| AnTT skill | `skills/antt/SKILL.md` | `/opt/rattle/skills/antt/SKILL.md` |
| Outside module | `rattle/tests/outside/` | `/opt/rattle/rattle/tests/outside/` |
| `max` example | `rattle/tests/programs/separate/a/` | `/opt/rattle/rattle/tests/programs/separate/a/` |
| `cat` | `rattle/tests/programs/cat/` | `/opt/rattle/rattle/tests/programs/cat/` |
| word_frequency | `rattle/tests/first_programs/word_frequency/` | `/opt/rattle/rattle/tests/first_programs/word_frequency/` |
| Dialect README | `rattle/tests/dialect/README.md` | `/opt/rattle/rattle/tests/dialect/README.md` |
| core README | `rattle/library/core/README.md` | `/opt/rattle/rattle/library/core/README.md` |
| Derivations README | `rattle/compiler/proving/derivation/README.md` | `/opt/rattle/rattle/compiler/proving/derivation/README.md` |
| Prelude | `rattle/logic/generated/src/Prelude.antt` | `/opt/rattle/rattle/logic/generated/src/Prelude.antt` |
| Bazel rules | `rattle/bazel/rules.bzl`, `rattle/bazel/proofs.bzl` | `/opt/rattle/rattle/bazel/` |
| Compiler | `rattle/build/rattle` (built, not in git) | `/opt/rattle/rattle/build/rattle` (`Containerfile:54`) |

Inside the image, the upstream relative paths in the skills (`rattle/…`, `antt/…`) resolve from `/opt/rattle`.

### What `cat` and `word_frequency` show

- **`cat`** (`rattle/tests/programs/cat/`):
  - The pattern for IO claims. `main` is `#[never_panics]` with `always io { specs.Own specs.Copying io.log }` and `ensures io { specs.Exits result (specs.all_calls io.log) }`. Helpers use `requires io` / `ensures io` over `specs.Behind`, `IsDone` and `HasFailed` (`src/main.rt:14-49`).
  - The specs define the claim over the syscall log (`Exchange`, `bytes_in`, `bytes_out`, `is_transfer`) (`specs/Lib.antt:17-51`).
  - Loop invariants are on `now.io.now` (`proofs/Invariants.antt:14-18`).
  - `proofs/Guarantee.antt` pins the verdict's claim by `refl` against `main-guarantee`, so "This fails if `main` loses a mark or a clause". It also proves `cannot_stop_there`, a sanity check that the spec rejects a bogus run (`proofs/Guarantee.antt:4-41`).
  - BUILD uses the internal `program_test` macro (`//tests:defs.bzl`) with `optimize_too = True`, not `rattle_binary` (`BUILD.bazel:4-12`).
  - `cat/vectored` is a `writev` variant.
- **`word_frequency`** (`rattle/tests/first_programs/word_frequency/`):
  - `#![dialect(Rust)]` ordinary Rust (iterators, closures, `println!`, `sort_by`) with no contracts and no `specs/`/`proofs/`. It is "proved safe without any contracts or handwritten proofs" (`GUIDE.md:37`, `src/main.rt:4`).
  - Proves safety only: it "may still panic, run forever or print the wrong answer" (`GUIDE.md:48`).
  - `expected.txt` is the golden output checked by `program_test`.

## 10. Pinned commit vs `main`

- On 2026-12-21, `git clone` of `https://github.com/anthropics/rattle.git` showed `origin/main` = `3237c1496bb7566637d2bacf51c67d8c984d4e56`. `git rev-list --count 3237c14..origin/main` = `0`.
- The pinned commit *is* `main`: a single commit, "Initial release", dated 2026-12-17 10:59:25 -0800.
- I found no differences. Every path requested in the assignment existed at the pinned commit, so I needed no `main` fallback.
- Other observations:
  - The recursive GitHub tree API for the commit is truncated (`"truncated": true`, 58,240 entries) and omits `skills/`, `x86-model/` and most of `rattle/tests`. List subtrees separately or use a sparse clone.
  - The top level is `AGENTS.md`, `CLAUDE.md`, `LICENSE`, `NOTICE`, `README.md`, `antt/`, `rattle/`, `skills/`, `x86-model/`.
  - Bootstrapping needs `../x86-model` (`rattle/README.md:55`); our image carries the whole repo [INFERENCE from `Containerfile:23-26` fetching the full commit].
  - Upstream's own `.bazelversion` for outside modules is `9.3.1` (`rattle/tests/outside/.bazelversion`).
