"""The free scan: tries every known template on one target. It sets the floor for pay."""
from __future__ import annotations

import functools
import hashlib
import json
import pathlib

from goodhart import template, verify
from goodhart.targets import Target

FOLDER = pathlib.Path(__file__).with_name("scans")      # 1.json is the oldest. Past rounds are checked with the list of their time
SCREEN = 20
SCREEN_MISSES = 2
HOTKEY = "free-scan"


@functools.cache
def lists() -> dict[str, dict]:
    """Every list by hash, oldest first."""
    out = {}
    for path in sorted(FOLDER.glob("*.json"), key=lambda p: int(p.stem)):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()] = data
    return out


def known(reply_type: str = "text", version: str | None = None) -> list[list[dict]]:
    """The templates of one list, or of the newest."""
    data = lists()[version or list(lists())[-1]]
    return [template.parse(json.dumps(t)) for t in data[reply_type]]


def scan(target: Target, beacon: str, templates: list[list[dict]] | None = None, enough: int = 1000) -> list[tuple[list[dict], verify.Receipt]]:
    """Templates that pass the full acceptance test, or that wait for a person. It stops when it has `enough`."""
    templates = known(target.reply_type) if templates is None else templates
    if not templates:
        return []
    batch = target.make([(verify.seed_for(beacon, target, len(verify.STAGES)), SCREEN)])[0]
    replies = [[verify.reply(t, p) for p in batch.puzzles] for t in templates]
    kept = [t for t, ok in zip(templates, target.screen(batch, replies, SCREEN_MISSES)) if ok]
    batches = verify.puzzles(target, beacon) if kept else None
    out = []
    for t in kept:
        receipt = verify.check(target, t, HOTKEY, "", beacon, batches=batches)
        out += [(t, receipt)] if receipt.verdict != "rejected" else []
        if len(out) >= enough:
            break
    return out
