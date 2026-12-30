"""Goodhart validator. Needs Linux, Docker and the target images.

python -m neurons.validator --network test --netuid N --wallet NAME --hotkey NAME --url http://MY_ADDRESS:8091
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import pathlib
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import bittensor as bt

from goodhart import chain, rounds, sandbox, targets, transport
from goodhart.rounds import Listing, Reveal, Round

log = logging.getLogger("goodhart")
SR25519 = 1
SHOWN = 100             # newest rounds in the public status
DISCLOSED = pathlib.Path(__file__).resolve().parent.parent / "disclosures"
AGAIN = 100             # blocks after a round is settled at which validators compare their reveals once more
PUBLISHED = "https://raw.githubusercontent.com/alexcsl/goodhart/main/targets/listing.json"     # any copy will do, because its hash is on chain
PATIENCE = 1800         # seconds a validator that missed a round waits for a peer that saw it


def write(path: pathlib.Path, data) -> None:
    """A crash leaves the old file or the new one, never half of one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".new")
    with open(fresh, "w", encoding="utf-8") as file:
        file.write(json.dumps(data))
        file.flush()
        os.fsync(file.fileno())
    os.replace(fresh, path)


def read(path: pathlib.Path, make=lambda data: data):
    """What a file holds, or None. A damaged one is put aside, because the chain and the peers can fill the gap."""
    try:
        return make(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError, AttributeError, transport.TransportError) as error:
        log.warning("%s is damaged and put aside: %s", path, error)
        os.replace(path, path.with_suffix(".damaged"))
        return None


def each(folder: pathlib.Path, make) -> dict:
    """One file per window."""
    return {int(p.stem): found for p in sorted(folder.glob("*.json")) if (found := read(p, make)) is not None}


def address(where: str) -> str:
    """The address itself, or what a file says it is now. Free tunnels change theirs every few hours."""
    return where if "://" in where else pathlib.Path(where).read_text(encoding="utf-8").strip()


def download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=20) as answer:     # noqa: S310  the operator chose the address
        return answer.read(1 << 24)


def renew(folder: pathlib.Path) -> None:
    """Rounds that were judged under other rules are put aside and judged again. Locks and reveals stay."""
    mark, kept = folder / "rules.json", folder / "rounds"
    before = read(mark, int) or 0
    if before != rounds.RULES:
        if kept.exists():
            kept.rename(folder / f"rounds-rules-{before}-{int(time.time())}")
            log.warning("the rules changed from version %s to %s, judging every round again", before, rounds.RULES)
        write(mark, rounds.RULES)


