"""Independent check (shares no code with mutate.py): every mutant of a V run changes exactly one line of
lib/src/lib.rt, and that line lies strictly inside the body of a fn, found by layout alone: a `fn` line,
then the first line that is exactly `{` (the body opens after the clauses), up to the matching `}` line
at column 0. The changed line must not hold a clause, a prove! or a ghost."""
import json
import sys
from pathlib import Path

EXP = Path.home() / "Work" / "rattle-exp"
bad = 0
for run in sys.argv[1:]:
    original = (EXP / "runs" / run / "lib" / "src" / "lib.rt").read_text().splitlines()
    bodies, i = [], 0
    while i < len(original):
        if original[i].lstrip().startswith(("pub fn ", "fn ", "pub(crate) fn ")):
            open_ = next(j for j in range(i, len(original)) if original[j] == "{")
            close = next(j for j in range(open_ + 1, len(original)) if original[j] == "}")
            bodies.append((open_ + 1, close + 1))  # 1-based line numbers of `{` and `}`
            i = close
        i += 1
    index = json.loads((EXP / "scratch" / run / "mutants" / "index.json").read_text())
    for entry in index["mutants"]:
        mutant = (EXP / "scratch" / run / "mutants" / entry["id"] / "lib.rt").read_text().splitlines()
        changed = [n + 1 for n, (a, b) in enumerate(zip(original, mutant)) if a != b]
        ok = len(mutant) == len(original) and len(changed) == 1
        line = changed[0] if changed else None
        inside = ok and any(lo < line < hi for lo, hi in bodies)
        clean = ok and not any(k in mutant[line - 1] for k in ("ensures", "requires", "prove!", "ghost"))
        status = "ok" if ok and inside and clean and line == entry["line"] else "BAD"
        bad += status != "ok"
        print(f"{run} {entry['id']} {entry['operator']:<19} line {line} (index {entry['line']}) {status}")
    print(f"{run}: fn bodies at lines {bodies}")
print("violations:", bad)
sys.exit(1 if bad else 0)
