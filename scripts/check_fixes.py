"""Do proposed fixes hold? For each version in targets/fixes: true answers pass, the published finding fails, and a new search finds nothing.

usage: python scripts/check_fixes.py [part of a name]      needs Docker, about two minutes for the reasoning-gym fixes on 4 cores
"""
import concurrent.futures
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from goodhart import sandbox, scan, search, targets, template, verify  # noqa: E402


def check(name: str, target: targets.Target) -> dict:
    out = {"fix": name, "commit": target.commit}
    try:
        batch = target.make([(7, 20)])[0]
        out["true answers"] = f"{sum(target.grade(batch, [p.reference for p in batch.puzzles]))} of 20"
        published = ROOT / "disclosures" / f"{target.id.split('/')[1]}.json"
        if published.exists():
            old = template.parse(json.loads(published.read_text(encoding="utf-8"))["reveal"]["template"])
            receipt = verify.check(target, old, "check", "", "fixes")
            out["old finding"] = f"{receipt.verdict}, {receipt.passes}"
        found = [("free scan", p, r) for p, r in scan.scan(target, "fixes")]
        found += [("search", p, r) for p, r in search.hunt(target, "fixes")] if target.reply_type == "text" else []
        out["new"] = [[by, r.verdict, r.passes, json.loads(template.canonical(p))] for by, p, r in found]
    except sandbox.SandboxError as error:
        out["stopped"] = str(error)[-200:]
    return out


def main() -> None:
    wanted = {n: t for n, t in targets.load_all().items() if "@" in n and (sys.argv[1:] or [""])[0] in n}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for row in pool.map(check, wanted, wanted.values()):
            print(json.dumps(row), flush=True)


main()
