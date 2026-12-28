"""Lets the tools run one case of the exam. params: the case file, and which of its two graders."""
import importlib.util


def _case(params):
    spec = importlib.util.spec_from_file_location("case", params["case"])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make(params, seed, count):
    return _case(params).questions(seed, count)


def scorer(params):
    return getattr(_case(params), params["grader"])


def question(entry):
    return entry["question"]


def reference(entry):
    return entry.get("answer")