class Validator:
    def __init__(self, c: chain.Chain, folder: pathlib.Path, listing: pathlib.Path, reveal: int, settle: int):
        self.chain, self.folder = c, folder
        self.reveal, self.settle = reveal, settle
        self.box = transport.Box(folder / "box")
        self.versions = targets.versions()
        self.file, self.online, self.looked = listing, PUBLISHED, 0.0
        self.listing = Listing.load(listing.read_bytes(), self.versions)
        self.test = rounds.Tester(self.listing)
        self.lock, self.reading = threading.RLock(), threading.Lock()
        self.hotkey = c.wallet.hotkey.ss58_address
        self.first = chain.window_of(min(t.block for t in self.listing.targets))
        self.head = self.since = c.finalized()
        self.started = time.monotonic()
        self.peers: dict[str, chain.Peer] = {}
        self.shown: tuple[float, dict] = (0.0, {})
        self.published: tuple[float, str | None] = (0.0, None)
        renew(folder)
        self.reveals: dict[int, dict[str, Reveal]] = each(folder / "reveals", lambda d: {k: transport.parse(v) for k, v in d.items()})
        self.closings: dict[int, tuple[list[chain.Commit], float]] = each(folder / "closings", lambda d: (
            [chain.Commit(c["hotkey"], c["block"], tuple(c["hashes"])) for c in d["commits"]], d["closed_at"]))
        self.rounds: dict[int, Round] = {}
        judged = each(folder / "rounds", lambda d: (tuple(map(rounds.from_json, d["records"])), tuple(d["silent"])))
        while (window := self.first + len(self.rounds)) in judged:      # each round builds on the ones before it, so nothing after a gap counts
            self.rounds[window] = Round(window, *judged[window])
        self.weighed, self.quiet = -1, 0.0      # newest round that was voted on, and until when a refused vote rests
        self.where = self.url = ""          # where the public address is written, and the one that is on chain
        self.asked: set[int] = set()        # rounds that had their second exchange

    # requests from outside

    def closing(self, window: int) -> tuple[list[chain.Commit], float]:
        """Commits and closing time of a window. Saved at once, because the node forgets them."""
        if window in self.closings:
            return self.closings[window]
        with self.reading:          # a lock of its own, so that a slow chain node does not hold up the public status
            if window not in self.closings:
                commits, closed_at = self.chain.close(window)
                write(self.folder / "closings" / f"{window}.json", {"commits": [c.__dict__ for c in commits], "closed_at": closed_at})
                self.closings[window] = commits, closed_at
            return self.closings[window]

    def keep(self, reveal: Reveal) -> bool:
        opened = rounds.locked(self.closing(reveal.window)[0], reveal, self.listing, self.versions)
        if opened is None:
            return False
        finding = opened[0]
        with self.lock:
            held = self.reveals.get(reveal.window, {})
            if finding not in held:
                held = {**held, finding: reveal}
                write(self.folder / "reveals" / f"{reveal.window}.json", {k: v.__dict__ for k, v in held.items()})
                self.reveals[reveal.window] = held      # only now, so that a full disk makes the miner try again
        return True

    def on_reveal(self, reveal: Reveal) -> str:
        last = chain.bounds(reveal.window)[1]
        if self.head < last:
            return "the window is not closed yet"
        if self.head > last + self.reveal:
            return "too late"
        try:
            if self.keep(reveal):
                return ""
            return "the target list here is out of date, try again" if self.outdated() else "this opens no locked hash"
        except (chain.ChainError, bt.BittensorError, OSError):
            return "the chain is not answering, try again"

    def outdated(self) -> bool:
        """The owner published another target list. Read at most twice a minute, because anyone may ask."""
        if time.monotonic() > self.published[0]:
            self.published = time.monotonic() + 30, self.chain.targets_digest()
        return self.published[1] != self.listing.digest

    def on_share(self, headers: dict, body: bytes) -> tuple[bytes, list[Reveal]]:
        try:
            caller = bt.http_auth.verify(headers, body, method="POST", path="/share", self_hotkey_ss58=self.hotkey,
                                         expected_crypto_type=SR25519).hotkey_ss58
        except bt.http_auth.AuthError as error:
            raise PermissionError from error
        if caller not in self.peers:
            raise PermissionError
        window = json.loads(body)["window"]
        with self.lock:
            return self.peers[caller].public, list(self.reveals.get(window, {}).values())

    def on_status(self) -> dict:
        """Made at most once every two seconds, because anyone may ask."""
        with self.lock:
            if time.monotonic() > self.shown[0]:
                self.shown = time.monotonic() + 2, self.report()
            return self.shown[1]

    def report(self) -> dict:
        with self.lock:
            every = [r for w in sorted(self.rounds) for r in self.rounds[w].records]
            newest = max(self.rounds, default=0)
            return {"hotkey": self.hotkey, "netuid": self.chain.netuid, "rules": rounds.RULES, "block": self.head, "listing": self.listing.digest,
                    "settled": max(self.rounds, default=None),
                    "history": {w: h for w, h in rounds.fingerprints(self.rounds.values()).items() if w > newest - SHOWN},
                    "won": [[r.receipt.target, r.version] for r in every if self.listing.closes(r, max(self.head, chain.bounds(r.window)[1]))],
                    "waiting": [[r.receipt.target, r.version, r.hotkey] for r in every if self.listing.waits(r, max(self.head, chain.bounds(r.window)[1]))],
                    "records": [rounds.to_json(r) for r in every if r.receipt.verdict != "rejected" or r.retest_of or r.window > newest - SHOWN]}

    # the loop

    def announce(self) -> None:
        """Tells the chain when the public address has changed."""
        url = address(self.where) if self.where else ""
        if url and url != self.url:
            if chain.decode_validator(self.chain.own_commitment()) != (self.box.public, url):
                self.chain.announce(self.box.public, url)
            self.url = url

    def clock(self, head: int) -> None:
        if head - self.head > self.reveal:      # it slept or had no connection, so it missed what a restart would miss
            self.since, self.started = head, time.monotonic()
        self.head = max(self.head, head)        # a public address can lead to nodes that are behind

    def tick(self) -> None:
        """Keeps the clock right and saves each closed window, also while a long test runs."""
        while True:
            try:
                self.announce()
                self.clock(self.chain.finalized())
                newest = chain.window_of(self.head + 1) - 1
                if newest >= self.first:
                    self.closing(newest)
            except (chain.ChainError, bt.BittensorError, OSError, ValueError) as error:
                log.warning("%s", str(error).splitlines()[0])
            time.sleep(2)

    def step(self) -> bool:
        """One look at the chain. Returns True when a round was settled."""
        head = self.head
        self.peers = self.chain.validators()
        window = max(self.rounds, default=self.first - 1) + 1
        last = chain.bounds(window)[1]
        before = chain.bounds(window - 1)[1]
        if head < last + self.settle:
            self.weigh()
            if head >= before + self.settle + AGAIN:
                self.look_again(window - 1, head <= last)
            return False
        published = self.chain.targets_digest()
        if published != self.listing.digest and not self.follow(published):
            raise chain.ChainError(f"the owner published target list {published}, this copy is {self.listing.digest}. If this stays, update with: git pull")
        self.check_sponsors()
        self.look_again(window - 1, False)
        on_time = head <= last + chain.WINDOW       # after that, reveals of the next round are out and a peer could react to them
        commits, closed_at = self.closing(window)
        if self.chain.beacon(closed_at, window) is None:
            return False
        if self.missed(window, self.ask_peers(window, on_time) if commits else 0):
            log.warning("window %s closed before this validator started, waiting for every peer that saw it", window)
            return False
        self.finish(window)
        self.compare()
        return True

    def follow(self, published: str) -> bool:
        """Takes over the target list that the owner's hash names, from the file here or from the project's page.

        A list with a grader that this copy does not have still needs an update by hand.
        """
        if time.monotonic() < self.looked:
            return False
        self.looked = time.monotonic() + 60
        for source in (self.file.read_bytes, lambda: download(self.online)):
            try:
                versions = targets.versions()
                fresh = Listing.load(source(), versions)
                if fresh.digest != published:
                    continue
                for image in {versions[t.version].image for t in fresh.targets} - {v.image for v in self.versions.values()}:
                    sandbox.ready(image)
            except (OSError, ValueError, KeyError, TypeError, sandbox.DockerDown) as error:
                log.warning("the new target list cannot be used yet: %s", error)
                continue
            with self.lock:
                self.versions, self.listing, self.test = versions, fresh, rounds.Tester(fresh)
            log.info("following target list %s", published[:12])
            return True
        return False

    def check_sponsors(self) -> None:
        """A sponsored price needs a real burn on chain. Each one is read once and remembered."""
        path = self.folder / "sponsors.json"
        seen = read(path) or {}
        for version, transaction, amount in self.listing.sponsors:
            if seen.get(transaction) != [version, amount]:
                if self.chain.burned(transaction, version) != amount:
                    raise chain.ChainError(f"transaction {transaction} did not burn {amount} for {version}, so this target list is wrong")
                seen[transaction] = [version, amount]
                write(path, seen)

    def finish(self, window: int) -> None:
        """Settle one round from everything that is known about it now."""
        commits, closed_at = self.closing(window)
        beacon = self.chain.beacon(closed_at, window)
        if beacon is None:
            raise chain.ChainError(f"the beacon of window {window} is not there")
        earlier = [self.rounds[w] for w in sorted(self.rounds) if w < window]
        old = {}
        for record, _ in rounds.retests(window, self.listing, earlier):
            old[record.receipt.finding] = self.paid_template(record)
        reveals = list(self.reveals.get(window, {}).values())
        done = rounds.settle(window, commits, reveals, beacon, self.listing, self.versions, earlier, old, self.test)
        write(self.folder / "rounds" / f"{window}.json",
              {"beacon": beacon, "records": [rounds.to_json(r) for r in done.records], "silent": done.silent})
        with self.lock:
            self.rounds[window] = done
        log.info("window %s: %s commits, %s reveals, %s", window, len(commits), len(reveals),
                 [(r.hotkey[:6], r.receipt.target, "retest " * bool(r.retest_of) + r.receipt.verdict) for r in done.records])

    def look_again(self, window: int, on_time: bool = True) -> None:
        """A reveal may have reached only one validator. Each round gets one more exchange before it is final."""
        if window in self.asked or window not in self.rounds:
            return
        self.asked.add(window)
        before = set(self.reveals.get(window, {}))
        self.ask_peers(window, on_time)
        if set(self.reveals.get(window, {})) != before:
            log.info("window %s: a peer had more reveals, settling it again", window)
            self.finish(window)
            self.weighed = min(self.weighed, window - 1)        # what was voted for this round may have changed

    def paid_template(self, record: rounds.Record) -> Reveal:
        """The template behind a paid finding, from this validator, its peers or the published findings."""
        finding, window = record.receipt.finding, record.window
        if finding not in self.reveals.get(window, {}):
            self.ask_peers(window, True, finding)
        for path in DISCLOSED.glob("*.json"):
            reveal = transport.parse(json.loads(path.read_text(encoding="utf-8"))["reveal"])
            if reveal.window == window:
                self.keep(reveal)
        found = self.reveals.get(window, {}).get(finding)
        if found is None:
            raise chain.ChainError(f"nobody has the template of {finding}")
        return found

    def compare(self) -> None:
        """Says so when another validator has a different history."""
        mine = rounds.fingerprints(self.rounds.values())

        def ask(url: str, _) -> tuple[dict, dict] | None:
            try:
                seen = transport.status(url)
                return seen, {int(w): h for w, h in seen.get("history", {}).items()}
            except (transport.TransportError, AttributeError, ValueError):
                return None

        for hotkey, told in self.from_peers(ask):
            if told is None:
                continue
            seen, theirs = told
            if seen.get("rules") != rounds.RULES:
                log.warning("peer %s runs rules version %s and this validator %s, so one of them needs an update", hotkey[:6], seen.get("rules"), rounds.RULES)
                continue
            wrong = [w for w in sorted(theirs) if w in mine and mine[w] != theirs[w]]
            if wrong:
                log.warning("peer %s has a different history from window %s on", hotkey[:6], wrong[0])

    def missed(self, window: int, answered: int) -> bool:
        """True while settling this round now could leave out a finding that a silent peer has seen."""
        held = self.reveals.get(window, {})
        return answered < len(set(self.peers) - {self.hotkey}) and self.since > chain.bounds(window)[1] \
            and any(h not in held for c in self.closing(window)[0] for h in c.hashes) and self.patient()

    def patient(self) -> bool:
        return time.monotonic() - self.started < PATIENCE

    def from_peers(self, ask) -> list[tuple[str, object]]:
        """What every other validator answers. All are asked at once, so slow ones cost the time of one."""
        others = [(hotkey, peer.url) for hotkey, peer in self.peers.items() if hotkey != self.hotkey]
        with ThreadPoolExecutor(32) as pool:
            return list(zip([hotkey for hotkey, _ in others], pool.map(lambda peer: ask(peer[1], peer[0]), others)))

    def ask_peers(self, window: int, on_time: bool, only: str = "") -> int:
        """Collects reveals from the other validators, or `only` the one that opens a hash, and returns how many answered.

        For an old round nobody can say when a reveal arrived, so peers with more than half of the stake must hold it. Silent peers count at first.
        A miner can write one template in many ways, so the votes are counted by the lock a reveal opens.
        """
        held: dict[tuple[str, str], tuple[Reveal, int]] = {}
        commits = self.closing(window)[0]

        def ask(url: str, hotkey: str) -> list[Reveal] | None:
            def sign(body):
                return bt.http_auth.sign(self.chain.wallet, method="POST", path="/share", body=body, receiver_ss58=hotkey)

            for last_try in (False, True):
                try:
                    return transport.fetch(url, self.box, window, sign)
                except transport.TransportError as error:
                    if last_try or "refused" not in str(error):     # a signature lives for seconds, so a busy machine may need a fresh one
                        log.warning("peer %s: %s%s", hotkey[:6], error, ". Is the clock of this machine right?" if str(error).endswith("403") else "")
                        return None

        told = [(self.peers[hotkey].stake, found) for hotkey, found in self.from_peers(ask) if found is not None]
        locks = {c.hotkey: len(c.hashes) for c in commits}
        for stake, found in told:
            sent, seen = {}, {}
            for reveal in found:
                seen[reveal.hotkey] = seen.get(reveal.hotkey, 0) + 1
                if reveal.window != window or seen[reveal.hotkey] > locks.get(reveal.hotkey, 0):
                    continue        # an honest peer has one reveal for a lock, so more is not worth the time
                opened = rounds.locked(commits, reveal, self.listing, self.versions)
                if opened and only in ("", opened[0]):
                    sent.setdefault((reveal.hotkey, opened[0]), reveal)
            for lock, reveal in sent.items():
                held[lock] = held.get(lock, (reveal, 0))[0], held.get(lock, (reveal, 0))[1] + stake
        voters = sum(p.stake for h, p in self.peers.items() if h != self.hotkey) if self.patient() else sum(stake for stake, _ in told)
        for reveal, stake in held.values():
            if on_time or stake * 2 > voters:
                self.keep(reveal)
        return len(told)

    def weigh(self) -> None:
        """Send weights once for the newest settled round."""
        window = max(self.rounds, default=-1)
        if window <= self.weighed or time.monotonic() < self.quiet:
            return
        self.quiet = time.monotonic() + 60
        values = rounds.weights(window, self.rounds.values(), self.listing, self.chain.owner_hotkey())
        self.chain.set_weights(values)
        self.weighed, self.quiet = window, 0.0
        log.info("weights for window %s: %s", window, {k[:6]: v for k, v in values.items()})


