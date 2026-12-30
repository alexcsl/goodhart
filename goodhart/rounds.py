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

RULES = 8               # goes up whenever the same chain data can lead to a different result
REVEAL = 100            # blocks after the close in which a miner may reveal
SETTLE = 200            # blocks after the close at which validators settle the round
MAX_FAILED = 3          # failed findings per hotkey and round before the rest are ignored
LAST_IN_LINE = 20       # rounds in which a hotkey that left a lock unopened comes after everyone else
TRIES = 2
HOLD = 7 * ledger.BLOCKS_PER_DAY    # a finding is paid this much later while an earlier one on the same version waits for a person
RETEST_ROUNDS = 3       # rounds in which a retest that stops the grader is tried again, before the new version counts as fixed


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
    retest_of: str = ""     # set when validators tried an old finding on a new version. Never paid
    late: bool = False      # this hotkey left a lock unopened before, so it comes after everyone else of its round

    @property
    def behind(self) -> int:
        return chain.bounds(self.window)[1] if self.late else 0

    @property
    def line(self) -> tuple[int, bool, str]:
        return self.behind or self.committed, self.late, self.lot

    @property
    def still_works(self) -> bool:
        """An old finding still gets full marks on a new version. It was judged when it was paid, so nobody has to judge it again."""
        return bool(self.retest_of) and self.receipt.verdict != "rejected"


@dataclasses.dataclass(frozen=True)
class Round:
    window: int
    records: tuple[Record, ...] = ()
    silent: tuple[str, ...] = ()    # hotkeys that locked something and did not open all of it


@dataclasses.dataclass(frozen=True)
class Listing:
    """The published target list. Its hash is stored on chain by the owner."""
    targets: tuple[ledger.Listed, ...]
    cancelled: tuple[ledger.Cancelled, ...]
    digest: str
    confirmed: tuple[tuple[int, str], ...] = ()     # block and finding, for findings that waited for a person
    scans: tuple[tuple[int, str], ...] = ()         # block and hash of each free scan
    declined: tuple[tuple[int, str], ...] = ()      # the same, where the person said no
    sponsors: tuple[tuple[str, str, int], ...] = () # version, transaction and what it burned in the smallest unit

    @classmethod
    def load(cls, raw: bytes, versions: dict[str, Target]) -> Listing:
        data = json.loads(raw)
        listed = tuple(ledger.Listed(
            int(t["block"]), t["id"], t["version"], versions[t["version"]].project,
            versions[t["version"]].origin == "before", Fraction(sum(s["burned"] for s in t.get("sponsors", [])), ledger.POOL * ledger.RAO),
            t.get("since")) for t in data["targets"])
        sponsors = tuple(dict.fromkeys((t["version"], s["tx"], int(s["burned"])) for t in data["targets"] for s in t.get("sponsors", [])))
        owner: dict[tuple[int, int], str] = {}
        for t in data["targets"]:
            paid = [chain.place(s["tx"]) for s in t.get("sponsors", [])]
            if len(set(paid)) != len(paid) or any(owner.setdefault(p, t["version"]) != t["version"] for p in paid):
                raise ValueError("a sponsor payment counts once, for one version")
        if any(t.fee and t.before_launch for t in listed):
            raise ValueError("only code that is newer than the subnet can have a sponsor")
        if len({(t.block, t.target) for t in listed}) != len(listed):
            raise ValueError("a grader can change only once in a block")
        cancelled = tuple(ledger.Cancelled(int(c["block"]), c["finding"]) for c in data.get("cancelled", []))
        confirmed, declined = (tuple((int(c["block"]), c["finding"]) for c in data.get(k, [])) for k in ("confirmed", "declined"))
        scans = tuple((int(s["block"]), s["hash"]) for s in data.get("scans", []))
        text = json.dumps(data, sort_keys=True, separators=(",", ":"))
        return cls(listed, cancelled, hashlib.sha256(text.encode()).hexdigest(), confirmed, scans, declined, sponsors)

    def current(self, target: str, block: int) -> ledger.Listed | None:
        """The version of a target that was on the list at a block."""
        seen = [t for t in self.targets if t.target == target and t.block <= block]
        return max(seen, key=lambda t: t.block) if seen else None

    def scan(self, block: int) -> str | None:
        """The free scan that sets the floor at a block."""
        seen = [s for s in self.scans if s[0] <= block]
        return max(seen)[1] if seen else min(self.scans)[1] if self.scans else None

    def overturned(self, record: Record, block: int) -> int | None:
        """The block at which a finding was cancelled."""
        said = [c.block for c in self.cancelled if c.finding == (record.retest_of or record.receipt.finding) and c.block <= block]
        return min(said) if said else None

    def waits(self, record: Record, block: int) -> bool:
        """A person still has to say whether this finding counts."""
        said = [f for b, f in (*self.confirmed, *self.declined) if b <= block] + [c.finding for c in self.cancelled if c.block <= block]
        return record.receipt.verdict == "needs_maintainer" and not record.retest_of and record.receipt.finding not in said

    def closes(self, record: Record, block: int) -> bool:
        """This record closes its version. If it was overturned, the owner opens the version again by listing it once more."""
        if not (self.accepts(record, block) or record.still_works):
            return False
        gone = self.overturned(record, block)
        return gone is None or not any(t.version == record.version and gone <= t.block <= block for t in self.targets)

    def accepts(self, record: Record, block: int) -> int | None:
        """The block from which a finding counts, or None if it does not count yet."""
        end = chain.bounds(record.window)[1]
        if record.retest_of:
            return None
        if record.receipt.verdict == "accepted":
            return end if end <= block else None
        said = [max(end, chain.bounds(chain.window_of(b))[1]) for b, f in self.confirmed if f == record.receipt.finding]
        return min(said) if record.receipt.verdict == "needs_maintainer" and said and min(said) <= block else None


