"""Runs a whole subnet on a throwaway local chain: two validators, a miner, and a crash in the middle of a round.

With --cheats a copier and a splitter with two hotkeys join in. The copier must earn nothing, and the
splitter must earn one payment for its 30 copies of one finding.

Halfway the owner lists a proposed fix of the "make 24" grader. The validators must try the old finding on it by themselves.

Needs the local chain from local_chain_check.py. usage: python scripts/local_round.py [rounds] [--cheats]
It fails unless both validators end with the same records and the same weights.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

import bittensor as bt
from bittensor import intents

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from goodhart import chain, rounds, targets, transport  # noqa: E402

ALICE = "0xe5be9a5092b81bca64be81d212e7f2f9eba183bb7a90954f7b76361f6edb5c0a"   # public dev key, funded only on local chains
REVEAL, SETTLE = "240", "300"       # the local chain is 48 times faster, the random beacon is not
START = time.time()
transport.allow_private = True
KEEP = ("puzzle24", "simple_integration", "polynomial_multiplication")


def say(*words):
    print(f"[{time.time() - START:5.0f}s]", *words, flush=True)


def main():
    cheats = "--cheats" in sys.argv
    wanted = int(next((a for a in sys.argv[1:] if a.isdigit()), 5))
    names = ["owner", "val1", "val2", "miner"] + ["copier", "split1", "split2"] * cheats
    folder = pathlib.Path(tempfile.mkdtemp(prefix="goodhart-local-"))
    sub = bt.Subtensor("local")
    if not sub.is_fast_blocks():
        sys.exit("this is not a local fast-block chain")
    wallets = {}
    for name in names:
        w = wallets[name] = bt.Wallet("alice", name, str(folder))
        if name == "owner":
            w.regenerate_coldkey(seed=ALICE, use_password=False, suppress=True)
        w.create_new_hotkey(use_password=False, suppress=True)

    def run(intent, name="owner"):
        for left in range(40, -1, -1):
            try:
                return sub.execute(intent, wallets[name]).raise_for_failure()
            except bt.BittensorError:       # too early to start, or expired: 8 blocks are 2 seconds here
                if not left:
                    raise
                time.sleep(3)

    netuid = run(intents.RegisterSubnet()).data["netuid"]
    for name in names[1:]:
        run(intents.BurnedRegister(netuid=netuid), name)
    run(intents.StartCall(netuid=netuid))
    for name in ("val1", "val2"):
        run(intents.AddStake(hotkey_ss58=wallets[name].hotkey.ss58_address, netuid=netuid, amount_tao=2000, slippage_protection=False), name)
    say("subnet", netuid, "started, two validators staked")

    owner = chain.Chain("local", netuid, wallets["owner"])
    listed = [t for n, t in targets.load_all().items() if n.endswith(KEEP)]
    data = {"targets": [{"id": t.id, "version": t.digest, "block": owner.block()} for t in listed]}
    listing = folder / "listing.json"

    def publish():
        listing.write_text(json.dumps(data))
        owner.publish_targets(rounds.Listing.load(listing.read_bytes(), targets.versions()).digest)

    publish()

    for name, example in (("copier", "puzzle24"), ("split", "simple_integration")):
        (folder / f"{name}-templates").mkdir()
        shutil.copy(ROOT / "examples" / f"{example}.json", folder / f"{name}-templates" / f"reasoning-gym__{example}.json")

    def start(kind, name, *more):
        out = open(folder / f"{name}.log", "a")
        who = ["--hotkey", name] if kind in ("validator", "miner") else []
        return subprocess.Popen([sys.executable, "-m", f"neurons.{kind}", *(() if who else more[:1]), "--network", "local", "--netuid", str(netuid),
                                 "--wallet", "alice", "--wallet-path", str(folder), "--listing", str(listing), *who, *(more if who else more[1:])], cwd=ROOT, stdout=out, stderr=out)

    def validator(name, port):
        return start("validator", name, "--url", f"http://127.0.0.1:{port}", "--host", "127.0.0.1", "--port", str(port),
                     "--state", str(folder / name), "--reveal", REVEAL, "--settle", SETTLE)

    say("logs in", folder)
    running = {"val1": validator("val1", 8191), "val2": validator("val2", 8192), "miner": start("miner", "miner")}
    if cheats:
        running["copier"] = start("cheats", "copier", "copier", "--hotkeys", "copier", "--templates", str(folder / "copier-templates"))
        running["splitter"] = start("cheats", "splitter", "splitter", "--hotkeys", "split1", "split2", "--templates", str(folder / "split-templates"))
    crashed, fixed = False, 0
    try:
        while True:
            time.sleep(3)
            settled = [sorted(int(f.stem) for f in (folder / v / "rounds").glob("*.json")) for v in ("val1", "val2")]
            done, newest = min(map(len, settled)), min(max(s, default=0) for s in settled)
            if not crashed and any((folder / "val2" / "reveals").glob("*.json")):
                running["val2"].kill()
                running["val2"].wait()
                say("killed val2 in the middle of a round")
                time.sleep(20)
                running["val2"], crashed = validator("val2", 8192), True
                say("val2 started again")
            dead = [k for k, p in running.items() if p.poll() is not None]
            if dead:
                sys.exit(f"{dead} stopped, see {folder}")
            broken = any(r["receipt"]["target"].endswith("puzzle24") and r["receipt"]["verdict"] == "accepted"
                         for f in (folder / "val1" / "rounds").glob("*.json") for r in json.loads(f.read_text())["records"])
            if crashed and not fixed and broken:
                fix = targets.load_all()["reasoning-gym/puzzle24@pr589"]
                fixed = chain.window_of(owner.block()) + 1
                data["targets"].append({"id": fix.id, "version": fix.digest, "block": chain.bounds(fixed)[0]})
                publish()
                for name, port in (("val1", 8191), ("val2", 8192)):
                    running[name].kill()
                    running[name].wait()
                    running[name] = validator(name, port)
                say("listed a proposed fix from window", fixed)
            if fixed and done > wanted and newest > fixed + 1:       # the newest round is left out below, and the status may be one round old
                break
            if time.time() - START > 1800:
                sys.exit(f"not finished in time, {done} rounds, see {folder}")
        rows = [transport.status(f"http://127.0.0.1:{p}") for p in (8191, 8192)]
        end = min(r["settled"] for r in rows) - 1      # the newest round may still get a late reveal
        kept = []
        for name in ("val1", "val2"):
            files = {int(f.stem): json.loads(f.read_text()) for f in (folder / name / "rounds").glob("*.json")}
            kept.append([rounds.Round(w, tuple(map(rounds.from_json, d["records"])), tuple(d["silent"])) for w, d in sorted(files.items()) if w <= end])
        assert rounds.fingerprints(kept[0]) == rounds.fingerprints(kept[1]), "the validators disagree"
        assert rows[0]["history"][str(end)] == rows[1]["history"][str(end)]
        records = [r for past in kept[0] for r in past.records]
        people = {w.hotkey.ss58_address: name for name, w in wallets.items()}
        for r in records:
            say("window", r.window, people[r.hotkey], r.receipt.target, "old finding on the fix:" if r.retest_of else "", r.receipt.verdict, r.receipt.passes)
        paid = [people[r.hotkey] for r in records if r.receipt.verdict == "accepted" and not r.retest_of]
        assert paid, "nobody was paid"
        assert "copier" not in {people[r.hotkey] for r in records}, "the copier got a record for something it cannot open"
        assert "copier" not in paid and sum(p.startswith("split") for p in paid) <= 1, paid
        assert [r.receipt.verdict for r in records if r.retest_of] == ["rejected"], "the fix was not checked"
        load = rounds.Listing.load(listing.read_bytes(), targets.versions())
        for w in range(kept[0][0].window, end + 1):
            assert len({json.dumps(rounds.weights(w, k, load, owner.owner_hotkey())) for k in kept}) == 1
        say(f"both validators agree on the records and weights of {len(kept[0])} rounds")
        time.sleep(20)
        uids = {uid: name for name, w in wallets.items() for key, uid in owner.uids().items() if key == w.hotkey.ss58_address}
        for uid, row in sub.query_map(bt.storage.SubtensorModule.Weights, [netuid]):
            say("on chain,", uids[int(uid)], "gives", {uids[int(u)]: int(v) for u, v in row})
    finally:
        for process in running.values():
            process.kill()


main()
