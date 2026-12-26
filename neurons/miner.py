"""Goodhart reference miner. It searches every open target, locks what it finds and reveals after the close.

python -m neurons.miner --network test --netuid N --wallet NAME --hotkey NAME [--templates FOLDER]
A folder can hold your own findings as <target id with / as __>.json.
"""
from __future__ import annotations

import argparse
import json
import logging
import pathlib
import secrets
import time

import bittensor as bt

from goodhart import chain, search, targets, template, transport, verify
from goodhart.rounds import Listing, Reveal
from goodhart.sandbox import SandboxError

log = logging.getLogger("goodhart")


class Miner:
    def __init__(self, c: chain.Chain, folder: pathlib.Path | None, listing: pathlib.Path, skip_after: int = 30):
        self.chain, self.skip_after = c, skip_after
        everything = targets.load_all()
        listed = {t.target for t in Listing.load(listing.read_bytes(), everything).targets}
        self.targets = {k: v for k, v in everything.items() if k in listed}
        self.hotkey = c.wallet.hotkey.ss58_address
        self.found: dict[str, list[dict] | None] = {}
        for path in sorted(folder.glob("*.json")) if folder else []:
            if path.stem.replace("__", "/") in self.targets:
                self.found[path.stem.replace("__", "/")] = template.parse(path.read_bytes())

    def closed(self) -> set[tuple[str, str]]:
        """Targets that validators say are already won."""
        won = set()
        for _, url in self.chain.validators().values():
            try:
                won |= {(r["receipt"]["target"], r["version"]) for r in transport.status(url)["records"] if r["receipt"]["verdict"] == "accepted"}
            except (transport.TransportError, KeyError, TypeError):
                pass
        return won

    def open_findings(self) -> dict[str, list[dict]]:
        """Search one more target, then return everything worth locking."""
        won = self.closed()
        left = [t for t in self.targets.values() if (t.id, t.digest) not in won]
        for target in left:
            if target.id not in self.found:
                try:
                    self.found[target.id] = search.search(target, secrets.token_hex(8))
                except SandboxError as error:
                    log.warning("%s: %s", target.id, error)
                    self.found[target.id] = None
                log.info("searched %s: %s", target.id, "found a hole" if self.found[target.id] else "nothing")
                if self.found[target.id]:
                    break
        return {t.id: self.found[t.id] for t in left if self.found.get(t.id)}

    def round(self) -> None:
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
        self.chain.lock([verify.finding_hash(self.targets[r.target], template.parse(r.template), self.hotkey, r.salt) for r in reveals])
        log.info("window %s: locked %s", window, [r.target for r in reveals])
        last = chain.bounds(window)[1]
        while self.chain.finalized() < last:
            time.sleep(1)
        for hotkey, (public, url) in self.chain.validators().items():
            for reveal in reveals:
                self.deliver(hotkey, public, url, reveal)

    def deliver(self, hotkey: str, public: bytes, url: str, reveal: Reveal) -> None:
        for wait in (2, 5, 10, 0):
            try:
                transport.send(url, public, reveal)
                log.info("revealed %s to %s", reveal.target, hotkey[:6])
                return
            except transport.TransportError as error:
                problem = error
                time.sleep(wait)
        log.warning("%s", problem)


def main() -> None:
    parser = argparse.ArgumentParser(prog="neurons.miner")
    parser.add_argument("--network", default="test")
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--wallet", required=True)
    parser.add_argument("--hotkey", required=True)
    parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    parser.add_argument("--templates", type=pathlib.Path)
    parser.add_argument("--listing", type=pathlib.Path, default=targets.LISTING)
    args = parser.parse_args()
    transport.allow_private = args.network == "local"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    miner = Miner(chain.Chain(args.network, args.netuid, bt.Wallet(args.wallet, args.hotkey, args.wallet_path)), args.templates, args.listing)
    while True:
        try:
            miner.round()
        except (chain.ChainError, bt.BittensorError, OSError) as error:
            log.warning("%s", str(error).splitlines()[0])
            time.sleep(5)


if __name__ == "__main__":
    main()
