#!/bin/bash
# prepare-run.sh RUN-ID TASK [DEST]: makes the run dir of one Arm V (Rattle) coder run.
#
#   RUN-ID  letters, digits, '.', '_' or '-'; names the run dir and the run's Bazel output base
#   TASK    T1, T2 or T3
#   DEST    the run dir to make (default: ~/Work/rattle-exp/runs/RUN-ID); it must not exist yet
#
# Copies template/rattle/TASK and the helpers ./rattle and ./copy-driver to DEST, and appends to
# DEST/.bazelrc the run's own output base plus the disk and repository caches that every run shares.
# Each run dir is mounted at /work, so without its own output base every run would share one Bazel
# output base. The coder builds with DEST/rattle (container rattle-RUN-ID, which stop-run.sh RUN-ID
# stops) and gets a runnable driver with DEST/copy-driver.
#
# Then it pre-warms the run's output base: in a fresh output base it runs the full proved build of the
# untouched template and builds //lib:NAME.dev, so the coder's first build doesn't check the logic and
# the standard library. That takes under a minute if the shared disk cache already has those checks,
# and 11 to 22 minutes if it doesn't. PREWARM=0 skips it. The log is DEST.prewarm.log, beside DEST.
# Exit: 0 made and pre-warmed, 1 DEST exists, 2 usage, 3 the pre-warm build failed (DEST is kept).
set -euo pipefail

usage() {
  sed -n '2,18s/^# \{0,1\}//p' "$0" >&2
  exit 2
}

[ $# -ge 2 ] && [ $# -le 3 ] || usage
run_id=$1
task=$2
[[ $run_id =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || { echo "prepare-run: bad RUN-ID '$run_id'" >&2; exit 2; }
case $task in T1|T2|T3) ;; *) echo "prepare-run: TASK must be T1, T2 or T3, not '$task'" >&2; exit 2 ;; esac

here=$(cd "$(dirname "$(realpath "$0")")" && pwd)
dest=${3:-$HOME/Work/rattle-exp/runs/$run_id}
if [ -e "$dest" ]; then
  echo "prepare-run: $dest already exists; every run gets a fresh dir" >&2
  exit 1
fi
mkdir -p "$(dirname "$dest")"
cp -a "$here/$task" "$dest"
cp -a "$here/rattle" "$here/copy-driver" "$dest/"

cat >> "$dest/.bazelrc" <<EOF

# Added by prepare-run.sh for run $run_id. Frozen like the rest of this file.
# Its own Bazel output base, since every run dir is /work in the container.
startup --output_base=/root/.cache/bazel-runs/$run_id
# Caches shared by all runs in the volume rattle-cache: the logic's and the library's checks are reused.
build --disk_cache=/root/.cache/bazel-disk
common --repository_cache=/root/.cache/bazel-repo
EOF

echo "prepare-run: made $dest ($task). Build in it with ./rattle bazel build //... (container rattle-$run_id, output base /root/.cache/bazel-runs/$run_id)"

if [ "${PREWARM:-1}" = 0 ]; then
  echo "prepare-run: not pre-warmed (PREWARM=0)"
  exit 0
fi
crate=t${task#T}
log=$dest.prewarm.log
start=$(date +%s)
# The output base is new: a run id that was used before gets none of that run's state.
if "$dest/rattle" bash -c "rm -rf /root/.cache/bazel-runs/$run_id && bazel build //... //lib:$crate.dev" > "$log" 2>&1; then
  status=0
else
  status=$?
fi
summary=$(grep -E '^INFO: [0-9]+ processes' "$log" | tail -n 1 | sed 's/^INFO: //' || true)
echo "prepare-run: pre-warm exit=$status wall=$(( $(date +%s) - start ))s ($summary); log $log"
if [ "$status" -ne 0 ]; then
  echo "prepare-run: the pre-warm build failed; see $log" >&2
  exit 3
fi