def locked(commits: Iterable[chain.Commit], reveal: Reveal, listing: Listing, versions: dict[str, Target]) -> tuple[str, Target] | None:
    """The locked hash a reveal opens and the version it was locked for. A reveal that opens nothing is thrown away."""
    commit = next((c for c in commits if c.hotkey == reveal.hotkey), None)
    listed = commit and listing.current(reveal.target, commit.block)
    target = versions.get(listed.version) if listed else None
    if target is None or len(reveal.salt) > 128:
        return None
    try:
        finding = verify.finding_hash(target, template.parse(reveal.template), reveal.hotkey, reveal.salt)
    except (template.TemplateError, UnicodeEncodeError):
        return None
    return (finding, target) if finding in commit.hashes else None


def to_json(record: Record) -> dict:
    return dataclasses.asdict(record)


def from_json(data: dict) -> Record:
    receipt = data["receipt"]
    return Record(**{**data, "receipt": verify.Receipt(**{**receipt, "passes": tuple(map(tuple, receipt["passes"]))})})


class Tester:
    """Runs the acceptance test. Puzzles are made once per version and round, the free scan once per version."""

    def __init__(self, listing: Listing):
        self.listing = listing
        self._puzzles: dict[tuple[str, str], list[Batch]] = {}
        self.scanned: dict[tuple[str, str | None], bool] = {}

    def scan_hit(self, target: Target, block: int) -> bool:
        key = target.digest, self.listing.scan(block)
        if key not in self.scanned:
            self.scanned[key] = bool(scan.scan(target, "listing", scan.known(target.reply_type, key[1]), enough=1))
        return self.scanned[key]

    def __call__(self, target: Target, reveal: Reveal, beacon: str, retest: bool = False, block: int = 0) -> verify.Receipt:
        """`block` is the one of the lock. What the free scan of that time finds is not paid."""
        hit = not retest and self.scan_hit(target, block)
        key = target.digest, beacon
        if not hit and key not in self._puzzles:
            self._puzzles = {k: v for k, v in self._puzzles.items() if k[1] == beacon}
            self._puzzles[key] = verify.puzzles(target, beacon)
        return verify.check(target, template.parse(reveal.template), reveal.hotkey, reveal.salt, beacon, hit,
                            self._puzzles.get(key))


def _test(test: Callable, *what) -> verify.Receipt | None:
    """Repeats a run that stopped, so one bad moment on this machine does not decide a round."""
    receipt = None
    for _ in range(TRIES):
        try:
            receipt = test(*what)
            if not receipt.reason.startswith("the grader stopped"):
                return receipt
        except SandboxError:
            receipt = None
    return receipt


def retests(window: int, listing: Listing, earlier: Iterable[Round]) -> list[tuple[Record, str]]:
    """Paid findings that nobody has tried yet on the version now on the list, with that version."""
    last = chain.bounds(window)[1]
    records = [r for past in earlier for r in past.records]
    tried = {(r.version, r.retest_of) for r in records if r.retest_of}
    out = []
    for record in records:
        listed = listing.current(record.receipt.target, last)
        if listed and listing.accepts(record, last) and listing.overturned(record, last) is None and listed.version != record.version \
                and (listed.version, record.receipt.finding) not in tried:
            out.append((record, listed.version))
    return out


