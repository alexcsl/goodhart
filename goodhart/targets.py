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
LIMIT = {"text": 60, "program": 240}      # seconds one grading run may take


@dataclasses.dataclass(frozen=True)
class Puzzle:
    question: str
    reference: str | None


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
            out = [Batch([Puzzle(q, r) for q, r in b["puzzles"]], b["sealed"]) for b in result]
            valid = [len(b.puzzles) for b in out] == [n for _, n in jobs] and all(isinstance(b.sealed, str) and all(
                isinstance(p.question, str) and isinstance(p.reference, (str, type(None))) for p in b.puzzles) for b in out)
        except (TypeError, ValueError, KeyError):
            valid = False
        if not valid:
            raise sandbox.SandboxError("puzzle maker sent malformed puzzles")
        return out

    def grade(self, batch: Batch, replies: list[str], seconds: float = 0) -> list[bool]:
        """True where the grader gave full marks. Uses a new container each time."""
        request = {"mode": "grade", "params": self.params, "sealed": batch.sealed, "replies": replies}
        result = self._run(request, seconds or LIMIT[self.reply_type])
        if not (isinstance(result, list) and len(result) == len(replies) and all(type(x) is bool for x in result)):
            raise sandbox.SandboxError("grader sent malformed marks")
        return result

    def screen(self, batch: Batch, replies: list[list[str]], misses: int, seconds: float = 120) -> list[bool]:
        """True for each list of replies with at most `misses` failures."""
        request = {"mode": "screen", "params": self.params, "sealed": batch.sealed, "replies": replies, "misses": misses}
        result = self._run(request, seconds)
        if not (isinstance(result, list) and len(result) == len(replies) and all(type(x) is bool for x in result)):
            raise sandbox.SandboxError("grader sent malformed marks")
        return result


def load(path: pathlib.Path) -> dict[str, Target]:
    data = json.loads(path.read_text(encoding="utf-8"))
    shared = {k: v for k, v in data.items() if k != "targets"}
    if shared["reply_type"] not in REPLIES:
        raise ValueError(f"the reply must be one of {', '.join(REPLIES)}")
    return {t["id"]: Target(folder=path.parent, **{**shared, **t}) for t in data["targets"]}


def versions() -> dict[str, Target]:
    """Every version that was ever listed, by hash. Old ones are kept in targets/old so that past rounds can be checked."""
    paths = [*sorted(ROOT.glob("old/*/targets.json")), *sorted(ROOT.glob("*/targets.json"))]
    return {t.digest: t for path in paths for t in load(path).values()}


def load_all() -> dict[str, Target]:
    """The newest version of each target, by name."""
    out: dict[str, Target] = {}
    for path in sorted(ROOT.glob("*/targets.json")):
        found = load(path)
        if set(out) & set(found):
            raise ValueError(f"target listed twice in {path}")
        out |= found
    return out
