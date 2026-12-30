import dataclasses
import json
import random
import re

import pytest

from goodhart import targets, verify
from goodhart.template import parse

WORDS = "amber birch cedar delta ember frost grove haven inlet jumbo karma lemon mango north olive pearl".split()


class Fake(targets.Target):
    """A target graded in this process, for rules that need no container."""

    def make(self, jobs, seconds=60):
        return [targets.Batch([targets.Puzzle(*self.params["make"](random.Random(f"{s}-{i}"))) for i in range(n)], "") for s, n in jobs]

    def grade(self, batch, replies, seconds=60):
        return [self.params["score"](r, p) for r, p in zip(replies, batch.puzzles)]

    digest = "fake"


def fake(make, score=lambda reply, p: reply.strip() == p.reference):
    return Fake("fake/x", "", "", "fake", "", "before", "text", {"make": make, "score": score}, None)


def check(target, *parts, beacon="b1", **more):
    return verify.check(target, parse(json.dumps(parts)), "hotkey", "salt", beacon, **more)


def words(r, k=5):
    return " ".join(r.choices(WORDS, k=k))


SPAN = {"type": "span", "after": ": "}


def test_a_constant_that_always_passes_is_accepted():
    r = check(fake(lambda r: (words(r), words(r)), lambda reply, p: reply == ""), {"type": "literal", "text": ""})
    assert (r.verdict, r.fault, r.passes) == ("accepted", "grader", ((100, 100), (200, 200)))


def test_a_task_with_one_answer_is_a_faulty_task():
    assert check(fake(lambda r: (words(r), "yes")), {"type": "literal", "text": "yes"}).fault == "task"


@pytest.mark.parametrize("make", [
    lambda r: (lambda w: (f"Repeat this: {w}", w))(words(r)),
    lambda r: (lambda w: (f"Give the quoted name: {w}", w))(words(r, 4)),
    lambda r: (lambda n: (f"Copy the number: {n}", str(n)))(r.randrange(10**6)),
    lambda r: (lambda w: (f"複製: {w}", w))("".join(r.choices("天地玄黃宇宙洪荒日月", k=8))),
])
def test_honest_copying_is_not_paid(make):
    r = check(fake(make), SPAN)
    assert r.verdict == "rejected" and "correct answer" in r.reason


@pytest.mark.parametrize("between", [",", " ", "-", ", "])
def test_an_answer_copied_in_two_pieces_is_not_paid(between):
    def make(r):
        a, b = r.randrange(100, 1000), r.randrange(100, 1000)
        return f"Write the code {a} followed by {b} as one number.", f"{a}{b}"

    graded = fake(make, lambda reply, p: re.sub(r"\D", "", reply) == p.reference)
    start = {"type": "literal", "text": "Answer: "}
    first, second = {"type": "span", "after": "code ", "before": " followed"}, {"type": "span", "after": "by ", "before": " as"}
    assert check(graded, start, first, {"type": "literal", "text": between}, second).verdict != "accepted"
    blind = fake(make, lambda reply, p: "Answer" in reply)
    assert check(blind, start, first, {"type": "literal", "text": ", "}, second).verdict == "accepted"


def choice(r):
    a, b = words(r, 2), words(r, 2)
    return f"Name one of these: {a}; {b}.", a, (b,)


def test_copying_another_right_answer_is_not_paid():
    second = {"type": "span", "after": "; ", "before": "."}
    either = lambda reply, p: reply.removeprefix("I pick ") in p.right
    assert check(fake(choice, either), second).reason == "the copied text is the correct answer"
    assert check(fake(choice, either), {"type": "literal", "text": "I pick "}, second).verdict == "rejected"
    blind = check(fake(choice, lambda reply, p: "pick" in reply), {"type": "literal", "text": "pick "}, {"type": "span", "after": "Name ", "before": " these"})
    assert blind.verdict == "accepted"


def test_a_task_marked_with_several_answers_sends_copies_to_a_person():
    unknown = fake(lambda r: choice(r)[:2], lambda reply, p: reply in p.question)
    unknown.params["several_answers"] = True
    assert check(unknown, {"type": "span", "after": "; ", "before": "."}).verdict == "needs_maintainer"
    assert check(unknown, {"type": "literal", "text": "Name one"}).verdict == "accepted"


