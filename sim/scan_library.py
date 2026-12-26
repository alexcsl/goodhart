"""Free scan over every reasoning-gym grader through the finished acceptance test.
usage: python sim/scan_library.py [out.txt]   (needs Docker and the target image)
"""
import dataclasses
import pathlib
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from goodhart import scan, targets, template

base = next(iter(targets.load_all().values()))
source = pathlib.Path("vendor/reasoning_gym/reasoning_gym")
names = sorted({n for f in source.rglob("*.py") for n in re.findall(r'DATASET_NAME = "(\w+)"', f.read_text(encoding="utf-8"))} - {"composite"})


def one(name):
    target = dataclasses.replace(base, id=f"reasoning-gym/{name}", params={"dataset": name})
    try:
        found = scan.scan(target, "library")
    except Exception as error:
        return name, f"did not run: {str(error).strip().splitlines()[-1][:110]}"
    return name, "; ".join(f"{r.verdict} {r.fault} {r.passes} {template.canonical(t).decode()}" for t, r in found) or "nothing found"


with ThreadPoolExecutor(5) as pool:
    rows = list(pool.map(one, names))
lines = [f"{n}: {r}" for n, r in rows]
ran = [r for _, r in rows if not r.startswith("did not run")]
lines.append(f"{len(rows)} graders, {len(ran)} ran, {sum(r != 'nothing found' for r in ran)} flagged")
pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "sim/scan_library.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(lines[-1])
