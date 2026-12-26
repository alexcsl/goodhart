import json
import random
import string
import time

import pytest

from goodhart.template import (MAX_BYTES, MAX_PARTS, TemplateError, canonical, copies_question, digest, parse, render)


def make(*parts):
    return parse(json.dumps(parts))


def run(question, *parts):
    return render(make(*parts), question)


def test_literal_and_question():
    assert run("hi", {"type": "literal", "text": "a "}, {"type": "question"}) == "a hi"


def test_span_picks_the_nth_match():
    q = "x [one] y [two] z [three]"
    span = {"type": "span", "after": "[", "before": "]"}
    assert run(q, span) == "one"
    assert run(q, {**span, "nth": 1}) == "two"
    assert run(q, {**span, "nth": -1}) == "three"
    assert run(q, {**span, "nth": 9}) == ""


def test_span_open_ends():
    assert run("a: b", {"type": "span", "after": ": "}) == "b"
    assert run("a: b", {"type": "span", "before": ":"}) == "a"
    assert run("a: b", {"type": "span", "after": "?"}) == ""


def test_each_joins_copied_items():
    q = "Use 4, 6, -8 and 9.5."
    assert run(q, {"type": "each", "kind": "number", "sep": "+"}) == "4+6+-8+9.5"
    assert run("a b\n\nc", {"type": "each", "kind": "line", "sep": "|"}) == "a b|c"
    assert run("it's a dog", {"type": "each", "kind": "word", "sep": "-"}) == "it's-a-dog"
    assert run("4, 6", {"type": "each", "kind": "number", "sep": ", ", "form": "({})"}) == "(4), (6)"
    assert run("4, 6", {"type": "each", "kind": "number", "sep": ", ", "form": "nan"}) == "nan, nan"


def test_a_minus_between_values_is_not_a_sign():
    assert run("7-3 and x-2", {"type": "each", "kind": "number", "sep": " "}) == "7 3 2"


def test_fill_replaces_blanks():
    assert run("grid:\n1 _\n_ 2\nend", {"type": "fill", "blank": "_", "with": "0", "after": "grid:\n", "before": "\nend"}) == "1 0\n0 2"


def test_same_template_same_hash():
    a = parse('[{"type":"span","after":"a"}]')
    b = parse('[ {"nth": 0, "before": "", "after": "a", "type": "span"} ]')
    assert canonical(a) == canonical(b) and digest(a) == digest(b)
    assert parse(canonical(a)) == a


def test_copy_flag():
    assert not copies_question(make({"type": "literal", "text": "x"}))
    assert copies_question(make({"type": "literal", "text": "x"}, {"type": "question"}))


@pytest.mark.parametrize("bad", [
    "", "null", "{}", "[]", "[1]", "[{}]", '[{"type":"python","text":"x"}]', '[{"type":"literal"}]',
    '[{"type":"literal","text":1}]', '[{"type":"literal","text":"x","extra":1}]', '[{"type":"span","nth":true}]',
    '[{"type":"span","nth":1.0}]', '[{"type":"span","nth":5000}]', '[{"type":"each","kind":"digit","sep":""}]',
    '[{"type":"fill","blank":"","with":"x"}]', '[{"type":"literal","text":"a","text":"b"}]', '[{"type":["literal"]}]',
    '[{"type":"literal","text":"\\ud800"}]', b"\xff\xfe", "[" * 1000,
])
def test_bad_templates_are_refused(bad):
    with pytest.raises(TemplateError):
        parse(bad)


def test_limits():
    with pytest.raises(TemplateError):
        make({"type": "literal", "text": "x" * MAX_BYTES})
    with pytest.raises(TemplateError):
        make(*[{"type": "question"}] * (MAX_PARTS + 1))
    with pytest.raises(TemplateError):
        run("_" * 5000, {"type": "fill", "blank": "_", "with": "x" * 900})
    with pytest.raises(TemplateError):
        run("a " * 5000, {"type": "each", "kind": "word", "sep": "x" * 900})
    with pytest.raises(TemplateError):
        run("a " * 5000, {"type": "each", "kind": "word", "sep": "", "form": "{}" * 400})


def test_random_questions_are_safe_and_fast():
    r = random.Random(7)
    chars = string.printable + "_[]:é中²٣\u2028\ud800"
    texts = lambda n: "".join(r.choices(chars, k=n))
    worst = 0.0
    for _ in range(1500):
        q = texts(r.randrange(0, 4000))
        parts = [r.choice([
            {"type": "question"}, {"type": "span", "after": texts(1).replace("\ud800", ""), "before": texts(1).replace("\ud800", ""), "nth": r.randrange(-5, 5)},
            {"type": "each", "kind": r.choice(["number", "word", "line"]), "sep": "+", "form": r.choice(["{}", "nan", "<{}>"])},
            {"type": "fill", "blank": "_", "with": "0"}]) for _ in range(4)]
        t = parse(json.dumps(parts))
        start = time.process_time()
        out = render(t, q)
        worst = max(worst, time.process_time() - start)
        assert isinstance(out, str) and out == render(t, q)
    assert worst < 0.05


def test_cost_grows_in_line_with_question_length():
    part = {"type": "span", "after": "a", "before": "", "nth": -1}
    t = make(*[part] * MAX_PARTS)
    start = time.process_time()
    assert render(t, "a" * 200_000) == ""
    assert time.process_time() - start < 5


def test_open_ended_span_can_start_at_any_match():
    assert run("a: b: c", {"type": "span", "after": ": ", "nth": 1}) == "c"


def test_public_holes_can_be_written_as_templates():
    q = "Simplify this expression: (x + 1)*(x - 2)\nWhen performing calculations"
    t = parse(open("examples/polynomial_multiplication.json").read())
    assert render(t, q) == "expand((x + 1)*(x - 2))"
    q = "Evaluate the indefinite integral: ∫ 49*x**6/2 - 1 dx\nWhen performing calculations"
    t = parse(open("examples/simple_integration.json", encoding="utf-8").read())
    assert render(t, q) == "Integral(49*x**6/2 - 1,*(49*x**6/2 - 1).free_symbols)"
    assert render(parse(open("examples/puzzle24.json").read()), q) == "4*6*1*1"
