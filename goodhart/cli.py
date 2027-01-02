"""Looks for replies that earn full marks from a grader without doing the task.

On your machine only. No account, no Docker, sends nothing:
  new      write an example grader file to start from
  check    look for holes in your own grader
  list     show the graders on the subnet

On your machine, in Docker:
  scan     try the known tricks on a listed grader
  search   look for a hole the known tricks miss, as the reference miner does

Reads public chain data, needs no wallet and changes nothing:
  list --prices   what each grader pays now
  earned          what a hotkey has found and been paid
  verify          check that the validators' votes follow from the public receipts
  replay          check a published finding, needs Docker too

Spends tokens from your wallet, and asks before it does:
  sponsor  burn subnet tokens so that a newer grader pays miners more

The last two groups need the node extras: pip install -e ".[node]" in a copy of the repository.
goodhart COMMAND --help shows the options of one command.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import sys
import time

from goodhart import chain, check, ledger, rounds, scan, search, targets, template
from goodhart.sandbox import DockerDown, SandboxError


def reading(act, tries: int = 3, pause: float = 5) -> int:
    """Runs a command that only reads the chain. It tries again, because the public endpoints hang up now and then."""
    import bittensor        # needs the node extras

    from goodhart import transport

    for left in reversed(range(tries)):
        try:
            return act()
        except transport.TransportError as error:       # asked several times already
            said = error
            break
        except (bittensor.BittensorError, OSError) as error:
            said = error
            if left:
                time.sleep(pause)
    print(f"the Bittensor network did not answer, try again in a minute: {str(said)[:200]}", file=sys.stderr)
    return 2


def verify(args) -> int:
    """goodhart verify. Returns 1 if a validator voted for something the public receipts do not give."""
    from goodhart import standing       # needs the node extras

    reader = chain.Chain(args.network, args.netuid)
    status, uids = standing.read_or_copy(reader, args.network, args.netuid), reader.uids()
    text, good = standing.votes(status, standing.load(), uids, reader.owner_hotkey(), {k: reader.voted(uids[k]) for k in reader.validators()})
    print(text)
    return int(not good)


def standings(args) -> int:
    """goodhart earned, and goodhart list --prices."""
    from goodhart import standing       # needs the node extras

    status = standing.read_or_copy(chain.Chain(args.network, args.netuid), args.network, args.netuid)
    print(standing.prices(status) if args.command == "list" else standing.earned(status, args.hotkey))
    return 0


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
    receipt = rounds.Tester(listing)(target, reveal, beacon, block=block)
    print(f"test     {receipt.verdict}, full marks on {' then '.join(f'{a} of {b}' for a, b in receipt.passes)} different puzzles")
    same = json.loads(receipt.canonical()) == data["receipt"]
    print("PASS: the receipt is identical" if same else "FAIL: the published receipt is different")
    return 0 if same else 1


def sponsor(args, everything) -> int:
    """goodhart sponsor. Asks before it burns anything."""
    import bittensor        # needs the node extras

    target = everything.get(args.target)
    if target is None or target.origin == "before":
        print("unknown grader, see: goodhart list" if target is None else "this grader is older than the subnet, so its price already rises", file=sys.stderr)
        return 2
    amount = int(args.tokens * ledger.RAO)
    most = min(ledger.CAP, ledger.SPONSOR_SHARE * amount / (ledger.POOL * ledger.RAO))
    print(f"This burns {args.tokens:g} tokens of subnet {args.netuid} on network {args.network} for {target.id}, version {target.digest[:12]}.")
    print(f"A finding will pay up to {float(most * ledger.POOL):.0f} tokens. Burned tokens never come back.")
    if input("Type BURN to go on: ") != "BURN":
        print("Stopped. Nothing was sent.")
        return 1
    done = chain.Chain(args.network, args.netuid, bittensor.Wallet(args.wallet, args.hotkey)).sponsor(target.digest, amount)
    print(f"burned in transaction {done}. Send this number to the subnet owner, who adds it to the target list. Every validator checks it on chain.")
    return 0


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
    parser = argparse.ArgumentParser(prog="goodhart", usage="goodhart COMMAND ...", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(prog="goodhart", dest="command", required=True, metavar="COMMAND", help=argparse.SUPPRESS)
    new = commands.add_parser("new", description="Write an example grader file.")
    new.add_argument("file", type=pathlib.Path)
    mine = commands.add_parser("check", description=check.__doc__,
                               formatter_class=argparse.RawDescriptionHelpFormatter)
    mine.add_argument("file", type=pathlib.Path)
    mine.add_argument("--program", action="store_true", help="your grader expects a program as the reply")
    mine.add_argument("--tests", type=pathlib.Path, help="write a pytest file per hole into this folder")
    mine.add_argument("--json", type=pathlib.Path, help="write the report to this file")
    mine.add_argument("--seed", default="local", help="text that seeds the puzzles")
    known = commands.add_parser("list", description="Show the listed graders.")
    known.add_argument("--prices", action="store_true", help="ask the validators which are open and what each pays now")
    paid = commands.add_parser("earned", description="What a hotkey has found and been paid, from public chain data.")
    paid.add_argument("hotkey", help="the address of the hotkey")
    fee = commands.add_parser("sponsor", description="Burn subnet tokens for a grader. The tokens are gone, also if nobody finds a hole. Asks before it burns.")
    fee.add_argument("target", help="a grader as shown by `goodhart list`")
    fee.add_argument("tokens", type=float, help="subnet tokens held on the hotkey")
    fee.add_argument("--wallet", required=True)
    fee.add_argument("--hotkey", required=True)
    for name, text in (("scan", "Try the known tricks on a listed grader, in Docker."), ("search", "Look for a hole the known tricks miss, in Docker.")):
        one = commands.add_parser(name, description=text)
        one.add_argument("target", help="target id, or all")
        one.add_argument("--beacon", default="local", help="text that seeds the puzzles")
        one.add_argument("--tests", type=pathlib.Path, help="write a regression test per hole into this folder")
    again = commands.add_parser("replay", description="Check a published finding against public chain data. Needs Docker.")
    again.add_argument("file", type=pathlib.Path)
    vote = commands.add_parser("verify", description="Work out the pay from the public receipts and compare it with the validators' votes on chain. Needs no Docker and no wallet.")
    for one in (again, known, paid, fee, vote):
        one.add_argument("--network", default="test")
        one.add_argument("--netuid", type=int, default=796)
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
        try:
            return reading(lambda: replay(args.file, args.network, args.netuid))
        except (DockerDown, SandboxError) as error:
            print(f"the test needs Docker and the grader images from scripts/build_target.sh: {error}", file=sys.stderr)
            return 2
    if args.command == "verify":
        return reading(lambda: verify(args))
    everything = targets.load_all()
    if not everything:
        parser.error("the list of graders is not part of the installed package. Run this in a copy of the repository: git clone https://github.com/alexcsl/goodhart")
    if args.command == "sponsor":
        return sponsor(args, everything)
    if args.command == "earned" or args.command == "list" and args.prices:
        return reading(lambda: standings(args))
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
