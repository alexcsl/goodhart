"""Would Goodhart have found the holes other people reported? Runs the free scan and the reference miner on an old version.

usage: python scripts/backtest.py [version] [part of a grader name]      needs Docker and git, about 15 minutes for all graders
Results go to sim/backtest-<version>.json.
"""
import concurrent.futures
import dataclasses
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from goodhart import sandbox, scan, search, targets, template  # noqa: E402

BEFORE_THE_REPORTS = "49b07130b3fcd12f2d064bba7c43869543a0e7e7"      # the main branch on 28 October 2026
REPO = "https://github.com/open-thought/reasoning-gym"


def old_version(version: str) -> str:
    """The published image with the library swapped for an old version."""
    source, name = ROOT / "vendor" / f"backtest-{version[:7]}", f"goodhart-backtest:{version[:7]}"
    if not (source / "reasoning_gym").exists():
        subprocess.run(["git", "init", "-q", source], check=True)
        subprocess.run(["git", "-C", source, "fetch", "-q", "--depth", "1", REPO, version], check=True)
        subprocess.run(["git", "-C", source, "checkout", "-q", "FETCH_HEAD"], check=True)
    base = next(t.image for t in targets.load_all().values() if t.project == "reasoning-gym")
    recipe = f"FROM {base}\nUSER root\nRUN rm -rf /opt/lib/reasoning_gym\nCOPY reasoning_gym /opt/lib/reasoning_gym\nUSER 65534:65534\n"
    subprocess.run(["docker", "build", "-q", "-t", name, "-f", "-", source], input=recipe.encode(), check=True)
    return name


def hunt(target: targets.Target) -> dict:
    start, out = time.monotonic(), {"grader": target.id.split("/")[1]}
    try:
        hits = scan.scan(target, "backtest")
        if hits:
            parts, receipt = hits[0]
            out |= {"by": "free scan", "templates": len(hits), "verdict": receipt.verdict}
        else:
            parts = search.search(target, "backtest")
            out |= {"by": "miner", "verdict": "accepted"} if parts else {"by": ""}
        out["template"] = json.loads(template.canonical(parts)) if parts else None
    except sandbox.SandboxError as error:
        out |= {"by": "", "stopped": str(error)[-200:]}
    return out | {"seconds": round(time.monotonic() - start)}


def main() -> None:
    version = sys.argv[1] if len(sys.argv) > 1 else BEFORE_THE_REPORTS
    image = old_version(version)
    every = [dataclasses.replace(t, image=image, commit=version) for n, t in targets.load_all().items()
             if t.project == "reasoning-gym" and "@" not in n and (sys.argv[2] if len(sys.argv) > 2 else "") in n]
    found = []
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for row in pool.map(hunt, every):
            found.append(row)
            if row["by"] or "stopped" in row:
                print(json.dumps(row), flush=True)
    print(f"{len(found)} graders, {sum(bool(r['by']) for r in found)} holes, {sum('stopped' in r for r in found)} stopped")
    if len(sys.argv) < 3:
        (ROOT / "sim" / f"backtest-{version[:7]}.json").write_text(json.dumps(found, indent=1), encoding="utf-8")


main()
