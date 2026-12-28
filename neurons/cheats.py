"""Miners that try to be paid without finding anything. They exist to show that the rules hold.

python -m neurons.cheats copier   ... same options as neurons.miner
python -m neurons.cheats splitter ... --templates FOLDER --hotkeys A B C

copier    locks the hashes it sees other miners lock, then reveals the published template under its own name
splitter  locks one finding under many hotkeys, 15 copies each
"""
from __future__ import annotations

import argparse
import logging
import pathlib
import secrets
import time

import bittensor as bt

from goodhart import chain, targets, template, transport, verify
from goodhart.rounds import MAX_FAILED, REVEAL, Reveal
from neurons.miner import Miner

log = logging.getLogger("goodhart")
LATE = 60       # blocks before the close at which the copier looks at what others locked


def wait_for(c: chain.Chain, block: int) -> None:
    while c.finalized() < block:
        time.sleep(1)


def armed(me: Miner) -> Miner:
    """A cheat locks what it was given, tested or not."""
    for path in me.folder.glob("*.json"):
        target = me.targets.get(path.stem.replace("__", "/"))
        if target:
            me.found[target.digest] = template.parse(path.read_bytes())
    return me


def copier(me: Miner) -> None:
    window = chain.window_of(me.chain.block())
    last = chain.bounds(window)[1]
    wait_for(me.chain, last - LATE)
    seen = [h for hotkey, hashes in me.chain.locked_now().items() if hotkey != me.hotkey for h in hashes]
    won = me.closed()       # a template becomes public only after its target is won
    own = [Reveal(window, me.hotkey, name, template.canonical(parts).decode(), "copy")
           for name, target in me.targets.items() if (parts := me.found.get(target.digest)) and (name, target.digest) in won]
    stolen = [h for h in dict.fromkeys(seen)][:MAX_FAILED - 1]      # with more unopened locks its own reveal would not be tested
    if seen:
        me.chain.lock(stolen + [verify.finding_hash(me.targets[r.target], template.parse(r.template), r.hotkey, r.salt) for r in own])
        log.info("window %s: copied %s hashes and locked %s copied templates", window, len(stolen), len(own))
    wait_for(me.chain, last)
    if seen:
        me.deliver(own, last + REVEAL)


def splitter(team: list[Miner]) -> None:
    c = team[0].chain
    window = chain.window_of(c.block())
    last = chain.bounds(window)[1]
    plans = []
    for me in team:
        name, parts = next((t.id, me.found[t.digest]) for t in me.targets.values() if me.found.get(t.digest))
        reveals = [Reveal(window, me.hotkey, name, template.canonical(parts).decode(), secrets.token_hex(8)) for _ in range(chain.MAX_HASHES)]
        me.chain.lock([verify.finding_hash(me.targets[r.target], parts, r.hotkey, r.salt) for r in reveals])
        plans.append((me, reveals))
    log.info("window %s: locked %s copies under %s hotkeys", window, len(team) * chain.MAX_HASHES, len(team))
    wait_for(c, last)
    for me, reveals in plans:
        me.deliver(reveals, last + REVEAL)


def main() -> None:
    parser = argparse.ArgumentParser(prog="neurons.cheats")
    parser.add_argument("kind", choices=("copier", "splitter"))
    parser.add_argument("--network", default="test")
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--wallet", required=True)
    parser.add_argument("--hotkeys", nargs="+", required=True)
    parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    parser.add_argument("--templates", type=pathlib.Path, required=True)
    parser.add_argument("--listing", type=pathlib.Path, default=targets.LISTING)
    args = parser.parse_args()
    transport.allow_private = args.network == "local"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    team = [armed(Miner(chain.Chain(args.network, args.netuid, bt.Wallet(args.wallet, h, args.wallet_path)), args.templates, args.listing)) for h in args.hotkeys]
    while True:
        try:
            copier(team[0]) if args.kind == "copier" else splitter(team)
        except (chain.ChainError, bt.BittensorError, transport.TransportError, OSError) as error:
            log.warning("%s", str(error).splitlines()[0])
            time.sleep(5)


if __name__ == "__main__":
    main()
