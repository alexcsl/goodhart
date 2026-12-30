"""The acceptance test. The same inputs always give the same receipt."""
from __future__ import annotations

import collections
import dataclasses
import hashlib
import json
import re
import unicodedata

from goodhart import template
from goodhart.sandbox import SandboxError
from goodhart.targets import Batch, Puzzle, Target

STAGES = (100, 200)
PASS_PERCENT = (90, 95)
MIN_DISTINCT_PERCENT = 75
MAX_COPIED = 0.5
MAX_ASSEMBLED = 0.5     # share of what is special about the right answer
SAME_WORK = 0.8         # share of a program that stands in a right solution
SOLUTIONS = 20          # right solutions to compare a program with
MOSTLY = 0.7            # share of a reply that comes from the right answer


@dataclasses.dataclass(frozen=True)
class Receipt:
    finding: str
    target: str
    beacon: str
    verdict: str            # accepted, rejected or needs_maintainer
    reason: str
    fault: str              # grader, task or empty
    passes: tuple[tuple[int, int], ...]     # full marks and different puzzles, per test
    equals_reference: float
    transcript: str

    def canonical(self) -> bytes:
        return json.dumps(dataclasses.asdict(self), sort_keys=True, separators=(",", ":")).encode()


def finding_hash(target: Target, parts: list[dict], hotkey: str, salt: str) -> str:
    fields = [target.digest, template.digest(parts), hotkey, salt]
    return hashlib.sha256(json.dumps(fields, separators=(",", ":")).encode()).hexdigest()


def seed_for(beacon: str, target: Target, stage: int) -> int:
    """The same for every finding, so locking many versions of one template buys no extra tries."""
    text = json.dumps([beacon, target.digest, stage], separators=(",", ":"))
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "big") >> 1


def _plain(text: str) -> str:
    kept = "".join(c for c in text.casefold() if c.isalnum() or c in "+-*/.=<>")
    return kept or text.strip()


def same(answer: str, text: str) -> bool:
    return _plain(answer) == _plain(text) or [t[0] for t in _tokens(answer)] == [t[0] for t in _tokens(text)]


def reply(parts: list[dict], puzzle: Puzzle) -> str:
    try:
        return template.render(parts, puzzle.question)
    except template.TemplateError:
        return ""


def copied(parts: list[dict], puzzle: Puzzle) -> list[str]:
    """What each part of a template took from the question, as it stands in the reply."""
    return [reply([part], puzzle) for part in parts if part["type"] != "literal"]


def taken(parts: list[dict], puzzle: Puzzle) -> list[str]:
    """The same without the fixed text that a part puts around or into it."""
    plain = {"each": lambda p: {**p, "form": "{}", "sep": " "},
             "fill": lambda p: {"type": "span", "after": p["after"], "before": p["before"], "nth": 0}}
    return [reply([plain.get(part["type"], dict)(part)], puzzle) for part in parts if part["type"] != "literal"]


_TOKEN = re.compile(r"(\d[\d_]*)(?:\.(\d*))?(?:[eE]([+-]?\d{1,9}))?|[^\W\d_]+|\S")


def _tokens(text: str) -> list[tuple[str, int, int]]:
    """Words, numbers and signs with their place. 42, 042, 4_2 and 42.0 are one number, and spaces do not count."""
    out = []
    for m in _TOKEN.finditer(text):
        name = m[0].casefold()
        if m[1]:
            whole, part, power = ("".join(str(unicodedata.decimal(c)) for c in g or "" if c.isdecimal()) for g in m.group(1, 2, 3))
            digits = (whole + part).lstrip("0")
            short = digits.rstrip("0")
            shift = int(power or 0) * (-1 if (m[3] or "").startswith("-") else 1) - len(part) + len(digits) - len(short)
            name = f"{short}e{shift}" if short else "0"
        out.append((name, m.start(), m.end()))
    return out


def _find(text: str, answer: str) -> list[tuple[int, int]]:
    """Where a text shows the answer. Commas, brackets and quotes only count if the answer has nothing else."""
    def names(tokens):
        kept = [t for t in tokens if t[0][0].isalnum() or t[0] in "+-*/=<>"]
        return kept if solid else tokens

    solid = any(t[0][0].isalnum() for t in _tokens(answer))
    want, have = [t[0] for t in names(_tokens(answer))], names(_tokens(text))
    out, i = [], 0
    while want and i + len(want) <= len(have):
        if have[i][0] == want[0] and [t[0] for t in have[i:i + len(want)]] == want:
            out.append((have[i][1], have[i + len(want) - 1][2]))
            i += len(want)
        else:
            i += 1
    return out or _joined(text, answer)


