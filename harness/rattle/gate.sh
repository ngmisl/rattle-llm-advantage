#!/bin/bash
# gate.sh RUN-DIR: the Arm V (Rattle) mechanical gate for one run dir made by prepare-run.sh.
#
#   (a) Static checks, before any build. It refuses, printing each offending line, if
#       - a frozen file differs from the template (MODULE.bazel, .bazelversion, .bazelrc, ./rattle,
#         ./copy-driver, driver/),
#       - there is a Bazel file outside lib/BUILD.bazel and driver/BUILD.bazel, or lib/BUILD.bazel
#         loads anything but @rattle//bazel:rules.bzl or calls anything but rattle_library/rattle_test,
#       - a coder-owned file (all of lib/) contains an escape hatch: proved = False, proved=False,
#         axioms, #[partial], unproved, extern,
#       - an API fn's signature differs from the frozen one, or it lacks #[total] (or a crate-wide
#         #![total]) or an ensures, or it has a requires.
#   (b) The full proved build, bazel build //..., in the toolchain image, in a container named
#       rattle-RUN-ID (stop-run.sh RUN-ID stops it) with RLIMIT_CORE = 1 byte, with the gate's own
#       flags: no .bazelrc of the run dir is read, and its caches are in the volume GATE_VOLUME,
#       which coders never mount.
#   (c) Prints the build's exit code and every line of its output that mentions an axiom. After a
#       build that exits 0 it copies the driver to RUN-DIR/.gate/driver.bin, beside the stub
#       RUN-DIR/.gate/driver that runs it with RLIMIT_CORE = 1 byte. Run the stub, not driver.bin.
#
# Exit: 0 pass, 1 refused by (a), 2 usage, 3 build failed, 4 a container rattle-RUN-ID is already
# running (a build of the run's own; stop it with stop-run.sh RUN-ID). The log is RUN-DIR/.gate/build.log.
# Environment:
#   GATE_VOLUME         Podman volume for the gate's Bazel caches (default rattle-gate-cache). The
#                       shared rattle-cache is faster at first, but every coder can write to it.
#   GATE_BUILD_ANYWAY=1 also build after (a) refuses, for the record; the exit code stays 1.
#   GATE_STATIC_ONLY=1  stop after (a), with its exit code.
#   RATTLE_IMAGE        the toolchain image (default localhost/rattle-toolchain:latest).
set -uo pipefail

usage() {
  sed -n '2,28s/^# \{0,1\}//p' "$0" >&2
  exit 2
}

