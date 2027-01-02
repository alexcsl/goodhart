"""What anyone can read from outside: the state and price of every grader, and what a hotkey has earned.

It asks the validators for their receipts and works out the rest with the same rules they use.
"""
from __future__ import annotations

import dataclasses
import json
import time
import urllib.request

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


def story(status: dict, window: int) -> tuple:
    """What a validator says happened up to a round: its running hash and every receipt that decided something."""
    receipts = [r for r in status["records"] if r["window"] <= window and (r["receipt"]["verdict"] != "rejected" or r["retest_of"])]
    return status["history"].get(str(window)), json.dumps(receipts, sort_keys=True)


def support(status: dict, found: list[dict]) -> int:
    """The stake behind the same story. What one validator alone claims about newer rounds has only its own."""
    window = status["settled"]
    return sum(s["stake"] for s in found if (s["settled"] or 0) >= window and story(s, window) == story(status, window)) if window else 0


def read(reader, tries: int = 6, pause: float = 20) -> dict:
    """The status with the most stake behind it, out of all that the chain names. One that lies stands alone.

    If nobody answers it asks again, with the addresses the chain names by then: a validator may be moving to a new one.
    """
    found = []
    for left in reversed(range(tries)):
        for peer in reader.validators().values():
            try:
                found.append(transport.status(peer.url) | {"stake": peer.stake})
            except transport.TransportError as error:
                print(error)
        if found:
            break
        if left:
            time.sleep(pause)
    else:
        raise transport.TransportError("no validator answered")
    best = max(found, key=lambda s: (support(s, found), s["settled"] or 0))
    first = min(found, key=lambda s: s["settled"] or 0)
    known = [r for r in best["records"] if r["window"] <= (best["settled"] or 0)]
    return {k: v for k, v in best.items() if k != "stake"} | {"records": known, "answered": len(found), "agree": support(first, found) == sum(s["stake"] for s in found)}


COPY = "https://alexcsl.github.io/goodhart/status.json"      # the newest answer of the validators, renewed every hour


def read_or_copy(reader, network: str, netuid: int, **how) -> dict:
    """The validators' answer, or the public copy of their last one while they are all switched off."""
    try:
        return read(reader, **how)
    except transport.TransportError:
        try:
            with urllib.request.urlopen(COPY, timeout=30) as answer:
                copy = json.loads(answer.read(1 << 24))
            if (copy["network"], copy["netuid"]) != (network, netuid):
                raise ValueError("another subnet")
        except (OSError, ValueError, KeyError, TypeError):
            raise transport.TransportError("no validator answered, and there is no public copy of their receipts") from None
        print(f"No validator answers now. These are their receipts of {time.strftime('%d %B %Y, %H:%M UTC', time.gmtime(copy['time']))}, from {COPY}")
        return copy


def load() -> rounds.Listing:
    return rounds.Listing.load(targets.LISTING.read_bytes(), targets.versions())


def credits(status: dict, listing: rounds.Listing) -> dict[str, ledger.Credit]:
    return rounds.credits(map(rounds.from_json, status["records"]), listing, status["block"])


def every(status: dict, listing: rounds.Listing) -> list[Standing]:
    records, block = [rounds.from_json(r) for r in status["records"]], status["block"]
    paid = credits(status, listing)
    closes = {id(r): listing.closes(r, block) for r in records}         # not if it was overturned and the version is open again
    won = {r.version: r for r in records if r.receipt.finding in paid and not r.retest_of and closes[id(r)]}
    waiting = {r.version for r in records if listing.waits(r, block)} - set(won)
    retested = {r.version: r for r in sorted((r for r in records if r.retest_of), key=lambda r: closes[id(r)])}     # one that still works counts most
    out = []
    newest = {(t.target, t.version): t for t in listing.targets}        # a sponsor lists a version once more
    for item in newest.values():
        again = retested.get(item.version)
        state = "broken" if item.version in won or again and closes[id(again)] else "waiting" if item.version in waiting else "open"
        price = ledger.price(item, block) * ledger.DECAY ** ledger.recent(paid.values(), item, block)
        out.append(Standing(item, listing.current(item.target, block) == item, state, float(price), won.get(item.version), again))
    return out


LATE = 5        # rounds a vote may lag behind the newest settled one


def votes(status: dict, listing: rounds.Listing, uids: dict[str, int], owner: str, voted: dict[str, dict[int, int]]) -> tuple[str, bool]:
    """Works out who has to be paid from the public receipts, and compares it with what each validator voted on chain."""
    history, last = [rounds.Round(0, tuple(map(rounds.from_json, status["records"])))], status["settled"]
    due = {}
    for window in range(max(0, last - LATE), last + 1):
        shares = chain.by_uid(rounds.weights(window, history, listing, owner), uids, owner)
        due[window] = {uid: round(value * 65535 / max(shares.values())) for uid, value in shares.items()}
    lines, good = [f"{len(status['records'])} receipts up to round {last}, {status['answered']} validators" + (" agree" if status["agree"] else " do NOT agree")], status["agree"] and bool(voted)
    for hotkey, found in voted.items():
        same = [w for w, want in due.items() if set(want) == set(found) and all(abs(want[uid] - found[uid]) <= 1 for uid in want)]
        good = good and bool(same)
        lines.append(f"validator {hotkey[:6]} voted {found}: " + (f"PASS, the receipts up to round {same[-1]} give the same" if same else f"FAIL, the receipts give {due[last]}"))
    return "\n".join(lines), good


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
