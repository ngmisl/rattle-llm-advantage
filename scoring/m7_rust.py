#!/usr/bin/env python3
"""M7 owner review load of one Arm R package, in o200k_base tokens (CONTRACT.md, "M7").

    uv run --quiet --no-project --with tiktoken==0.14.0 python3 m7_rust.py <pkg-dir>

tokens            = src/lib.rs whole + every file under tests/ (each file encoded on its own, summed)
tests_only_tokens = the test items of src/lib.rs + every file under tests/

A test item is found with the frozen mutation tool's own lexer and rule (an attribute naming `test`
but not `not`, e.g. `#[cfg(test)]` or `#[test]`, through the end of the item it is attached to), so
M7 and mutate.py agree on what is test code. Doc-comment examples are not test items. Prints JSON.
"""
import importlib.util
import json
import sys
from pathlib import Path

import tiktoken

MUTATE = Path.home() / "Work" / "rattle-exp" / "private" / "mutate.py"


def load_mutate():
    spec = importlib.util.spec_from_file_location("mutate_frozen", MUTATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_item_spans(mut, src: str):
    """(start, end) byte offsets of each test item, mirroring mutate.mutable_mask's test rule."""
    toks = mut.lex(src)
    n, i, spans = len(toks), 0, []
    while i < n:
        t = toks[i]
        if t.kind == "punct" and t.text == "#":
            close = mut.attr_span(toks, i)
            if close is not None:
                idents = {toks[k].text for k in range(i, close + 1) if toks[k].kind == "ident"}
                if "test" in idents and "not" not in idents:
                    start = close + 1
                    while start < n and toks[start].text == "#" and mut.attr_span(toks, start) is not None:
                        start = mut.attr_span(toks, start) + 1
                    end = mut.item_end(toks, start)
                    spans.append((toks[i].start, toks[end].end))
                    i = end + 1
                    continue
                i = close + 1
                continue
        i += 1
    return spans


def main() -> int:
    pkg = Path(sys.argv[1])
    enc = tiktoken.get_encoding("o200k_base")

    def count(text: str) -> int:
        return len(enc.encode(text, disallowed_special=()))

    lib = pkg / "src" / "lib.rs"
    tests_dir = pkg / "tests"
    test_files = sorted(p for p in tests_dir.rglob("*") if p.is_file()) if tests_dir.is_dir() else []
    files = [lib] + test_files
    per_file = {p.relative_to(pkg).as_posix(): count(p.read_text(encoding="utf-8")) for p in files}

    src = lib.read_text(encoding="utf-8")
    spans = test_item_spans(load_mutate(), src)
    lib_test_tokens = sum(count(src[a:b]) for a, b in spans)
    lines = [[src.count("\n", 0, a) + 1, src.count("\n", 0, b) + 1] for a, b in spans]

    print(json.dumps({
        "tokens": sum(per_file.values()),
        "files": list(per_file),
        "tests_only_tokens": lib_test_tokens + sum(v for k, v in per_file.items() if k != "src/lib.rs"),
        "per_file": per_file,
        "lib_test_items_lines": lines,
        "lib_test_items_tokens": lib_test_tokens,
        "encoding": "o200k_base",
        "tiktoken": tiktoken.__version__,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
