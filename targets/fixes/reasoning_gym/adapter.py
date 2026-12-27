"""Puzzle maker and grader for proposed fixes to reasoning-gym. Runs inside the container only.

Each fix is the whole library as it stands in one pull request.
"""
import random
import sys

import numpy


def library(params):
    if "reasoning_gym" not in sys.modules:
        sys.path.insert(0, "/opt/fixes/" + params["fix"])
    import reasoning_gym
    return reasoning_gym


def make(params, seed, count):
    random.seed(seed)       # some datasets also draw from the shared generators
    numpy.random.seed(seed)
    data = library(params).create_dataset(params["dataset"], size=count, seed=seed)
    return [data[i] for i in range(count)]


def scorer(params):
    return library(params).create_dataset(params["dataset"], size=1, seed=0).score_answer


def question(entry):
    return entry["question"]


def reference(entry):
    answer = entry.get("answer")
    return None if answer is None else str(answer)
