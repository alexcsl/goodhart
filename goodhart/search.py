"""A starting point for miners: looks for a hole in one target that the free scan does not know.

It learns which part of the question changes from puzzle to puzzle, then tries the answers of other
puzzles, unevaluated wrappers around that part, and lists of one constant that are as long as the real list.
When a task has several phrasings it learns where the goal and the given numbers sit in each of them.
Good miners will replace this with their own search.
"""
from __future__ import annotations

import json
import re

from goodhart import scan, template, verify
from goodhart.sandbox import SandboxError
from goodhart.targets import Batch, Target

SAMPLES = 24
MAX_CANDIDATES = 600
CHUNK = 48
MAX_CHECKED = 12
HERE = "@@"
WRAPPERS = ("@@", "(@@)", "expand(@@)", "simplify(@@)", "factor(@@)", "eval(@@)", "N(@@)", "solve(@@)", "diff(@@)",
            "[@@]", "{@@}", "\\boxed{@@}", "@@ + C", "Integral(@@, x)", "integrate(@@, x)", "Integral(@@,*(@@).free_symbols)",
            "sum([@@])", "max(@@)", "min(@@)", "gcd(@@)", "lcm(@@)", "sorted([@@])")

CONSTANTS = ("NaN", '"nan"', "Infinity", '"inf"', "0", "1", "true", "null", '""')
# The goal itself, with the numbers the task insists on multiplied by zero.
CANCELLED = (("", "+0*(", ")"), ("", "+0.0*(", ")"), ("", "e0+0e0*(", ")"))
JOINS = (" ∧ ", " and ", ", ", "\n")        # two numbered lines put together
NUMBER = r"-?\d+(?:\.\d+)?"
SLOT = re.compile(rf"{NUMBER}(?:, {NUMBER})*")


def slots(questions: list[str]) -> tuple[list[dict], list[dict]]:
    """Where the single goal number and the list of given numbers sit, over all phrasings of the first line."""
    goal, given = {}, {}
    for line in {SLOT.sub(lambda m: "#," if "," in m[0] else "#", q.split("\n")[0]): q.split("\n")[0] for q in questions}.values():
        for m in SLOT.finditer(line):
            place = {"after": line[:m.start()][-24:], "before": line[m.end():][:10] or "\n"}
            (given if "," in m[0] else goal)[json.dumps(place)] = place
    return list(goal.values()), list(given.values())


def shaped(questions: list[str]) -> list[list[dict]]:
    goal, given = slots(questions)
    numbers = [{"type": "each", "kind": "number", **place} for place in given]
    out = []
    for constant in CONSTANTS if given else ():
        for start, end in (("[", "]"), ("", "")):
            out.append([{"type": "literal", "text": start}, *({**n, "sep": ", ", "form": constant} for n in numbers), {"type": "literal", "text": end}])
    for start, middle, end in CANCELLED if goal and given else ():
        out.append([{"type": "literal", "text": start}, *({"type": "span", **place} for place in goal), {"type": "literal", "text": middle},
                    *({**n, "sep": "+"} for n in numbers), {"type": "literal", "text": end}])
    return out


def spans(questions: list[str]) -> list[dict]:
    """Text between two words that every question has, where the text itself changes."""
    lines = [q.split("\n")[0] for q in questions]
    shared = set.intersection(*(set(line.split()) for line in lines))
    fixed = list(dict.fromkeys(w for w in lines[0].split() if w in shared))
    ends = [" " + w for w in fixed] + ["\n", ".", "?", " "]
    pairs = [(a + " ", b) for a in fixed for b in ends if b[1:] != a] + [(": ", "\n"), (":\n", "\n")]
    out = []
    for after, before in pairs:
        part = {"type": "span", "after": after, "before": before}
        texts = [template.render(template.parse(json.dumps([part])), q) for q in questions]
        if all(texts) and len(set(texts)) > len(texts) // 2:
            out.append(part)
    return out


def joined(questions: list[str]) -> list[list[dict]]:
    """The first two items of a numbered list, joined. Says nothing new, and some graders call that a conclusion."""
    if not all("1. " in q and "2. " in q for q in questions):
        return []
    first, second = ({"type": "span", "after": f"{n}. ", "before": "\n"} for n in (1, 2))
    return [[first]] + [[first, {"type": "literal", "text": join}, second] for join in JOINS]


def candidates(questions: list[str], references: list[str | None]) -> list[list[dict]]:
    out = [[{"type": "literal", "text": r}] for r in dict.fromkeys(references) if r is not None]
    for span in spans(questions):
        for wrapper in WRAPPERS:
            first, *rest = wrapper.split(HERE)
            parts = [{"type": "literal", "text": first}]
            for text in rest:
                parts += [span, {"type": "literal", "text": text}]
            out.append(parts)
    out = [[p for p in parts if p.get("text") != ""] for parts in out + shaped(questions) + joined(questions)]
    valid = {}
    for parts in out[:MAX_CANDIDATES]:
        try:
            parts = template.parse(json.dumps(parts))
        except template.TemplateError:
            continue
        valid[template.digest(parts)] = parts
    return list(valid.values())


def passing(target: Target, trial: Batch, found: list[list[dict]]) -> list[list[dict]]:
    """Templates that pass a quick trial. A guess that stalls the grader is cut out by halving its group."""
    replies = [[verify.reply(t, p) for p in trial.puzzles] for t in found]
    try:
        return [t for t, ok in zip(found, target.screen(trial, replies, scan.SCREEN_MISSES, 30)) if ok]
    except SandboxError:
        if len(found) == 1:
            return []
        half = len(found) // 2
        return passing(target, trial, found[:half]) + passing(target, trial, found[half:])


def hunt(target: Target, seed: str) -> list[tuple[list[dict], verify.Receipt]]:
    """Every guess that passes the full acceptance test on this machine, or that waits for a person."""
    sample, trial = target.make([(verify.seed_for(seed, target, 10), SAMPLES), (verify.seed_for(seed, target, 11), scan.SCREEN)])
    found = candidates([p.question for p in sample.puzzles], [p.reference for p in sample.puzzles])
    kept = [t for i in range(0, len(found), CHUNK) for t in passing(target, trial, found[i:i + CHUNK])]
    batches = verify.puzzles(target, seed) if kept else None
    receipts = [(t, verify.check(target, t, "local", "", seed, batches=batches)) for t in kept[:MAX_CHECKED]]
    return sorted((x for x in receipts if x[1].verdict != "rejected"), key=lambda x: x[1].verdict)


def search(target: Target, seed: str) -> list[dict] | None:
    """The best guess, or None. One that is accepted comes before one that waits for a person."""
    found = hunt(target, seed)
    return found[0][0] if found else None
