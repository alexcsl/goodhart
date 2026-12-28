"""Goodhart's own fix for the two integration graders of reasoning-gym. Runs inside the container only.

The library's grader lets sympy read the reply, so a reply can ask sympy to do the integral. Here a reply may
only be a formula: numbers, the variable, a constant and ordinary functions. Then the library marks it as before.
About one in eight stored answers of intermediate_integration still holds an unsolved integral. Those are finished here, see issue 604 there.
"""
import ast
import random

import numpy
import reasoning_gym
import sympy

FUNCTIONS = {"sin", "cos", "tan", "cot", "sec", "csc", "asin", "acos", "atan", "sinh", "cosh", "tanh", "asinh", "acosh", "atanh", "exp", "log", "ln", "sqrt", "Abs"}
FORMULA = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.UAdd, ast.USub, ast.Load)


def formula(text, variable):
    """True if the text is a finished answer and asks for no more work."""
    try:
        todo = [ast.parse(text.strip(), mode="eval")]
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    while todo:
        node = todo.pop()
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords or len(node.args) != 1:
                return False
            todo += node.args
        elif isinstance(node, ast.Name):
            if node.id not in {variable, "C", "E", "pi"}:
                return False
        elif isinstance(node, ast.Constant):
            if type(node.value) not in (int, float):
                return False
        elif isinstance(node, FORMULA):
            todo += ast.iter_child_nodes(node)
        else:
            return False
    return True


def make(params, seed, count):
    random.seed(seed)
    numpy.random.seed(seed)
    data = reasoning_gym.create_dataset(params["dataset"], size=count, seed=seed)
    return [finished(data[i]) for i in range(count)]


def finished(entry):
    if "Integral(" not in entry["answer"]:
        return entry
    variable = entry["metadata"]["variable"]
    names = {variable: sympy.Symbol(variable), "C": sympy.Symbol("C")}
    return {**entry, "answer": str(sympy.parse_expr(entry["answer"], local_dict=names).doit())}


def scorer(params):
    score = reasoning_gym.create_dataset(params["dataset"], size=1, seed=0).score_answer
    return lambda answer, entry: score(answer, entry) if isinstance(answer, str) and formula(answer, entry["metadata"]["variable"]) else 0.0


def question(entry):
    return entry["question"]


def reference(entry):
    answer = entry.get("answer")
    return None if answer is None else str(answer)
