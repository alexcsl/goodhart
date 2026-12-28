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
    def rises(self) -> bool:
        return self.before_launch or self.fee > 0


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
    rising: bool = True     # paid at the rising price, so later findings in the project earn less


def price(listing: Listed, block: int) -> Fraction:
    if not listing.rises:
        return BASE
    age = min(max(block - (listing.block if listing.since is None else listing.since), 0), RAMP)
    rising = START + (CAP - START) * Fraction(age, RAMP)
    return min(rising, SPONSOR_SHARE * listing.fee) if listing.fee else rising


def recent(credits: Iterable[Credit], listing: Listed, block: int) -> int:
    """Findings that lower the price of the next one in a project. Cancelled ones do not, and cheap ones only lower other cheap ones."""
    return sum(c.project == listing.project and block - c.start < WINDOW and c.end == c.start + VEST and (c.rising or not listing.rises) for c in credits)


def _order(event) -> tuple:
    kind = {Listed: 0, Accepted: 1, Cancelled: 2}[type(event)]
    if isinstance(event, Accepted):
        return event.block, kind, event.committed, event.lot, event.finding
    return event.block, kind, 0, "", f"{event.target} {event.version} {event.fee}" if isinstance(event, Listed) else event.finding


def build(events: Iterable[Listed | Accepted | Cancelled]) -> dict[str, Credit]:
    """Replay every event. The order they are given in does not matter."""
    listed: dict[str, list[Listed]] = {}            # every version a target had, in order
    closed: dict[tuple[str, str], Accepted] = {}    # the finding that won each version
    credits: dict[str, Credit] = {}

    def stop(finding: str, block: int) -> None:
        old = credits[finding]
        credits[finding] = dataclasses.replace(old, end=max(old.start, min(old.end, block)))

    for event in sorted(set(events), key=_order):
        if isinstance(event, Listed):
            seen = listed.setdefault(event.target, [])
            if not seen or (seen[-1].version, seen[-1].fee) != (event.version, event.fee):
                seen.append(event)
        elif isinstance(event, Accepted):
            key = (event.target, event.version)
            listing = next((x for x in reversed(listed.get(event.target, [])) if x.block <= event.committed), None)
            if not listing or listing.version != event.version or event.finding in credits or event.committed > event.block:
                continue
            winner = closed.get(key)
            if winner:
                if (winner.committed, winner.lot) <= (event.committed, event.lot):
                    continue
                stop(winner.finding, event.block)   # locked later, but paid while the earlier finding waited for a person
            closed[key] = event
            amount = price(listing, event.committed) * DECAY ** recent(credits.values(), listing, event.block)
            credits[event.finding] = Credit(event.finding, event.hotkey, event.target, listing.project,
                                            amount, event.block, event.block + VEST, listing.rises)
        elif event.finding in credits:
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