[ $# -eq 1 ] || usage
[ -d "$1" ] && [ -f "$1/MODULE.bazel" ] || { echo "gate: $1 is not a run dir" >&2; exit 2; }
run_dir=$(realpath "$1")
template=$(cd "$(dirname "$(realpath "$0")")" && pwd)
volume=${GATE_VOLUME:-rattle-gate-cache}
image=${RATTLE_IMAGE:-localhost/rattle-toolchain:latest}

# The run id is in the output base line that prepare-run.sh added.
run_id=$(sed -n 's|^startup --output_base=/root/.cache/bazel-runs/\([A-Za-z0-9][A-Za-z0-9._-]*\)$|\1|p' "$run_dir/.bazelrc" | head -n 1)
if [ -z "$run_id" ]; then
  echo "gate: REFUSED: $run_dir/.bazelrc has no output base line from prepare-run.sh"
  exit 1
fi

echo "gate: run $run_id in $run_dir"

# ---- (a) static checks
python3 - "$run_dir" "$template" "$run_id" <<'PY'
import ast, os, re, sys

run, template, run_id = sys.argv[1:4]
problems = []

def refuse(where, line, why):
    problems.append(f"{where}: {why}\n    {line.rstrip()}")

def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()

# Which task this is: the one whose frozen MODULE.bazel the run's equals.
task = None
for t in ("T1", "T2", "T3"):
    if os.path.exists(os.path.join(template, t, "driver", "BUILD.bazel")) and \
       read(os.path.join(template, t, "MODULE.bazel")) == read(os.path.join(run, "MODULE.bazel")):
        task = t
if task is None:
    print("gate: REFUSED: MODULE.bazel matches no task's frozen MODULE.bazel")
    sys.exit(1)
tdir = os.path.join(template, task)

# Frozen files.
expected_rc = read(os.path.join(tdir, ".bazelrc")) + f"""
# Added by prepare-run.sh for run {run_id}. Frozen like the rest of this file.
# Its own Bazel output base, since every run dir is /work in the container.
startup --output_base=/root/.cache/bazel-runs/{run_id}
# Caches shared by all runs in the volume rattle-cache: the logic's and the library's checks are reused.
build --disk_cache=/root/.cache/bazel-disk
common --repository_cache=/root/.cache/bazel-repo
"""
frozen = {".bazelrc": expected_rc, "rattle": read(os.path.join(template, "rattle")),
          "copy-driver": read(os.path.join(template, "copy-driver"))}
for rel in ("MODULE.bazel", ".bazelversion"):
    frozen[rel] = read(os.path.join(tdir, rel))
for root, _, files in os.walk(os.path.join(tdir, "driver")):
    for name in files:
        path = os.path.join(root, name)
        frozen[os.path.relpath(path, tdir)] = read(path)
for rel, text in sorted(frozen.items()):
    path = os.path.join(run, rel)
    if not os.path.isfile(path):
        refuse(rel, "(missing)", "a frozen file is missing")
    elif read(path) != text:
        mine, theirs = text.splitlines(), read(path).splitlines()
        first = next((i for i in range(max(len(mine), len(theirs)))
                      if i >= len(mine) or i >= len(theirs) or mine[i] != theirs[i]), 0)
        shown = theirs[first] if first < len(theirs) else "(the template has more lines)"
        refuse(f"{rel}:{first + 1}", shown, "a frozen file was changed")
for root, _, files in os.walk(os.path.join(run, "driver")):
    for name in files:
        rel = os.path.relpath(os.path.join(root, name), run)
        if rel not in frozen:
            refuse(rel, "(extra file)", "a file was added to the frozen driver")

# Bazel files: only the two packages of the template.
bazel_names = {"BUILD", "BUILD.bazel", "REPO.bazel", "WORKSPACE", "WORKSPACE.bazel", "WORKSPACE.bzlmod",
               "MODULE.bazel", ".bazelignore"}
skip = {".gate"}
for root, dirs, files in os.walk(run):
    dirs[:] = [d for d in dirs if not (os.path.islink(os.path.join(root, d)) or
                                       (root == run and (d in skip or d.startswith("bazel-"))))]
    for name in files:
        rel = os.path.relpath(os.path.join(root, name), run)
        if rel in ("MODULE.bazel", "lib/BUILD.bazel", "driver/BUILD.bazel"):
            continue
        if name in bazel_names or name.endswith(".bzl"):
            refuse(rel, "(file)", "a Bazel file outside lib/BUILD.bazel and driver/BUILD.bazel")

# Escape hatches in every coder-owned file.
hatches = [("proved = False", "proved = False"), ("proved=False", "proved=False"), ("axioms", "axioms"),
           ("#[partial]", "#[partial]"), ("#![partial]", "#![partial]"), ("unproved", "unproved"),
           ("extern", "extern")]
lib = os.path.join(run, "lib")
for root, _, files in os.walk(lib):
    for name in sorted(files):
        path = os.path.join(root, name)
        rel = os.path.relpath(path, run)
        for number, line in enumerate(read(path).splitlines(), 1):
            for needle, label in hatches:
                if needle in line:
                    refuse(f"{rel}:{number}", line, f"escape hatch `{label}`")

# lib/BUILD.bazel: Rattle's rules only, and no attribute that skips or weakens a proof.
build = os.path.join(lib, "BUILD.bazel")
banned_attrs = {"proved", "unproved", "unproved_tests", "axioms", "cc_deps", "rust_deps", "logic",
                "proves_on_build", "needs_type_depth"}
try:
    module = ast.parse(read(build))
    for node in module.body:
        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)):
            refuse(f"lib/BUILD.bazel:{node.lineno}", ast.get_source_segment(read(build), node) or "",
                   "only load(...), rattle_library(...) and rattle_test(...) are allowed")
            continue
        call, name = node.value, node.value.func.id
        if name == "load":
            first = call.args[0].value if call.args and isinstance(call.args[0], ast.Constant) else None
            if first != "@rattle//bazel:rules.bzl":
                refuse(f"lib/BUILD.bazel:{node.lineno}", f"load({first!r}, ...)", "loads something but Rattle's rules")
        elif name in ("rattle_library", "rattle_test"):
            for keyword in call.keywords:
                if keyword.arg is None or keyword.arg in banned_attrs:
                    refuse(f"lib/BUILD.bazel:{keyword.value.lineno}", f"{keyword.arg} = ...",
                           "an attribute that skips or weakens a proof, or adds foreign code")
        else:
            refuse(f"lib/BUILD.bazel:{node.lineno}", f"{name}(...)", "only rattle_library and rattle_test may be called")
