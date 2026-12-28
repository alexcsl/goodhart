"""What anyone can read from outside: the state and price of every grader, and what a hotkey has earned.

It asks the validators for their receipts and works out the rest with the same rules they use.
"""
from __future__ import annotations

import dataclasses

from goodhart import chain, ledger, rounds, targets, transport


@dataclasses.dataclass(frozen=True)
class Standing:
    """One listed version. `price` is what the first new finding would be worth now, in pool days."""
    listed: ledger.Listed
    current: bool
    state: str                          # open, broken or waiting
    price: float
    won: rounds.Record | None
    retest: rounds.Record | None


def agree(found: list[dict]) -> bool:
    """True if every pair has the same history up to the newest round both know."""
    known = [s["history"] for s in found]
    shared = set.intersection(*map(set, known))
    return bool(shared) and len({h[max(shared, key=int)] for h in known}) == 1


def read(reader) -> dict:
    """The status of the validator that is furthest, out of all that the chain names."""
    found = []
    for _, url in reader.validators().values():
        try:
            found.append(transport.status(url))
        except transport.TransportError as error:
            print(error)
    if not found:
        raise transport.TransportError("no validator answered")
    return max(found, key=lambda s: s["settled"] or 0) | {"answered": len(found), "agree": agree(found)}


def load() -> rounds.Listing:
    return rounds.Listing.load(targets.LISTING.read_bytes(), targets.versions())


def credits(status: dict, listing: rounds.Listing) -> dict[str, ledger.Credit]:
    records, block = map(rounds.from_json, status["records"]), status["block"]
    return ledger.build([*listing.targets, *listing.cancelled, *(
        ledger.Accepted(start, r.receipt.target, r.version, r.receipt.finding, r.hotkey, r.committed, r.lot)
        for r in records if (start := listing.accepts(r, block)) is not None)])


def every(status: dict, listing: rounds.Listing) -> list[Standing]:
    records, block = [rounds.from_json(r) for r in status["records"]], status["block"]
    paid = credits(status, listing)
    won = {r.version: r for r in records if r.receipt.finding in paid}
    waiting = {r.version for r in records if r.receipt.verdict == "needs_maintainer" and not r.retest_of} - set(won)
    retested = {r.version: r for r in records if r.retest_of}
    out = []
    newest = {(t.target, t.version): t for t in listing.targets}        # a sponsor lists a version once more
    for item in newest.values():
        again = retested.get(item.version)
        state = "broken" if item.version in won or again and again.still_works else "waiting" if item.version in waiting else "open"
        price = ledger.price(item, block) * ledger.DECAY ** ledger.recent(paid.values(), item, block)
        out.append(Standing(item, listing.current(item.target, block) == item, state, float(price), won.get(item.version), again))
    return out


def prices(status: dict) -> str:
    """Every grader a miner can work on, best price first."""
    rows = sorted((s for s in every(status, load()) if s.current), key=lambda s: (s.state != "open", -s.price, s.listed.target))
    lines = [f"block {status['block']}. One pool day is {ledger.POOL} subnet tokens, paid over 14 days", "",
             f"{'grader':<48}{'state':<10}{'pool days':>10}{'tokens':>9}"]
    for s in rows:
        price = (f"{s.price:>10.2f}{s.price * ledger.POOL:>9.0f}" if s.state == "open" else "")
        lines.append(f"{s.listed.target:<48}{s.state:<10}{price}{'   sponsored' if s.listed.fee else ''}".rstrip())
    return "\n".join(lines)


def earned(status: dict, hotkey: str) -> str:
    """What validators hold about one miner."""
    records, block = [rounds.from_json(r) for r in status["records"]], status["block"]
    paid = credits(status, load())
    lines = [f"{hotkey} at block {block}"]
    for r in records:
        if r.hotkey != hotkey or r.retest_of:
            continue
        credit = paid.get(r.receipt.finding)
        if credit:
            tokens, done = float(credit.amount * ledger.POOL), float(ledger.paid_by(credit, block) * ledger.POOL)
            result = f"{done:.0f} of {tokens:.0f} tokens released, " + (f"{max(0, credit.end - block) / ledger.BLOCKS_PER_DAY:.1f} days left" if block < credit.end else "finished")
        else:
            result = "waits for a person" if r.receipt.verdict == "needs_maintainer" else r.receipt.reason or "someone else was first"
        lines.append(f"  window {r.window}  {r.receipt.target:<44} {r.receipt.verdict:<17} {result}")
    if len(lines) == 1:
        lines.append("  no finding of this hotkey was judged yet")
    return "\n".join(lines + ["The chain scales this down when the live credit of all miners is worth more than the pool."])
