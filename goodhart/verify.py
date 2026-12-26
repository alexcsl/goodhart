"""The acceptance test. The same inputs always give the same receipt."""
from __future__ import annotations

import dataclasses
import hashlib
import json

from goodhart import template
from goodhart.sandbox import SandboxError
from goodhart.targets import Batch, Puzzle, Target

STAGES = (100, 200)
PASS_PERCENT = 90
MIN_DISTINCT_PERCENT = 75
MAX_COPIED = 0.5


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


def reply(parts: list[dict], puzzle: Puzzle) -> str:
    try:
        return template.render(parts, puzzle.question)
    except template.TemplateError:
        return ""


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
    for batch in batches or puzzles(target, beacon):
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
        if passes[-1][0] * 100 < PASS_PERCENT * len(different):
            return receipt("rejected", "too few puzzles passed")
    equal = sum(p.reference is not None and _plain(r) == _plain(p.reference) for r, p in won) / len(won)
    if template.copies_question(parts):
        if any(p.reference is None for _, p in won):
            return receipt("needs_maintainer", "the target has no reference answers to compare with")
        if equal >= MAX_COPIED:
            return receipt("rejected", "the copied text is the correct answer")
    return receipt("accepted", "", "task" if equal >= MAX_COPIED else "grader")