except (OSError, SyntaxError) as error:
    refuse("lib/BUILD.bazel", str(error), "can't be read as a BUILD file")

# The API fns of lib/src/lib.rt.
api = {
    "T1": {"encode": "pub fn encode(n: u64, out: &mut [u8; 9]) -> usize",
           "decode": "pub fn decode(input: &[u8]) -> Result<(u64, usize), DecodeError>"},
    "T2": {"sum": "pub fn sum(amounts: &[u64]) -> Option<u64>",
           "fee": "pub fn fee(inputs: &[u64], outputs: &[u64]) -> Result<u64, FeeError>",
           "transfer": "pub fn transfer(from: u64, to: u64, amount: u64) -> Option<(u64, u64)>"},
    "T3": {"barrett_reduce": "pub fn barrett_reduce(a: i16) -> i16",
           "to_canonical": "pub fn to_canonical(a: i16) -> u16"},
}[task]

# The frozen items besides the fns: constants, and enums with their variants in order.
frozen_items = {
    "T1": [r"pub\s+enum\s+DecodeError\s*\{\s*Truncated\s*,\s*NonCanonical\s*,?\s*\}"],
    "T2": [r"pub\s+const\s+MAX_MONEY\s*:\s*u64\s*=\s*2_100_000_000_000_000\s*;",
           r"pub\s+enum\s+FeeError\s*\{\s*InvalidAmount\s*,\s*Overspend\s*,?\s*\}"],
    "T3": [r"pub\s+const\s+Q\s*:\s*i16\s*=\s*3329\s*;"],
}[task]
frozen_names = {"T1": ["DecodeError"], "T2": ["MAX_MONEY", "FeeError"], "T3": ["Q"]}[task]

