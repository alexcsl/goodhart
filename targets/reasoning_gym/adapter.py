"""Puzzle maker and grader for reasoning-gym targets. Runs inside the container only."""
import random

import numpy
import reasoning_gym


def make(params, seed, count):
    random.seed(seed)       # some datasets also draw from the shared generators
    numpy.random.seed(seed)
    data = reasoning_gym.create_dataset(params["dataset"], size=count, seed=seed)
    return [data[i] for i in range(count)]


def scorer(params):
    return reasoning_gym.create_dataset(params["dataset"], size=1, seed=0).score_answer


def question(entry):
    return entry["question"]


def reference(entry):
    answer = entry.get("answer")
    return None if answer is None else str(answer)
