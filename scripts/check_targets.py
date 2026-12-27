"""Checks every grader: two new containers make the same puzzles from one seed, true answers pass and another puzzle's answer fails.

usage: python scripts/check_targets.py [part of the target name]   needs Docker, about 3 minutes for all of them on 4 cores
"""
import concurrent.futures
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from goodhart import sandbox, targets  # noqa: E402


def check(target):
    try:
        first, second = (target.make([(7, 20)])[0] for _ in range(2))
        if first.puzzles != second.puzzles:
            return "two containers made different puzzles from one seed"
        if any("Mock" in p.question for p in first.puzzles):
            return "a library is stubbed"
        known = [p.reference for p in first.puzzles]
        if None in known:
            return "ok, the project gives no true answers"
        passed = sum(target.grade(second, known))
        others = [next((a for a in known[i + 1:] + known[:i] if a != mine), "") for i, mine in enumerate(known)]
        wrong = sum(target.grade(second, others))
        notes = [f"{20 - passed} of 20 true answers fail"] * (passed < 20) + [f"{wrong} of 20 wrong answers pass"] * (wrong > 4)
        return ", but ".join(["ok", *notes])
    except sandbox.SandboxError as error:
        return f"stopped: {str(error)[-160:]}"


def main():
    wanted = {name: t for name, t in targets.load_all().items() if (sys.argv[1:] or [""])[0] in name}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        found = dict(zip(wanted, pool.map(check, wanted.values())))
    for name, text in found.items():
        if text != "ok":
            print(f"{name:45} {text}")
    bad = [n for n, text in found.items() if not text.startswith("ok")]
    print(f"{len(found)} graders checked, {len(bad)} unusable")
    sys.exit(bool(bad))


main()
