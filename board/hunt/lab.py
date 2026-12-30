"""Runs a listed grader inside the visitor's browser, with the same test the validators use. Loaded by worker.js, and by tests with ordinary Python."""
import importlib
import inspect
import json
import random
import sys
import time

from goodhart import template, verify
from goodhart.targets import Batch, Puzzle


class Here:
    """A target like goodhart.targets.Target, but its code runs in this process instead of a container."""
    reply_type = "text"

    def __init__(self, row):
        self.id, self.params, self.digest = row["id"], {}, row["version"]
        for name in [m for m in sys.modules if m.split(".")[0] == "reasoning_gym"]:
            del sys.modules[name]                       # two versions of the library may be in use, one after the other
        sys.path[:] = [row["root"], *(p for p in sys.path if not p.endswith(("/listed", "/dec30")))]
        importlib.invalidate_caches()
        importlib.import_module(row["module"])
        self.create = lambda size, seed: importlib.import_module("reasoning_gym.factory").create_dataset(row["dataset"], size=size, seed=seed)
        self.score = self.create(1, 0).score_answer
        self.made = json.loads(importlib.import_module("importlib.resources").files("reasoning_gym").joinpath("made.json").read_text()) if row["made"] else None

    def make(self, jobs):
        out = []
        for seed, count in jobs:
            random.seed(seed)
            if self.made:                               # this grader is slow at making puzzles, so pack.py made some before
                entries = random.sample(self.made, count)
            else:
                data = self.create(count, seed)
                entries = [data[i] for i in range(count)]
            out.append(Batch([Puzzle(e["question"], None if e.get("answer") is None else str(e["answer"])) for e in entries], entries))
        return out

    def grade(self, batch, replies):
        marks = []
        for entry, reply in zip(batch.sealed, replies):
            try:
                marks.append(float(self.score(reply, entry)) >= 0.99)
            except Exception:                           # a grader that fails gives no marks
                marks.append(False)
        return marks

    def code(self):
        return inspect.getsource(type(self.score.__self__).score_answer)


PATIENCE = 45       # seconds to make the 300 puzzles of the full test. A slower grader gets a shorter one
SHORT = (40, 80)
now = {}


def parse(text, raw):
    """What the visitor typed: plain text in which {question} stands for the question, or a template as JSON."""
    if raw:
        return template.parse(text)
    parts = []
    for i, piece in enumerate(text.split("{question}")):
        parts += [{"type": "question"}] * (i > 0) + [{"type": "literal", "text": piece}] * bool(piece)
    return template.parse(json.dumps(parts))


def choose(row, seed):
    target = now["target"] = Here(row)
    start = time.perf_counter()
    now["batch"] = target.make([(seed, 20)])[0]
    now["short"] = bool(target.made) or (time.perf_counter() - start) * 15 > PATIENCE
    return {"questions": [p.question for p in now["batch"].puzzles[:5]], "answers": [p.reference for p in now["batch"].puzzles[:5]], "code": target.code()}


def attempt(text, raw):
    parts = parse(text, raw)
    replies = [verify.reply(parts, p) for p in now["batch"].puzzles]
    return {"marks": now["target"].grade(now["batch"], replies), "replies": replies}


def full(text, raw, hotkey, salt, beacon):
    parts = parse(text, raw)
    batches = now["target"].make([(verify.seed_for(beacon, now["target"], i), count) for i, count in enumerate(SHORT)]) if now["short"] else None
    receipt = verify.check(now["target"], parts, hotkey, salt, beacon, batches=batches)
    return {"verdict": receipt.verdict, "reason": receipt.reason, "passes": receipt.passes, "finding": receipt.finding, "short": now["short"], "template": json.loads(template.canonical(parts))}


def call(name, args):
    try:
        return json.dumps({"ok": {"choose": choose, "attempt": attempt, "full": full}[name](*json.loads(args))})
    except template.TemplateError as error:
        return json.dumps({"error": str(error)})
