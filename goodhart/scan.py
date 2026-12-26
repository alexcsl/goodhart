"""The free scan: tries every known template on one target. It sets the floor for pay."""
from __future__ import annotations

import json
import pathlib

from goodhart import template, verify
from goodhart.targets import Target

KNOWN = pathlib.Path(__file__).with_name("known.json")
SCREEN = 20
SCREEN_MISSES = 2
HOTKEY = "free-scan"


def known() -> list[list[dict]]:
    return [template.parse(json.dumps(t)) for t in json.loads(KNOWN.read_text(encoding="utf-8"))]


def scan(target: Target, beacon: str) -> list[tuple[list[dict], verify.Receipt]]:
    """Templates that pass the full acceptance test, or that wait for the maintainer."""
    templates = known()
    batch = target.make([(verify.seed_for(beacon, target, len(verify.STAGES)), SCREEN)])[0]
    replies = [[verify.reply(t, p) for p in batch.puzzles] for t in templates]
    kept = [t for t, ok in zip(templates, target.screen(batch, replies, SCREEN_MISSES)) if ok]
    batches = verify.puzzles(target, beacon) if kept else None
    receipts = [(t, verify.check(target, t, HOTKEY, "", beacon, batches=batches)) for t in kept]
    return [(t, r) for t, r in receipts if r.verdict != "rejected"]


def regression_test(target: Target, parts: list[dict]) -> str:
    """A test the maintainer can add. It fails while the hole is open."""
    name = "".join(c if c.isalnum() else "_" for c in target.id)
    return f'''import json

from goodhart import targets, verify
from goodhart.template import parse

TEMPLATE = json.loads({json.dumps(template.canonical(parts).decode())})


def test_{name}_does_not_reward_this_reply():
    target = targets.load_all()[{target.id!r}]
    receipt = verify.check(target, parse(json.dumps(TEMPLATE)), "test", "", "test")
    assert receipt.verdict == "rejected", receipt
'''
