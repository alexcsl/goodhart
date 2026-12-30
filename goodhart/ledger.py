"""Who gets paid. Rules 6 to 11 of docs/DESIGN.md, as pure functions over ordered events.

Money is counted in days of the whole miner reward pool. Fractions keep every validator
on exactly the same number.
"""
from __future__ import annotations

import dataclasses
from collections.abc import Iterable
from fractions import Fraction

BLOCKS_PER_DAY = 7200
POOL = 2952                     # subnet tokens miners share in a day: 7,200 blocks, one token each, 41 percent for miners
RAO = 10 ** 9                   # smallest units in one token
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
    """A target version goes on the list, or gets a sponsor.

    An older version that comes back starts again at the first price, and stays closed if it was broken.
    """
    block: int
    target: str
    version: str
    project: str
    before_launch: bool = False
    fee: Fraction = Fraction(0)     # tokens a sponsor burned for it, in pool days
    since: int | None = None        # when the price started to rise, if this grader's own code is older than this entry

    @property
    def kind(self) -> str:
        return "older" if self.before_launch else "sponsored" if self.fee else "new"


@dataclasses.dataclass(frozen=True)
class Accepted:
    """A finding passed the acceptance test. The block of its lock sets the price, and `line` its place among others."""
    block: int
    target: str
    version: str
    finding: str
    hotkey: str
    committed: int
    lot: str        # breaks a tie inside one block, see chain.lot
    behind: int = 0 # the last block of the round, for a hotkey that is sent to the end of the line

    @property
    def line(self) -> tuple[int, bool, str]:
        return self.behind or self.committed, bool(self.behind), self.lot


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
    kind: str = "older"     # what the listing was, see Listed.kind


def price(listing: Listed, block: int) -> Fraction:
    if listing.kind == "new":
        return BASE
    age = min(max(block - (listing.block if listing.since is None else listing.since), 0), RAMP)
    rising = START + (CAP - START) * Fraction(age, RAMP)
    return max(BASE, min(rising, SPONSOR_SHARE * listing.fee)) if listing.fee else rising


def recent(credits: Iterable[Credit], listing: Listed, block: int) -> int:
    """Findings that lower the price of the next one in a project. Cancelled ones do not.

    A sponsored price is already paid for, so it neither gets the discount nor causes it. Findings on new code lower only each other.
    """
    counts = {"older": ("older",), "new": ("older", "new"), "sponsored": ()}[listing.kind]
    return sum(c.project == listing.project and block - c.start < WINDOW and c.end == c.start + VEST and c.kind in counts for c in credits)


def _order(event) -> tuple:
    kind = {Cancelled: 0, Listed: 1, Accepted: 2}[type(event)]
    if isinstance(event, Accepted):
        return event.block, kind, event.line, event.finding
    return event.block, kind, (0, False, ""), f"{event.target} {event.version} {event.fee}" if isinstance(event, Listed) else event.finding


def build(events: Iterable[Listed | Accepted | Cancelled]) -> dict[str, Credit]:
    """Replay every event. The order they are given in does not matter."""
    listed: dict[str, list[Listed]] = {}            # every version a target had, in order
    closed: dict[tuple[str, str], Accepted] = {}    # the finding that won each version
    credits: dict[str, Credit] = {}
    shares: dict[tuple[str, str], list[str]] = {}   # every finding that was paid for a version
    overturned: set[str] = set()

    def stop(finding: str, block: int) -> None:
        old = credits[finding]
        credits[finding] = dataclasses.replace(old, end=max(old.start, min(old.end, block)))

    for event in sorted(set(events), key=_order):
        if isinstance(event, Listed):
            seen, key = listed.setdefault(event.target, []), (event.target, event.version)
            again = key in closed and closed[key].finding in overturned
            if again:                   # listed once more after its finding was overturned, so it is open again
                del closed[key]
            if again or not seen or (seen[-1].version, seen[-1].fee) != (event.version, event.fee):
                seen.append(event)
        elif isinstance(event, Accepted):
            key = (event.target, event.version)
            listing = next((x for x in reversed(listed.get(event.target, [])) if x.block <= event.committed), None)
            if not listing or listing.version != event.version or event.finding in credits or event.finding in overturned or event.committed > event.block:
                continue
            winner = closed.get(key)
            if winner:
                if winner.line <= event.line:
                    continue
                stop(winner.finding, event.block)   # locked later, but paid while the earlier finding waited for a person
            closed[key] = event
            amount = price(listing, event.committed) * DECAY ** recent(credits.values(), listing, event.block)
            released = sum((paid_by(credits[f], event.block) for f in shares.get(key, ())), Fraction(0))
            amount = max(Fraction(0), amount - released)        # one version never costs more than its price
            shares.setdefault(key, []).append(event.finding)
            credits[event.finding] = Credit(event.finding, event.hotkey, event.target, listing.project,
                                            amount, event.block, event.block + VEST, listing.kind)
        else:
            overturned.add(event.finding)
            if event.finding in credits:
                stop(event.finding, event.block)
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
