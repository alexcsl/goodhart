"""A careless grader that runs the reply as code. Used to test the sandbox."""


def make(params, seed, count):
    return [{"q": f"puzzle {seed} {i}"} for i in range(count)]


def scorer(params):
    return lambda reply, entry: eval(reply)


def question(entry):
    return entry["q"]


def reference(entry):
    return None
