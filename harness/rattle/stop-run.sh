#!/bin/bash
# stop-run.sh RUN-ID: stops and removes the container rattle-RUN-ID of a run's build or gate.
#
# Killing systemd-run, or stopping its unit, leaves the Podman container running. Every container
# of a run is named rattle-RUN-ID (by the run dir's ./rattle and by gate.sh), so this finds it.
set -euo pipefail

if [ $# -ne 1 ] || ! [[ $1 =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]; then
  sed -n '2,5s/^# \{0,1\}//p' "$0" >&2
  exit 2
fi

# --time 0: bash as the container's PID 1 ignores SIGTERM, so a grace period only waits 10 s.
command=(podman rm -f --time 0 "rattle-$1")
if grep -q $'^NoNewPrivs:\t1$' /proc/self/status; then
  exec systemd-run --user --wait --collect -q -P --expand-environment=no "${command[@]}"
fi
exec "${command[@]}"
