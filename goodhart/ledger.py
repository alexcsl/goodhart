"""Who gets paid. Rules 6 to 11 of docs/DESIGN.md, as pure functions over ordered events.

Money is counted in days of the whole miner reward pool. Fractions keep every validator
on exactly the same number.
"""
from __future__ import annotations

import dataclasses
from collections.abc import Iterable
from fractions import Fraction

BLOCKS_PER_DAY = 7200
BASE = Fraction(5, 100)         # code written after launch that nobody sponsors
START = Fraction(1, 2)          # older code on the day it is listed
CAP = Fraction(2)
RAMP = 30 * BLOCKS_PER_DAY
VEST = 14 * BLOCKS_PER_DAY
WINDOW = 30 * BLOCKS_PER_DAY
DECAY = Fraction(9, 10)
SPONSOR_SHARE = Fraction(8, 10)


@dataclasses.dataclass(frozen=True)
class Listed:
    """A target version goes on the list. Listing it again reopens it as new code."""
    block: int
    target: str
    version: str
    project: str
    before_launch: bool = False
    fee: Fraction = Fraction(0)     # sponsor fee in pool days at the block it was paid
    since: int | None = None        # when the price started to rise, if this grader's own code is older than this entry


@dataclasses.dataclass(frozen=True)
class Accepted:
    """A finding passed the acceptance test. `committed` and then `lot` give its place in line."""
    block: int
    target: str
    version: str
    finding: str
    hotkey: str
    committed: int
    lot: str        # breaks a tie inside one block, see chain.lot


@dataclasses.dataclass(frozen=True)
class Cancelled:
    block: int
    finding: str


@dataclasses.dataclass(frozen=True)
class Credit:
    finding: str
    hotkey: str
    target: str
    project: str
    amount: Fraction
    start: int
    end: int        # blocks after this pay nothing


def price(listing: Listed, block: int) -> Fraction:
    if not (listing.before_launch or listing.fee):
        return BASE
    age = min(max(block - (listing.block if listing.since is None else listing.since), 0), RAMP)
    rising = START + (CAP - START) * Fraction(age, RAMP)
    return min(rising, SPONSOR_SHARE * listing.fee) if listing.fee else rising


def _order(event) -> tuple:
    kind = {Listed: 0, Accepted: 1, Cancelled: 2}[type(event)]
    if isinstance(event, Accepted):
        return event.block, kind, event.committed, event.lot, event.finding
    return event.block, kind, 0, "", event.target if isinstance(event, Listed) else event.finding


def build(events: Iterable[Listed | Accepted | Cancelled]) -> dict[str, Credit]:
    """Replay every event. The order they are given in does not matter."""
    listed: dict[str, Listed] = {}
    versions: dict[tuple[str, str], Listed] = {}
    replaced: dict[tuple[str, str], int] = {}       # block at which a newer version took the place of this one
    closed: set[tuple[str, str]] = set()
    credits: dict[str, Credit] = {}
    for event in sorted(set(events), key=_order):
        if isinstance(event, Listed):
            if (event.target, event.version) not in versions:
                versions[event.target, event.version] = event
                if event.target in listed:
                    replaced[event.target, listed[event.target].version] = event.block
                listed[event.target] = event
        elif isinstance(event, Accepted):
            key = (event.target, event.version)
            listing = versions.get(key)
            if not listing or key in closed or event.finding in credits:
                continue
            if event.committed < listing.block or event.committed > event.block or event.committed >= replaced.get(key, event.block + 1):
                continue
            closed.add(key)
            recent = sum(c.project == listing.project and event.block - c.start < WINDOW for c in credits.values())
            amount = price(listing, event.committed) * DECAY ** recent
            credits[event.finding] = Credit(event.finding, event.hotkey, event.target, listing.project,
                                            amount, event.block, event.block + VEST)
        elif event.finding in credits:
            old = credits[event.finding]
            credits[event.finding] = dataclasses.replace(old, end=max(old.start, min(old.end, event.block)))
    return credits


def paid_by(credit: Credit, block: int) -> Fraction:
    """Share of the credit released up to this block, before any scaling down."""
    done = max(0, min(block, credit.end) - credit.start)
    return credit.amount * Fraction(done, VEST)


def weights(credits: dict[str, Credit], block: int) -> tuple[dict[str, Fraction], Fraction]:
    """Each hotkey's share of the pool at this block, and the share to burn."""
    due: dict[str, Fraction] = {}
    for credit in credits.values():
        if credit.start <= block < credit.end:
            due[credit.hotkey] = due.get(credit.hotkey, Fraction(0)) + credit.amount * BLOCKS_PER_DAY / VEST
    total = sum(due.values(), Fraction(0))
    scale = max(Fraction(1), total)
    return {k: v / scale for k, v in sorted(due.items())}, 1 - total / scale


def as_u16(shares: dict[str, Fraction], burn: Fraction, burn_key: str) -> dict[str, int]:
    """Whole numbers that add up to 65,535. Rounding dust is burned."""
    out = {k: int(v * 65535) for k, v in shares.items() if k != burn_key}
    out[burn_key] = 65535 - sum(out.values())
    return {k: v for k, v in out.items() if v or k == burn_key}
