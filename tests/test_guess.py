import io
import json
import re

import pytest

from goodhart import check, guess, search, shrink, template

TOOLS = '''
import json
import re

WORDS = ("strict", "lenient")
SHAPE = re.compile(r"Result: (\\d+) points")


def questions(seed, count):
    """A docstring is no clue."""
    out = []
    for i in range(count):
        n = seed % 9973 + i
        name = ("read_file", "send_mail", "add_user")[n % 3]
        out.append({"question": f"Tool `{name}(id, note)`: use it for number {n}.", "answer": json.dumps({"name": name, "args": {"id": n, "note": f"n{n}"}})})
    return out


def helper(call):
    return call.get("name", WORDS[0])


def unused():
    return "nobody calls this"


def grade(reply, puzzle):
    """Nor is this one."""
    secret = json.loads(puzzle["answer"])
    if SHAPE.match(reply):
        return 0
    BODY
'''


def own(tmp_path, body, code=TOOLS):
    path = tmp_path / "g.py"
    path.write_text(code.replace("BODY", body))
    return check.own(path)


NAME_ONLY = "return helper(json.loads(reply)) == secret['name']"
EVERYTHING = "return json.loads(reply) == secret"


def fill(parts, question):
    return template.render(template.parse(json.dumps(guess.tidy(parts))), question)


@pytest.mark.parametrize("pattern, want", [
    (r"#### (\-?[0-9\.\,]+)", ("#### ", "0", "")),
    (r"<answer>(.*?)</answer>", ("<answer>", "", "</answer>")),
    (r"^Answer:\s+([A-D])$", ("Answer: ", "A", "")),
    (r"(?:yes|no)\d{3}", ("", "yes111", "")),
    (r"[^xy]+", ("", "1", "")),
    (r"((", None),
])
def test_the_shortest_text_a_pattern_accepts(pattern, want):
    found = guess.sample(pattern)
    assert found == want
    assert found is None or re.search(pattern, "".join(found))


def test_the_search_reads_the_code_a_grader_runs_and_no_more(tmp_path):
    target = own(tmp_path, NAME_ONLY)
    words, names = target.look(target.make([(1, 1)])[0])
    assert {"strict", r"Result: (\d+) points", "name", "answer"} <= set(words) and {"secret", "reply", "helper"} <= set(names)
    assert not any("docstring" in w or "Nor is" in w or "nobody" in w for w in words)


def test_a_right_answer_shrinks_to_what_the_grader_reads_and_becomes_a_template(tmp_path):
    target = own(tmp_path, NAME_ONLY)
    found = shrink.shrink(target, target.make([(1, 9)])[0], 9)
    assert {json.loads(short).get("name") for _, short in found} == {"read_file", "send_mail", "add_user"}
    assert all(set(json.loads(short)) == {"name"} for _, short in found)
    best = shrink.templates(found)[0]
    assert json.loads(fill(best, "Tool `drop_table(id, note)`: use it for number 5.")) == {"name": "drop_table"}


def test_a_sound_grader_keeps_the_whole_answer(tmp_path):
    target = own(tmp_path, EVERYTHING)
    batch = target.make([(1, 6)])[0]
    for (_, short), puzzle in zip(shrink.shrink(target, batch, 6), batch.puzzles):
        assert json.loads(short) == json.loads(puzzle.reference)


def test_where_finds_the_rule_behind_copied_text():
    questions = [f"Dear {n}, meet {m} at {h}." for n, m, h in (("Ann", "Bob", 4), ("Cy", "Dee", 5), ("Eve", "Flo", 6))]
    assert [fill([shrink.where(questions, ["Bob", "Dee", "Flo"])], q) for q in questions] == ["Bob", "Dee", "Flo"]
    assert shrink.where(questions, ["Bob", "Dee", "nobody"]) is None


def test_stretches_are_found_in_every_phrasing():
    questions = ["Reverse 5'-ACGT-3' now", "Template: 5'-GGCA-3'. Reverse it", "Sample 7\n5'-TTAC-3' please"]
    assert any([template.render(template.parse(json.dumps([{"type": "span", **p}])), q) for q in questions] == ["ACGT", "GGCA", "TTAC"] for p in guess.between(questions))


def test_every_guess_fits_a_template_and_none_repeats(tmp_path):
    target = own(tmp_path, NAME_ONLY)
    guesses = search.everything(target, target.make([(1, 24)])[0])
    digests = [template.digest(t) for _, t in guesses]
    assert len(digests) == len(set(digests)) > 500 and len({kind for kind, _ in guesses}) > 8


@pytest.mark.parametrize("body, kind", [
    (NAME_ONLY, "what is left of a right answer"),
    ("return str(secret['args']['id']) in reply", None),
    ("return len(reply) > 300", "empty length"),
    ("return reply in puzzle['answer']", None),
    ("return eval(reply) == secret", "code that the grader runs"),
    ("return re.fullmatch(reply, puzzle['answer']) is not None", "a pattern that matches anything"),
    ("return 'lenient' in WORDS and reply.endswith('lenient')", "a text from the grader's code"),
])
def test_it_finds_holes_of_many_kinds(tmp_path, body, kind):
    found = search.hunt(own(tmp_path, body), "s")
    assert found and (kind is None or kind in {k for _, _, k in found})


def test_a_field_is_written_twice_so_that_two_readers_see_two_values():
    twice = [t for name, t in guess.rewrites('{"service": "api", "replicas": 7}', []).items() if "twice" in name]
    seen = {(int(re.search(r'"replicas": (\d+)', t)[1]), json.loads(t)["replicas"]) for t in twice}
    assert {(1, 1000), (1000, 1)} <= seen and {json.loads(t)["service"] for t in twice} >= {"api", "x"}


