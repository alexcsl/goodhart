"""How many miners the subnet feeds: the head count at which the next miner stops earning, by supply of graders.

usage: python sim/entry.py [runs]
"""
import pathlib
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from supply import job  # noqa: E402

MINERS, WEEKS, HOLE = (3, 5, 8, 12, 16, 20, 30, 45), (0, 7, 21, 50, 100), .05


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    found = {}
    with Pool(4) as pool:
        for (_, n, week), x in pool.imap_unordered(job, [(HOLE, n, w, s) for n in MINERS for w in WEEKS for s in range(runs)], chunksize=4):
            found.setdefault((week, n), []).append(x)
    print(f"{'new graders a week':>18}" + "".join(f"{n:>13}" for n in MINERS) + f"{'room for':>10}{'holes found then':>18}")
    for w in WEEKS:
        net = np.array([np.mean([x[0] for x in found[w, n]]) for n in MINERS])
        err = [np.std([x[0] for x in found[w, n]]) / runs ** .5 for n in MINERS]
        holes = [np.mean([x[3] for x in found[w, n]]) for n in MINERS]
        below = next((i for i, v in enumerate(net) if v < 0), None)
        room = np.interp(0, [-net[below - 1], -net[below]], [MINERS[below - 1], MINERS[below]]) if below else None
        print(f"{w:>18}" + "".join(f"{v:>7.2f}+-{e:.2f}" for v, e in zip(net, err))
              + (f"{room:>10.0f}{np.interp(room, MINERS, holes):>18.0f}" if below else f"{'over ' + str(MINERS[-1]):>10}{holes[-1]:>18.0f}"))


if __name__ == '__main__':
    main()
