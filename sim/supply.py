"""How many sponsored graders a week make mining pay, if only 5 percent have a hole that needs real search.

usage: python sim/supply.py [runs]
"""
import pathlib
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from mechanism_mc import FULL, run  # noqa: E402


def job(a):
    hole, miners, week, seed = a
    x = run(seed, FULL, 'honest', dict(hole=hole, miners=miners, arrive=week / 7, sponsored=1.0))
    return a[:3], (x['honest_net'], x['profitable'], x['burn'], x['distinct'])


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    cases = [(hole, miners, week) for hole, miners in ((.05, 5), (.05, 20), (.10, 20)) for week in (0, 7, 21, 50, 100, 200)]
    found = {}
    with Pool(4) as pool:
        for case, x in pool.imap_unordered(job, [(*c, s) for c in cases for s in range(runs)], chunksize=4):
            found.setdefault(case, []).append(x)
    print(f"{'holes':>6}{'miners':>8}{'new graders a week':>20}{'net per miner':>15}{'+-':>6}{'in profit':>11}{'burned':>8}{'holes found':>13}")
    for c in cases:
        x = np.array(found[c])
        m, e = x.mean(0), x.std(0) / len(x) ** .5
        print(f"{c[0]:>6.0%}{c[1]:>8}{c[2]:>20}{m[0]:>15.2f}{e[0]:>6.2f}{m[1]:>11.0%}{m[2]:>8.0%}{m[3]:>13.0f}")


if __name__ == '__main__':
    main()
