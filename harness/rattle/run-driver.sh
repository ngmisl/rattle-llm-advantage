#!/bin/bash
# run-driver.sh BINARY [ARGS...]: runs a Rattle binary, such as a run's driver, with core dumps off.
#
# A Rattle panic aborts with SIGILL. Under systemd-coredump that journals a crash, which the desktop
# announces, and stores a core. The kernel skips the coredump pipe only if RLIMIT_CORE is exactly 1
# byte: `ulimit -c 0` doesn't stop the pipe, and bash's `ulimit -c 1` is 1024 bytes (512 in POSIX mode).
# prlimit takes bytes. Standard input, output and the exit status (132 for SIGILL) pass through.
set -euo pipefail

if [ $# -eq 0 ]; then
  sed -n '2,7s/^# \{0,1\}//p' "$0" >&2
  exit 2
fi
exec prlimit --core=1:1 -- "$@"