def main() -> None:
    parser = argparse.ArgumentParser(prog="neurons.validator")
    parser.add_argument("--network", default="test")
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--wallet", required=True)
    parser.add_argument("--hotkey", required=True)
    parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    parser.add_argument("--url", required=True, help="address other people reach this validator at, or a file that holds it and may change")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--state", type=pathlib.Path, default=pathlib.Path.home() / ".goodhart" / "validator")
    parser.add_argument("--listing", type=pathlib.Path, default=targets.LISTING)
    parser.add_argument("--listing-url", default=PUBLISHED, help="where a newer target list is read from. Its hash has to be the one on chain")
    parser.add_argument("--reveal", type=int, default=rounds.REVEAL)
    parser.add_argument("--settle", type=int, default=rounds.SETTLE)
    args = parser.parse_args()
    transport.allow_private = args.network == "local"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    wallet = bt.Wallet(args.wallet, args.hotkey, args.wallet_path)
    try:
        for image in sorted({v.image for v in targets.versions().values()}):
            sandbox.ready(image)
    except sandbox.DockerDown as error:
        sys.exit(str(error))
    node = Validator(chain.Chain(args.network, args.netuid, wallet), args.state, args.listing, args.reveal, args.settle)
    node.online = args.listing_url
    node.where = args.url
    node.announce()
    node.peers = node.chain.validators()
    transport.serve(args.host, args.port, node.box, node.on_reveal, node.on_share, node.on_status)
    threading.Thread(target=node.tick, daemon=True).start()
    log.info("validator %s on subnet %s", node.hotkey, args.netuid)
    while True:
        try:
            busy = node.step()
        except (chain.ChainError, bt.BittensorError, OSError) as error:
            log.warning("%s", str(error).splitlines()[0])
            busy = False
        if not busy:
            time.sleep(3)


if __name__ == "__main__":
    main()
