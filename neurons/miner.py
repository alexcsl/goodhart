"""Goodhart reference miner. It searches every open target, locks what it finds and reveals after the close.

python -m neurons.miner --network test --netuid N --wallet NAME --hotkey NAME [--templates FOLDER] [--search MODULE:FUNCTION]

A folder can hold your own findings as <target id with / as __>.json. New files are picked up while it runs, and each is tested here before it is locked.
Your own search is a function that gets a target and a seed and returns the parts of a template, or None. `none` switches searching off.
"""
from __future__ import annotations

import argparse
import dataclasses
import importlib
import json
import logging
import pathlib
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import bittensor as bt

from goodhart import chain, search, targets, template, transport, verify
from goodhart.rounds import REVEAL, SETTLE, Listing, Reveal, Tester
from goodhart.sandbox import SandboxError

log = logging.getLogger("goodhart")


class Miner:
    def __init__(self, c: chain.Chain, folder: pathlib.Path | None, listing: pathlib.Path, skip_after: int = 30, hunt=search.search, state: pathlib.Path | None = None):
        self.chain, self.skip_after, self.folder, self.hunt = c, skip_after, folder, hunt
        self.hotkey = c.wallet.hotkey.ss58_address
        self.listing, self.raw = listing, b""
        self.found: dict[str, list[dict] | None] = {}       # by version. None after a search without a result
        self.targets: dict[str, targets.Target] = {}
        self.read: dict[pathlib.Path, bytes] = {}           # own templates that were looked at, as they were
        self.state = state
        self.sent: dict[str, Reveal] = {}                   # what was locked last, by version. Validators need most of an hour to judge it
        self.judged: set[str] = set()                       # findings of ours that validators have a receipt for
        self.gone: set[tuple[str, str]] = set()             # what validators said last. A moment without an answer opens nothing again
        self.tester: Tester | None = None
        try:            # a lock from before a restart still has to be opened
            self.locked = [Reveal(**r) for r in json.loads(state.read_text(encoding="utf-8"))] if state else []
        except (OSError, ValueError, TypeError):
            self.locked = []
        self.refresh()

    def own_templates(self) -> None:
        """Test new files in the folder. A failed lock costs a place in line, so only what passes here is locked."""
        for path in sorted(self.folder.glob("*.json")) if self.folder else []:
            raw, target = path.read_bytes(), self.targets.get(path.stem.replace("__", "/"))
            if self.read.get(path) == raw:
                continue
            self.read[path] = raw
            if not target:
                log.warning("%s: no grader on the list has this name, see: goodhart list", path.name)
                continue
            try:
                parts = template.parse(raw)
                receipt = verify.check(target, parts, self.hotkey, "", secrets.token_hex(8))
            except (template.TemplateError, SandboxError) as error:
                log.warning("%s: %s", path.name, error)
                continue
            log.info("%s: %s %s %s", path.name, receipt.verdict, receipt.passes, receipt.reason)
            if receipt.verdict != "rejected" and self.scanned(target):
                log.warning("%s: the free scan already finds a hole in this grader, so nothing is paid for it", path.name)
            elif receipt.verdict != "rejected":
                self.found[target.digest] = parts

    def scanned(self, target: targets.Target) -> bool:
        try:
            return self.tester.scan_hit(target, self.chain.block())
        except SandboxError as error:
            log.warning("%s: %s", target.id, error)
            return False

    def refresh(self) -> None:
        """The version of each target that is on the list now. The file changes when the owner lists something new."""
        raw, block = self.listing.read_bytes(), self.chain.block()
        if raw != self.raw:
            versions = targets.versions()
            listing = Listing.load(raw, versions)
            self.tester = Tester(listing)
            self.targets = {t.target: versions[listing.current(t.target, block).version] for t in listing.targets if t.block <= block}
            if all(t.block <= block for t in listing.targets):
                self.raw = raw

    def closed(self) -> set[tuple[str, str]]:
        """Targets that validators say are already won, or where this miner waits for a person's answer. Notes which of its findings were judged."""
        def ask(peer: chain.Peer) -> tuple[int, set, set] | None:
            try:
                seen = transport.status(peer.url)
                return peer.stake, {(t, v) for t, v in seen["won"]} | {(t, v) for t, v, hotkey in seen["waiting"] if hotkey == self.hotkey}, \
                    {r["receipt"]["finding"] for r in seen.get("records", []) if r["hotkey"] == self.hotkey}
            except (transport.TransportError, KeyError, TypeError, ValueError, AttributeError):
                return None

        with ThreadPoolExecutor(64) as pool:
            told = [t for t in pool.map(ask, self.chain.validators().values()) if t is not None]

        def most(which: int) -> set:        # by stake, so validators without any cannot stop the search
            return {what for what in set().union(*(t[which] for t in told)) if sum(t[0] for t in told if what in t[which]) * 2 > sum(t[0] for t in told)}

        self.judged |= most(2)
        self.gone = most(1) if told else self.gone
        return self.gone

    def done(self, target: targets.Target) -> bool:
        """This template was locked before, and validators judged it or still have the time to. A second lock would only cost them work."""
        last = self.sent.get(target.digest)
        if last is None or last.template != template.canonical(self.found[target.digest]).decode():
            return False
        return verify.finding_hash(target, self.found[target.digest], self.hotkey, last.salt) in self.judged \
            or self.chain.block() <= chain.bounds(last.window)[1] + SETTLE + REVEAL

    def open_findings(self) -> dict[str, list[dict]]:
        """Search one more target, then return everything worth locking."""
        self.refresh()
        self.own_templates()
        won = self.closed()
        left = [t for t in self.targets.values() if (t.id, t.digest) not in won]
        for target in left if self.hunt else []:
            if target.digest not in self.found:
                try:
                    self.found[target.digest] = self.hunt(target, secrets.token_hex(8))
                except SandboxError as error:
                    log.warning("%s: %s", target.id, error)
                    self.found[target.digest] = None
                log.info("searched %s: %s", target.id, "found a hole" if self.found[target.digest] else "nothing")
                if self.found[target.digest]:
                    break
        return {t.id: self.found[t.digest] for t in left if self.found.get(t.digest) and not self.done(t)}

    def remember(self, reveals: list[Reveal]) -> None:
        """Without the salt a lock cannot be opened, so it is on disk before the lock is on chain."""
        if self.state:
            self.state.parent.mkdir(parents=True, exist_ok=True)
            new = self.state.with_suffix(".new")
            new.write_text(json.dumps([dataclasses.asdict(r) for r in reveals]), encoding="utf-8")
            new.replace(self.state)
        self.locked = reveals

    def open_locks(self) -> None:
        """Waits for the end of the window and opens what was locked in it. After a restart or an error it goes on here."""
        window = self.locked[0].window
        last = chain.bounds(window)[1]
        while self.chain.finalized() < last:
            time.sleep(1)
        if self.chain.finalized() > last + REVEAL:
            log.warning("window %s: too late to open its locks", window)
        self.deliver(self.locked, last + REVEAL)
        self.sent |= {self.targets[r.target].digest: r for r in self.locked if r.target in self.targets}
        self.remember([])

    def hashes(self) -> list[str]:
        return [verify.finding_hash(self.targets[r.target], template.parse(r.template), self.hotkey, r.salt) for r in self.locked]

    def round(self) -> None:
        if self.locked:
            block = self.chain.block()
            if chain.window_of(block) > self.locked[0].window or set(self.hashes()) & set(self.chain.locked_now().get(self.hotkey, ())):
                return self.open_locks()
            self.remember([])       # the lock itself never reached the chain
        ready = self.open_findings()
        if not ready:
            time.sleep(10)
            return
        block = self.chain.block()
        if chain.bounds(chain.window_of(block))[1] - block < self.skip_after:
            self.chain.client.wait_for_block(chain.bounds(chain.window_of(block))[1] + 1)
        window = chain.window_of(self.chain.block())
        reveals = []
        for name, parts in list(ready.items())[:chain.MAX_HASHES]:
            reveals.append(Reveal(window, self.hotkey, name, template.canonical(parts).decode(), secrets.token_hex(16)))
        self.remember(reveals)
        self.chain.lock(self.hashes())
        log.info("window %s: locked %s", window, [r.target for r in reveals])
        self.open_locks()

    def deliver(self, reveals: list[Reveal], until: int) -> None:
        """Brings every reveal to every validator. Tries again until the time to reveal is over."""
        left = {hotkey: reveals for hotkey in self.chain.validators()}
        wait = 2
        while left and self.chain.finalized() <= until:
            known = self.chain.validators()
            with ThreadPoolExecutor(64) as pool:        # one line each, so a slow validator holds up nobody else
                still = list(pool.map(lambda hotkey: self.bring(hotkey, known.get(hotkey), left[hotkey]), left))
            left = {hotkey: rest for hotkey, rest in zip(left, still) if rest}
            time.sleep(wait if left else 0)
            wait = min(wait * 2, 60)

    def bring(self, hotkey: str, line: tuple[bytes, str] | None, reveals: list[Reveal]) -> list[Reveal]:
        """One try with one validator. Returns what it has not taken yet."""
        refused = []
        for number, reveal in enumerate(reveals if line else []):
            try:
                transport.send(line[1], line[0], reveal)
                log.info("revealed %s to %s", reveal.target, hotkey[:6])
            except transport.TransportError as error:
                log.warning("%s", error)
                if "opens no locked hash" not in str(error):
                    return refused + reveals[number:]
                refused.append(reveal)      # its node may be behind, so it is asked again
        return refused if line else reveals


