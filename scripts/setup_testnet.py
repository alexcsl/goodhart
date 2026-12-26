"""Starts the registered subnet on the TEST network and applies config/hyperparameters.json.

Run by a person, never by a bot. In WSL: ~/goodhart-venv/bin/python scripts/setup_testnet.py NETUID [wallet]
It lists what will change and sends nothing until APPLY is typed. Running it again is safe.
"""
import pathlib
import sys

import bittensor as bt
from bittensor import intents

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from goodhart import chain  # noqa: E402

IDENTITY = {
    "subnet_name": "Goodhart",
    "github_repo": "https://github.com/alexcsl/goodhart",
    "description": "Pays miners to find loopholes in automatic graders.",
}


def main():
    netuid = int(sys.argv[1])
    wallet = bt.Wallet(sys.argv[2] if len(sys.argv) > 2 else "goodhart-owner", "owner")
    c = chain.Chain("test", netuid, wallet)
    if c.owner_hotkey() != wallet.hotkey.ss58_address:
        sys.exit(f"Subnet {netuid} does not belong to this wallet. Nothing was sent.")
    steps = []
    if not c.client.query(bt.storage.SubtensorModule.FirstEmissionBlockNumber, [netuid]):
        steps.append(("start the subnet", intents.StartCall(netuid=netuid)))
    for name, (live, wanted) in chain.differences(c.live_settings(), chain.settings()).items():
        steps.append((f"{name}: {live} -> {wanted}", intents.SetHyperparameter(netuid=netuid, name=name, value=int(wanted))))
    if not c.client.query(bt.storage.SubtensorModule.SubnetIdentitiesV3, [netuid]):
        steps.append((f"publish the name and {IDENTITY['github_repo']}", intents.SetSubnetIdentity(netuid=netuid, **IDENTITY)))
    if not steps:
        sys.exit("Everything is already set. Nothing was sent.")
    print(f"network test, subnet {netuid}", *(f"  {text}" for text, _ in steps), sep="\n")
    if input("Type APPLY to send these: ") != "APPLY":
        sys.exit("Stopped. Nothing was sent.")
    failed = 0
    for text, intent in steps:
        try:
            c.client.execute(intent, wallet).raise_for_failure()
            print("done   ", text)
        except bt.BittensorError as problem:
            failed += 1
            print("failed ", text, "|", str(problem).splitlines()[0])
    print("Run this again later for the failed steps." if failed else "All steps done.")


if __name__ == "__main__":
    main()