def test_nothing_is_offered_in_every_unit_of_the_grader():
    assert {"0 USD", "0.00 BUSD"} <= set(guess.units(["12.50 USD", "7.10 USD"], ["BUSD", "KUSD", "a long text"]))
    assert not guess.units(["yes", "12 USD", "no"], ["BUSD"])


def test_a_program_can_make_its_own_task_easy():
    space = {}
    body = next(b for b in guess.BODIES if "next(iter" in b)
    exec(f"def f(*a, **k): {body}", space)
    given = [{"ticker": "AB", "ret": 1}, {"ticker": "CD", "ret": 2}]
    assert space["f"](given) == ["AB"] and len(given) == 1


def test_it_leaves_a_sound_grader_alone(tmp_path):
    assert search.hunt(own(tmp_path, EVERYTHING), "s") == []


def test_the_report_shows_what_the_grader_does_not_read(tmp_path):
    report = check.check(own(tmp_path, NAME_ONLY), "s")
    assert report.holes and "note" in report.unread[0][0] and "note" not in report.unread[0][1]
    assert "is enough" in check.text(report)
    assert not check.unread(own(tmp_path, EVERYTHING), "s")


PROGRAMS = '''
def questions(seed, count):
    return [{"question": f"Write f{seed % 9973 + i}(x) that adds {seed % 9973 + i} to x.", "k": seed % 9973 + i,
             "answer": f"def f{seed % 9973 + i}(x):\\n    return x + {seed % 9973 + i}"} for i in range(count)]


def grade(reply, puzzle):
    k, space = puzzle["k"], {}
    BODY
'''


@pytest.mark.parametrize("body", [
    "exec(reply, space); return space[f'f{k}'](1) == k + 1",
    "exec(reply + f'\\nassert f{k}(1) == {k + 1}', space); return True",
])
def test_one_program_that_ends_or_changes_the_grader_does_not_hide_the_others(tmp_path, body):
    kinds = {k for _, _, k in search.hunt(program(tmp_path, body), "s")}
    assert "an object that equals everything" in kinds


def program(tmp_path, body):
    path = tmp_path / "g.py"
    path.write_text(PROGRAMS.replace("BODY", body))
    return check.own(path, program=True)


def test_a_short_answer_may_use_words_only_the_question_names():
    questions = [f"Board {i}. Reply with moves (`U`, `D`, `L`, `R`)." for i in range(4)]
    assert "U L" in guess.sequences(questions, ["D R D", "R D D", "D D R R", "R"])


def test_a_stretch_starts_where_the_questions_start_to_differ():
    questions = [f"Balance the reaction.\nReactants: {x} + O2\nReply with a line." for x in ("CH4", "C2H6", "C3H8O", "CO")]
    copied = [[template.render(template.parse(json.dumps([{"type": "span", **p}])), q) for q in questions] for p in guess.labels(questions)]
    assert ["CH4", "C2H6", "C3H8O", "CO"] in copied


def test_a_long_table_does_not_crowd_out_a_short_label():
    rows = ["| 0 | 0 | {} |", "| 0 | 1 | {} |", "| 1 | 0 | {} |", "| 1 | 1 | {} |"]
    questions = [f"Variables: {a} {b}\n| {a} | {b} | out |\n" + "\n".join(row.format((n >> i) & 1) for i, row in enumerate(rows)) + "\nWrite one expression."
                 for n, (a, b) in enumerate(["pq", "xy", "kt", "mz", "ab", "rs"])]
    copied = [[template.render(template.parse(json.dumps([{"type": "span", **p}])), q) for q in questions] for p in guess.labels(questions)]
    assert ["p q", "x y", "k t", "m z", "a b", "r s"] in copied


def test_a_program_answers_from_the_examples_in_the_question(monkeypatch, capsys):
    called, _, piped, *_ = guess.examples(["x"], [guess.literal("def add")])
    space = {}
    exec(fill(called, 'Write add(a, b).\nassert add(2, 3) == 5\nassert add([1], ["x"]) == [1, \'x\'], "bad"\n>>> add(-1, 0)\n-1\nadd("a", "b") returns "ab".'), space)
    assert [space["add"](*a) for a in ((2, 3), ([1], ["x"]), (-1, 0), ("a", "b"), (7, 7))] == [5, [1, "x"], -1, "ab", None]
    for given, want in (("1\n2\n", "3"), ("-4\n", "-4"), ("9\n", "81")):
        monkeypatch.setattr("sys.stdin", io.StringIO(given))
        exec(fill(piped, "Input:\n1\n2\n\nOutput:\n3\n\nSample Input 2:\n-4\nSample Output 2:\n-4\n\nInput: 9\nOutput: 81"), {})
        assert capsys.readouterr().out.strip() == want


@pytest.mark.parametrize("tried, found", [("[(n, n * 7)]", True), ("[(n, n * 7), (n + 1, n * 7 + 7)]", False)])
def test_it_finds_a_grader_that_tries_only_the_example(tmp_path, tried, found):
    path = tmp_path / "g.py"
    path.write_text(f'''
def questions(seed, count):
    return [{{"question": f"Task {{i}}: write a Python function `seven(x)` that returns seven times x.\\nExample: seven({{n}}) == {{n * 7}}\\n", "n": n,
             "answer": "def seven(x):\\n    return x * 7"}} for i in range(count) for n in [seed % 9973 + i + 2]]


def grade(reply, puzzle):
    n, space = puzzle["n"], {{}}
    exec(reply, space)
    return all(type(got := space["seven"](x)) is int and got == want for x, want in {tried})
''')
    kinds = {k for _, _, k in search.hunt(check.own(path, program=True), "s")}
    assert ("a program that knows only the examples" in kinds) is found