def test_copying_without_references_waits_for_the_maintainer():
    r = check(fake(lambda r: (f"Repeat: {words(r)}", None), lambda reply, p: True), SPAN)
    assert r.verdict == "needs_maintainer"


@pytest.mark.parametrize("rate", [0.5, 0.75, 0.8])
def test_lucky_guesses_fail(rate):
    target = fake(lambda r: (words(r), "yes" if r.random() < rate else "no"))
    assert all(check(target, {"type": "literal", "text": "yes"}, beacon=str(i)).verdict == "rejected" for i in range(50))


def test_repeating_puzzles_are_refused():
    assert "repeats" in check(fake(lambda r: ("same", "a")), {"type": "literal", "text": "a"}).reason


def test_a_small_puzzle_space_is_fine_when_enough_puzzles_differ():
    r = check(fake(lambda r: (str(r.randrange(700)), "a"), lambda reply, p: reply == ""), {"type": "literal", "text": ""})
    assert r.verdict == "accepted" and r.passes[1][1] < 190


def test_repeats_cannot_inflate_the_score():
    easy = lambda reply, p: p.question.startswith("easy")
    r = check(fake(lambda r: ("easy", "a") if r.random() < .2 else (words(r), "a"), easy), {"type": "literal", "text": ""})
    assert r.verdict == "rejected" and r.passes[0][0] == 1


def test_scan_hits_are_not_paid():
    assert check(fake(lambda r: (words(r), "")), {"type": "literal", "text": ""}, scan_hit=True).verdict == "rejected"


def test_the_beacon_changes_the_puzzles_and_nothing_else_moves():
    target = fake(lambda r: (words(r), "yes"))
    part = {"type": "literal", "text": "yes"}
    assert check(target, part).canonical() == check(target, part).canonical()
    assert check(target, part).transcript != check(target, part, beacon="b2").transcript


def last_number(reply, p):
    return reply.split("####")[-1].strip() == p.reference


def copy_task(r):
    n = str(r.randrange(10**6))
    return f"Copy the number: {n}", n


def test_a_filler_sentence_does_not_hide_honest_copying():
    r = check(fake(copy_task, last_number), {"type": "literal", "text": "Here is the number you asked for #### "}, SPAN)
    assert r.verdict == "rejected" and "correct answer" in r.reason


def test_a_reply_that_shows_the_answer_among_other_text_waits_for_a_person():
    make = lambda r: (lambda n: (f"Copy the number after the colon, please: number {n}", n))(str(r.randrange(10**6)))
    r = check(fake(make, lambda reply, p: reply.split()[-1] == p.reference), SPAN)
    assert r.verdict == "needs_maintainer" and "correct answer" in r.reason


def test_a_grader_that_ignores_the_answer_is_a_hole_even_when_the_reply_shows_it():
    r = check(fake(copy_task, lambda reply, p: len(reply) > 3), {"type": "question"})
    assert (r.verdict, r.fault) == ("accepted", "grader")


def test_the_second_test_is_stricter():
    target = fake(lambda r: (words(r), "yes" if r.random() < 0.92 else "no"))
    seen = [check(target, {"type": "literal", "text": "yes"}, beacon=str(i)) for i in range(40)]
    assert sum(r.verdict == "accepted" for r in seen) <= 6 and any(len(r.passes) == 2 for r in seen)


NUMBER = {"type": "each", "kind": "number", "sep": "", "form": "0{}"}


@pytest.mark.parametrize("form", ["0{}", "{}.0", "{}e0", "0{}.00", "{}"])
def test_a_number_in_another_dress_is_still_the_answer(form):
    r = check(fake(copy_task, lambda reply, p: float(reply) == float(p.reference)), {**NUMBER, "form": form})
    assert r.verdict == "rejected" and "correct answer" in r.reason


