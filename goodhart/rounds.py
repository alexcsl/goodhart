"""One round: turns the commits and reveals of a closed window into receipts, credit and weights.

Nothing here touches the network. Two validators with the same inputs reach the same weights.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Callable, Iterable
from fractions import Fraction

from goodhart import chain, ledger, scan, template, verify
from goodhart.sandbox import SandboxError
from goodhart.targets import Batch, Target

REVEAL = 100            # blocks after the close in which a miner may reveal
SETTLE = 200            # blocks after the close at which validators settle the round
MAX_REJECTED = 3        # failed findings per hotkey and round before the rest are ignored
TRIES = 3


@dataclasses.dataclass(frozen=True)
class Reveal:
    window: int
    hotkey: str
    target: str
    template: str
    salt: str


@dataclasses.dataclass(frozen=True)
class Record:
    """One tested finding and its place in line."""
    window: int
    hotkey: str
    version: str
    committed: int
    lot: str
    receipt: verify.Receipt


@dataclasses.dataclass(frozen=True)
class Listing:
    """The published target list. Its hash is stored on chain by the owner."""
    targets: tuple[ledger.Listed, ...]
    cancelled: tuple[ledger.Cancelled, ...]
    digest: str

    @classmethod
    def load(cls, raw: bytes, targets: dict[str, Target]) -> Listing:
        data = json.loads(raw)
        listed = tuple(ledger.Listed(
            int(t["block"]), t["id"], t["version"], targets[t["id"]].project,
            targets[t["id"]].origin == "before", Fraction(t.get("fee", "0"))) for t in data["targets"])
        cancelled = tuple(ledger.Cancelled(int(c["block"]), c["finding"]) for c in data.get("cancelled", []))
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        return cls(listed, cancelled, hashlib.sha256(text.encode()).hexdigest())

    def current(self, target: str, block: int) -> ledger.Listed | None:
        """The version of a target that was on the list at a block."""
        seen = [t for t in self.targets if t.target == target and t.block <= block]
        return max(seen, key=lambda t: t.block) if seen else None


def match(reveal: Reveal, commits: Iterable[chain.Commit], targets: dict[str, Target]) -> str | None:
    """The locked hash this reveal opens, or None. A reveal that opens nothing is thrown away."""
    target = targets.get(reveal.target)
    if target is None or len(reveal.salt) > 128:
        return None
    try:
        finding = verify.finding_hash(target, template.parse(reveal.template), reveal.hotkey, reveal.salt)
    except (template.TemplateError, UnicodeEncodeError):
        return None
    return finding if any(c.hotkey == reveal.hotkey and finding in c.hashes for c in commits) else None


def to_json(record: Record) -> dict:
    return dataclasses.asdict(record)


def from_json(data: dict) -> Record:
    receipt = data["receipt"]
    return Record(**{**data, "receipt": verify.Receipt(**{**receipt, "passes": tuple(map(tuple, receipt["passes"]))})})


class Tester:
    """Runs the acceptance test. Puzzles are made once per target and round, the free scan once per version."""

    def __init__(self, targets: dict[str, Target]):
        self.targets = targets
        self._puzzles: dict[tuple[str, str], list[Batch]] = {}
        self.scanned: dict[str, bool] = {}

    def scan_hit(self, target: Target) -> bool:
        if target.digest not in self.scanned:
            self.scanned[target.digest] = bool(scan.scan(target, "listing"))
        return self.scanned[target.digest]

    def __call__(self, reveal: Reveal, beacon: str) -> verify.Receipt:
        target = self.targets[reveal.target]
        hit = self.scan_hit(target)
        key = target.digest, beacon
        if not hit and key not in self._puzzles:
            self._puzzles = {k: v for k, v in self._puzzles.items() if k[1] == beacon}
            self._puzzles[key] = verify.puzzles(target, beacon)
        return verify.check(target, template.parse(reveal.template), reveal.hotkey, reveal.salt, beacon, hit,
                            self._puzzles.get(key))


def _test(test: Callable, reveal: Reveal, beacon: str) -> verify.Receipt | None:
    """Repeats a run that stopped, so one bad moment on this machine does not decide a round."""
    receipt = None
    for _ in range(TRIES):
        try:
            receipt = test(reveal, beacon)
            if not receipt.reason.startswith("the grader stopped"):
                return receipt
        except SandboxError:
            receipt = None
    return receipt


def settle(window: int, commits: Iterable[chain.Commit], reveals: Iterable[Reveal], beacon: str, listing: Listing,
           targets: dict[str, Target], earlier: Iterable[Record], test: Callable[[Reveal, str], verify.Receipt]) -> list[Record]:
    """Test findings in the order they were locked in. Work stops for a target once it is won."""
    commits = list(commits)
    opened = {match(r, commits, targets): r for r in reveals}
    won = {(r.receipt.target, r.version) for r in earlier if r.receipt.verdict == "accepted"}
    rejected: dict[str, int] = {}
    out = []
    for commit in sorted(commits, key=lambda c: (c.block, chain.lot(beacon, c.hotkey))):
        for finding in commit.hashes:
            reveal = opened.get(finding)
            if reveal is None or reveal.hotkey != commit.hotkey or rejected.get(commit.hotkey, 0) >= MAX_REJECTED:
                continue
            listed = listing.current(reveal.target, commit.block)
            version = targets[reveal.target].digest
            if listed is None or listed.version != version or (reveal.target, version) in won:
                continue
            receipt = _test(test, reveal, beacon)
            if receipt is None:
                continue
            if receipt.verdict == "accepted":
                won.add((reveal.target, version))
            elif receipt.verdict == "rejected":
                rejected[commit.hotkey] = rejected.get(commit.hotkey, 0) + 1
            out.append(Record(window, commit.hotkey, version, commit.block, chain.lot(beacon, commit.hotkey), receipt))
    return out


def weights(window: int, records: Iterable[Record], listing: Listing, burn_key: str) -> dict[str, int]:
    """Whole-number weights by hotkey as of the last block of a window."""
    block = chain.bounds(window)[1]
    events = [ledger.Accepted(chain.bounds(r.window)[1], r.receipt.target, r.version, r.receipt.finding, r.hotkey, r.committed, r.lot)
              for r in records if r.receipt.verdict == "accepted" and r.window <= window]
    credits = ledger.build([*listing.targets, *listing.cancelled, *events])
    return ledger.as_u16(*ledger.weights(credits, block), burn_key)
