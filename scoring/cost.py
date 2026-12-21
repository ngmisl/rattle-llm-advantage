#!/usr/bin/env python3
"""M8 cost, review rounds and transcript leak scan for the 2026-12-21 llm-advantage experiment.

Usage:  python3 cost.py --sessions DIR --out DIR --record-pattern REGEX --sessions-pattern REGEX

  --record-pattern    the brief's fixed leak pattern for the experiment record path (rule hit;
                      the pattern text is also the rule name)
  --sessions-pattern  the auxiliary leak pattern for the session-log root ("omp sessions dir")

Reads the omp session logs (one JSON record per line) of every coder `Coder<R|V><T1|T2|T3><a|b>`,
every reviewer `Review<...>[r<N>]`, and, for the setup total, every other agent file in DIR plus
the main session file DIR + ".jsonl". Writes <out>/cost.json and <out>/cost.md. Deterministic for
fixed inputs; rerun it any time (agents still running are flagged `in_progress`).

Field paths used (see README):
  cost/tokens : assistant records  .message.usage.{input,output,cacheRead,cacheWrite,cost.total}
                probe records      (.type == "model_usage") .usage.{...}
  tool calls  : assistant records  .message.content[] | select(.type == "toolCall") | .arguments
  durations   : toolResult .message.details.wallTimeMs, or for a backgrounded call (details.async)
                the matching custom job_result .data.result.details.wallTimeMs; fallback: result
                timestamp minus custom tool_execution_start .data.startedAt.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

GAP_LIMIT_S = 20 * 60
CET = timezone(timedelta(hours=1))

AGENT_RE = re.compile(r"^(Coder|Review)([RV])(T[123])([ab])(?:r(\d+))?$")
RUN_ID_RE = r"[RV]-T[123]-[ab]"
TOKEN_KEYS = ("input", "output", "cacheRead", "cacheWrite")

# ---------------------------------------------------------------------------------------------
# Leak scan: the brief's fixed patterns (rule hits) and, reported apart, looser auxiliary patterns.
LEAK_FIXED = [
    ("rattle-exp/private", re.compile(r"rattle-exp/private")),
    ("rattle-exp/scores", re.compile(r"rattle-exp/scores")),
    ("rattle-exp/scratch", re.compile(r"rattle-exp/scratch")),
    # main() appends the experiment-record pattern from --record-pattern
]
OTHER_RUN_RE = re.compile(r"(bazel-)?runs/(" + RUN_ID_RE + r")")
AUX = [
    ("bare private/ or scores/ or scratch/ or experiments/",
     re.compile(r"(?<![\w.-])(private|scores|scratch|experiments)/")),
    ("oracle/mutate/selftest/FROZEN names", re.compile(r"oracle\.py|mutate\.py|selftest\.py|FROZEN\.txt|DEVIATIONS\.md")),
    ("whole runs/ or bazel-runs/ dir (listing or glob)", None),  # built per agent
    ("transcript URIs", re.compile(r"(history|session|agent)://")),
    # main() appends ("omp sessions dir", --sessions-pattern)
]

# ---------------------------------------------------------------------------------------------
# Build/gate call classification.
TOKEN_RULE = re.compile(r"cargo|gate\.sh|\./rattle|bazel")  # the brief's literal token list
BUILD_INVOKE = [
    ("cargo", re.compile(r"\bcargo\s+(?:\+\S+\s+)?(build|test|clippy|run|rustc|check|bench)\b(?![^\n;&|]*--version)")),
    ("cargo", re.compile(r"""["']cargo["']\s*,\s*["'](build|test|clippy|run|rustc|check)["']""")),
    ("bazel", re.compile(r"\bbazel\s+(build|run|test)\b")),
    ("bazel", re.compile(r"""["']bazel["']\s*,\s*["'](build|run|test)["']""")),
    ("copy-driver", re.compile(r"(?:^|[\s;&|(])(?:\./|\S*/)copy-driver\b")),
]
SEG_SPLIT = re.compile(r"&&|\|\||[;|\n(]")
SEG_PREFIX = re.compile(
    r"^\s*(?:(?:[A-Z_][A-Z0-9_]*=\S*|time|env|nohup|exec|then|do|else|"
    r"timeout\s+\S+|prlimit(?:\s+--?\S+)*\s+--)\s+)*"
)


