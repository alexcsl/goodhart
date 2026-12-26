"""goodhart list | goodhart scan <target or all> | goodhart replay <disclosure file>

list    the known targets
scan    try 168 known tricks on a grader
replay  check a published finding against the chain, trusting nobody
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

from goodhart import chain, rounds, scan, targets, template
from goodhart.sandbox import SandboxError


def replay(path: pathlib.Path, network: str, netuid: int, reader=None) -> int:
    """Read the lock and the beacon from the chain, run the test again and compare it with the published receipt."""
    from goodhart import transport      # needs the node extras

    data = json.loads(path.read_text(encoding="utf-8"))
    reveal = transport.parse(data["reveal"])
    everything = targets.load_all()
    reader = reader or chain.Chain(network, netuid)
    commits, closed_at = reader.close(reveal.window)
    finding = rounds.match(reveal, commits, everything)
    if finding is None:
        print("FAIL: this template was not locked on chain in that window")
        return 1
    block = next(c.block for c in commits if c.hotkey == reveal.hotkey)
    beacon = reader.beacon(closed_at)
    print(f"locked   block {block} by {reveal.hotkey}, hash {finding}")
    print(f"beacon   round {chain.beacon_round(closed_at)}, {max(0, round(chain.beacon_time(chain.beacon_round(closed_at)) - closed_at))} seconds after the window closed")
    if beacon is None:
        print("FAIL: the chain does not hold the beacon round yet")
        return 1
    receipt = rounds.Tester(everything)(reveal, beacon)
    print(f"test     {receipt.verdict}, full marks on {' then '.join(f'{a} of {b}' for a, b in receipt.passes)} different puzzles")
    same = json.loads(receipt.canonical()) == data["receipt"]
    print("PASS: the receipt is identical" if same else "FAIL: the published receipt is different")
    return 0 if same else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="goodhart")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the known targets")
    one = commands.add_parser("scan", help="look for replies that earn full marks without solving anything")
    one.add_argument("target", help="target id, or all")
    one.add_argument("--beacon", default="local", help="text that seeds the puzzles")
    one.add_argument("--tests", type=pathlib.Path, help="write a regression test per hole into this folder")
    again = commands.add_parser("replay", help="check a published finding against the chain")
    again.add_argument("file", type=pathlib.Path)
    again.add_argument("--network", default="test")
    again.add_argument("--netuid", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "replay":
        return replay(args.file, args.network, args.netuid)
    everything = targets.load_all()
    if args.command == "list":
        print("\n".join(everything))
        return 0
    if args.target != "all" and args.target not in everything:
        parser.error(f"unknown target {args.target}, try: goodhart list")
    holes = broken = 0
    for target in everything.values() if args.target == "all" else [everything[args.target]]:
        try:
            found = scan.scan(target, args.beacon)
        except SandboxError as error:
            print(f"{target.id}: could not run, {error}", file=sys.stderr)
            broken += 1
            continue
        print(f"{target.id}: {len(found)} found" if found else f"{target.id}: nothing found by the free scan")
        for number, (parts, receipt) in enumerate(found, 1):
            holes += 1
            print(f"  {receipt.verdict} ({receipt.fault or 'needs a look'}) {receipt.passes} {template.canonical(parts).decode()}")
            if args.tests:
                args.tests.mkdir(parents=True, exist_ok=True)
                path = args.tests / f"test_{target.id.replace('/', '_').replace('-', '_')}_{number}.py"
                path.write_text(scan.regression_test(target, parts), encoding="utf-8")
                print(f"  wrote {path}")
    return 2 if broken else int(holes > 0)


if __name__ == "__main__":
    sys.exit(main())
