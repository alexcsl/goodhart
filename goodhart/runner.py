"""Runs next to one grader. Reads one JSON request on stdin, writes one JSON reply. The argument is the grader's file.

The file is either an adapter of the subnet (make, scorer, question, reference) or the shorter form that
`goodhart check` explains (questions, grade).
"""
import base64
import importlib.util
import json
import os
import pickle
import re
import sys
import sysconfig
import types

STANDARD = os.path.normcase(sysconfig.get_paths()["stdlib"])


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


def look(score, limit=300):
    """Every text and name in the code of a grader, nearest first. It follows the functions a grader calls, outside Python's own library."""
    words, names, seen, todo = {}, {}, set(), [score]

    def take(thing, depth=0):
        if isinstance(thing, str):
            words.setdefault(thing)
        elif isinstance(thing, re.Pattern) and isinstance(thing.pattern, str):
            words.setdefault(thing.pattern)
        elif isinstance(thing, dict) and depth < 3:
            for pair in list(thing.items())[:50]:
                take(pair, depth + 1)
        elif isinstance(thing, (list, tuple, set, frozenset)) and depth < 3:
            for item in (thing if isinstance(thing, (list, tuple)) else sorted(thing, key=repr))[:50]:
                take(item, depth + 1)
        elif isinstance(thing, (types.FunctionType, types.MethodType, type)):
            todo.append(thing)

    while todo and len(seen) < limit:
        thing = todo.pop(0)
        owner = getattr(thing, "__self__", None)
        thing = getattr(thing, "__func__", thing)
        if isinstance(thing, type) or not isinstance(thing, types.FunctionType):
            thing = getattr(thing, "__call__", None) if not isinstance(thing, type) else getattr(thing, "__init__", None)
            owner, thing = getattr(thing, "__self__", owner), getattr(thing, "__func__", thing)
        if not isinstance(thing, types.FunctionType) or id(thing) in seen:
            continue
        seen.add(id(thing))
        file = os.path.normcase(thing.__code__.co_filename)
        if file.startswith((STANDARD, "<")) and "site-packages" not in file:
            continue
        around = {}
        for name, cell in zip(thing.__code__.co_freevars, thing.__closure__ or ()):
            try:
                around[name] = cell.cell_contents
            except ValueError:
                pass
        codes = [thing.__code__]
        for code in codes:
            for const in code.co_consts:
                if isinstance(const, types.CodeType):
                    codes.append(const)
                elif not (code is thing.__code__ and const == thing.__doc__):
                    take(const)
            for name in (*code.co_varnames[:code.co_argcount], *code.co_varnames, *code.co_names):
                names.setdefault(name)
            for name in dict.fromkeys((*code.co_names, *code.co_freevars)):
                found = around.get(name, thing.__globals__.get(name))
                if isinstance(found, types.ModuleType):
                    todo += [f for n in code.co_names if isinstance(f := getattr(found, n, None), types.FunctionType)]
                elif found is not None:
                    take(found)
                elif owner is not None:
                    take(getattr(type(owner), name, None))
                    if isinstance(getattr(type(owner), name, None), types.FunctionType):
                        todo[-1] = types.MethodType(todo[-1], owner)
    return [[w for w in words if len(w) <= 400][:limit], list(names)[:limit]]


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

        if request["mode"] == "look":
            result = look(score)
        elif request["mode"] == "marks":
            result = [[mark(r, e) for r in replies] for replies, e in zip(request["replies"], entries, strict=True)]
        elif request["mode"] == "grade":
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
