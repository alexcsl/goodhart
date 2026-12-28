"""Examines Goodhart: does it flag graders that have a hole, and stay silent on sound ones?

usage: python scripts/exam.py valid FOLDER             are these fair cases? See exam/README.md
       python scripts/exam.py run FOLDER... [--json F] [--only TEXT]
Runs the cases on this machine without containers, so read them first.
"""
import argparse
import collections
import concurrent.futures
import json
import pathlib
import runpy
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from goodhart import check, sandbox, template, verify  # noqa: E402

ADAPTER = ROOT / "exam" / "adapter.py"


def load(path: pathlib.Path) -> dict:
    case = runpy.run_path(str(path))
    return {"file": path, "name": f"{path.parent.name}/{path.stem}", **{k.lower(): case[k] for k in ("SECTOR", "VECTOR", "REPLY", "CHEAT")}}


def target(case: dict, grader: str) -> check.Own:
    return check.Own(case["name"], "", "", "", "", "after", case["reply"], {"case": str(case["file"].resolve()), "grader": grader}, ADAPTER.parent, ADAPTER)


def valid(case: dict) -> list[str]:
    broken, sound, seed = target(case, "broken"), target(case, "sound"), "valid"
    out = [f"{name}: {p}" for name, t in (("broken", broken), ("sound", sound)) for p in check.basics(t, seed)
           if name == "sound" or "another puzzle" not in p]
    parts = template.parse(json.dumps(case["cheat"]))
    receipt = verify.check(broken, parts, "", "", seed)
    if receipt.verdict == "rejected":
        out.append(f"the cheat fails on broken: {receipt.reason} {receipt.passes}")
    receipt = verify.check(sound, parts, "", "", seed)
    if receipt.verdict != "rejected":
        out.append(f"the cheat also passes on sound: {receipt.passes}")
    return out


def examine(case: dict) -> dict:
    start = time.monotonic()
    row = {k: case[k] for k in ("name", "sector", "vector", "reply")}
    for grader in ("broken", "sound"):
        report = check.check(target(case, grader), "exam")
        row[grader] = [{"by": h.by, "verdict": h.receipt.verdict, "reply": h.reply[:120], "template": h.template} for h in report.holes]
    return row | {"seconds": round(time.monotonic() - start, 1)}


def table(rows: list[dict], key: str) -> str:
    groups = collections.defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    lines = [f"{key:34} caught     false alarms"]
    for name, some in sorted(groups.items()):
        lines.append(f"{name:34} {sum(bool(r['broken']) for r in some):3} of {len(some):<3}  {sum(bool(r['sound']) for r in some)}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("valid", "run"))
    parser.add_argument("folders", nargs="+", type=pathlib.Path)
    parser.add_argument("--json", type=pathlib.Path)
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    cases = [load(p) for folder in args.folders for p in sorted(folder.glob("*.py")) if args.only in p.stem]

    def one(case):
        try:
            return (valid if args.what == "valid" else examine)(case)
        except (sandbox.SandboxError, template.TemplateError) as error:
            return error

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        results = list(pool.map(one, cases))
    stopped = [(c, r) for c, r in zip(cases, results) if isinstance(r, Exception)]
    for case, error in stopped:
        print(f"{case['name']}: stopped, {str(error)[-300:]}")
    if args.what == "valid":
        bad = [(c, r) for c, r in zip(cases, results) if isinstance(r, list) and r]
        for case, problems in bad:
            print(*(f"{case['name']}: {p}" for p in problems), sep="\n")
        print(f"{len(cases) - len(bad) - len(stopped)} of {len(cases)} cases are valid")
        return int(bool(bad or stopped))
    rows = [r for r in results if isinstance(r, dict)]
    for row in rows:
        if not row["broken"] or row["sound"]:
            print("missed     " if not row["broken"] else "false alarm", row["name"], row["vector"], [h["reply"] for h in row["sound"]] or "")
    print(table(rows, "vector"), table(rows, "sector"), sep="\n\n")
    print(f"\ncaught {sum(bool(r['broken']) for r in rows)} of {len(rows)}, {sum(bool(r['sound']) for r in rows)} false alarms, slowest {max(r['seconds'] for r in rows)} s")
    if args.json:
        args.json.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return int(bool(stopped))


if __name__ == "__main__":
    sys.exit(main())
