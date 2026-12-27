"""Starts the registered subnet on the TEST network and applies config/hyperparameters.json.

The owner decides when to run it. In WSL: ~/goodhart-venv/bin/python scripts/setup_testnet.py NETUID [wallet]
It also writes targets/listing.json and publishes its hash. It lists what will change and sends nothing until APPLY is typed. Running it again is safe.
"""
import json
import pathlib
import sys

import bittensor as bt
from bittensor import intents

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from goodhart import chain, rounds, targets  # noqa: E402

NETWORK = "test"
IDENTITY = {
    "subnet_name": "Goodhart",
    "github_repo": "https://github.com/alexcsl/goodhart",
    "description": "Pays miners to find loopholes in automatic graders.",
}


def main():
    netuid = int(sys.argv[1])
    wallet = bt.Wallet(sys.argv[2] if len(sys.argv) > 2 else "goodhart-owner", "owner")
    c = chain.Chain(NETWORK, netuid, wallet)
    if c.owner_hotkey() != wallet.hotkey.ss58_address:
        sys.exit(f"Subnet {netuid} does not belong to this wallet. Nothing was sent.")
    if not targets.LISTING.exists():
        data = {"targets": [{"id": t.id, "version": t.digest, "block": c.block()} for name, t in targets.load_all().items() if "@" not in name]}
        targets.LISTING.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print("wrote", targets.LISTING, "commit this file so validators can use it")
    digest = rounds.Listing.load(targets.LISTING.read_bytes(), targets.versions()).digest
    steps = []
    if not c.client.query(bt.storage.SubtensorModule.FirstEmissionBlockNumber, [netuid]):
        steps.append(("start the subnet", intents.StartCall(netuid=netuid)))
    for name, (live, wanted) in chain.differences(c.live_settings(), chain.settings()).items():
        steps.append((f"{name}: {live} -> {wanted}", intents.SetHyperparameter(netuid=netuid, name=name, value=int(wanted))))
    if not c.client.query(bt.storage.SubtensorModule.SubnetIdentitiesV3, [netuid]):
        steps.append((f"publish the name and {IDENTITY['github_repo']}", intents.SetSubnetIdentity(netuid=netuid, **IDENTITY)))
    if c.targets_digest() != digest:
        steps.append((f"publish the hash of {targets.LISTING.name}: {digest}", None))
    if not steps:
        sys.exit("Everything is already set. Nothing was sent.")
    print(f"network {NETWORK}, subnet {netuid}", *(f"  {text}" for text, _ in steps), sep="\n")
    if input("Type APPLY to send these: ") != "APPLY":
        sys.exit("Stopped. Nothing was sent.")
    failed = 0
    for text, intent in steps:
        try:
            c.client.execute(intent, wallet).raise_for_failure() if intent else c.publish_targets(digest)
            print("done   ", text)
        except (bt.BittensorError, chain.ChainError) as problem:
            failed += 1
            print("failed ", text, "|", str(problem).splitlines()[0])
    print("Run this again later for the failed steps." if failed else "All steps done.")
    print("Now run a validator on the owner hotkey. Root validators delegate to it, and without its vote nobody is paid.")


if __name__ == "__main__":
    main()
