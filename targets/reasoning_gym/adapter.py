"""Puzzle maker and grader for reasoning-gym targets. Runs inside the container only."""
import sys
from unittest.mock import MagicMock

for name in ("magiccube", "pyfiglet", "zss", "cellpylib", "bfi", "arckit", "pycosat"):
    for part in ("", ".board", ".cube", ".cube_base", ".solver", ".solver.basic", ".solver.basic.basic_solver", ".cube_move"):
        sys.modules[name + part] = MagicMock()

import reasoning_gym


def make(params, seed, count):
    data = reasoning_gym.create_dataset(params["dataset"], size=count, seed=seed)
    return [data[i] for i in range(count)]


def scorer(params):
    return reasoning_gym.create_dataset(params["dataset"], size=1, seed=0).score_answer


def question(entry):
    return entry["question"]


def reference(entry):
    answer = entry.get("answer")
    return None if answer is None else str(answer)
