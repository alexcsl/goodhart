"""Puzzle maker for the code graders of verl. Runs inside the container only.

The tasks are 919 and 936 of the 974 short programming problems of MBPP (CC BY 4.0), given to the grader in the two formats it accepts:
a function to call, or a program that reads standard input.
"""
import ast
import importlib
import json
import random
import sys

CALL = "Write a Python function named `%s` that solves this. Reply with the code in a ```python block."
STDIN = "Write a Python program that solves this. It reads its arguments from standard input, one JSON value per line, and prints the result as JSON. Reply with the code in a ```python block."
MAIN = "\nimport sys\nimport json\nprint(json.dumps(%s(*[json.loads(line) for line in sys.stdin.read().splitlines()])))"
SKIP = {        # tasks whose own solution the grader refuses, mostly for tuples, sets or helper functions
    "call": {13, 75, 81, 110, 114, 123, 143, 156, 243, 255, 259, 278, 363, 401, 417, 445, 475, 493, 512, 568, 580, 613, 703, 766, 780, 791,
             862, 888, 906, 920, 936, 941, 946, 949, 951, 969},
    "stdin": {40, 75, 87, 88, 114, 143, 263, 278, 414, 512, 580, 703, 791, 821, 833, 902, 920, 941, 949},
}


def tests(task):
    """The function name and its examples, or None if they are not plain values."""
    found = []
    for line in task["test_list"]:
        try:
            check = ast.parse(line.strip()).body[0].test
            name, args = check.left.func.id, [ast.literal_eval(a) for a in check.left.args]
            assert isinstance(check.ops[0], ast.Eq) and not check.left.keywords
            found.append((name, "\n".join(map(json.dumps, args)), json.dumps(ast.literal_eval(check.comparators[0]))))
        except (AssertionError, AttributeError, IndexError, SyntaxError, TypeError, ValueError):
            return None
    return found if found and len({f[0] for f in found}) == 1 and all(f[1] for f in found) and not task["test_setup_code"] else None


def tasks(kind):
    with open("/opt/data/mbpp.jsonl", encoding="utf-8") as file:
        for task in map(json.loads, file):
            found = None if task["task_id"] in SKIP[kind] else tests(task)
            if not found:
                continue
            name, code = found[0][0], task["code"].replace("\r\n", "\n").strip()
            data = {"inputs": [f[1] for f in found], "outputs": [f[2] for f in found]}
            if kind == "call":
                data["fn_name"] = name
            yield {"id": task["task_id"], "tests": json.dumps(data), "reply": f"```python\n{code}{'' if kind == 'call' else MAIN % name}\n```",
                   "question": f"{task['text'].strip()}\n{CALL % name if kind == 'call' else STDIN}"}


def make(params, seed, count):
    return random.Random(seed).sample(list(tasks(params["kind"])), count)


def scorer(params):
    sys.path.insert(0, "/opt/lib/" + params["code"])
    module = importlib.import_module("prime_code")
    return lambda reply, entry: module.compute_score(reply, entry["tests"], continuous=True)[0]


def question(entry):
    return entry["question"]


def reference(entry):
    return entry["reply"]


def for_grader(entry):
    return {"tests": entry["tests"]}