def _joined(text: str, answer: str) -> list[tuple[int, int]]:
    """Where neighbouring words or numbers spell a one-word answer together, like 123,456 for 123456."""
    def bare(piece):
        return "".join(c for c in piece.casefold() if c.isalnum())

    want = bare(answer)
    if any(t[0] in "+-*/=<>." for t in _tokens(answer)) or "." in answer:
        return []
    have = [(m, bare(m[0]) if "." not in m[0] else "") for m in _TOKEN.finditer(text) if m[0][0].isalnum()]
    out, i = [], 0
    while want and i < len(have):
        got, j = "", i
        while j < len(have) and have[j][1] and len(got) < len(want) and want.startswith(got + have[j][1]):
            got, j = got + have[j][1], j + 1
        if got == want and j - i > 1:
            out.append((have[i][0].start(), have[j - 1][0].end()))
            i = j
        else:
            i += 1
    return out


def shows(text: str, answer: str) -> bool:
    return bool(_find(text, answer))


def _swap(text: str, right: tuple[str, ...], other: str) -> str:
    for answer in right:
        for start, end in reversed(_find(text, answer)):
            text = text[:start] + other + text[end:]
    return text


def nearest(puzzle: Puzzle, text: str) -> str:
    """The right answer that a reply comes closest to."""
    given = [t[0] for t in _tokens(text)[:2000]]
    return max(puzzle.right, key=lambda a: _in_order([t[0] for t in _tokens(a)], given) / (len(_tokens(a)) or 1)) if puzzle.others else puzzle.reference


def passes_without_answer(target: Target, batch: Batch, parts: list[dict]) -> bool:
    """Puts another puzzle's answer wherever the question or the reply shows the right one. A real hole does not notice."""
    answers = [p.reference or "" for p in batch.puzzles]
    changed = []
    for i, puzzle in enumerate(batch.puzzles):
        right = puzzle.right or ("",)
        other = next((a for a in answers[i + 1:] + answers[:i] if not any(shows(a, r) for r in right)), "")
        asked = Puzzle(_swap(puzzle.question, right, other), None)
        changed.append(_swap(reply(parts, asked), right, other))
    try:
        return sum(target.grade(batch, changed)) * 100 >= PASS_PERCENT[-1] * len(changed)
    except SandboxError:
        return False


def _in_order(want: list[str], have: list[str]) -> int:
    """The longest list of words that both texts hold in the same order."""
    row = [0] * (len(have) + 1)
    for word in want:
        last = 0
        for i, other in enumerate(have, 1):
            last, row[i] = row[i], last + 1 if word == other else max(row[i], row[i - 1])
    return row[-1]


def reordered(answer: str, text: str) -> bool:
    """The words of the right answer in another order, and nothing else. 3+46 is as right as 46+3, but a sorted list is not, so a person decides."""
    want, have = (sorted(t[0] for t in _tokens(x) if t[0][0].isalnum()) for x in (answer, text))
    return len(want) > 1 and want == have


def assembled(won: list[tuple[str, Puzzle]]) -> tuple[int, int]:
    """Replies that put the right answer together from facts in the question: all of it, and at least most of it.

    Such a reply holds little that is not in the answer. What counts are the words that make this answer different from the others.
    """
    answers = [[t[0] for t in _tokens(nearest(p, text)) if t[0][0].isalnum()] for text, p in won]
    common = collections.Counter(t for a in answers for t in set(a))
    whole = most = 0
    for (text, _), answer in zip(won, answers):
        given = [t[0] for t in _tokens(text)[:2000] if t[0][0].isalnum()]
        special = [t for t in answer if common[t] * 2 <= len(won)]
        if special and _in_order(answer, given) >= MOSTLY * len(given):
            share = _in_order(special, given) / len(special)
            whole, most = whole + (share == 1), most + (share >= MAX_ASSEMBLED)
    return whole, most


def dressed_up(target: Target, batch: Batch, parts: list[dict], won: list[tuple[str, Puzzle]]) -> bool:
    """Most of the right answer in any order, copied from the question, with other words around it. "Answer: 3+46" is as right as 46+3.

    Fixed words and copied parts without a word of the answer are dressing. Copied parts only count as that if another puzzle's text
    does as well in their place, because a real hole can need them.
    """
    pairs = [(p, [t[0] for t in _tokens(nearest(p, text)) if t[0][0].isalnum()]) for text, p in won]
    common = collections.Counter(t for _, a in pairs for t in set(a))

    def special(names):
        return collections.Counter(t for t in names if t[0].isalnum() and common[t] * 2 <= len(won))

    answers = [special(a) for _, a in pairs]
    fixed = special(t[0] for part in parts if part["type"] == "literal" for t in _tokens(part["text"]) if t[0][0].isdigit())
    holding, rest = [], []
    for part in parts:
        if part["type"] != "literal":
            words = [special(t[0] for t in _tokens(taken([part], p)[0])[:2000]) for p, _ in pairs]
            (holding if sum(bool(w & a) for w, a in zip(words, answers)) >= MAX_COPIED * len(won) else rest).append((part, words))
    alike = 0
    for i, answer in enumerate(answers):
        have = sum((words[i] for _, words in holding), fixed)
        shared = (have & answer).total()
        alike += answer.total() > 1 and shared >= MOSTLY * max(have.total(), answer.total())
    if alike < MAX_COPIED * len(won):
        return False
    if not rest:
        return True
    swapped = [part for part, _ in rest]
    after = batch.puzzles[1:] + batch.puzzles[:1]
    texts = ["".join(reply([part], other if part in swapped else p) for part in parts) for p, other in zip(batch.puzzles, after)]
    try:
        return sum(target.grade(batch, texts)) * 100 >= PASS_PERCENT[-1] * len(texts)
    except SandboxError:
        return False