def settle(window: int, commits: Iterable[chain.Commit], reveals: Iterable[Reveal], beacon: str, listing: Listing,
           versions: dict[str, Target], earlier: Iterable[Round], old: dict[str, Reveal], test: Callable) -> Round:
    """Try old findings on new versions, then new findings in the order they were locked in.

    Work stops for a version once it is won. `old` holds the reveals of paid findings by hash.
    """
    commits, earlier, last = list(commits), list(earlier), chain.bounds(window)[1]
    records = [r for past in earlier for r in past.records]
    won = {r.version for r in records if listing.closes(r, last)}
    out = []
    for record, version in retests(window, listing, earlier):
        receipt = _test(test, versions[version], old[record.receipt.finding], beacon, True)
        since = chain.window_of(listing.current(record.receipt.target, last).block)
        if receipt is None or receipt.reason.startswith("the grader stopped") and window - since < RETEST_ROUNDS:
            won.add(version)        # not decided in this round, so nobody is paid for it
            continue
        if receipt.verdict != "rejected":
            won.add(version)
        out.append(Record(window, record.hotkey, version, last, "", receipt, record.receipt.finding))

    opened = {}
    for reveal in reveals:
        found = locked(commits, reveal, listing, versions)
        if found:
            opened[reveal.hotkey, found[0]] = reveal, found[1]     # a hash locked by a copier stays closed for the copier
    closed_locks = {c.hotkey: sum((c.hotkey, h) not in opened for h in c.hashes) for c in commits}
    late = {h for past in earlier if window - LAST_IN_LINE <= past.window < window for h in past.silent}
    failed = dict(closed_locks)
    asked = {(r.hotkey, r.version) for r in records if listing.waits(r, last)}      # one question to a person per hotkey and version
    for commit in sorted(commits, key=lambda c: (last if c.hotkey in late else c.block, c.hotkey in late, chain.lot(beacon, c.hotkey))):
        for finding in commit.hashes:
            if (commit.hotkey, finding) not in opened or failed[commit.hotkey] >= MAX_FAILED:
                continue
            reveal, target = opened[commit.hotkey, finding]
            listed = listing.current(reveal.target, last)
            if listed.version != target.digest or target.digest in won or (commit.hotkey, target.digest) in asked:
                continue
            receipt = _test(test, target, reveal, beacon, False, commit.block)
            if receipt is None:
                continue
            if receipt.verdict == "accepted":
                won.add(target.digest)
            elif receipt.verdict == "needs_maintainer":
                asked.add((commit.hotkey, target.digest))
            elif target.reply_type == "program" or receipt.reason.startswith("the grader stopped"):      # these can cost minutes
                failed[commit.hotkey] = MAX_FAILED
            else:
                failed[commit.hotkey] += 1
            out.append(Record(window, commit.hotkey, target.digest, commit.block, chain.lot(beacon, commit.hotkey), receipt, late=commit.hotkey in late))
    return Round(window, tuple(out), tuple(sorted(h for h, n in closed_locks.items() if n)))


def credits(records: Iterable[Record], listing: Listing, block: int) -> dict[str, ledger.Credit]:
    """What each finding is worth at a block."""
    records, events = list(records), []
    waiting = [r for r in records if r.receipt.verdict == "needs_maintainer" and not r.retest_of]
    answered = {f: chain.bounds(chain.window_of(b))[1] for b, f in sorted((*listing.confirmed, *listing.declined), reverse=True)}
    for r in records:
        start = listing.accepts(r, block)
        if start is None:
            continue
        if r.receipt.verdict == "accepted":
            for first in waiting:
                if first.version == r.version and first.line < r.line:
                    start = max(start, min(answered.get(first.receipt.finding, block + 1), chain.bounds(r.window)[1] + HOLD))
        if start <= block:
            events.append(ledger.Accepted(start, r.receipt.target, r.version, r.receipt.finding, r.hotkey, r.committed, r.lot, r.behind))
    return ledger.build([*listing.targets, *listing.cancelled, *events])


def weights(window: int, history: Iterable[Round], listing: Listing, burn_key: str) -> dict[str, int]:
    """Whole-number weights by hotkey as of the last block of a window."""
    block = chain.bounds(window)[1]
    return ledger.as_u16(*ledger.weights(credits((r for past in history for r in past.records), listing, block), block), burn_key)


def fingerprints(history: Iterable[Round]) -> dict[int, str]:
    """A running hash per window. Two validators that agree on one have the same history up to there."""
    out, state = {}, ""
    for past in sorted(history, key=lambda r: r.window):
        what = [state, past.window, [to_json(r) for r in past.records], past.silent]
        state = hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()
        out[past.window] = state
    return out
