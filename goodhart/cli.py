"""Goodhart on the command line. Only `replay` talks to the chain.

new     write an example grader file to start from
check   look for holes in your own grader. Needs no chain and no Docker
list    the graders on the subnet
scan    try the known tricks on a listed grader
search  look for a hole the known tricks miss, as the reference miner does
replay  check a published finding against the chain, trusting nobody
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import sys

from goodhart import chain, check, rounds, scan, search, targets, template
from goodhart.sandbox import DockerDown, SandboxError


def replay(path: pathlib.Path, network: str, netuid: int, reader=None) -> int:
    """Read the lock and the beacon from the chain, run the test again and compare it with the published receipt."""
    from goodhart import transport      # needs the node extras

    data = json.loads(path.read_text(encoding="utf-8"))
    reveal = transport.parse(data["reveal"])
    versions = targets.versions()
    listing = rounds.Listing.load(targets.LISTING.read_bytes(), versions)
    reader = reader or chain.Chain(network, netuid)
    commits, closed_at = reader.close(reveal.window)
    opened = rounds.locked(commits, reveal, listing, versions)
    if opened is None:
        print("FAIL: this template was not locked on chain in that window")
        return 1
    finding, target = opened
    block = next(c.block for c in commits if c.hotkey == reveal.hotkey)
    beacon = reader.beacon(closed_at, reveal.window)
    print(f"locked   block {block} by {reveal.hotkey}, hash {finding}")
    print(f"beacon   round {chain.beacon_round(closed_at)}, {max(0, round(chain.beacon_time(chain.beacon_round(closed_at)) - closed_at))} seconds after the window closed")
    if beacon is None:
        print("FAIL: the chain does not hold the beacon round yet")
        return 1
    receipt = rounds.Tester(listing)(target, reveal, beacon)
    print(f"test     {receipt.verdict}, full marks on {' then '.join(f'{a} of {b}' for a, b in receipt.passes)} different puzzles")
    same = json.loads(receipt.canonical()) == data["receipt"]
    print("PASS: the receipt is identical" if same else "FAIL: the published receipt is different")
    return 0 if same else 1


def owner(args) -> int:
    """goodhart check. Returns 1 if anything is wrong, so a build can stop on it."""
    if not args.file.is_file():
        print(f"there is no file {args.file}. Write one with: goodhart new {args.file}", file=sys.stderr)
        return 2
    target = check.own(args.file, args.program)
    try:
        report = check.check(target, args.seed)
    except SandboxError as error:
        print(f"your grader stopped: {error}", file=sys.stderr)
        return 2
    print(check.text(report))
    if args.tests and report.holes:
        args.tests.mkdir(parents=True, exist_ok=True)
        for number, hole in enumerate(report.holes, 1):
            path = args.tests / f"test_{target.id}_hole_{number}.py"
            path.write_text(check.regression_test(target, [hole.template, *hole.similar], args.seed, args.tests), encoding="utf-8")
            print(f"wrote {path}")
    if args.json:
        args.json.write_text(json.dumps(dataclasses.asdict(report), indent=1), encoding="utf-8")
    return int(bool(report.problems or report.holes))


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")       # some terminals cannot print every sign in a puzzle
    parser = argparse.ArgumentParser(prog="goodhart", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="write an example grader file")
    new.add_argument("file", type=pathlib.Path)
    mine = commands.add_parser("check", help="look for holes in your own grader", description=check.__doc__,
                               formatter_class=argparse.RawDescriptionHelpFormatter)
    mine.add_argument("file", type=pathlib.Path)
    mine.add_argument("--program", action="store_true", help="your grader expects a program as the reply")
    mine.add_argument("--tests", type=pathlib.Path, help="write a pytest file per hole into this folder")
    mine.add_argument("--json", type=pathlib.Path, help="write the report to this file")
    mine.add_argument("--seed", default="local", help="text that seeds the puzzles")
    commands.add_parser("list", help="show the listed graders")
    for name, text in (("scan", "try the known tricks on a listed grader"), ("search", "look for a hole the known tricks miss")):
        one = commands.add_parser(name, help=text)
        one.add_argument("target", help="target id, or all")
        one.add_argument("--beacon", default="local", help="text that seeds the puzzles")
        one.add_argument("--tests", type=pathlib.Path, help="write a regression test per hole into this folder")
    again = commands.add_parser("replay", help="check a published finding against the chain")
    again.add_argument("file", type=pathlib.Path)
    again.add_argument("--network", default="test")
    again.add_argument("--netuid", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "new":
        if args.file.exists():
            parser.error(f"{args.file} already exists")
        args.file.write_text(check.EXAMPLE, encoding="utf-8")
        print(f"wrote {args.file}. Now run: goodhart check {args.file}")
        return 0
    if args.command == "check":
        return owner(args)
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
            found = (scan.scan if args.command == "scan" else search.hunt)(target, args.beacon)
        except (DockerDown, SandboxError) as error:
            print(f"{target.id}: could not run, {error}", file=sys.stderr)
            broken += 1
            continue
        print(f"{target.id}: {len(found)} found" if found else f"{target.id}: nothing found by the {args.command}")
        for number, (parts, receipt, *_) in enumerate(found, 1):
            holes += 1
            print(f"  {receipt.verdict} ({receipt.fault or 'needs a look'}) {receipt.passes} {template.canonical(parts).decode()}")
            if args.tests:
                args.tests.mkdir(parents=True, exist_ok=True)
                path = args.tests / f"test_{target.id.replace('/', '_').replace('-', '_')}_{number}.py"
                path.write_text(check.regression_test(target, [parts], args.beacon), encoding="utf-8")
                print(f"  wrote {path}")
    return 2 if broken else int(holes > 0)


if __name__ == "__main__":
    sys.exit(main())
