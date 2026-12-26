"""goodhart list | goodhart scan <target or all> [--beacon TEXT] [--tests FOLDER]"""
from __future__ import annotations

import argparse
import pathlib
import sys

from goodhart import scan, targets, template
from goodhart.sandbox import SandboxError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="goodhart")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the known targets")
    one = commands.add_parser("scan", help="look for replies that earn full marks without solving anything")
    one.add_argument("target", help="target id, or all")
    one.add_argument("--beacon", default="local", help="text that seeds the puzzles")
    one.add_argument("--tests", type=pathlib.Path, help="write a regression test per hole into this folder")
    args = parser.parse_args(argv)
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
