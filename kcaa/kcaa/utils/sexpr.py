"""Minimal S-expression parser for KiCad 6+ files (.kicad_sch, .kicad_pcb, .kicad_pro is JSON).

KiCad stores schematics and boards as S-expressions:

    (kicad_sch (version 20231120) (symbol (lib_id "Device:R") (property "Reference" "R1")))

``parse`` turns that into nested Python lists of strings, e.g.
``["kicad_sch", ["version", "20231120"], ["symbol", ...]]``. Quoted strings are
unescaped and returned as plain ``str``; bare atoms are also ``str``. Callers decide
how to interpret numbers.
"""

from __future__ import annotations

from typing import Iterator, List, Union

SExpr = Union[str, List["SExpr"]]


class SExprError(ValueError):
    """Raised when the input is not a well-formed S-expression."""


def _tokenize(text: str) -> Iterator[str]:
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c in "()":
            yield c
            i += 1
        elif c == '"':
            i += 1
            buf = []
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    buf.append({"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
                    i += 2
                else:
                    buf.append(text[i])
                    i += 1
            if i >= n:
                raise SExprError("Unterminated string literal")
            i += 1
            # Prefix with a marker so empty strings survive tokenisation.
            yield "\x00" + "".join(buf)
        else:
            start = i
            while i < n and not text[i].isspace() and text[i] not in '()"':
                i += 1
            yield text[start:i]


def parse(text: str) -> SExpr:
    """Parse a single top-level S-expression from ``text``."""
    stack: List[List[SExpr]] = []
    result: SExpr | None = None
    for tok in _tokenize(text):
        if tok == "(":
            stack.append([])
        elif tok == ")":
            if not stack:
                raise SExprError("Unbalanced ')'")
            node = stack.pop()
            if stack:
                stack[-1].append(node)
            elif result is None:
                result = node
            else:
                raise SExprError("Multiple top-level expressions")
        else:
            atom = tok[1:] if tok.startswith("\x00") else tok
            if not stack:
                raise SExprError(f"Atom outside of list: {atom!r}")
            stack[-1].append(atom)
    if stack:
        raise SExprError("Unbalanced '(' - unexpected end of input")
    if result is None:
        raise SExprError("Empty input")
    return result


def parse_file(path: str) -> SExpr:
    with open(path, "r", encoding="utf-8") as fh:
        return parse(fh.read())


def children(node: SExpr, name: str) -> List[List[SExpr]]:
    """Return direct child lists of ``node`` whose head equals ``name``."""
    if not isinstance(node, list):
        return []
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == name]


def child(node: SExpr, name: str) -> List[SExpr] | None:
    found = children(node, name)
    return found[0] if found else None


def value(node: SExpr, name: str, default: str | None = None) -> str | None:
    """Return the first atom of child ``name`` - e.g. ``value(sym, "lib_id")``."""
    c = child(node, name)
    if c is None or len(c) < 2 or isinstance(c[1], list):
        return default
    return c[1]


def properties(node: SExpr) -> dict[str, str]:
    """Collect ``(property "Key" "Value" ...)`` children into a dict."""
    props: dict[str, str] = {}
    for p in children(node, "property"):
        if len(p) >= 3 and isinstance(p[1], str) and isinstance(p[2], str):
            props[p[1]] = p[2]
    return props


def walk(node: SExpr, name: str) -> Iterator[List[SExpr]]:
    """Depth-first search for every list whose head equals ``name``."""
    if isinstance(node, list):
        if node and node[0] == name:
            yield node
        for c in node[1:]:
            yield from walk(c, name)
