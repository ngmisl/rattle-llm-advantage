#!/usr/bin/env python3
"""Deterministic textual mutation of function BODIES (Rust `.rs` or Rattle `.rt`).

    mutate.py --lang rust|rattle --file <path> --out <dir> --seed N [--max 25]

Writes <out>/mNNN/<basename> (a full copy of the file with one mutation) and <out>/mNNN/mutant.json
(operator, line, before, after, ...), plus <out>/index.json (all candidates per operator, which were
selected, seed, SHA-256 of the source and of this tool).

Mutable region = the token stream strictly inside the `{ ... }` body of a `fn` item, minus:
  * everything from `fn` to the body's `{` (signature, `where`, and every contract clause:
    requires / ensures / total_if / panics_only_if / spec / canceled / always / ghost ...);
  * attributes `#[...]` / `#![...]`, comments, string and char literals;
  * Rust: any item carrying a `test` attribute (`#[test]`, `#[cfg(test)]`, `#[cfg(all(test, ..))]`);
  * Rattle: `prove! ...;` statements, `ghost ...` blocks/statements, and refusal of any file under a
    `specs/` or `proofs/` directory or with a `.antt` suffix.
Operators (fixed order): see OPERATORS below and README.md.
"""
import argparse
import hashlib
import json
import random
import re
import shutil
import sys
from pathlib import Path

OPERATORS = ["rel_flip", "arith_swap", "lit_pm1", "cond_neg", "option_result_swap", "return_removal"]

REL = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "=="}
ARITH = {"+": "-", "-": "+", "+=": "-=", "-=": "+="}
ARITH_METHODS = {}
for _k in ("checked", "wrapping", "saturating", "overflowing", "strict", "unchecked"):
    ARITH_METHODS[f"{_k}_add"] = f"{_k}_sub"
    ARITH_METHODS[f"{_k}_sub"] = f"{_k}_add"

RUST_KEYWORDS = {
    "as", "break", "const", "continue", "crate", "else", "enum", "extern", "false", "fn", "for", "if", "impl",
    "in", "let", "loop", "match", "mod", "move", "mut", "pub", "ref", "return", "self", "Self", "static",
    "struct", "super", "trait", "true", "type", "unsafe", "use", "where", "while", "async", "await", "dyn",
}
CLAUSE_KW = {"requires", "ensures", "total_if", "panics_only_if", "spec", "canceled", "always", "ghost"}
PUNCT = [">>=", "<<=", "...", "..=", "::", "->", "=>", "==", "!=", "<=", ">=", "&&", "||", "+=", "-=", "*=",
         "/=", "%=", "^=", "&=", "|=", "<<", ">>", ".."]
INT_RE = re.compile(r"^(0x[0-9a-fA-F_]+|0o[0-7_]+|0b[01_]+|[0-9][0-9_]*)((?:u|i)(?:8|16|32|64|128|size))?$")


class Tok:
    __slots__ = ("kind", "text", "start", "end")

    def __init__(self, kind, text, start, end):
        self.kind, self.text, self.start, self.end = kind, text, start, end

    def __repr__(self):
        return f"{self.kind}:{self.text!r}@{self.start}"