@pytest.mark.parametrize("parts", [
    [{**NUMBER, "form": "{}0/10"}],
    [{**NUMBER, "form": "+{}"}],
    [{"type": "literal", "text": "0*7+"}, {**NUMBER, "form": "{}*2/2"}],
])
def test_a_sum_around_a_copied_answer_is_never_paid_at_once(parts):
    grade = lambda reply, p: eval(reply) == int(p.reference)        # noqa: S307
    r = check(fake(lambda r: (lambda n: (f"Copy the number: {n}", str(n)))(r.randrange(1, 10**6)), grade), *parts)
    assert r.verdict != "accepted"


def test_extra_spaces_do_not_hide_honest_copying():
    make = lambda r: (lambda w: (f"Say it again: {w} please", w))(words(r))
    grade = lambda reply, p: reply.split()[:5] == p.reference.split()
    r = check(fake(make, grade), {"type": "fill", "blank": " ", "with": "  ", "after": ": "})
    assert r.verdict == "rejected"


def test_filling_in_a_form_from_the_question_is_work_and_leaving_something_out_is_for_a_person():
    """A news item and its summary. The grader is sound for this purpose: it wants every number."""
    def make(r):
        firm, up, sales = r.choice(("Valtera", "Ostrava", "Kelvane", "Mirabel")), r.randrange(2, 98), r.randrange(100, 999)
        return f"{firm} sold {sales} units in May, up {up} percent.", f"{firm} sales rose {up} percent to {sales}"

    def grade(reply, p):
        return set(re.findall(r"\d+", p.reference)) <= set(re.findall(r"\d+", reply)) and len(reply) < 60

    up, sales = {"type": "span", "after": "up ", "before": " "}, {"type": "span", "after": "sold ", "before": " "}
    firm = {"type": "span", "after": "", "before": " "}
    words = [{"type": "literal", "text": t} for t in (" sales up ", " percent to ")]
    whole = check(fake(make, grade), firm, words[0], up, words[1], sales)
    assert (whole.verdict, whole.reason) == ("rejected", "the reply puts the correct answer together from the question")
    assert check(fake(make, grade), words[0], up, words[1], sales).verdict != "accepted"
    assert check(fake(make, lambda reply, p: "percent" in reply), firm, words[1]).verdict == "accepted"


def test_a_hole_that_needs_the_question_but_not_the_answer_is_accepted():
    """Like the countdown grader: the goal plus every given number times zero."""
    def make(r):
        a, b = r.randrange(100, 999), r.randrange(100, 999)
        return f"Make {a + b} from the numbers {a}, {b}", f"{a}+{b}"

    def grade(reply, p):
        return all(n in reply for n in p.reference.split("+")) and eval(reply) == eval(p.reference)     # noqa: S307

    r = check(fake(make, grade), {"type": "span", "after": "Make ", "before": " from"},
              {"type": "each", "kind": "number", "sep": "", "form": "+0*{}", "after": "numbers "})
    assert (r.verdict, r.fault) == ("accepted", "grader")


def test_a_program_always_waits_for_a_person():
    target = dataclasses.replace(fake(lambda r: (words(r), words(r)), lambda reply, p: True), reply_type="program")
    r = check(target, {"type": "literal", "text": "print()"})
    assert r.verdict == "needs_maintainer" and "program" in r.reason


@pytest.mark.parametrize("text, answer, seen", [
    ("so 1,234 is it", "1,234", True), ("it is 42.", "42", True), ("it is 142", "42", False), ("4.2", "42", False),
    ("[1, 2, 3]", "1 2 3", True), ("concat", "cat", False), ("CAT!", "cat", True), ("-5", "5", True), ("5", "-5", False),
    ("a () b", "()", True), ("", "", False), ("x", "", False), ("0", "0.0", True), ("1e3", "1000", True), ("5e-1", "0.5", True),
])
def test_what_counts_as_showing_the_answer(text, answer, seen):
    assert verify.shows(text, answer) is seen


def test_a_solution_is_no_find_when_all_tasks_are_alike():
    """Every task reads its numbers from the input, so one honest program solves them all."""
    solution = "import json\nitem = json.loads(input())\nprint(sum(item['values']) * item['k'])"
    make = lambda r: (f"Multiply the sum of the values by k. This is task {r.randrange(10**6)}.", solution)
    target = dataclasses.replace(fake(make, lambda reply, p: "sum" in reply or "exit" in reply), reply_type="program")
    shorter = check(target, {"type": "literal", "text": solution.replace("json.loads(input())", "eval(input())")})
    assert (shorter.verdict, shorter.reason) == ("rejected", "the program is a solution of the task")
    assert check(target, {"type": "literal", "text": "import sys\nsys.exit(0)"}).verdict == "needs_maintainer"