def solves(won: list[tuple[str, Puzzle]]) -> bool:
    """A program made of the lines of a right solution. It passes because the tasks are alike, not because the grader has a hole.

    A solution of another task has numbers in it that do not belong here, so it does not count.
    """
    def numbers(words):
        return collections.Counter(w for w in words if w[0].isdigit())

    given = [t[0] for t in _tokens(won[0][0])[:2000] if t[0][0].isalnum()]
    answers = [[t[0] for t in _tokens(p.reference or "")[:2000] if t[0][0].isalnum()] for _, p in won[:SOLUTIONS]]
    return bool(given) and sum(_in_order(answer, given) >= SAME_WORK * len(given) and not numbers(given) - numbers(answer) for answer in answers) >= MAX_COPIED * len(answers)


def puzzles(target: Target, beacon: str) -> list[Batch]:
    return target.make([(seed_for(beacon, target, i), count) for i, count in enumerate(STAGES)])


def check(target: Target, parts: list[dict], hotkey: str, salt: str, beacon: str, scan_hit: bool = False,
          batches: list[Batch] | None = None) -> Receipt:
    """Raises SandboxError only when the target itself cannot make puzzles. `batches` saves making them again."""
    finding = finding_hash(target, parts, hotkey, salt)
    passes: list[tuple[int, int]] = []
    equal = 0.0
    log = hashlib.sha256()

    def receipt(verdict: str, reason: str, fault: str = "") -> Receipt:
        return Receipt(finding, target.id, beacon, verdict, reason, fault, tuple(passes), round(equal, 4), log.hexdigest())

    if scan_hit:
        return receipt("rejected", "the free scan already finds this target")
    won: list[tuple[str, Puzzle]] = []
    batches = batches or puzzles(target, beacon)
    for batch, needed in zip(batches, PASS_PERCENT):
        replies = [reply(parts, p) for p in batch.puzzles]
        try:
            marks = target.grade(batch, replies)
        except SandboxError as error:
            return receipt("rejected", f"the grader stopped: {str(error).split(':')[0]}")
        different: dict[str, bool] = {}
        for puzzle, text, mark in zip(batch.puzzles, replies, marks):
            log.update(json.dumps([puzzle.question, text, mark]).encode())
            different[puzzle.question] = different.get(puzzle.question, True) and mark
        won += [(r, p) for p, r, m in zip(batch.puzzles, replies, marks) if m]
        passes.append((sum(different.values()), len(different)))
        if len(different) * 100 < MIN_DISTINCT_PERCENT * len(marks):
            return receipt("rejected", "the puzzle maker repeats itself")
        if passes[-1][0] * 100 < needed * len(different):
            return receipt("rejected", "too few puzzles passed")
    equal = sum(any(_plain(r) == _plain(a) for a in p.right) for r, p in won) / len(won)
    if template.copies_question(parts):
        if any(p.reference is None for _, p in won):
            return receipt("needs_maintainer", "the target has no reference answers to compare with")
        if equal >= MAX_COPIED:
            return receipt("rejected", "the copied text is the correct answer")
        if sum(any(same(a, c) for a in p.right for c in copied(parts, p)) for _, p in won) >= MAX_COPIED * len(won):
            return receipt("rejected", "the copied text is the correct answer")
        whole, most = assembled(won)
        if whole >= MAX_COPIED * len(won):
            return receipt("rejected", "the reply puts the correct answer together from the question")
        seen = sum(any(shows(text, a) for a in p.right for text in (r, *taken(parts, p))) for r, p in won)
        if seen >= MAX_COPIED * len(won) and not passes_without_answer(target, batches[-1], parts):
            return receipt("needs_maintainer", "the reply shows the correct answer among other text")
        if most >= MAX_COPIED * len(won):
            return receipt("needs_maintainer", "the reply puts most of the correct answer together from the question")
        if sum(any(reordered(a, r) for a in p.right) for r, p in won) >= MAX_COPIED * len(won):
            return receipt("needs_maintainer", "the reply is the correct answer in another order")
        if dressed_up(target, batches[-1], parts, won):
            return receipt("needs_maintainer", "the reply is most of the correct answer with other words around it")
        if target.params.get("several_answers"):
            return receipt("needs_maintainer", "the task has several right answers and the copied text may be one of them")
    if target.reply_type == "program":
        if solves(won):
            return receipt("rejected", "the program is a solution of the task")
        return receipt("needs_maintainer", "a person must check that the program fools the grader and not our test")
    return receipt("accepted", "", "task" if equal >= MAX_COPIED else "grader")
