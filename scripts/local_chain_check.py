"""Live check of goodhart.chain on a throwaway local chain. It refuses to run anywhere else.

docker run -d --rm --name goodhart-chain -p 127.0.0.1:9944:9944 ghcr.io/raofoundation/subtensor-localnet:testnet
python scripts/local_chain_check.py
"""
import hashlib
import pathlib
import sys
import tempfile
import time

import bittensor as bt
from bittensor import intents

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from goodhart import chain  # noqa: E402

ALICE = "0xe5be9a5092b81bca64be81d212e7f2f9eba183bb7a90954f7b76361f6edb5c0a"   # public dev key, funded only on local chains
START = time.time()


def say(*words):
    print(f"[{time.time() - START:5.0f}s]", *words, flush=True)


def fake_hash(*words):
    return hashlib.sha256(repr(words).encode()).hexdigest()


def main():
    folder = tempfile.mkdtemp(prefix="goodhart-local-")
    sub = bt.Subtensor("local")
    if not sub.is_fast_blocks():
        sys.exit("this is not a local fast-block chain")

    def wallet(hotkey):
        w = bt.Wallet("alice", hotkey, folder)
        if not (pathlib.Path(folder) / "alice" / "coldkey").exists():
            w.regenerate_coldkey(seed=ALICE, use_password=False, suppress=True)
        w.create_new_hotkey(use_password=False, suppress=True)
        return w

    def run(intent, w, **more):
        result = sub.execute(intent, w, **more)
        result.raise_for_failure()
        return result

    owner, miner, second = wallet("owner"), wallet("miner"), wallet("second")
    netuid = run(intents.RegisterSubnet(), owner).data["netuid"]
    say("subnet", netuid, "spec", sub.spec_version)
    for w in (miner, second):
        run(intents.BurnedRegister(netuid=netuid), w)
    ours = {w.hotkey_str: chain.Chain("local", netuid, w) for w in (owner, miner, second)}
    c = ours["miner"]
    assert set(c.uids()) == {w.hotkey.ss58_address for w in (owner, miner, second)}
    assert c.owner_hotkey() == owner.hotkey.ss58_address
    say("three hotkeys registered, owner hotkey read back")

    assert c.targets_digest() is None
    ours["owner"].publish_targets(fake_hash("list"))
    assert c.targets_digest() == fake_hash("list")
    say("target list hash published and read back")

    if chain.bounds(chain.window_of(c.block()))[1] - c.block() < 120:
        sub.wait_for_block(chain.bounds(chain.window_of(c.block()))[1] + 1)
    window = chain.window_of(c.block())
    full = [fake_hash("m", i) for i in range(chain.MAX_HASHES)]
    c.lock([fake_hash("replaced")])
    c.lock(full)
    ours["second"].lock([fake_hash("s")])
    say("window", window, "locked", len(full), "hashes in one commitment, and one from the second miner")

    count, error = 0, ""
    while count < 40:
        try:
            ours["owner"].publish_targets(fake_hash("list", count))
            count += 1
        except chain.ChainError as problem:
            error = str(problem).splitlines()[0]
            break
    say("small commitments accepted in a row:", count, "then:", error[:160])

    last = chain.bounds(window)[1]
    while c.finalized() < last:
        time.sleep(1)
    commits, closed_at = c.close(window)
    found = {x.hotkey: x.hashes for x in commits}
    assert c.beacon(closed_at, window) is None
    assert found == {miner.hotkey.ss58_address: tuple(full), second.hotkey.ss58_address: (fake_hash("s"),)}
    say("commits of the closed window read back, target list ignored")
    beacon, waited = None, time.time()
    while beacon is None and time.time() - waited < 90:
        beacon = c.beacon(closed_at, window)
        time.sleep(1)
    say("beacon", beacon, f"after {time.time() - waited:.0f}s")

    before = c.live_settings()
    say("settings that differ on a new subnet:", chain.differences(before, chain.settings()))


main()
