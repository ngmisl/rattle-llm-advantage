# Deviations from the protocol

## D1: account rate limit paused four agents (2026-12-21)

At about 16:48 CET the model provider returned `429 rate_limit_error` to every running subagent at
once, with `retry-after` 7,277 to 7,307 s (about 2 h 01 min). Four were mid-task and stopped
without output. They were resumed at 18:59:52 CET, so the pause in their logs is about 2 h 11 min.

| Agent | Run | Started (CET) | Cut (CET) | State at cut |
|---|---|---|---|---|
| CoderVT1b | V-T1-b coder | 16:38 | 16:48 | `lib/` partly written, gate not yet green (9 min 58 s in) |
| ReviewRT1b | R-T1-b review 1 | about 16:31 | 16:48 | no verdict |
| ReviewVT2b | V-T2-b review 1 | 16:47 | 16:48 | no verdict |
| ReviewVT3b | V-T3-b review 1 | 16:46 | 16:48 | no verdict |

Checked before resuming: no `rattle-*` container left running, run dirs unchanged since the cut
(newest file mtimes 16:29 to 16:48).

Handling: each agent was resumed in its own session (context kept) with a message that named the
interruption and stated that nothing had changed on disk. The pause is not the coder's time: V-T1-b's
90-minute cap and its M8 wall time count active time only. No agent was restarted fresh, because a
fresh coder would have got more total time than its replicate. Same model, effort and brief as every
other run.

Side effect on M8: the resumed sessions had to rewrite their prompt cache, about 2.60 USD extra in
arm V (CoderVT1b 1.64, ReviewVT2b 0.65, ReviewVT3b 0.31) and 0.79 USD in arm R (ReviewRT1b). Without
it, V's cost ratio is about 1.49 instead of 1.54.

What this cannot rule out: an agent's reasoning after a resume may differ from an uninterrupted
run. The four affected runs are V-T1-b (coder), R-T1-b, V-T2-b and V-T3-b (reviewers); the report's
D1 note names them.

## D2: Rattle coders could read three in-house documents (recorded after the runs)

The protocol says a coder reads only its own run dir, the toolchain image and the web, and it names
only the upstream skills as the arm V asymmetry. Every arm V coder brief **also** allowed three
in-house documents: our general Rattle playbook (`PLAYBOOK.md`), a sourced brief of upstream Rattle
at the pinned commit (`reference/upstream-brief.md`), and a small proved example (`lab/max/`). The
brief (14:45 CET) and the example (14:44 CET) predate the experiment, which was requested at 14:58.
The playbook was first written at 14:44 and edited at 15:41, after the protocol's first draft; those
edits added operational material (machine specs, build timings, sandbox and build-setup notes), none
of it task-specific. All three are byte-identical to the versions in
the freeze commit (16:12:07 CET), and none changed afterwards. Reads, from the session
logs: the playbook by all 6 arm V coders, the brief by 5, the example's sources by 4 (the other 2
only listed its files). Arm R coders had no equivalent.

The protocol was not amended before the runs, so this is a deviation, not a stated asymmetry. None
of the three documents contains task-specific content: a search for every task term (CompactSize,
Barrett, ML-KEM, 3329, 20159, `MAX_MONEY`, overspend, non-canonical, `0xFD`, varint) finds none, and
the only related lines are generic mentions. Sanitised copies are published with the bundle so
readers can check this themselves. The direction of any bias is in arm V's favour.

The briefs that allowed these reads were written before the runs, and the cost scorer logged the
reads during scoring. They were recognised as a deviation only in the adversarial review of the
report.
