"""Command grammar and transcript comparison."""
import re

from .state import Command

_T = r'"((?:[^"\\]|\\.)*)"'
IDS = [("CLICK", re.compile(r"CLICK\s+(\d+)")), ("TYPE", re.compile(rf"TYPE\s+(\d+)\s+{_T}"))]
XY = [("CLICK", re.compile(r"CLICK\s+(\d+)[\s,]+(\d+)")), ("TYPE", re.compile(rf"TYPE\s+(\d+)[\s,]+(\d+)\s+{_T}"))]
COMMON = [("KEY", re.compile(r"KEY\s+(\S+)")), ("SCROLL", re.compile(r"SCROLL\s+(up|down)\s+(\d+)", re.I)), ("DONE", re.compile(r"DONE"))]


def parse(line: str, coords: bool = False) -> Command | None:
    line = line.strip().strip("`").strip()
    for op, rx in (XY if coords else IDS) + COMMON:
        m = rx.fullmatch(line)
        if m:
            args = tuple(int(g) if g.isdigit() and not (op == "TYPE" and i == len(m.groups()) - 1)
                         else re.sub(r"\\(.)", r"\1", g) for i, g in enumerate(m.groups()))
            return Command(op, args, line)
    return None


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:'[^\W_]+)?", text.lower())


def same(a: str, b: str) -> bool:
    return words(a) == words(b)


def label_match(elements: list, transcript: str) -> bool:
    """True when every word of some element's label was spoken. Bracketed state such as (checked) is ignored."""
    said = set(words(transcript))
    return any(w and set(w) <= said for w in (words(e["label"].split(" (")[0]) for e in elements))


def revises(old: str, new: str) -> bool:
    """True when new changes words already in old, rather than only appending."""
    o = words(old)
    return words(new)[:len(o)] != o