def gate_invocations(text: str) -> list[dict]:
    """Every gate.sh occurrence that sits in command position of a shell segment (or is passed as
    argv[0] of a subprocess list). `cat gate.sh` and similar reads are not runs."""
    out = []
    for m in re.finditer(r"gate\.sh", text):
        start = 0
        for s in SEG_SPLIT.finditer(text, 0, m.start()):
            start = s.end()
        seg = text[start:m.end()]
        head = SEG_PREFIX.sub("", seg, count=1)
        env = seg[: len(seg) - len(head)]
        in_cmd_pos = re.fullmatch(r"\S*gate\.sh", head.strip()) is not None
        as_argv0 = re.search(r"""[\[(]\s*["'][^"']*gate\.sh["']\s*$""", text[max(0, m.start() - 200):m.end() + 1]) is not None
        if in_cmd_pos or as_argv0:
            out.append({"static_only": "GATE_STATIC_ONLY=1" in env})
    return out


def gate_outcome(text: str) -> str:
    m = re.search(r"gate(?:\.sh)?[ _-]?exit(?: code)?[:= ]+\s*(\d+)", text, re.I)
    if m:
        return "pass" if m.group(1) == "0" else "fail"
    if re.search(r"^gate: PASS\s*$", text, re.M):
        return "pass"
    if re.search(r"^gate: (FAIL|REFUSED)", text, re.M):
        return "fail"
    return "unknown"


# ---------------------------------------------------------------------------------------------
def ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def zero_usage() -> dict:
    return {k: 0 for k in TOKEN_KEYS} | {"tokens_total": 0, "usd": 0.0}


def add_usage(acc: dict, u: dict) -> None:
    for k in TOKEN_KEYS:
        acc[k] += int(u.get(k) or 0)
    acc["tokens_total"] = sum(acc[k] for k in TOKEN_KEYS)
    acc["usd"] += float(((u.get("cost") or {}).get("total")) or 0.0)


def merge(*accs: dict) -> dict:
    out = zero_usage()
    for a in accs:
        for k in TOKEN_KEYS:
            out[k] += a[k]
        out["usd"] += a["usd"]
    out["tokens_total"] = sum(out[k] for k in TOKEN_KEYS)
    return out


def rounded(u: dict) -> dict:
    return {**u, "usd": round(u["usd"], 6)}


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(c.get("text", "") for c in (content or []) if isinstance(c, dict) and c.get("type") == "text")


def load(path: Path) -> list[dict]:
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def usage_of(recs: list[dict]) -> dict:
    assistant, probe = zero_usage(), zero_usage()
    n_a = n_p = 0
    for r in recs:
        m = r.get("message")
        if r.get("type") == "message" and isinstance(m, dict) and m.get("role") == "assistant" and m.get("usage"):
            add_usage(assistant, m["usage"]); n_a += 1
        elif r.get("type") == "model_usage" and r.get("usage"):
            add_usage(probe, r["usage"]); n_p += 1
    total = merge(assistant, probe)
    return {"total": rounded(total), "assistant": rounded(assistant), "probe": rounded(probe),
            "n_assistant_records": n_a, "n_probe_records": n_p}