def strip_comments(text):
    """Blanks out comments, keeping offsets and line breaks; string literals are left alone."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                out[i] = " "
                i += 1
        elif text.startswith("/*", i):
            depth = 0
            while i < n:
                if text.startswith("/*", i):
                    depth += 1
                    out[i] = out[i + 1] = " "
                    i += 2
                elif text.startswith("*/", i):
                    depth -= 1
                    out[i] = out[i + 1] = " "
                    i += 2
                    if depth == 0:
                        break
                else:
                    if text[i] != "\n":
                        out[i] = " "
                    i += 1
        elif text[i] == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
        else:
            i += 1
    return "".join(out)

def balanced(text, i, opening, closing):
    """The index after the group that opens at text[i]."""
    depth = 0
    while i < len(text):
        if text[i] == opening:
            depth += 1
        elif text[i] == closing:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)

def line_of(text, i):
    return text.count("\n", 0, i) + 1

clause = re.compile(r"(?<![A-Za-z0-9_])(ensures|requires|total_if|panics_only_if|spec|always|canceled)\b\*?")
root_rt = os.path.join(lib, "src", "lib.rt")
if not os.path.isfile(root_rt):
    refuse("lib/src/lib.rt", "(missing)", "the crate root lib/src/lib.rt is missing")
else:
    raw = read(root_rt)
    code = strip_comments(raw)
    raw_lines = raw.splitlines()
    # A crate-wide #![total] counts only at the top, before any item's braces (not inside a module).
    crate_mark = re.search(r"#!\[\s*total\s*\]", code)
    crate_total = crate_mark is not None and "{" not in code[:crate_mark.start()]
    for pattern, name in zip(frozen_items, frozen_names):
        found = list(re.finditer(pattern, code))
        named = list(re.finditer(r"\b(const|enum|struct|type|static)\s+" + name + r"\b", code))
        if len(found) != 1 or len(named) != 1:
            at = named[0].start() if named else 0
            refuse(f"lib/src/lib.rt:{line_of(code, at)}", raw_lines[line_of(code, at) - 1] if named else f"({name})",
                   f"`{name}` must be declared once, exactly as in the frozen API")
    for name, signature in api.items():
        where = [m for m in re.finditer(r"\bfn\s+" + name + r"\b", code)]
        if len(where) != 1:
            refuse("lib/src/lib.rt", f"fn {name}", f"expected exactly one fn `{name}`, found {len(where)}")
            continue
        at = where[0].start()
        # Its attributes and `pub`: back over whitespace, `pub` and #[...] groups.
        start = code.rfind("\n", 0, at) + 1
        head = code[start:at]
        attributes = [re.sub(r"\s+", "", a) for a in re.findall(r"#!?\[[^\]]*\]", head)]
        head = re.sub(r"#!?\[[^\]]*\]", "", head)
        j = start
        while True:
            k = j - 1
            while k >= 0 and code[k].isspace():
                k -= 1
            if k >= 0 and code[k] == "]":
                depth, m = 0, k
                while m >= 0:
                    if code[m] == "]":
                        depth += 1
                    elif code[m] == "[":
                        depth -= 1
                        if depth == 0:
                            break
                    m -= 1
                if m >= 1 and code[m - 1] == "#":
                    attributes.append(re.sub(r"\s+", "", code[m - 1:k + 1]))
                    j = m - 1
                    continue
            break
        # The signature: `fn name(...)`, then `-> type` up to the first clause or the body.
        paren = code.index("(", at)
        after = balanced(code, paren, "(", ")")
        i = after
        clauses, body, sig_end = [], None, None
        while i < len(code):
            if code[i].isspace():
                i += 1
                continue
            match = clause.match(code, i)
            if match:
                sig_end = i if sig_end is None else sig_end
                brace = code.find("{", match.end())
                clauses.append((match.group(0), line_of(code, i)))
                if brace < 0:
                    break
                i = balanced(code, brace, "{", "}")
                continue
            if code[i] == "{":
                body = i
                break
            i += 1
        returns = code[after:(sig_end if sig_end is not None else i)]
        sig = re.sub(r"\s+", " ", (head + code[at:after] + returns).strip())
        sig = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", sig))
        line = line_of(code, at)
        shown = raw_lines[line - 1] if line - 1 < len(raw_lines) else ""
        if sig != signature:
            refuse(f"lib/src/lib.rt:{line}", shown, f"signature differs from the frozen `{signature}` (read as `{sig}`)")
        if "#[total]" not in attributes and not crate_total:
            refuse(f"lib/src/lib.rt:{line}", shown, f"API fn `{name}` lacks #[total]")
        if not any(c.startswith("ensures") for c, _ in clauses):
            refuse(f"lib/src/lib.rt:{line}", shown, f"API fn `{name}` has no ensures")
        for c, at_line in clauses:
            if c.startswith("requires"):
                refuse(f"lib/src/lib.rt:{at_line}", raw_lines[at_line - 1], f"API fn `{name}` has a requires")

if problems:
    print(f"gate: REFUSED ({task}): {len(problems)} problem(s)")
    for p in problems:
        print("  " + p)
    sys.exit(1)
print(f"gate: static checks passed ({task}: {', '.join(api)} are #[total] with an ensures and no requires)")
PY
static=$?
if [ "${GATE_STATIC_ONLY:-0}" = 1 ]; then
  exit $(( static == 0 ? 0 : 1 ))
fi
if [ "$static" -ne 0 ] && [ "${GATE_BUILD_ANYWAY:-0}" != 1 ]; then
  exit 1
fi

# ---- (b) the full proved build, in a container that mounts only the run dir and the gate's volume
host() {
  # Rootless Podman fails under no_new_privs, and the user's systemd manager doesn't have it. Without
  # --expand-environment=no, systemd-run would expand ${VAR} and $$ in the script below.
  if grep -q $'^NoNewPrivs:\t1$' /proc/self/status; then
    systemd-run --user --wait --collect -q -P --expand-environment=no "$@"
  else
    "$@"
  fi
}
if host podman container exists "rattle-$run_id"; then
  echo "gate: a container rattle-$run_id is running; stop it with stop-run.sh $run_id, then gate again"
  exit 4
fi
mkdir -p "$run_dir/.gate"
rm -f "$run_dir/.gate/driver" "$run_dir/.gate/driver.bin"
script='
out=/root/.cache/gate/'"$run_id"'
flags=(--noworkspace_rc --nohome_rc --nosystem_rc --output_base="$out")
build=(--incompatible_strict_action_env --sandbox_default_allow_network=false --keep_going
       --disk_cache=/root/.cache/gate-disk --repository_cache=/root/.cache/gate-repo
       --lockfile_mode=off --symlink_prefix=/ --color=no --curses=no --show_progress_rate_limit=60)
start=$(date +%s)
bazel "${flags[@]}" build "${build[@]}" //...
rc=$?
echo "gate-build: exit=$rc wall=$(( $(date +%s) - start ))s"
if [ "$rc" -eq 0 ]; then
  file=$(bazel "${flags[@]}" cquery "${build[@]}" --output=files //driver:driver 2>/dev/null | head -n 1)
  cp -L "$out/execroot/_main/$file" /work/.gate/driver.bin && echo "gate-build: copied $file"
fi
exit $rc
'
host podman run --rm -i --name "rattle-$run_id" --ulimit core=1:1 -v "$volume:/root/.cache" -v "$run_dir:/work:z" -w /work \
  -e USE_BAZEL_VERSION="$(cat "$template/T1/.bazelversion")" "$image" bash -c "$script" \
  > "$run_dir/.gate/build.log" 2>&1
rc=$?
if [ -f "$run_dir/.gate/driver.bin" ]; then
  # The same stub as copy-driver's: a Rattle panic (SIGILL) then stores no core and fires no notice.
  cat > "$run_dir/.gate/driver" <<'EOF'
#!/bin/sh
# Runs driver.bin beside this file with RLIMIT_CORE = 1 byte, so a Rattle panic (SIGILL) stores no
# core dump and fires no desktop crash notice. Invoke this file, never driver.bin itself.
exec prlimit --core=1:1 -- "$(dirname "$(readlink -f "$0")")/driver.bin" "$@"
EOF
  chmod 755 "$run_dir/.gate/driver"
fi

# ---- (c) the exit code, the axioms and the binary
echo "gate: build exit code $rc (log: $run_dir/.gate/build.log)"
grep -E '^gate-build: ' "$run_dir/.gate/build.log" | sed 's/^/  /'
axioms=$(grep -i 'axiom' "$run_dir/.gate/build.log")
if [ -n "$axioms" ]; then
  echo "gate: lines that mention an axiom:"
  printf '%s\n' "$axioms" | sed 's/^/  /'
else
  echo "gate: no line of the build output mentions an axiom"
fi
if [ "$rc" -ne 0 ]; then
  echo "gate: errors and open goals (the first 40 such lines of the log):"
  grep -E '^(ERROR|error|Error in fail)|^    goal ' "$run_dir/.gate/build.log" | head -n 40 | sed 's/^/  /'
fi
if [ "$static" -ne 0 ]; then
  echo "gate: FAIL (refused by the static checks; built only for the record)"
  exit 1
fi
if [ "$rc" -ne 0 ]; then
  echo "gate: FAIL (the proved build failed)"
  exit 3
fi
if [ -f "$run_dir/.gate/driver.bin" ]; then
  echo "gate: verified driver: run $run_dir/.gate/driver (driver.bin sha256 $(sha256sum "$run_dir/.gate/driver.bin" | cut -c1-16))"
fi
echo "gate: PASS"
exit 0
