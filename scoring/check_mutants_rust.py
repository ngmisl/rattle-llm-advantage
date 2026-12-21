#!/usr/bin/env python3
"""Independent check of the Arm R mutants scored by score_rust.py (shares no code with mutate.py).

    python3 check_mutants_rust.py <run-id> [<run-id> ...]

For every mutant in ~/Work/rattle-exp/scratch/<run-id>/mutants/ it diffs the mutant lib.rs against
the pristine scratch/<run-id>/orig/lib.rs and checks, with its own comment/string scanner and brace
matcher, that the one changed region lies strictly inside the `{ ... }` body of a `fn` item, outside
every signature and every `#[test]` / `#[cfg(test)]` item, and touches no comment or string. It also
checks that the mutant's line equals mutant.json's `after` and that the score file lists exactly these
mutants. Exit 0 only if every mutant of every run passes.
"""
import json
import re
import sys
from pathlib import Path

EXP = Path.home() / "Work" / "rattle-exp"


def code_only(src: str) -> str:
    """src with comments, strings and char literals replaced by spaces (same offsets)."""
    out = list(src)
    i, n = 0, len(src)

    def blank(a, b):
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
        elif src.startswith("/*", i):
            depth, j = 0, i
            while j < n:
                if src.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif src.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                    if depth == 0:
                        break
                else:
                    j += 1
            blank(i, j)
            i = j
        elif (m := re.compile(r'b?r(#*)"').match(src, i)) and not (i and (src[i - 1].isalnum() or src[i - 1] == "_")):
            close = '"' + m[1]
            j = src.find(close, m.end())
            j = n if j < 0 else j + len(close)
            blank(i, j)
            i = j
        elif src[i] == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            blank(i, j + 1)
            i = j + 1
        elif src[i] == "'":
            m = re.compile(r"'(\\.[^']*|[^'\\])'").match(src, i)
            if m:  # char literal; otherwise a lifetime/label, left alone
                blank(i, m.end())
                i = m.end()
            else:
                i += 1
        else:
            i += 1
    return "".join(out)


def match_brace(code: str, open_idx: int) -> int:
    depth = 0
    for k in range(open_idx, len(code)):
        if code[k] == "{":
            depth += 1
        elif code[k] == "}":
            depth -= 1
            if depth == 0:
                return k
    raise ValueError("unbalanced brace")


def regions(code: str):
    """fn items (name, fn_start, body_open, body_close) and test items (start, end)."""
    fns = []
    for m in re.finditer(r"\bfn\s+([A-Za-z_]\w*)", code):
        # signature ends at the first `{` after the parameter list's `)` at bracket depth 0
        j = code.index("(", m.end())
        depth = 0
        while True:
            c = code[j]
            depth += c in "(["
            depth -= c in ")]"
            if depth == 0 and c == ")":
                break
            j += 1
        semi = code.find(";", j)
        brace = code.find("{", j)
        if brace < 0 or (0 <= semi < brace):
            continue  # no body
        fns.append((m[1], m.start(), brace, match_brace(code, brace)))
    tests = []
    for m in re.finditer(r"#\s*\[[^\]]*\]", code):
        if not re.search(r"\btest\b", m[0]) or re.search(r"\bnot\b", m[0]):
            continue
        brace = code.find("{", m.end())
        semi = code.find(";", m.end())
        end = semi if 0 <= semi < brace or brace < 0 else match_brace(code, brace)
        tests.append((m.start(), end))
    return fns, tests


def check_run(run_id: str) -> list[str]:
    work = EXP / "scratch" / run_id
    orig = (work / "orig" / "lib.rs").read_text()
    code = code_only(orig)
    fns, tests = regions(code)
    score = json.loads((EXP / "scores" / f"{run_id}.json").read_text())
    ids = sorted(p.name for p in (work / "mutants").iterdir() if p.is_dir())
    problems = []
    if ids != [m["id"] for m in score["mutants"]]:
        problems.append(f"{run_id}: mutant dirs {ids} != score file ids")
    for mid in ids:
        mut = (work / "mutants" / mid / "lib.rs").read_text()
        meta = json.loads((work / "mutants" / mid / "mutant.json").read_text())
        p = 0
        while p < min(len(orig), len(mut)) and orig[p] == mut[p]:
            p += 1
        s = 0
        while s < min(len(orig), len(mut)) - p and orig[-1 - s] == mut[-1 - s]:
            s += 1
        a, b = p, len(orig) - s  # changed region of orig (empty for a pure insertion at a)
        lo, hi = a, max(b, a + 1) - 1  # inclusive span; an insertion counts as touching offset a
        where = [f for f in fns if f[2] < a and b <= f[3]]
        bad = []
        if not where:
            bad.append("not strictly inside a fn body")
        if any(not (hi < f[1] or lo > f[2]) for f in fns):
            bad.append("touches a signature")
        if any(not (hi < t0 or lo > t1) for t0, t1 in tests):
            bad.append("inside a test item")
        if code[a:b] != orig[a:b] or code[a - 1:a + 1] != orig[a - 1:a + 1]:
            bad.append("touches a comment or string")
        line = orig.count("\n", 0, a) + 1
        if line != meta["line"]:
            bad.append(f"diff at line {line}, mutant.json says {meta['line']}")
        # the mutant is the original with mutant.json's `before` line(s) replaced by `after`
        ls = sum(len(x) for x in orig.splitlines(keepends=True)[: meta["line"] - 1])
        before, after = meta["before"], meta["after"]
        if orig[ls:ls + len(before)] != before or mut != orig[:ls] + after + orig[ls + len(before):]:
            bad.append("mutant != original with mutant.json before -> after")
        fn = min(where, key=lambda f: f[3] - f[2])[0] if where else None
        print(f"{run_id} {mid} {meta['operator']:<18} L{line:<4} fn={str(fn):<14} {orig[a:b]!r} -> {mut[a:len(mut) - s]!r}"
              f"  {'OK' if not bad else 'BAD: ' + '; '.join(bad)}")
        problems += [f"{run_id} {mid}: {x}" for x in bad]
    return problems


def main() -> int:
    problems = []
    for run_id in sys.argv[1:]:
        problems += check_run(run_id)
    print("\n".join(problems) if problems else "ALL MUTANTS OK: each diff is one region strictly inside a fn body, "
          "outside every signature, test item, comment and string")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
