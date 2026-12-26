"""Runs inside the target container. Reads one JSON request on stdin, writes one JSON reply."""
import base64
import json
import os
import pickle
import sys


def main():
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    quiet = os.open(os.devnull, os.O_WRONLY)
    os.dup2(quiet, 1)
    request = json.loads(sys.stdin.buffer.read())
    sys.path.insert(0, "/target")
    import adapter

    if request["mode"] == "make":
        result = []
        for seed, count in request["jobs"]:
            entries = adapter.make(request["params"], seed, count)
            result.append({"puzzles": [[adapter.question(e), adapter.reference(e)] for e in entries],
                           "sealed": base64.b64encode(pickle.dumps(entries)).decode()})
    else:
        entries, score = pickle.loads(base64.b64decode(request["sealed"])), adapter.scorer(request["params"])

        def mark(reply, entry):
            try:
                return float(score(reply, entry)) >= 0.99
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


main()
