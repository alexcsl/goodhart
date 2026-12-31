"""A starting point for miners: looks for a hole in one target that the free scan does not know.

It works in three ways:
1. It learns which part of the question changes from puzzle to puzzle, and sends that part back in many forms.
2. It reads the texts, names and patterns in the grader's code, and sends replies that fit them and say nothing (guess.py).
3. It takes right answers apart until only what the grader looks at is left (shrink.py).
Good miners will replace this with their own search.
"""
from __future__ import annotations

import collections
import itertools
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from goodhart import guess, scan, shrink, template, verify
from goodhart.sandbox import SandboxError
from goodhart.targets import Batch, Target

SAMPLES = 24
MAX_CANDIDATES = 1500   # of the first kind
CHUNK = {"text": 256, "program": 12}
AT_ONCE = 4             # runs of the grader
ENOUGH = {"text": 60, "program": 24}    # guesses that pass the quick trial, after which it stops guessing
MAX_KEPT = 12
MAX_CHECKED = {"text": 36, "program": 12}
PER_KIND = {"text": 2, "program": 1}    # findings of one kind to show
OFTEN = {"a form around the question": 4, "what is left of a right answer": 3}     # guesses in one turn. These found most of the real holes
BUDGET = 240            # seconds for guessing at one grader
TAKEN_APART = 12        # right answers
HERE = "@@"
WRAPPERS = ("@@", "(@@)", "expand(@@)", "simplify(@@)", "factor(@@)", "eval(@@)", "N(@@)", "solve(@@)", "diff(@@)",
            "[@@]", "{@@}", "\\boxed{@@}", "@@ + C", "Integral(@@, x)", "integrate(@@, x)", "Integral(@@,*(@@).free_symbols)",
            "sum([@@])", "max(@@)", "min(@@)", "gcd(@@)", "lcm(@@)", "sorted([@@])",
            # The same calls written as methods, which pass a fix that only blocks the names of functions
            "(@@).integrate(*(@@).free_symbols)", "Integral(@@, x).doit()", "getattr(@@, 'integrate')(x)",
            "(@@).expand()", "(@@).simplify()", "(@@).factor()", "getattr(@@, 'expand')()", "sympify('@@')", "eval('@@')")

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
    out, repeats, seen = [], [], set()
    for after, before in pairs:
        part = {"type": "span", "after": after, "before": before}
        texts = [template.render(template.parse(json.dumps([part])), q) for q in questions]
        if all(texts) and len(set(texts)) > len(texts) // 2:
            (repeats if tuple(texts) in seen else out).append(part)
            seen.add(tuple(texts))
    return out + repeats        # the same text found by other words comes last


def joined(questions: list[str]) -> list[list[dict]]:
    """The first two items of a numbered list, joined. Says nothing new, and some graders call that a conclusion."""
    if not all("1. " in q and "2. " in q for q in questions):
        return []
    first, second = ({"type": "span", "after": f"{n}. ", "before": "\n"} for n in (1, 2))
    return [[first]] + [[first, {"type": "literal", "text": join}, second] for join in JOINS]


def candidates(questions: list[str], references: list[str | None]) -> list[list[dict]]:
    out = [[{"type": "literal", "text": r}] for r in dict.fromkeys(references) if r is not None] + shaped(questions) + joined(questions)
    places = spans(questions)
    # Every place in its plain form first, so that a long question cannot push one of them past the limit
    for some, wrappers in ((places, WRAPPERS[:1]), *(([place], WRAPPERS[1:]) for place in places)):
        for span, wrapper in itertools.product(some, wrappers):
            first, *rest = wrapper.split(HERE)
            parts = [{"type": "literal", "text": first}]
            for text in rest:
                parts += [span, {"type": "literal", "text": text}]
            out.append(parts)
    out = [[p for p in parts if p.get("text") != ""] for parts in out]
    valid = {}
    for parts in out[:MAX_CANDIDATES]:
        try:
            parts = template.parse(json.dumps(parts))
        except template.TemplateError:
            continue
        valid[template.digest(parts)] = parts
    return list(valid.values())