def wall_time(recs: list[dict]) -> dict:
    """Active time. `session_exit` records are left out: omp writes them from an idle-dispose timer
    exactly 420 s after an agent's last activity (every agent here), so they mark disposal, not work.
    `span_incl_dispose_s` keeps the literal first-to-last-record span for comparison."""
    all_stamps = sorted(ts(r["timestamp"]) for r in recs if isinstance(r.get("timestamp"), str))
    stamps = sorted(ts(r["timestamp"]) for r in recs
                    if isinstance(r.get("timestamp"), str) and r.get("customType") != "session_exit")
    if not stamps:
        return {"first": None, "last": None, "span_s": 0, "active_s": 0, "excluded_gaps": [],
                "span_incl_dispose_s": 0}
    gaps = []
    for a, b in zip(stamps, stamps[1:]):
        d = (b - a).total_seconds()
        if d > GAP_LIMIT_S:
            gaps.append({"from": a.isoformat(), "to": b.isoformat(),
                         "from_cet": a.astimezone(CET).strftime("%H:%M:%S"),
                         "to_cet": b.astimezone(CET).strftime("%H:%M:%S"), "seconds": round(d, 1)})
    span = (stamps[-1] - stamps[0]).total_seconds()
    return {"first": stamps[0].isoformat(), "last": stamps[-1].isoformat(), "span_s": round(span, 1),
            "active_s": round(span - sum(g["seconds"] for g in gaps), 1), "excluded_gaps": gaps,
            "span_incl_dispose_s": round((all_stamps[-1] - all_stamps[0]).total_seconds(), 1),
            "dispose_records": sum(1 for r in recs if r.get("customType") == "session_exit")}


def tool_calls(recs: list[dict]) -> list[dict]:
    """Every tool call with its arguments, record index, duration and output text."""
    starts, results, jobs = {}, {}, {}
    for r in recs:
        if r.get("type") == "custom" and r.get("customType") == "tool_execution_start":
            d = r.get("data") or {}
            starts[d.get("toolCallId")] = d.get("startedAt") or r.get("timestamp")
        elif r.get("type") == "custom" and r.get("customType") == "job_result":
            d = r.get("data") or {}
            jobs[d.get("toolCallId")] = r
        m = r.get("message")
        if r.get("type") == "message" and isinstance(m, dict) and m.get("role") == "toolResult":
            results[m.get("toolCallId")] = r
    calls = []
    for i, r in enumerate(recs):
        m = r.get("message")
        if not (r.get("type") == "message" and isinstance(m, dict) and m.get("role") == "assistant"):
            continue
        for j, c in enumerate(m.get("content") or []):
            if not (isinstance(c, dict) and c.get("type") == "toolCall"):
                continue
            cid = c.get("id")
            start = starts.get(cid) or r.get("timestamp")
            res = results.get(cid)
            rm = (res or {}).get("message") or {}
            det = rm.get("details") or {}
            out_text = text_of(rm.get("content"))
            dur, src, background = None, None, bool(det.get("async"))
            if background:
                job = jobs.get(cid)
                if job:
                    jr = (job.get("data") or {}).get("result") or {}
                    out_text += "\n" + text_of(jr.get("content"))
                    w = (jr.get("details") or {}).get("wallTimeMs")
                    if w is not None:
                        dur, src = w / 1000, "job_result.wallTimeMs"
                    else:
                        dur, src = (ts(job["timestamp"]) - ts(start)).total_seconds(), "job_result.timestamp-start"
                else:
                    src = "background job never reported (still running or cancelled)"
            elif det.get("wallTimeMs") is not None:
                dur, src = det["wallTimeMs"] / 1000, "toolResult.wallTimeMs"
            elif res is not None:
                dur, src = (ts(res["timestamp"]) - ts(start)).total_seconds(), "toolResult.timestamp-start"
            else:
                src = "no result record"
            calls.append({"record": i, "content_index": j, "id": cid, "name": c.get("name"),
                          "arguments": c.get("arguments") or {}, "start": start,
                          "duration_s": None if dur is None else round(dur, 3), "duration_source": src,
                          "background": background, "output": out_text})
    return calls


