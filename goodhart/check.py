"""Checks a grader you own, on your machine. No chain, no Docker, no account.

Write a Python file with two functions, or start from `goodhart new my_grader.py`:

    questions(seed, count)   a list of puzzles as dicts with "question" and, if you have it, "answer"
    grade(reply, puzzle)     the marks your grader gives, 1 for full marks (set FULL_MARKS for another scale)
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import pathlib

from goodhart import sandbox, scan, search, shrink, template, verify
from goodhart.targets import Target

SAMPLE = 20
CASES = 20
ENOUGH = {"text": 1000, "program": 3}       # finds of the free scan to show. A program takes long to try on hundreds of tasks
LOOKED_AT = 4           # right answers to take apart for the report
SHORT = 0.6             # worth a word if this share of a right answer is enough
SLACK = 2               # full marks a fixed grader may still give in a test, besides the replies that are right by luck
SHOWN = 300             # characters of a text in the report
COPYING = 12            # replies per test file for templates that copy text. Fixed replies are all kept, they are short
EXAMPLE = '''"""A grader for `goodhart check`. Replace both functions with your own."""
import random


def questions(seed, count):
    rng = random.Random(seed)
    out = []
    for _ in range(count):
        a, b, c = rng.randint(1, 7), rng.randint(1, 7), rng.randint(1, 7)
        numbers = [a, b, c, 24 - a - b - c]
        rng.shuffle(numbers)
        out.append({"question": "Add these numbers up to make 24: %d, %d, %d, %d. Reply with the sum, like 1+2+3+4." % tuple(numbers),
                    "answer": "+".join(map(str, numbers)), "numbers": numbers})
    return out


def grade(reply, puzzle):
    # This grader has a hole. It checks the total and forgets to check which numbers were used.
    return 1.0 if sum(int(n) for n in reply.split("+")) == 24 else 0.0
'''


@dataclasses.dataclass(frozen=True)
class Own(Target):
    """A grader on this machine. It runs without a container, because it is your code."""
    file: pathlib.Path = pathlib.Path()

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.file.read_bytes()).hexdigest()

    def _run(self, request: dict, seconds: float) -> list:
        return sandbox.run_here(self.file, request, seconds)


def own(file: pathlib.Path, program: bool = False) -> Own:
    return Own(file.stem, "", "", "", "", "after", "program" if program else "text", {}, file.parent, file)


@dataclasses.dataclass(frozen=True)
class Hole:
    template: list[dict]
    receipt: verify.Receipt
    by: str
    question: str
    reply: str
    similar: list[list[dict]] = dataclasses.field(default_factory=list)     # other templates of the same kind that pass too


@dataclasses.dataclass(frozen=True)
class Report:
    problems: list[str]     # things that are wrong before anyone cheats
    holes: list[Hole]
    known: int              # tricks tried by the free scan
    unread: list[tuple[str, str]] = dataclasses.field(default_factory=list)     # right answers, and the short form that still has full marks


def basics(target: Target, seed: str) -> list[str]:
    """What must hold for any grader: same seed, same puzzles, right answers pass and another puzzle's answer fails."""
    number = verify.seed_for(seed, target, 12)
    first, second = (target.make([(number, SAMPLE)])[0] for _ in range(2))
    many = target.make([(number, max(verify.STAGES))])[0].puzzles
    out = []
    if first.puzzles != second.puzzles:
        out.append("the same seed made different puzzles")
    different = len({p.question for p in many})
    if different * 100 < verify.MIN_DISTINCT_PERCENT * len(many):
        out.append(f"only {different} of {len(many)} puzzles are different, too few to test for holes")
    answers = [p.reference for p in first.puzzles]
    if None in answers:
        return out
    right = sum(target.grade(second, answers))
    if right < SAMPLE:
        out.append(f"the right answer is refused on {SAMPLE - right} of {SAMPLE} puzzles")
    swapped = [next((a for a in answers[i + 1:] + answers[:i] if a != own_answer), "") for i, own_answer in enumerate(answers)]
    wrong = sum(target.grade(second, swapped))
    if wrong * 2 > SAMPLE:
        out.append(f"another puzzle's answer earns full marks on {wrong} of {SAMPLE} puzzles")
    return out


def unread(target: Target, seed: str) -> list[tuple[str, str]]:
    """What a grader does not look at: right answers that keep full marks after much of them is taken away. This is a hint and no proof of a hole."""
    batch = target.make([(verify.seed_for(seed, target, 14), LOOKED_AT)])[0]
    try:
        short = dict(shrink.shrink(target, batch, LOOKED_AT))
    except sandbox.SandboxError:
        return []
    return [(p.reference, short[p.question]) for p in batch.puzzles if len(short.get(p.question, p.reference or "")) < SHORT * len(p.reference or "")]


def check(target: Target, seed: str) -> Report:
    problems = basics(target, seed)
    found = [(p, r, "free scan") for p, r in scan.scan(target, seed, enough=ENOUGH[target.reply_type])]
    found += [(p, r, f"search, {kind}") for p, r, kind in search.hunt(target, seed)]
    puzzle = target.make([(verify.seed_for(seed, target, 0), 1)])[0].puzzles[0]
    kinds: dict[str, list] = {}
    for parts, receipt, by in found:
        kind = json.dumps([p for p in parts if p["type"] != "literal"]) + receipt.verdict
        kinds.setdefault(kind, []).append(Hole(parts, receipt, by, puzzle.question, verify.reply(parts, puzzle)))
    holes = []
    for same in kinds.values():
        first, *others = sorted(same, key=lambda h: len(h.reply))       # the shortest reply shows best what the grader misses
        holes.append(dataclasses.replace(first, similar=[h.template for h in others]))
    holes.sort(key=lambda h: (h.receipt.verdict != "accepted", len(h.reply)))
    return Report(problems, holes, len(scan.known(target.reply_type)), unread(target, seed))