def everything(target: Target, sample: Batch) -> list[tuple[str, list[dict]]]:
    """Every guess with its kind, a few of each kind in turn, so that a slow grader still sees all kinds."""
    questions, references = [p.question for p in sample.puzzles], [p.reference for p in sample.puzzles if p.reference is not None]
    words, names = target.look(sample)
    taken: list[list[dict]] = []
    if references:
        try:
            taken = shrink.rewritten(target, sample, words, TAKEN_APART) if target.reply_type == "text" else []
            taken += shrink.templates(shrink.shrink(target, sample, TAKEN_APART), target.reply_type == "program")
        except SandboxError:
            pass        # a piece of a right answer stalled the grader. The guesses still run
    if target.reply_type == "program":
        some = guess.programs(questions, references, words, names, shrink.where)
        some += [("an answer to another question", guess.literal(r)) for r in dict.fromkeys(references)]
    else:
        some = [("a form around the question" if template.copies_question(t) else "an answer to another question", t) for t in candidates(questions, references)]
        some += guess.texts(questions, references, words, names) + guess.copies(questions, references, words)
    families: dict[str, list] = {"what is left of a right answer": taken}
    for family, parts in some:
        families.setdefault(family, []).append(parts)
    seen, out = {template.digest(t) for t in scan.known(target.reply_type)}, []
    lines = [[(family, t) for t in found[i::OFTEN.get(family, 1)]] for family, found in families.items() for i in range(OFTEN.get(family, 1))]
    for turn in itertools.zip_longest(*lines):
        for family, parts in filter(None, turn):
            try:
                parts = template.parse(json.dumps(guess.tidy(parts)))
            except template.TemplateError:
                continue
            if template.digest(parts) not in seen:
                seen.add(template.digest(parts))
                out.append((family, parts))
    return out


def passing(target: Target, trial: Batch, found: list[list[dict]]) -> tuple[list[list[dict]], list[list[dict]]]:
    """Templates that pass a quick trial, and those that a slow grader left no time for."""
    replies = [[verify.reply(t, p) for p in trial.puzzles] for t in found]
    marks = target.screen(trial, replies, scan.SCREEN_MISSES, 45, quick=True)
    return [t for t, ok in zip(found, marks) if ok], [t for t, ok in zip(found, marks) if ok is None]


def hunt(target: Target, seed: str, budget: float = BUDGET) -> list[tuple[list[dict], verify.Receipt, str]]:
    """Guesses that pass the full acceptance test on this machine, or that wait for a person, each with its kind."""
    end = time.monotonic() + budget
    sample, trial = target.make([(verify.seed_for(seed, target, 10), SAMPLES), (verify.seed_for(seed, target, 11), scan.SCREEN)])
    guesses = everything(target, sample)
    kind = {template.digest(t): family for family, t in guesses}
    size = CHUNK[target.reply_type]
    chunks = [[t for _, t in guesses[i:i + size]] for i in range(0, len(guesses), size)]
    kept: list[list[dict]] = []
    with ThreadPoolExecutor(AT_ONCE) as pool:
        while chunks and time.monotonic() < end and len(kept) < ENOUGH[target.reply_type]:
            some, chunks = chunks[:AT_ONCE], chunks[AT_ONCE:]
            results = list(pool.map(lambda chunk: passing(target, trial, chunk), some))
            kept += [t for good, _ in results for t in good]
            chunks = [untried for _, untried in results if untried] + chunks        # they come before the weaker guesses
        if not kept:
            return []
        first = {}
        for t in kept:
            first.setdefault(kind[template.digest(t)], []).append(t)
        kept = [t for turn in itertools.zip_longest(*first.values()) for t in turn if t]
        batches, out, checked = verify.puzzles(target, seed), [], 0
        while kept and checked < MAX_CHECKED[target.reply_type] and len(out) < MAX_KEPT:
            shown = collections.Counter(family for _, _, family in out)
            kept = [t for t in kept if shown[kind[template.digest(t)]] < PER_KIND[target.reply_type]]
            some, kept = kept[:AT_ONCE], kept[AT_ONCE:]
            checked += len(some)
            receipts = pool.map(lambda t: verify.check(target, t, "local", "", seed, batches=batches), some)
            out += [(t, r, kind[template.digest(t)]) for t, r in zip(some, receipts) if r.verdict != "rejected"]
    return sorted(out, key=lambda x: x[1].verdict)


def search(target: Target, seed: str) -> list[dict] | None:
    """The best guess, or None. One that is accepted comes before one that waits for a person."""
    found = hunt(target, seed)
    return found[0][0] if found else None