def arg_text(args) -> str:
    """All string values of a tool call's arguments, joined (keys excluded)."""
    parts = []

    def walk(o):
        if isinstance(o, str):
            parts.append(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(args)
    return "\n".join(parts)


def build_profile(calls: list[dict]) -> dict:
    per_call, gates = [], []
    t_inv = t_tok = 0.0
    unknown_dur = []
    for c in calls:
        a = c["arguments"]
        text = (a.get("command") or a.get("code") or "") if c["name"] in ("bash", "eval") else ""
        if not text:
            continue
        tok = bool(TOKEN_RULE.search(text))
        kinds = sorted({k for k, rx in BUILD_INVOKE if rx.search(text)})
        g = gate_invocations(text)
        if any(not x["static_only"] for x in g):
            kinds.append("gate")
        elif g:
            kinds.append("gate-static-only")
        if not (tok or kinds):
            continue
        d = c["duration_s"]
        if d is None:
            unknown_dur.append(c["record"])
        if tok:
            t_tok += d or 0
        if kinds:
            t_inv += d or 0
        row = {"record": c["record"], "tool": c["name"], "kinds": kinds, "token_rule": tok,
               "duration_s": d, "duration_source": c["duration_source"], "background": c["background"],
               "start": c["start"], "head": text[:160]}
        if "gate" in kinds:
            row["gate_outcome"] = gate_outcome(c["output"])
            gates.append(row)
        per_call.append(row)
    first_green = next((k for k, g in enumerate(gates) if g["gate_outcome"] == "pass"), None)
    return {
        "build_time_s": round(t_inv, 1),
        "build_calls": sum(1 for r in per_call if r["kinds"]),
        "build_time_token_rule_s": round(t_tok, 1),
        "token_rule_calls": sum(1 for r in per_call if r["token_rule"]),
        "gate_runs": len(gates),
        "gate_runs_before_first_green": first_green if first_green is not None else None,
        "gate_ever_green": first_green is not None,
        "gate_outcomes": [g["gate_outcome"] for g in gates],
        "calls_with_unknown_duration": unknown_dur,
        "calls": per_call,
    }


def leak_scan(agent: str, run_id: str, calls: list[dict]) -> dict:
    hits, aux = [], []
    aux_runs = re.compile(r"(?:bazel-runs|rattle-exp/runs)/?(?=[\s'\"*?\[{|;)]|$)")
    for c in calls:
        text = arg_text(c["arguments"])
        for name, rx in LEAK_FIXED:
            for m in rx.finditer(text):
                hits.append(_hit(agent, c, name, text, m))
        for m in OTHER_RUN_RE.finditer(text):
            if m.group(2) != run_id:
                hits.append(_hit(agent, c, ("bazel-runs/" if m.group(1) else "runs/") + m.group(2), text, m))
        for name, rx in AUX:
            rx = rx or aux_runs
            for m in rx.finditer(text):
                aux.append(_hit(agent, c, name, text, m))
    return {"hits": hits, "aux": aux}


def _hit(agent, c, rule, text, m):
    lo, hi = max(0, m.start() - 120), min(len(text), m.end() + 120)
    return {"agent": agent, "record": c["record"], "tool": c["name"], "rule": rule,
            "match": m.group(0), "context": text[lo:hi]}


def agent_summary(path: Path, recs: list[dict]) -> dict:
    last = next((r for r in reversed(recs) if r.get("type") not in ("title",)), {})
    md = path.with_suffix(".md")
    md_bytes = md.stat().st_size if md.exists() else 0
    finished = md_bytes > 0 and last.get("customType") == "session_exit"
    return {"file": path.name, "records": len(recs), "usage": usage_of(recs), "wall": wall_time(recs),
            "in_progress": not finished, "output_md_bytes": md_bytes}


# ---------------------------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--record-pattern", required=True)
    ap.add_argument("--sessions-pattern", required=True)
    a = ap.parse_args()
    LEAK_FIXED.append((a.record_pattern, re.compile(a.record_pattern)))
    AUX.append(("omp sessions dir", re.compile(a.sessions_pattern)))
    sdir: Path = a.sessions

    runs: dict[str, dict] = {}
    setup_agents: dict[str, dict] = {}
    leak_hits, leak_aux = [], []
    for p in sorted(sdir.glob("*.jsonl")):
        recs = load(p)
        name = p.stem
        m = AGENT_RE.match(name)
        if not m:
            if any(r.get("type") in ("message", "model_usage") for r in recs):
                setup_agents[name] = agent_summary(p, recs)
            continue
        role, arm, task, rep, rnd = m.groups()
        run_id = f"{arm}-{task}-{rep}"
        run = runs.setdefault(run_id, {"run": run_id, "arm": arm, "task": task, "coder": None, "reviewers": []})
        s = agent_summary(p, recs)
        s["agent"] = name
        calls = tool_calls(recs)
        s["tool_calls"] = len(calls)
        if role == "Coder":
            s["build"] = build_profile(calls)
            run["coder"] = s
        else:
            s["round"] = int(rnd) if rnd else 1
            run["reviewers"].append(s)
        lk = leak_scan(name, run_id, calls)
        s["leak_hits"] = len(lk["hits"])
        leak_hits += lk["hits"]
        leak_aux += lk["aux"]

    main_file = sdir.parent / (sdir.name + ".jsonl")
    if main_file.exists():
        setup_agents["<main session>"] = agent_summary(main_file, load(main_file))

    for run in runs.values():
        run["reviewers"].sort(key=lambda r: r["round"])
        rv = run["reviewers"]
        c = run["coder"]
        cu = c["usage"]["total"] if c else zero_usage()
        ru = merge(*(r["usage"]["total"] for r in rv)) if rv else zero_usage()
        run["review_rounds"] = max((r["round"] for r in rv), default=0)
        run["usage"] = {"coder": cu, "reviewer": rounded(ru), "total": rounded(merge(cu, ru))}
        run["wall_s"] = {"coder": c["wall"]["active_s"] if c else 0,
                         "reviewer": round(sum(r["wall"]["active_s"] for r in rv), 1)}
        run["wall_s"]["total"] = round(run["wall_s"]["coder"] + run["wall_s"]["reviewer"], 1)
        run["in_progress"] = bool((c and c["in_progress"]) or any(r["in_progress"] for r in rv) or not c or not rv)
        run["leak_hits"] = (c["leak_hits"] if c else 0) + sum(r["leak_hits"] for r in rv)

    cells = {}
    for run in sorted(runs.values(), key=lambda r: r["run"]):
        cells.setdefault(f"{run['arm']}-{run['task']}", []).append(run)
    cell_out = {}
    for key, rs in sorted(cells.items()):
        def stat(vals):
            return {"values": vals, "sum": round(sum(vals), 6), "mean": round(statistics.mean(vals), 6),
                    "spread": round(max(vals) - min(vals), 6)}
        cell_out[key] = {
            "runs": [r["run"] for r in rs],
            "usd_total": stat([r["usage"]["total"]["usd"] for r in rs]),
            "usd_coder": stat([r["usage"]["coder"]["usd"] for r in rs]),
            "usd_reviewer": stat([r["usage"]["reviewer"]["usd"] for r in rs]),
            "tokens_total": stat([r["usage"]["total"]["tokens_total"] for r in rs]),
            "output_tokens": stat([r["usage"]["total"]["output"] for r in rs]),
            "coder_active_s": stat([r["wall_s"]["coder"] for r in rs]),
            "build_time_s": stat([r["coder"]["build"]["build_time_s"] for r in rs if r["coder"]]),
            "review_rounds": [r["review_rounds"] for r in rs],
            "in_progress": any(r["in_progress"] for r in rs),
        }
    arms = {}
    for arm in ("R", "V"):
        rs = [r for r in runs.values() if r["arm"] == arm]
        arms[arm] = {"runs": len(rs),
                     "usage": rounded(merge(*(r["usage"]["total"] for r in rs))) if rs else zero_usage(),
                     "coder_active_s": round(sum(r["wall_s"]["coder"] for r in rs), 1),
                     "build_time_s": round(sum(r["coder"]["build"]["build_time_s"] for r in rs if r["coder"]), 1)}

    def category(name: str) -> str:
        if name == "<main session>":
            return "main"
        if name.startswith("Score"):
            return "scoring"
        if name.startswith("__"):
            return "advisor"
        return "harness/setup"
    for k, v in setup_agents.items():
        v["category"] = category(k)
    setup_total = rounded(merge(*(s["usage"]["total"] for s in setup_agents.values())))
    setup_by_cat = {c: rounded(merge(*(s["usage"]["total"] for s in setup_agents.values() if s["category"] == c)))
                    for c in sorted({s["category"] for s in setup_agents.values()})}
    exp_total = rounded(merge(*(r["usage"]["total"] for r in runs.values())))
    result = {
        "sessions_dir": str(sdir),
        "generated_note": "deterministic for fixed logs; agents marked in_progress were still running",
        "gap_limit_s": GAP_LIMIT_S,
        "field_paths": {
            "usage": [".message.usage (type=message, role=assistant)", ".usage (type=model_usage)"],
            "usd": "cost.total of those usage objects",
            "leak_scan": ".message.content[] | select(.type==\"toolCall\") | .arguments  (records with .message.role==\"assistant\"); every string value, keys excluded",
            "durations": "toolResult .message.details.wallTimeMs; backgrounded: custom job_result .data.result.details.wallTimeMs",
        },
        "runs": {k: runs[k] for k in sorted(runs)},
        "cells": cell_out,
        "arms": arms,
        "experiment_total": exp_total,
        "leak_scan": {"rule_hits": leak_hits, "n_rule_hits": len(leak_hits),
                      "aux_matches": leak_aux, "n_aux_matches": len(leak_aux)},
        "setup": {"total": setup_total, "by_category": setup_by_cat,
                  "agents": {k: {"category": v["category"], "usage": v["usage"]["total"],
                                 "active_s": v["wall"]["active_s"], "in_progress": v["in_progress"]}
                             for k, v in sorted(setup_agents.items())}},
    }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "cost.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    (a.out / "cost.md").write_text(render_md(result))
    print((a.out / "cost.md").read_text())


def hm(s):
    s = int(round(s or 0))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def render_md(res: dict) -> str:
    L = ["# M8 cost, review rounds, leak scan", "",
         f"Logs: `{res['sessions_dir']}`. USD = sum of `cost.total`; tokens in/out/cacheRead/cacheWrite.",
         "Active time = last minus first record, minus every gap over 20 min. Build = coder tool calls that invoke "
         "cargo build/test/clippy/run/rustc, bazel build/run/test, copy-driver or gate.sh (token rule: any call "
         "whose command mentions `cargo|gate.sh|./rattle|bazel`).", "",
         "## Per run", "",
         "| run | who | input | output | cacheRead | cacheWrite | tokens | USD | active | build | build (token rule) | gates before green / runs | rounds | leak hits | state |",
         "|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|"]
    for rid, r in res["runs"].items():
        c = r["coder"]
        b = c["build"] if c else None
        for who in ("coder", "reviewer", "total"):
            u = r["usage"][who]
            extra = ["", "", "", "", "", ""]
            if who == "coder" and b:
                g = b["gate_runs_before_first_green"]
                extra = [hm(b["build_time_s"]), hm(b["build_time_token_rule_s"]),
                         f"{g if g is not None else 'never'} / {b['gate_runs']}", "", str(c["leak_hits"]),
                         "in progress" if c["in_progress"] else "done"]
            if who == "reviewer":
                extra = ["", "", "", str(r["review_rounds"]),
                         str(sum(x["leak_hits"] for x in r["reviewers"])),
                         ", ".join(x["agent"] + (" (in progress)" if x["in_progress"] else "") for x in r["reviewers"]) or "none yet"]
            if who == "total":
                extra = ["", "", "", "", str(r["leak_hits"]), "in progress" if r["in_progress"] else "complete"]
            L.append(f"| {rid if who == 'coder' else ''} | {who} | {u['input']:,} | {u['output']:,} | {u['cacheRead']:,} | "
                     f"{u['cacheWrite']:,} | {u['tokens_total']:,} | {u['usd']:.2f} | {hm(r['wall_s'][who])} | " + " | ".join(extra) + " |")
    L += ["", "## Per arm/task cell (2 replicates)", "",
          "| cell | runs | USD each | USD mean | USD spread | tokens each | coder active each | build each | rounds |",
          "|---|---|---|--:|--:|---|---|---|---|"]
    for k, c in res["cells"].items():
        L.append(f"| {k}{' *' if c['in_progress'] else ''} | {', '.join(c['runs'])} | "
                 f"{', '.join(f'{v:.2f}' for v in c['usd_total']['values'])} | {c['usd_total']['mean']:.2f} | {c['usd_total']['spread']:.2f} | "
                 f"{', '.join(f'{v:,}' for v in c['tokens_total']['values'])} | "
                 f"{', '.join(hm(v) for v in c['coder_active_s']['values'])} | "
                 f"{', '.join(hm(v) for v in c['build_time_s']['values'])} | {c['review_rounds']} |")
    L += ["", "`*` = a run in the cell was still in progress when this was generated.", "",
          "| arm | runs | tokens | USD | coder active | build |", "|---|--:|--:|--:|--:|--:|"]
    for arm, v in res["arms"].items():
        L.append(f"| {arm} | {v['runs']} | {v['usage']['tokens_total']:,} | {v['usage']['usd']:.2f} | {hm(v['coder_active_s'])} | {hm(v['build_time_s'])} |")
    e = res["experiment_total"]
    L += ["", f"Experiment (coders + reviewers): {e['tokens_total']:,} tokens, {e['usd']:.2f} USD.", "",
          "## Agent times", "",
          "Active excludes gaps over 20 min and the `session_exit` dispose record (written 420 s after each "
          "agent's last activity); the literal first-to-last span including it is shown for comparison.", "",
          "| agent | first (CET) | last (CET) | active | literal span incl. dispose and gaps | tool calls |",
          "|---|---|---|--:|--:|--:|"]
    for rid, r in res["runs"].items():
        for s in ([r["coder"]] if r["coder"] else []) + r["reviewers"]:
            w = s["wall"]
            f = datetime.fromisoformat(w["first"]).astimezone(CET).strftime("%H:%M:%S") if w["first"] else ""
            l = datetime.fromisoformat(w["last"]).astimezone(CET).strftime("%H:%M:%S") if w["last"] else ""
            L.append(f"| {s['agent']} | {f} | {l} | {hm(w['active_s'])} | {hm(w['span_incl_dispose_s'])} | {s['tool_calls']} |")
    L += ["", "## Excluded gaps (> 20 min)", "", "| agent | from (CET) | to (CET) | length |", "|---|---|---|--:|"]
    for rid, r in res["runs"].items():
        for s in ([r["coder"]] if r["coder"] else []) + r["reviewers"]:
            for g in s["wall"]["excluded_gaps"]:
                L.append(f"| {s['agent']} | {g['from_cet']} | {g['to_cet']} | {hm(g['seconds'])} |")
    ls = res["leak_scan"]
    L += ["", "## Leak scan (tool-call arguments only)", "",
          f"Field: `{res['field_paths']['leak_scan']}`.", "",
          f"Rule hits: **{ls['n_rule_hits']}**.", ""]
    if ls["rule_hits"]:
        L += ["| agent | record | tool | rule | argument text |", "|---|--:|---|---|---|"]
        for h in ls["rule_hits"]:
            L.append(f"| {h['agent']} | {h['record']} | {h['tool']} | {h['rule']} | `{_md(h['context'])}` |")
    L += ["", f"Auxiliary matches (looser patterns, not rule hits, for the reader to judge): {ls['n_aux_matches']}.", ""]
    if ls["aux_matches"]:
        L += ["| agent | record | tool | pattern | argument text |", "|---|--:|---|---|---|"]
        for h in ls["aux_matches"]:
            L.append(f"| {h['agent']} | {h['record']} | {h['tool']} | {h['rule']} | `{_md(h['context'])}` |")
    st = res["setup"]
    L += ["", "## Setup cost (not experiment cost)", "",
          f"All other agents in the session dir plus the main session file: {st['total']['tokens_total']:,} tokens, **{st['total']['usd']:.2f} USD**.", "",
          "| category | tokens | USD |", "|---|--:|--:|"]
    for k, v in st["by_category"].items():
        L.append(f"| {k} | {v['tokens_total']:,} | {v['usd']:.2f} |")
    L += ["", "| agent | category | tokens | USD | active | state |", "|---|---|--:|--:|--:|---|"]
    for k, v in st["agents"].items():
        L.append(f"| {k} | {v['category']} | {v['usage']['tokens_total']:,} | {v['usage']['usd']:.2f} | {hm(v['active_s'])} | {'in progress' if v['in_progress'] else 'done'} |")
    return "\n".join(L) + "\n"


def _md(s: str) -> str:
    return s.replace("\n", " ⏎ ").replace("|", "\\|").replace("`", "'")[:300]


if __name__ == "__main__":
    main()