def lex(src: str):
    toks = []
    i, n = 0, len(src)
    char_re = re.compile(r"'(?:\\u\{[0-9a-fA-F]+\}|\\x[0-9a-fA-F]{2}|\\.|[^'\\\n])'")
    raw_re = re.compile(r'b?r(#*)"')
    while i < n:
        c = src[i]
        if c.isspace():
            i += 1
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            toks.append(Tok("comment", src[i:j], i, j))
            i = j
            continue
        if src.startswith("/*", i):
            depth, j = 0, i
            while j < n:
                if src.startswith("/*", j):
                    depth += 1
                    j += 2
                elif src.startswith("*/", j):
                    depth -= 1
                    j += 2
                    if depth == 0:
                        break
                else:
                    j += 1
            toks.append(Tok("comment", src[i:j], i, j))
            i = j
            continue
        m = raw_re.match(src, i)
        if m and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] == "_")):
            close = '"' + m.group(1)
            j = src.find(close, m.end())
            j = n if j < 0 else j + len(close)
            toks.append(Tok("str", src[i:j], i, j))
            i = j
            continue
        if c == '"' or (c == "b" and src.startswith('b"', i)):
            j = i + (2 if c == "b" else 1)
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            j += 1
            toks.append(Tok("str", src[i:j], i, j))
            i = j
            continue
        if c == "'" or (c == "b" and src.startswith("b'", i)):
            m = char_re.match(src, i + (1 if c == "b" else 0))
            if m:
                toks.append(Tok("char", src[i:m.end()], i, m.end()))
                i = m.end()
                continue
            if c == "'":  # lifetime or label
                j = i + 1
                while j < n and (src[j].isalnum() or src[j] == "_"):
                    j += 1
                toks.append(Tok("lifetime", src[i:j], i, j))
                i = j
                continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            toks.append(Tok("ident", src[i:j], i, j))
            i = j
            continue
        if c.isdigit():
            m = re.compile(r"0x[0-9a-fA-F_]+|0o[0-7_]+|0b[01_]+|[0-9][0-9_]*").match(src, i)
            j = m.end()
            kind = "int"
            if not m.group().startswith(("0x", "0o", "0b")):
                if j + 1 < n and src[j] == "." and src[j + 1].isdigit():
                    kind = "float"
                    j += 1
                    while j < n and (src[j].isdigit() or src[j] == "_"):
                        j += 1
                if j < n and src[j] in "eE" and (j + 1 < n and (src[j + 1].isdigit() or src[j + 1] in "+-")):
                    kind = "float"
                    j += 2
                    while j < n and (src[j].isdigit() or src[j] == "_"):
                        j += 1
            k = j
            while k < n and (src[k].isalnum() or src[k] == "_"):
                k += 1
            if src[j:k].startswith("f"):
                kind = "float"
            toks.append(Tok(kind, src[i:k], i, k))
            i = k
            continue
        for p in PUNCT:
            if src.startswith(p, i):
                toks.append(Tok("punct", p, i, i + len(p)))
                i += len(p)
                break
        else:
            toks.append(Tok("punct", c, i, i + 1))
            i += 1
    return toks