def searcher(name: str):
    """The function behind MODULE:FUNCTION, or None to search nothing."""
    if name == "none":
        return None
    module, _, function = name.partition(":")
    sys.path.insert(0, "")
    return getattr(importlib.import_module(module), function)


def main() -> None:
    parser = argparse.ArgumentParser(prog="neurons.miner")
    parser.add_argument("--network", default="test")
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--wallet", required=True)
    parser.add_argument("--hotkey", required=True)
    parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    parser.add_argument("--templates", type=pathlib.Path)
    parser.add_argument("--search", default="goodhart.search:search", metavar="MODULE:FUNCTION", help="your own search, or none")
    parser.add_argument("--listing", type=pathlib.Path, default=targets.LISTING)
    parser.add_argument("--state", type=pathlib.Path, help="file for locks that are not open yet, by default in ~/.goodhart")
    args = parser.parse_args()
    transport.allow_private = args.network == "local"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    miner = Miner(chain.Chain(args.network, args.netuid, bt.Wallet(args.wallet, args.hotkey, args.wallet_path)), args.templates, args.listing, hunt=searcher(args.search),
                  state=args.state or pathlib.Path.home() / ".goodhart" / f"miner-{args.network}-{args.netuid}-{args.wallet}-{args.hotkey}.json")
    while True:
        try:
            miner.round()
        except (chain.ChainError, bt.BittensorError, OSError) as error:
            log.warning("%s", str(error).splitlines()[0])
            time.sleep(5)


if __name__ == "__main__":
    main()
