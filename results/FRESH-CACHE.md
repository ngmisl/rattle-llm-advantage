# Fresh-cache re-gate of the six Rattle verdicts (2026-12-21, after scoring)

The six arm V gate verdicts quoted in the report were first produced in the gate's shared, warm
cache volume (the coders' gate builds took 36 to 127 s in that warm cache). A cached verdict can be
stale: Rattle's own threat model lists edits during a build among its known holes. So, before the
results were published, scratch copies of the six final artifacts (`lib/` unchanged; `.gate/`,
`bazel-*` and `out/` left out) were gated again with the frozen `gate.sh`, in a newly created, empty
Podman volume (`GATE_VOLUME=rattle-gate-cold-e1`), one at a time.

| Run | Gate exit | Wall | Actions (81 each) | Driver SHA-256 (prefix) | Same driver as the original gate |
|---|---:|---:|---|---|---|
| V-T3-a | 0 | 1,151 s | 69 executed, 12 internal | `f287f7edf0d1f12e` | yes |
| V-T3-b | 0 | 55 s | 57 disk-cache hits, 12 executed, 12 internal | `d3e3dfc5f7277a6e` | yes |
| V-T2-a | 0 | 50 s | 56 disk-cache hits, 13 executed, 12 internal | `221c6b58cb6faa22` | yes |
| V-T2-b | 0 | 49 s | 56 disk-cache hits, 13 executed, 12 internal | `b83fbd162d56167e` | yes |
| V-T1-a | 0 | 53 s | 56 disk-cache hits, 13 executed, 12 internal | `e63d72ed59ccf3ac` | yes |
| V-T1-b | 0 | 40 s | 57 disk-cache hits, 12 executed, 12 internal | `ecf37622e48044f8` | yes |

The first run started from nothing, so it re-checked Rattle's logic, core and standard library as
well as the crate. The five after it took the library results from that same fresh volume (the disk
cache hits) and re-proved their own crate. The build logs give only counts (81 total, minus the cache
hits, minus 12 internal), so naming the 12 or 13 executed actions is an inference: it matches the
harness measurement of an edit-and-rebuild, where 12 actions ran (the crate's contracts and
theorems, the driver theorem and the verdict). No action in any of the six came from the cache the
original gates used.

Result: all six verdicts reproduce from an empty cache, and every verified driver is byte-identical
to the one the original gate produced.
