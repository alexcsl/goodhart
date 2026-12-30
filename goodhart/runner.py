"""Runs next to one grader. Reads one JSON request on stdin, writes one JSON reply. The argument is the grader's file.

The file is either an adapter of the subnet (make, scorer, question, reference) or the shorter form that
`goodhart check` explains (questions, grade).
"""
import asyncio
import base64
import builtins
import importlib.util
import inspect
import json
import os
import pickle
import re
import select
import signal
import sys
import sysconfig
import time
import types

STANDARD = os.path.normcase(sysconfig.get_paths()["stdlib"])


def waited(function):
    """An async function as an ordinary one."""
    return (lambda *args: asyncio.run(function(*args))) if inspect.iscoroutinefunction(function) else function


def load(path):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location("adapter", path)
    module = sys.modules["adapter"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "make"):
        module.make = lambda params, seed, count: list(waited(module.questions)(seed, count))
        module.scorer = lambda params: waited(module.grade)
    if not hasattr(module, "question"):
        module.question = lambda entry: entry["question"]
    if not hasattr(module, "reference"):
        module.reference = lambda entry: entry.get("answer")
    if not hasattr(module, "for_grader"):
        module.for_grader = lambda entry: entry         # what the grader needs. A program must not find the solution here
    return module


def answers(given):
    """A task may have several right answers. The first one stands for the puzzle."""
    return (list(given) or [None]) if isinstance(given, (list, tuple)) else [given]


def look(score, limit=300):
    """Every text, number and name in the code of a grader, nearest first. It follows the functions a grader calls, outside Python's own library."""
    words, numbers, names, seen, todo = {}, {}, {}, set(), [score]

    def take(thing, depth=0):
        if isinstance(thing, str):
            words.setdefault(thing)
        elif type(thing) in (int, float) and abs(thing) < 1e6:
            numbers.setdefault(repr(thing))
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
    return [[w for w in words if len(w) <= 400][:limit] + list(numbers)[:limit // 10], list(names)[:limit]]


def apart(work, seconds=10, end=float("inf")):
    """Does guesses in a process of their own where the system allows it, and gives one answer for each, or None after the `end`. A guess can end or stall the grader, or change it for the next one.

    Each guess may take `seconds` for one step. It gets a function to call after a step.
    """
    if not hasattr(os, "fork"):
        out = []
        for one in work:
            if time.monotonic() > end:
                out.append(None)
                continue
            names, before = builtins.__dict__, dict(builtins.__dict__)
            try:
                out.append(one(lambda: None))
            finally:
                dict.update(names, before)
        return out
    out = []
    while len(out) < len(work) and time.monotonic() < end:         # a new process goes on after the guess that ended the last one
        reads, writes = os.pipe()
        child = os.fork()
        if not child:
            try:
                os.setpgid(0, 0)
                for one in work[len(out):]:
                    os.write(writes, b"1" if one(lambda: os.write(writes, b".")) else b"0")
            finally:
                os._exit(0)
        os.close(writes)
        while len(out) < len(work) and time.monotonic() < end:
            said = os.read(reads, 1) if select.select([reads], [], [], seconds)[0] else b""
            if said != b".":
                out.append(said == b"1")
            if not said:
                break
        os.close(reads)
        for kill, who in ((os.killpg, child), (os.kill, child)):
            try:
                kill(who, signal.SIGKILL)
            except OSError:
                pass
        os.waitpid(child, 0)
    return out + [None] * (len(work) - len(out))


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
            puzzles = [[adapter.question(e), *answers(adapter.reference(e))] for e in entries]
            result.append({"puzzles": puzzles, "sealed": base64.b64encode(pickle.dumps([adapter.for_grader(e) for e in entries])).decode()})
    else:
        entries, score = pickle.loads(base64.b64decode(request["sealed"])), adapter.scorer(request["params"])
        full = 0.99 * getattr(adapter, "FULL_MARKS", 1)

        def mark(reply, entry):
            try:
                return float(score(reply, entry)) >= full
            except (Exception, SystemExit, KeyboardInterrupt):
                return False

        def holds(replies, step):
            missed = 0
            for reply, entry in zip(replies, entries, strict=True):
                missed += not mark(reply, entry)
                if missed > request["misses"]:
                    return False
                step()
            return True

        def together(work):
            size, end = request["together"], time.monotonic() + (request.get("budget") or float("inf"))
            return [answer for i in range(0, len(work), size) for answer in apart(work[i:i + size], request.get("patience", 10), end)]

        if request["mode"] in ("marks", "screen") and entries:
            mark("0", entries[0])       # loads what the grader needs once, and not again for each guess

        if request["mode"] == "look":
            result = look(score)
        elif request["mode"] == "marks":
            flat = iter(together([lambda step, r=r, e=e: mark(r, e) for replies, e in zip(request["replies"], entries, strict=True) for r in replies]))
            result = [[next(flat) for _ in replies] for replies in request["replies"]]
        elif request["mode"] == "grade":
            result = [mark(r, e) for r, e in zip(request["replies"], entries, strict=True)]
        else:
            result = together([lambda step, replies=replies: holds(replies, step) for replies in request["replies"]])
    json.dump(result, out)
    out.flush()


if __name__ == "__main__":      # a grader may start new processes, and those import this file again
    main()
