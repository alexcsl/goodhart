"""The subnet owner's tool for targets/listing.json. It changes the file only. scripts/setup_testnet.py publishes its hash.

python scripts/list_targets.py add NAME [NAME ...] [--link URL]     NAME as shown by `goodhart list`. Checks the grader first
python scripts/list_targets.py sponsor NAME TRANSACTION [...]       a sponsor burned tokens for this grader, see `goodhart sponsor`
python scripts/list_targets.py confirm FINDING --link URL           a finding that waited for a person counts from now on
python scripts/list_targets.py cancel FINDING --link URL            a finding was overturned, so the unpaid part stops
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from goodhart import chain, check, ledger, rounds, scan, targets  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("add", "sponsor", "confirm", "cancel"))
    parser.add_argument("names", nargs="+")
    parser.add_argument("--link", help="public page that explains this: a pull request, a fix or a report")
    parser.add_argument("--network", default="test")
    parser.add_argument("--netuid", type=int, default=796)
    parser.add_argument("--block", type=int, help="first block it counts from, if you know it. Otherwise the start of the next window")
    args = parser.parse_args()
    data = json.loads(targets.LISTING.read_text(encoding="utf-8"))
    reader = chain.Chain(args.network, args.netuid)
    block = args.block or chain.bounds(chain.window_of(reader.block() + 50) + 1)[0]
    link = {"link": args.link} if args.link else {}
    if args.what == "add":
        everything, listed = targets.load_all(), {t["version"] for t in data["targets"]}
        for name in args.names:
            target = everything[name]
            if target.digest in listed:
                sys.exit(f"{name} is already listed")
            problems = check.basics(target, "listing")
            known = scan.scan(target, "listing")
            if problems or known:
                sys.exit(f"{name} cannot be listed: {'; '.join(problems) or f'the free scan already finds {len(known)} holes, so report them first'}")
            data["targets"].append({"id": target.id, "version": target.digest, "block": block, **link})
            print("checked", name)
    elif args.what == "sponsor":
        name, *paid = args.names
        target = targets.load_all()[name]
        entries = [t for t in data["targets"] if t["version"] == target.digest]
        before = entries[-1].get("sponsors", []) if entries else []
        amounts = {tx: reader.burned(tx, target.digest) for tx in paid}
        if not entries or {s["tx"] for s in before} & set(paid) or not all(amounts.values()):
            sys.exit(f"list {name} first, use each transaction once, and check what it burned: {amounts}")
        entry = entries[-1]
        if entry["block"] < block:          # it is live already, so the new price needs its own entry
            entry = {**entry, "block": block, **link}
            data["targets"].append(entry)
        entry["sponsors"] = before + [{"tx": tx, "burned": amount} for tx, amount in amounts.items()]
        print("burned", {tx: amount / ledger.RAO for tx, amount in amounts.items()})
    else:
        data.setdefault("confirmed" if args.what == "confirm" else "cancelled", []).extend(
            {"block": block, "finding": finding, **link} for finding in args.names)
    first, scans = min(t["block"] for t in data["targets"]), data.setdefault("scans", [])
    for number, digest in enumerate(scan.lists()):
        if digest not in {s["hash"] for s in scans}:
            scans.append({"block": block if number or scans else first, "hash": digest})
    raw = json.dumps(data, indent=2) + "\n"
    digest = rounds.Listing.load(raw.encode(), targets.versions()).digest
    targets.LISTING.write_text(raw, encoding="utf-8", newline="\n")
    print(f"counts from block {block}. New hash {digest}")


main()