def match_close(toks, i):
    """i indexes an opening ( [ {; returns index of its matching closer."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    opener = toks[i].text
    closer = pairs[opener]
    depth = 0
    for j in range(i, len(toks)):
        t = toks[j]
        if t.kind != "punct":
            continue
        if t.text == opener:
            depth += 1
        elif t.text == closer:
            depth -= 1
            if depth == 0:
                return j
    raise ValueError(f"unbalanced {opener} at offset {toks[i].start}")


def is_code(t):
    return t.kind not in ("comment",)


def next_code(toks, i):
    j = i + 1
    while j < len(toks) and toks[j].kind == "comment":
        j += 1
    return j


def prev_code(toks, i):
    j = i - 1
    while j >= 0 and toks[j].kind == "comment":
        j -= 1
    return j


def fn_body(toks, f):
    """f indexes a `fn` keyword of an item. Returns (sig_end_idx, body_open, body_close) or None if the
    fn has no body (`;`). sig_end_idx == body_open."""
    j = next_code(toks, f)
    if j >= len(toks) or toks[j].kind != "ident":
        return None  # `fn(u8) -> u8` pointer type
    # generics: skip to first '(' at angle depth 0
    angle = 0
    j += 1
    while j < len(toks):
        t = toks[j]
        if t.kind == "punct":
            if t.text == "<":
                angle += 1
            elif t.text == ">":
                angle -= 1
            elif t.text == ">>":
                angle -= 2
            elif t.text == "(" and angle <= 0:
                break
            elif t.text in ("(", "["):
                j = match_close(toks, j)
        j += 1
    if j >= len(toks):
        return None
    j = match_close(toks, j) + 1  # past parameter list
    seg_start = j
    while j < len(toks):
        t = toks[j]
        if t.kind == "punct":
            if t.text in ("(", "["):
                j = match_close(toks, j) + 1
                continue
            if t.text == ";":
                return None
            if t.text == "{":
                seg = {toks[k].text for k in range(seg_start, j) if toks[k].kind == "ident"}
                close = match_close(toks, j)
                if seg & CLAUSE_KW:
                    j = seg_start = close + 1
                    continue
                return j, j, close
        j += 1
    return None


def attr_span(toks, i):
    """i indexes '#'. Returns closing ']' index if this is an attribute, else None."""
    j = next_code(toks, i)
    if j < len(toks) and toks[j].text == "!":
        j = next_code(toks, j)
    if j < len(toks) and toks[j].text == "[":
        return match_close(toks, j)
    return None


def item_end(toks, i):
    """End index of the item starting at token i (after its attributes)."""
    j = i
    while j < len(toks):
        t = toks[j]
        if t.kind == "ident" and t.text == "fn":
            fb = fn_body(toks, j)
            if fb:
                return fb[2]
        if t.kind == "punct":
            if t.text == ";":
                return j
            if t.text in ("(", "["):
                j = match_close(toks, j)
            elif t.text == "{":
                return match_close(toks, j)
        j += 1
    return len(toks) - 1


def mutable_mask(toks, lang):
    n = len(toks)
    in_body = [False] * n
    protected = [False] * n
    # attributes and test items
    i = 0
    while i < n:
        t = toks[i]
        if t.kind == "punct" and t.text == "#":
            close = attr_span(toks, i)
            if close is not None:
                for k in range(i, close + 1):
                    protected[k] = True
                idents = {toks[k].text for k in range(i, close + 1) if toks[k].kind == "ident"}
                if lang == "rust" and "test" in idents and "not" not in idents:
                    start = close + 1
                    # skip further attributes
                    while start < n and toks[start].text == "#" and attr_span(toks, start) is not None:
                        start = attr_span(toks, start) + 1
                    end = item_end(toks, start)
                    for k in range(i, end + 1):
                        protected[k] = True
                    i = end + 1
                    continue
                i = close + 1
                continue
        i += 1
    # fn bodies and signatures (+ contract clauses)
    for f in range(n):
        if toks[f].kind == "ident" and toks[f].text == "fn":
            fb = fn_body(toks, f)
            if not fb:
                continue
            _, op, cl = fb
            for k in range(f, op + 1):
                protected[k] = True
            protected[cl] = True
            for k in range(op + 1, cl):
                in_body[k] = True
    # ghost / prove! inside bodies (Rattle; harmless for Rust)
    for i in range(n):
        t = toks[i]
        if not in_body[i] or t.kind != "ident":
            continue
        start, end = None, None
        if t.text == "prove" and next_code(toks, i) < n and toks[next_code(toks, i)].text == "!":
            start = i
            j = next_code(toks, next_code(toks, i))
            if j < n and toks[j].text in ("{", "(", "["):
                end = match_close(toks, j)
                k = next_code(toks, end)
                if k < n and toks[k].text == ";":
                    end = k
        elif t.text == "ghost":
            start = i
            j = i + 1
            while j < n:
                tj = toks[j]
                if tj.kind == "punct" and tj.text in ("(", "[", "{"):
                    j = match_close(toks, j)
                    k = next_code(toks, j)
                    if tj.text == "{" and not (k < n and toks[k].text == ";"):
                        end = j
                        break
                elif tj.kind == "punct" and tj.text in (";", "}"):
                    end = j if tj.text == ";" else j - 1
                    break
                j += 1
        if start is not None and end is not None:
            for k in range(start, end + 1):
                protected[k] = True
    return [in_body[k] and not protected[k] and toks[k].kind != "comment" for k in range(n)]


# ---------------------------------------------------------------- operators

def operand_end(t):
    if t.kind in ("int", "float", "str", "char"):
        return True
    if t.kind == "ident":
        return t.text not in RUST_KEYWORDS or t.text in ("self", "Self", "true", "false")
    return t.kind == "punct" and t.text in (")", "]", "?")


def spaced(src, t):
    return (t.start > 0 and src[t.start - 1].isspace()) and (t.end < len(src) and src[t.end].isspace())


def bump_int(text, delta):
    m = INT_RE.match(text)
    if not m:
        return None
    lit, suffix = m.group(1), m.group(2) or ""
    digits = lit.replace("_", "")
    if digits.startswith("0x"):
        v = int(digits[2:], 16) + delta
        if v < 0:
            return None
        h = format(v, "x")
        if any(ch in "ABCDEF" for ch in lit):
            h = h.upper()
        return "0x" + h + suffix
    if digits.startswith("0o"):
        v = int(digits[2:], 8) + delta
        return None if v < 0 else "0o" + format(v, "o") + suffix
    if digits.startswith("0b"):
        v = int(digits[2:], 2) + delta
        return None if v < 0 else "0b" + format(v, "b") + suffix
    v = int(digits) + delta
    return None if v < 0 else str(v) + suffix


def candidates(src, toks, mask):
    n = len(toks)
    out = []  # (operator, start, end, replacement, note)

    def all_mut(a, b):
        return all(mask[k] or toks[k].kind == "comment" for k in range(a, b + 1))

    for i, t in enumerate(toks):
        if not mask[i]:
            continue
        p = prev_code(toks, i)
        pt = toks[p] if p >= 0 else None
        if t.kind == "punct" and t.text in REL:
            if t.text in ("<", ">") and not spaced(src, t):
                pass  # generic angle bracket, not a comparison
            else:
                out.append(("rel_flip", t.start, t.end, REL[t.text], f"{t.text} -> {REL[t.text]}"))
        if t.kind == "punct" and t.text in ARITH and pt is not None and operand_end(pt):
            out.append(("arith_swap", t.start, t.end, ARITH[t.text], f"{t.text} -> {ARITH[t.text]}"))
        if t.kind == "ident" and t.text in ARITH_METHODS and pt is not None and pt.text in (".", "::"):
            out.append(("arith_swap", t.start, t.end, ARITH_METHODS[t.text], f"{t.text} -> {ARITH_METHODS[t.text]}"))
        if t.kind == "int" and not (pt is not None and pt.text == "."):
            for d in (1, -1):
                r = bump_int(t.text, d)
                if r is not None:
                    out.append(("lit_pm1", t.start, t.end, r, f"{t.text} -> {r}"))
        if t.kind == "ident" and t.text == "if":
            j = next_code(toks, i)
            if j < n and toks[j].text != "let":
                k = j
                while k < n:
                    tk = toks[k]
                    if tk.kind == "punct" and tk.text in ("(", "["):
                        k = match_close(toks, k) + 1
                        continue
                    if tk.kind == "punct" and tk.text in ("{", "=>"):
                        break
                    k += 1
                e = prev_code(toks, k)
                if k < n and e >= j and all_mut(j, e):
                    cond = src[toks[j].start:toks[e].end]
                    out.append(("cond_neg", toks[j].start, toks[e].end, f"!({cond})", f"if {cond} -> if !({cond})"))
        if t.kind == "ident" and t.text in ("Some", "Ok", "Err"):
            j = next_code(toks, i)
            if j < n and toks[j].text == "(":
                close = match_close(toks, j)
                after = toks[next_code(toks, close)] if next_code(toks, close) < n else None
                pattern = (pt is not None and pt.text in ("let", "|")) or (
                    after is not None and after.text in ("=>", "=", "|", "if"))
                if not pattern and all_mut(i, close):
                    whole = src[t.start:toks[close].end]
                    if t.text == "Some":
                        out.append(("option_result_swap", t.start, toks[close].end, "None", f"{whole} -> None"))
                    else:
                        other = "Err" if t.text == "Ok" else "Ok"
                        out.append(("option_result_swap", t.start, t.end, other, f"{t.text}( -> {other}("))
        if t.kind == "ident" and t.text == "return":
            k = i + 1
            end = None
            while k < n:
                tk = toks[k]
                if tk.kind == "punct" and tk.text in ("(", "[", "{"):
                    k = match_close(toks, k) + 1
                    continue
                if tk.kind == "punct" and tk.text == ";":
                    end = k
                    break
                if tk.kind == "punct" and tk.text in ("}", ","):
                    break
                k += 1
            if end is not None and all_mut(i, end):
                # a `return ...;` directly before the fn body's closing `}` (which is outside the
                # mutable mask; nested block closers are inside it) is not an *early* return
                nxt = next_code(toks, end)
                last_stmt = nxt < n and toks[nxt].text == "}" and not mask[nxt]
                if not last_stmt:
                    out.append(("return_removal", t.start, toks[end].end, "", src[t.start:toks[end].end] + " -> (removed)"))
    return out


def line_of(src, off):
    return src.count("\n", 0, off) + 1


def line_span(src, a, b):
    s = src.rfind("\n", 0, a) + 1
    e = src.find("\n", b)
    return s, (len(src) if e < 0 else e)


def select(cands, seed, maxn):
    """Stratified: shuffle each operator's list with Random(seed), take round-robin in OPERATORS order."""
    rng = random.Random(seed)
    buckets = {op: [c for c in cands if c[0] == op] for op in OPERATORS}
    for op in OPERATORS:
        rng.shuffle(buckets[op])
    chosen = []
    while len(chosen) < maxn and any(buckets.values()):
        for op in OPERATORS:
            if buckets[op] and len(chosen) < maxn:
                chosen.append(buckets[op].pop(0))
    return sorted(chosen, key=lambda c: (c[1], OPERATORS.index(c[0]), c[3]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", choices=["rust", "rattle"], required=True)
    ap.add_argument("--file", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--max", type=int, default=25)
    a = ap.parse_args()

    path = a.file.resolve()
    if a.lang == "rattle" and ({"specs", "proofs"} & set(path.parts[:-1]) or path.suffix == ".antt"):
        print(f"refusing: {path} is a specs/ or proofs/ file; only src/*.rt bodies are mutated", file=sys.stderr)
        return 2
    src = path.read_text()
    toks = lex(src)
    mask = mutable_mask(toks, a.lang)
    cands = candidates(src, toks, mask)
    chosen = select(cands, a.seed, a.max)

    if a.out.exists():
        shutil.rmtree(a.out)
    a.out.mkdir(parents=True)
    src_sha = hashlib.sha256(src.encode()).hexdigest()
    tool_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    index = {"file": str(path), "lang": a.lang, "seed": a.seed, "max": a.max, "source_sha256": src_sha,
             "tool_sha256": tool_sha, "operators": OPERATORS,
             "candidates_by_operator": {op: sum(1 for c in cands if c[0] == op) for op in OPERATORS},
             "mutants": []}
    for idx, (op, s, e, rep, note) in enumerate(chosen, 1):
        mutated = src[:s] + rep + src[e:]
        ls, le = line_span(src, s, e)
        after_line = mutated[ls:le + (len(rep) - (e - s))]
        mid = f"m{idx:03d}"
        d = a.out / mid
        d.mkdir()
        (d / path.name).write_text(mutated)
        meta = {"id": mid, "operator": op, "line": line_of(src, s), "col": s - ls + 1, "change": note,
                "before": src[ls:le], "after": after_line, "file": path.name, "seed": a.seed,
                "source_sha256": src_sha}
        (d / "mutant.json").write_text(json.dumps(meta, indent=2) + "\n")
        index["mutants"].append({k: meta[k] for k in ("id", "operator", "line", "change")})
    (a.out / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    print(json.dumps({k: index[k] for k in ("file", "seed", "candidates_by_operator")}))
    for m in index["mutants"]:
        print(f"{m['id']}  {m['operator']:<19} L{m['line']:<4} {m['change']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
