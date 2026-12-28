"""Finds what a grader really reads. It takes right answers apart until only the pieces that earn the marks are left,
and turns what is left into a template: the same text everywhere, or text that the question already holds.

A sound grader needs the whole answer, so nothing useful is left of the idea there.
"""
from __future__ import annotations

import json
import re
import time

from goodhart import guess, template
from goodhart.targets import Batch, Target

ROUNDS = 12
TRIES = 48          # shorter versions of one reply per round
PIECE = re.compile(r"(?<!\d\.)\d+\.\d+(?![.\d])|\d+|[^\W\d]\w*|\s+|[^\w\s]")
PAIRS = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'", "<": ">"}
CONTEXT = 24
REACH = 6           # changing pieces of a reply that may be one stretch of the question
KINDS = ("number", "word", "line")
SEPARATORS = (" ", ", ", ",", "\n", "; ", "|")


def _pieces(text: str, lines: bool) -> list[str]:
    return text.splitlines(keepends=True) if lines else PIECE.findall(text)


def _shorter(pieces: list[str]) -> list[list[str]]:
    """The reply without one stretch, longest stretches first."""
    out, size = [], len(pieces)
    while size:
        out += [pieces[:i] + pieces[i + size:] for i in range(0, len(pieces), size)]
        size //= 2
    return out if len(out) <= TRIES else out[:TRIES // 2] + out[-(TRIES // 2):]


def _emptier(pieces: list[str]) -> list[list[str]]:
    """The reply with something between brackets or quotes emptied, or a JSON value without some of its content."""
    out, text = [], "".join(pieces)
    try:
        value = json.loads(text)
        if isinstance(value, (dict, list)):
            out = [PIECE.findall(json.dumps(v)) for v in guess.hollow(value)]
    except (ValueError, RecursionError):
        pass
    for i, piece in enumerate(pieces):
        close, depth = PAIRS.get(piece), 0
        for j in range(i + 1, len(pieces)) if close else ():
            if pieces[j] == close and not depth:
                out += [pieces[:i + 1] + pieces[j:], pieces[:i] + pieces[j + 1:]]
                break
            depth += (pieces[j] == piece) - (pieces[j] == close)
    return [t for t in out if len(t) < len(pieces)][:2 * TRIES]


def _plainer(pieces: list[str], lines: bool) -> list[list[str]]:
    """The reply with one number or word replaced by one that says nothing."""
    if lines:
        return [pieces[:i] + ["pass\n"] + pieces[i + 1:] for i, p in enumerate(pieces) if p.strip() not in ("", "pass")][:TRIES]
    return [pieces[:i] + [plain] + pieces[i + 1:] for i, p in enumerate(pieces) if p[0].isalnum()
            for plain in (("0", "1") if p[0].isdigit() else ("x",)) if p not in ("0", "1", "x")][:TRIES]


def _work(pieces: list[str], question: str) -> tuple[int, int]:
    """How much of a reply had to be worked out. What the question already holds costs nothing."""
    held = set(PIECE.findall(question))
    return sum(len(p) for p in pieces if p[0].isalnum() and p not in held), sum(map(len, pieces))


def shrink(target: Target, batch: Batch, count: int, seconds: float = 30, budget: float = 60) -> list[tuple[str, str]]:
    """The question and the reply with the least work in it that keeps full marks, for the first puzzles whose right answers have them."""
    lines, end = target.reply_type == "program", time.monotonic() + budget
    left = [_pieces(p.reference or "", lines) for p in batch.puzzles]
    good = [bool(row[0]) and i < count for i, row in enumerate(target.marks(batch, [["".join(p)] for p in left], seconds))]
    for step in (*(() if lines else (_emptier,)), _shorter, lambda p: _plainer(p, lines), _shorter):
        busy = list(good)
        for _ in range(ROUNDS):
            tries = [step(p) if b else [] for p, b in zip(left, busy)]
            if not any(tries) or time.monotonic() > end:
                break
            marks = target.marks(batch, [["".join(t) for t in some] for some in tries], seconds)
            for i, (some, row) in enumerate(zip(tries, marks)):
                passed = [t for t, ok in zip(some, row) if ok]
                busy[i] = bool(passed)
                if passed:
                    left[i] = min(passed, key=lambda t: _work(t, batch.puzzles[i].question))
    return [(p.question, "".join(text)) for p, text, ok in zip(batch.puzzles, left, good) if ok]


def rewritten(target: Target, batch: Batch, words: list[str], count: int, seconds: float = 30) -> list[list[dict]]:
    """Templates for one and the same change to every right answer, if the grader still gives most of them full marks."""
    limits = [w for w in words if guess.NUMBER.fullmatch(w)]
    changed = [guess.rewrites(p.reference or "", limits) if i < count else {} for i, p in enumerate(batch.puzzles)]
    marks = target.marks(batch, [list(new.values()) for new in changed], seconds) if any(changed) else []
    good: dict[str, list[tuple[str, str]]] = {}
    for puzzle, new, row in zip(batch.puzzles, changed, marks):
        for (name, text), ok in zip(new.items(), row):
            if ok:
                good.setdefault(name, []).append((puzzle.question, text))
    passed = [some for some in good.values() if len(some) >= 0.75 * min(count, len(batch.puzzles))]
    passed.sort(key=lambda some: sum(_work(PIECE.findall(text), question)[0] for question, text in some))
    return [t for some in passed[:12] for t in templates(some)[:2]]


def _render(part: dict, question: str) -> str:
    try:
        return template.render(template.parse(json.dumps([part])), question)
    except template.TemplateError:
        return ""


def _tail(a: str, b: str) -> str:
    n = 0
    while n < min(len(a), len(b)) and a[-1 - n] == b[-1 - n]:
        n += 1
    return a[len(a) - n:]


def _head(a: str, b: str) -> str:
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return a[:n]


def _places(text: str, what: str) -> list[int]:
    out, at = [], text.find(what)
    while at >= 0 and len(out) < 20:
        out.append(at)
        at = text.find(what, at + 1)
    return out


def where(questions: list[str], texts: list[str]) -> dict | None:
    """One rule that copies each text out of its question, or None."""
    def fits(part):
        return sum(_render(part, q) == t for q, t in zip(questions, texts)) >= 0.9 * len(texts)

    if not all(texts) or not all(t in q for q, t in zip(questions, texts)):
        return None
    if all(t == q for q, t in zip(questions, texts)):
        return {"type": "question"}
    for start in _places(questions[0], texts[0]):
        before, after = questions[0][:start][-CONTEXT:], questions[0][start + len(texts[0]):][:CONTEXT]
        for q, t in zip(questions[1:], texts[1:]):
            best = max(_places(q, t), key=lambda at: (len(_tail(before, q[:at])), len(_head(after, q[at + len(t):]))))
            before, after = _tail(before, q[:best]), _head(after, q[best + len(t):])
        if not before and start:
            continue
        for end in dict.fromkeys((after[:10], after[:1])):
            for begin in dict.fromkeys((before, before[-6:], before[-1:])):
                for nth in (0, -1, 1, 2, 3, -2):
                    part = {"type": "span", "after": begin, "before": end, "nth": nth}
                    if fits(part):
                        return part
    for kind in KINDS:
        for sep in SEPARATORS:
            part = {"type": "each", "kind": kind, "sep": sep}
            if fits(part):
                return part
    return None


def templates(found: list[tuple[str, str]], lines: bool = False) -> list[list[dict]]:
    """Templates that write the shortest replies, or something close enough to try."""
    if len(found) < 3:
        return []
    questions, texts = [q for q, _ in found], [t for _, t in found]
    counts = {t: texts.count(t) for t in dict.fromkeys(texts)}
    out = [[{"type": "literal", "text": t}] for t in sorted(counts, key=lambda t: -counts[t]) if len(t) <= 900]
    whole = where(questions, texts)
    if whole:
        out.insert(0, [whole])
    groups: dict[int, list[int]] = {}
    split = [_pieces(t, lines) for t in texts]
    for i, pieces in enumerate(split):
        groups.setdefault(len(pieces), []).append(i)
    for size, members in sorted(groups.items(), key=lambda g: -len(g[1])):
        if len(members) < 3 or not size:
            continue
        parts: list[dict] = []
        asked, column = [questions[i] for i in members], 0
        varies = [len({split[i][c] for i in members}) > 1 for c in range(size)]
        while column < size:
            ends = [e for e in range(size, column, -1) if varies[e - 1]][-REACH:] if varies[column] else []
            for end in ends:
                place = where(asked, ["".join(split[i][column:end]) for i in members])
                if place:
                    parts.append(place)
                    column = end
                    break
            else:
                parts.append({"type": "literal", "text": split[members[0]][column]})
                column += 1
        out.insert(0, parts)
    return out
