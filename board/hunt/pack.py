"""Packs the graders that need plain Python only, so that hunt.html can run them in a browser.

python board/hunt/pack.py      needs the sources that scripts/build_target.sh gets. Writes library.zip and graders.json next to this file
"""
import functools
import json
import pathlib
import re
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO))
from goodhart import targets  # noqa: E402

LIBRARIES = {"": ("listed", REPO / "vendor/reasoning_gym"), "main-30dec": ("dec30", REPO / "vendor/reasoning_gym_main/main-30dec")}
WARM_UP = ("reasoning-gym/puzzle24",)          # broken and paid already, so a first try can succeed
NEEDS = {"numpy", "sympy"}                      # what Pyodide can add
OUTSIDE = re.compile(r"^\s*(?:import|from) (arckit|bfi|cellpylib|dateutil|magiccube|numpy|pycosat|pyfiglet|pytz|sympy|tabulate|yaml|zss)\b", re.M)
PLAIN = {"__init__.py": "", "coaching/__init__.py": "from .attributes import AttributeDefinition, RangeAttributeDefinition, ScalarAttributeDefinition\nfrom .base_curriculum import BaseCurriculum\n"}
SLOW = 5            # seconds for 20 puzzles in ordinary Python. A browser needs several times as long
NOTE = "The graders in this archive are from https://github.com/open-thought/reasoning-gym, Apache 2.0, see LICENSE.\nGoodhart emptied the __init__.py files so that one grader loads without the others. Nothing else was changed.\n"
TRIAL = """import json, sys
sys.path[:0] = [{here!r}, {repo!r}, {zip!r}]
import lab, time
start = time.time()
out = lab.choose(json.loads(sys.argv[1]), 7)
assert time.time() - start < {slow}, "too slow for a browser"
batch = lab.now["batch"]
assert sum(lab.now["target"].grade(batch, [p.reference for p in batch.puzzles])) >= 19, "true answers fail"
assert sum(lab.now["target"].grade(batch, [""] * 20)) == 0, "an empty reply passes"
print("fine")"""


@functools.lru_cache
def made() -> str:
    """Puzzles for the warm-up, in the target's own container."""
    import base64
    import pickle
    target = targets.versions()[next(e["version"] for e in json.loads(targets.LISTING.read_bytes())["targets"] if e["id"] == WARM_UP[0])]
    entries = pickle.loads(base64.b64decode(target.make([(24, 130)])[0].sealed))
    return json.dumps(list({e["question"]: e for e in entries}.values())[:121])


def pack(file, rows):
    done = set()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        def add(name, text):
            if name not in done:
                done.add(name)
                out.writestr(zipfile.ZipInfo(name, (2026, 12, 30, 0, 0, 0)), text, zipfile.ZIP_DEFLATED)

        add("NOTICE.txt", NOTE)
        for name in ("__init__", "template", "verify", "sandbox", "targets"):
            add(f"goodhart/{name}.py", (REPO / f"goodhart/{name}.py").read_bytes().replace(b"\r\n", b"\n"))
        for root, source in LIBRARIES.values():
            add(f"{root}/LICENSE", (source / "LICENSE").read_bytes())
            library = source / "reasoning_gym"
            for path in sorted(library.rglob("*.py")):
                name = path.relative_to(library).as_posix()
                used = path.name == "__init__.py" and name != "data/__init__.py"
                if used or name.count("/") == 0 or name.startswith("coaching/") or name == "data/__init__.py" or (root, name) in {(r["root"], r["file"]) for r in rows} | HELPERS:
                    add(f"{root}/reasoning_gym/{name}", PLAIN.get(name, "") if used else path.read_bytes())
            if any(r["made"] and r["root"] == root for r in rows):
                add(f"{root}/reasoning_gym/made.json", made())
            for root_of, name in sorted(DATA):
                if root_of == root:
                    add(f"{root}/reasoning_gym/data/{name}", (library / "data" / name).read_bytes())


HELPERS, DATA = set(), set()


def main():
    rows = []
    listing = json.loads(targets.LISTING.read_bytes())["targets"]
    everything, newest = targets.versions(), {}
    for entry in listing:
        newest[entry["id"]] = entry["version"]
    first = {e["id"]: e["version"] for e in reversed(listing)}
    wanted = [(v, False) for v in newest.values()] + [(first[i], True) for i in WARM_UP]
    for version, warm in wanted:
        target = everything[version]
        root, source = LIBRARIES.get(target.params.get("fix", ""), (None, None))
        if target.project != "reasoning-gym" or not root or target.folder.name == "goodhart":
            continue
        name, library = target.params["dataset"], source / "reasoning_gym"
        file = next((p for p in sorted(library.rglob("*.py")) if re.search(rf'DATASET_NAME = "{name}"|register_dataset\(\s*"{name}"', p.read_text(encoding="utf-8"))), None)
        if file is None:
            continue
        text, needs = file.read_text(encoding="utf-8"), set()
        needs = set(OUTSIDE.findall(text))
        if needs - NEEDS:
            continue
        inside = file.relative_to(library).as_posix()
        data = {d for d in re.findall(r'(?:read_data_file|get_data_file_path)\(\s*"([^"]+)"', text)}
        if sum((library / "data" / d).stat().st_size for d in data) > 700_000:
            continue
        DATA.update((root, d) for d in data)
        rows.append({"id": target.id, "version": version, "root": root, "file": inside, "module": "reasoning_gym." + inside[:-3].replace("/", "."), "dataset": name,
                     "needs": sorted(needs), "paid": warm, "made": warm, "source": f"{target.repo}/blob/{target.commit}/reasoning_gym/{inside}"})
        HELPERS.update((root, p.relative_to(library).as_posix()) for p in file.parent.glob("*.py") if re.search(rf"from \.{p.stem} import|from \.\w*\.{p.stem} import|{p.stem}", text) and p != file and p.name != "__init__.py")
        for package in re.findall(r"from (?:\.|reasoning_gym\.)([\w.]+) import", text):
            helper = library / (package.replace(".", "/") + ".py")
            if helper.exists():
                HELPERS.add((root, helper.relative_to(library).as_posix()))
    file = HERE / "library.zip"
    pack(file, rows)
    good = []
    def trial(row):
        code = TRIAL.format(slow=SLOW, here=str(HERE), repo=str(REPO), zip=str(file))
        try:
            run = subprocess.run([sys.executable, "-c", code, json.dumps({**row, "root": f"{file}/{row['root']}"})], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return "too slow"
        return "" if run.stdout.strip() == "fine" else run.stderr.strip().splitlines()[-1]

    with ThreadPoolExecutor(4) as pool:
        for row, problem in zip(rows, pool.map(trial, rows)):
            print(f"{row['id']:<45}{problem or 'fine'}")
            if not problem:
                good.append(row)
    (HERE / "graders.json").write_text(json.dumps(good, indent=1) + "\n", encoding="utf-8", newline="\n")
    pack(file, good)
    print(len(good), "graders,", file.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
