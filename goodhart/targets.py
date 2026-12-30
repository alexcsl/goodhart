"""Target definitions: one pinned grader with a puzzle maker."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import pathlib

from goodhart import sandbox

ROOT = pathlib.Path(__file__).resolve().parent.parent / "targets"
LISTING = ROOT / "listing.json"
REPLIES = ("text", "program")
TOGETHER = {"text": 16, "program": 1}      # guesses of a search that share one process of the grader
PATIENCE = 2            # seconds for one reply in a search
LIMIT = {"text": 60, "program": 240}      # seconds one grading run of 200 replies may take. A shorter run gets its share, but at least 60


@dataclasses.dataclass(frozen=True)
class Puzzle:
    question: str
    reference: str | None
    others: tuple[str, ...] = ()        # more right answers, if the puzzle maker knows them

    @property
    def right(self) -> tuple[str, ...]:
        return () if self.reference is None else (self.reference, *self.others)


@dataclasses.dataclass(frozen=True)
class Batch:
    puzzles: list[Puzzle]
    sealed: str     # the target's own puzzle objects, only ever opened inside a container


@dataclasses.dataclass(frozen=True)
class Target:
    id: str
    repo: str
    commit: str
    project: str
    image: str
    origin: str
    reply_type: str
    params: dict
    folder: pathlib.Path

    @property
    def digest(self) -> str:
        fields = {f.name: getattr(self, f.name) for f in dataclasses.fields(self) if f.name != "folder"}
        source = (self.folder / "adapter.py").read_bytes().replace(b"\r\n", b"\n")
        fields["adapter"] = hashlib.sha256(source).hexdigest()
        return hashlib.sha256(json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def _run(self, request: dict, seconds: float) -> list:
        return sandbox.run(self.image, self.folder, request, seconds)

    def make(self, jobs: list[tuple[int, int]], seconds: float = 180) -> list[Batch]:
        """One batch of new puzzles per (seed, count)."""
        result = self._run({"mode": "make", "params": self.params, "jobs": jobs}, seconds)
        try:
            out = [Batch([Puzzle(q, r, tuple(more)) for q, r, *more in b["puzzles"]], b["sealed"]) for b in result]
            valid = [len(b.puzzles) for b in out] == [n for _, n in jobs] and all(isinstance(b.sealed, str) and all(
                isinstance(p.question, str) and isinstance(p.reference, (str, type(None))) and all(isinstance(a, str) for a in p.others) for p in b.puzzles) for b in out)
        except (TypeError, ValueError, KeyError):
            valid = False
        if not valid:
            raise sandbox.SandboxError("puzzle maker sent malformed puzzles")
        return out

    def grade(self, batch: Batch, replies: list[str], seconds: float = 0) -> list[bool]:
        """True where the grader gave full marks. Uses a new container each time."""
        request = {"mode": "grade", "params": self.params, "sealed": batch.sealed, "replies": replies}
        result = self._run(request, seconds or max(60, LIMIT[self.reply_type] * len(replies) / 200))
        if not (isinstance(result, list) and len(result) == len(replies) and all(type(x) is bool for x in result)):
            raise sandbox.SandboxError("grader sent malformed marks")
        return result

    def screen(self, batch: Batch, replies: list[list[str]], misses: int, seconds: float = 120, quick: bool = False) -> list[bool | None]:
        """True for each list of replies with at most `misses` failures. A list that stops the grader is found by halving, and fails.

        A `quick` screen is for searching. It gives up on slow lists, says None for those it had no time for, and lets some share one process of the grader.
        """
        request = {"mode": "screen", "params": self.params, "sealed": batch.sealed, "replies": replies, "misses": misses, "together": 1, **(self._quick(seconds) if quick else {})}
        try:
            result = self._run(request, seconds)
        except sandbox.SandboxError:
            if len(replies) < 2:
                return [False] * len(replies)
            half = len(replies) // 2
            return self.screen(batch, replies[:half], misses, seconds, quick) + self.screen(batch, replies[half:], misses, seconds, quick)
        if not (isinstance(result, list) and len(result) == len(replies) and all(type(x) is bool or quick and x is None for x in result)):
            raise sandbox.SandboxError("grader sent malformed marks")
        return result

    def _quick(self, seconds: float) -> dict:
        return {"together": TOGETHER[self.reply_type], "patience": PATIENCE, "budget": 0.6 * seconds}

    def marks(self, batch: Batch, replies: list[list[str]], seconds: float = 60) -> list[list[bool]]:
        """Any number of replies to each puzzle. For the search, which wants to know what a grader reads."""
        result = self._run({"mode": "marks", "params": self.params, "sealed": batch.sealed, "replies": replies, **self._quick(seconds)}, seconds)
        if not (isinstance(result, list) and [len(r) for r in result] == [len(r) for r in replies]):
            raise sandbox.SandboxError("grader sent malformed marks")
        return [[mark is True for mark in row] for row in result]

    def look(self, batch: Batch, seconds: float = 60) -> tuple[list[str], list[str]]:
        """The texts and the names in the grader's code."""
        result = self._run({"mode": "look", "params": self.params, "sealed": batch.sealed}, seconds)
        if not (isinstance(result, list) and len(result) == 2 and all(isinstance(x, str) for part in result for x in part)):
            raise sandbox.SandboxError("grader sent malformed text")
        return result[0], result[1]


def load(path: pathlib.Path) -> list[Target]:
    data = json.loads(path.read_text(encoding="utf-8"))
    shared = {k: v for k, v in data.items() if k != "targets"}
    if shared["reply_type"] not in REPLIES:
        raise ValueError(f"the reply must be one of {', '.join(REPLIES)}")
    return [Target(folder=path.parent, **{**shared, **t}) for t in data["targets"]]


def versions() -> dict[str, Target]:
    """Every version by hash: the projects' own code, proposed fixes in targets/fixes, and what is no longer current in targets/old.

    Old versions stay, so that anyone can check a past round.
    """
    paths = [path for where in ("old/*", "fixes/*", "*") for path in sorted(ROOT.glob(f"{where}/targets.json"))]
    return {t.digest: t for path in paths for t in load(path)}


def load_all() -> dict[str, Target]:
    """The projects' own code by name, and proposed fixes as name@fix."""
    out: dict[str, Target] = {}
    for path in sorted(ROOT.glob("*/targets.json")):
        for target in load(path):
            if target.id in out:
                raise ValueError(f"target listed twice in {path}")
            out[target.id] = target
    for path in sorted(ROOT.glob("fixes/*/targets.json")):
        for target in load(path):
            out[f"{target.id}@{target.params.get('fix') or target.params['code']}"] = target
    return out
