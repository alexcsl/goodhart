"""Runs next to one grader. Reads one JSON request on stdin, writes one JSON reply. The argument is the grader's file.

The file is either an adapter of the subnet (make, scorer, question, reference) or the shorter form that
`goodhart check` explains (questions, grade).
"""
import base64
import importlib.util
import json
import os
import pickle
import sys


def load(path):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location("adapter", path)
    module = sys.modules["adapter"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "make"):
        module.make = lambda params, seed, count: list(module.questions(seed, count))
        module.scorer = lambda params: module.grade
    if not hasattr(module, "question"):
        module.question = lambda entry: entry["question"]
    if not hasattr(module, "reference"):
        module.reference = lambda entry: entry.get("answer")
    if not hasattr(module, "for_grader"):
        module.for_grader = lambda entry: entry         # what the grader needs. A program must not find the solution here
    return module


def main():
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    quiet = os.open(os.devnull, os.O_WRONLY)
    os.dup2(quiet, 1)
    request = json.loads(sys.stdin.buffer.read())
    adapter = load(sys.argv[1])

    if request["mode"] == "make":
        result = []
        for seed, count in request["jobs"]:
            entries = adapter.make(request["params"], seed, count)
            puzzles = [[adapter.question(e), adapter.reference(e)] for e in entries]
            result.append({"puzzles": puzzles, "sealed": base64.b64encode(pickle.dumps([adapter.for_grader(e) for e in entries])).decode()})
    else:
        entries, score = pickle.loads(base64.b64decode(request["sealed"])), adapter.scorer(request["params"])
        full = 0.99 * getattr(adapter, "FULL_MARKS", 1)

        def mark(reply, entry):
            try:
                return float(score(reply, entry)) >= full
            except Exception:
                return False

        if request["mode"] == "grade":
            result = [mark(r, e) for r, e in zip(request["replies"], entries, strict=True)]
        else:
            result = []
            for replies in request["replies"]:
                missed = 0
                for reply, entry in zip(replies, entries, strict=True):
                    missed += not mark(reply, entry)
                    if missed > request["misses"]:
                        break
                result.append(missed <= request["misses"])
    json.dump(result, out)
    out.flush()


if __name__ == "__main__":      # a grader may start new processes, and those import this file again
    main()