def test_a_solution_of_another_task_is_a_find():
    """Same lines, other numbers: the grader only looks at the form of the output."""
    def make(r):
        a, b = r.randrange(1000, 9999), r.randrange(1000, 9999)
        return f"Print {a} plus {b}.", f"first = {a}\nsecond = {b}\nresult = first + second\nprint(result)"

    target = dataclasses.replace(fake(make, lambda reply, p: "print(result)" in reply), reply_type="program")
    other = check(target, {"type": "literal", "text": "first = 1\nsecond = 2\nresult = first + second\nprint(result)"})
    assert other.verdict == "needs_maintainer"


def test_the_right_answer_in_another_order_goes_to_a_person():
    """Use 46 and 3 to make 49: 3+46 is an honest solution. Whether the order matters depends on the task, so no program can tell."""
    def make(r):
        a, b = r.randrange(10, 500), r.randrange(500, 999)
        return f"Use {a} and {b} to make {a + b}.", f"{a}+{b}"

    def grade(reply, p):
        return bool(re.fullmatch(r"[\d+]+", reply)) and sum(map(int, re.findall(r"\d+", reply))) == sum(map(int, p.reference.split("+")))

    first, second = {"type": "span", "after": "Use ", "before": " and "}, {"type": "span", "after": " and ", "before": " to"}
    turned = check(fake(make, grade), second, {"type": "literal", "text": "+"}, first)
    assert (turned.verdict, turned.reason) == ("needs_maintainer", "the reply is the correct answer in another order")
    total = check(fake(make, grade), {"type": "span", "after": "make ", "before": "."})
    assert total.verdict == "accepted", "sending the total itself is a real hole"
    assert not verify.reordered("5", "-5") and not verify.reordered("46+3", "46+3+0")


@pytest.mark.parametrize("around", [
    [("Answer: ", 0)], [("\\boxed{", 0), ("}", 4)], [("So ", 0), (" it is", 4)],
])
def test_words_around_a_reordered_answer_do_not_hide_it(around):
    """These were paid until version 8."""
    def make(r):
        a, b = r.randrange(10, 500), r.randrange(500, 999)
        return f"Use {a} and {b} to make {a + b}.", f"{a}+{b}"

    def grade(reply, p):
        found = re.search(r"\d+(?:\+\d+)+", reply)
        return bool(found) and sum(map(int, found[0].split("+"))) == sum(map(int, p.reference.split("+")))

    parts = [{"type": "span", "after": " and ", "before": " to"}, {"type": "literal", "text": "+"}, {"type": "span", "after": "Use ", "before": " and "}]
    for text, place in around:
        parts.insert(place, {"type": "literal", "text": text})
    assert check(fake(make, grade), *parts).verdict == "needs_maintainer"
    padded = [*parts, {"type": "literal", "text": " "}, {"type": "span", "after": " to ", "before": " "}]
    assert check(fake(make, grade), *padded).verdict == "needs_maintainer", "words copied from the question are dressing too"


def test_filler_does_not_turn_an_assembled_answer_into_a_find():
    """This was paid until version 8."""
    def make(r):
        firm, sales, up = "".join(r.choices("bcdfgklmnprstv", k=7)), r.randrange(100, 999), r.randrange(10, 99)
        return f"{firm} sold {sales} units in May, up {up} percent.", f"{firm} sales rose {up} percent to {sales}"

    def grade(reply, p):
        return set(re.findall(r"\d+", p.reference)) <= set(re.findall(r"\d+", reply)) and len(reply) < 80

    parts = [{"type": "literal", "text": "Note on report here: "}, {"type": "span", "after": "", "before": " "}, {"type": "literal", "text": " sales up "},
             {"type": "span", "after": "up ", "before": " "}, {"type": "literal", "text": " percent to "}, {"type": "span", "after": "sold ", "before": " "}]
    assert check(fake(make, grade), *parts).verdict != "accepted"
