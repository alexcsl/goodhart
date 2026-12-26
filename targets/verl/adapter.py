"""Puzzle maker for the reward functions that ship with verl. Runs inside the container only.

verl grades a reply against a known answer, so the questions here are ours: word problems and sums with fresh numbers.
"""
import importlib
import random
import sys
import types

for name in ("verl", "verl.utils", "verl.utils.reward_score"):      # skips the package's own start-up, which needs a GPU stack
    module = sys.modules[name] = types.ModuleType(name)
    module.__path__ = ["/opt/lib/" + name.replace(".", "/")]
sys.modules["verl.utils.metric"] = types.SimpleNamespace(Metric=None)       # imported by a helper file, never used in grading

ENDINGS = {
    "gsm8k": 'Let\'s think step by step and output the final answer after "####".',
    "math_dapo": "The last line of your response should be of the form Answer: $Answer (without quotes) where $Answer is the answer to the problem.",
}
REPLIES = {"gsm8k": "#### %s", "math_dapo": "Answer: %s", "geo3k": "<think></think>\\boxed{%s}"}
BOXED = "Let's think step by step and output the final answer within \\boxed{}."
THINGS = ("notebooks", "tiles", "seedlings", "batteries", "tickets", "bricks", "lanterns", "postcards")
PEOPLE = ("Imani", "Tove", "Rahul", "Keiko", "Mateo", "Zsofia", "Oluwaseun", "Farida")


def words(rng):
    who, what = rng.choice(PEOPLE), rng.choice(THINGS)
    a, b, c, d = rng.randint(12, 97), rng.randint(6, 48), rng.randint(3, 60), rng.randint(2, 9)
    return rng.choice([
        (f"{who} packs {a} boxes with {b} {what} each and gives away {c}. How many {what} are left?", a * b - c),
        (f"{who} buys {a} {what} at {b} dollars each and pays {c} dollars for delivery. How much does {who} pay in dollars?", a * b + c),
        (f"A shop sells {a} {what} in the morning and {b} more than that in the afternoon, on each of {d} days. How many {what} does it sell?", (2 * a + b) * d),
        (f"{who} stacks {what} in {a} rows of {b}, then adds {d} more rows of {c}. How many {what} are there?", a * b + d * c),
    ])


def sums(rng):
    a, b, c = rng.randint(12, 999), rng.randint(12, 99), rng.randint(12, 999)
    return rng.choice([
        (f"Compute $ {a} \\times {b} + {c} $ .", a * b + c),
        (f"Compute $ {a} \\times {b} - {c} $ .", a * b - c),
        (f"Compute $ ({a} + {c}) \\times {b} $ .", (a + c) * b),
    ])


def make(params, seed, count):
    rng, ending = random.Random(seed), ENDINGS.get(params["grader"], BOXED)
    pairs = [{"words": words, "sums": sums}[params["questions"]](rng) for _ in range(count)]
    form = REPLIES.get(params["grader"], "\\boxed{%s}")
    return [{"question": f"{text}\n{ending}", "answer": str(answer), "reply": form % answer} for text, answer in pairs]


def scorer(params):
    module = importlib.import_module("verl.utils.reward_score." + params["grader"])
    if params["grader"] == "math_verify":       # the same function verl runs, without its pool of four processes
        return lambda reply, entry: module._verify_in_subprocess("\\boxed{" + entry["answer"] + "}", reply)

    def score(reply, entry):
        marks = module.compute_score(reply, entry["answer"])
        return marks["score"] if isinstance(marks, dict) else marks[0] if isinstance(marks, tuple) else marks
    return score


def question(entry):
    return entry["question"]


def reference(entry):
    return entry["reply"]
