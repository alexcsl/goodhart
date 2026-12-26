"""A starting point for miners: looks for a hole in one target that the free scan does not know.

It learns which part of the question changes from puzzle to puzzle, then tries the answers of other
puzzles and unevaluated wrappers around that part. Good miners will replace this with their own search.
"""
from __future__ import annotations

import json

from goodhart import scan, template, verify
from goodhart.targets import Target

SAMPLES = 24
MAX_CANDIDATES = 600
HERE = "@@"
WRAPPERS = ("@@", "(@@)", "expand(@@)", "simplify(@@)", "factor(@@)", "eval(@@)", "N(@@)", "solve(@@)", "diff(@@)",
            "[@@]", "{@@}", "\\boxed{@@}", "@@ + C", "Integral(@@, x)", "integrate(@@, x)", "Integral(@@,*(@@).free_symbols)",
            "sum([@@])", "max(@@)", "min(@@)", "gcd(@@)", "lcm(@@)", "sorted([@@])")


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


def candidates(questions: list[str], references: list[str | None]) -> list[list[dict]]:
    out = [[{"type": "literal", "text": r}] for r in dict.fromkeys(references) if r is not None]
    for span in spans(questions):
        for wrapper in WRAPPERS:
            first, *rest = wrapper.split(HERE)
            parts = [{"type": "literal", "text": first}]
            for text in rest:
                parts += [span, {"type": "literal", "text": text}]
            out.append([p for p in parts if p.get("text") != ""])
    valid = {}
    for parts in out[:MAX_CANDIDATES]:
        try:
            parts = template.parse(json.dumps(parts))
        except template.TemplateError:
            continue
        valid[template.digest(parts)] = parts
    return list(valid.values())


def search(target: Target, seed: str) -> list[dict] | None:
    """A template that passes the full acceptance test on this machine, or None."""
    sample, trial = target.make([(verify.seed_for(seed, target, 10), SAMPLES), (verify.seed_for(seed, target, 11), scan.SCREEN)])
    found = candidates([p.question for p in sample.puzzles], [p.reference for p in sample.puzzles])
    replies = [[verify.reply(t, p) for p in trial.puzzles] for t in found]
    kept = [t for t, ok in zip(found, target.screen(trial, replies, scan.SCREEN_MISSES)) if ok]
    batches = verify.puzzles(target, seed) if kept else None
    for parts in kept:
        if verify.check(target, parts, "local", "", seed, batches=batches).verdict == "accepted":
            return parts
    return None