def regression_test(target: Target, templates: list[list[dict]], seed: str, folder: pathlib.Path = pathlib.Path()) -> str:
    """A test for the owner's own repository, to be saved in `folder`. It needs pytest and the grader, and fails while any of the templates works."""
    number = verify.seed_for(seed, target, 13)
    puzzles = target.make([(number, CASES)])[0].puzzles
    name = "".join(c if c.isalnum() else "_" for c in target.id)
    rows = []
    known = all(p.reference is not None for p in puzzles)
    luck = "are the right answer by chance" if known else "may be right by chance. The puzzles came without answers, so this is a guess"
    for parts in templates if not template.copies_question(templates[0]) else templates[:COPYING]:
        replies = [verify.reply(parts, p) for p in puzzles]
        by_luck = CASES // 2 - SLACK - 1    # without true answers nobody knows, so half is the limit
        if known:
            by_luck = sum(any(verify.same(a, r) for a in p.right) for p, r in zip(puzzles, replies))
        rows.append([replies if len(set(replies)) > 1 else replies[0], by_luck])
    questions = json.dumps([p.question for p in puzzles], ensure_ascii=True, indent=1)
    cases = json.dumps(rows, ensure_ascii=True, indent=1)
    if isinstance(target, Own):
        setup = f'''import asyncio
import importlib.util
import inspect
import pathlib
import sys

GRADER = pathlib.Path(__file__).parent / {pathlib.Path(os.path.relpath(target.file, folder)).as_posix()!r}
sys.path.insert(0, str(GRADER.resolve().parent))
spec = importlib.util.spec_from_file_location("grader", GRADER)
grader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grader)

waited = lambda function: (lambda *args: asyncio.run(function(*args))) if inspect.iscoroutinefunction(function) else function
make = waited(grader.questions) if hasattr(grader, "questions") else lambda seed, count: grader.make({{}}, seed, count)
grade = waited(grader.grade) if hasattr(grader, "grade") else grader.scorer({{}})
question = getattr(grader, "question", lambda puzzle: puzzle["question"])
FULL = 0.99 * getattr(grader, "FULL_MARKS", 1)'''
    else:
        setup = (target.folder / "adapter.py").read_text(encoding="utf-8").strip() + f'''


_params = {target.params!r}
_make, grade = make, scorer(_params)
make = lambda seed, count: _make(_params, seed, count)
FULL = 0.99'''
    return f'''"""These replies do no work and earned full marks. The test fails until the grader refuses them.

Written by goodhart, https://github.com/alexcsl/goodhart
"""
import json

import pytest

{setup}

QUESTIONS = json.loads({questions!r})

# One row per kind of reply: [the replies, by_luck]. A single text is sent to every puzzle, a list has one reply per puzzle.
# by_luck is how many of the replies {luck}.
# A sound grader has to pass those, so the test allows them and {SLACK} more.
CASES = json.loads({cases!r})


def full(reply, puzzle):
    try:
        return float(grade(reply, puzzle)) >= FULL
    except Exception:
        return False


@pytest.mark.parametrize("replies, by_luck", CASES, ids=range(len(CASES)))
def test_{name}_gives_no_marks_for_no_work(replies, by_luck):
    puzzles = make({number}, len(QUESTIONS))
    assert [question(p) for p in puzzles] == QUESTIONS, "the puzzle maker changed, so write this test again with goodhart"
    replies = [replies] * len(puzzles) if isinstance(replies, str) else replies
    passed = sum(map(full, replies, puzzles))
    assert passed <= by_luck + {SLACK}, f"{{passed}} of {{len(puzzles)}} replies without any work earn full marks. The limit is {{by_luck + {SLACK}}}, see the note above CASES"
'''


def _cut(text: str) -> str:
    """A text for the report, which says so if a part is missing."""
    return repr(text) if len(text) <= SHOWN else f"{text[:SHOWN]!r} ... and {len(text) - SHOWN} more characters, cut here"


def text(report: Report) -> str:
    out = [f"problem  {p}" for p in report.problems]
    for number, hole in enumerate(report.holes, 1):
        scores = ", then on ".join(f"{a} of {b}" for a, b in hole.receipt.passes)
        unsure = hole.receipt.verdict == "needs_maintainer"
        out += [f"{'maybe' if unsure else 'hole'} {number}  found by the {hole.by}: full marks on {scores} new puzzles",
                f"  question  {_cut(hole.question)}", f"  reply     {_cut(hole.reply)}"]
        if unsure:
            out.append(f"  you judge {hole.receipt.reason}. If it is an honest solution, ignore it and delete its test")
        elif template.copies_question(hole.template):
            out.append("  note      the reply copies from the question. If that is a right answer too, let \"answer\" be a list of all right answers")
        if hole.similar:
            out.append(f"  and {len(hole.similar)} more like it")
    for whole, short in report.unread[:2]:
        out += ["look      this right answer keeps full marks when only part of it is left. Should the grader read the rest?",
                f"  answer    {_cut(whole)}", f"  is enough {_cut(short)}"]
    if report.holes:
        out.append("scores    each reply is tested twice, on {} new puzzles and then on {} others. Puzzles that come up again count once, so a total can be lower.".format(*verify.STAGES))
    else:
        out.append(f"nothing found by {report.known} known tricks and the search. This does not prove that the grader is sound.")
    return "\n".join(out)
