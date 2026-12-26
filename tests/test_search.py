import json

from goodhart import search, template
from test_verify import fake, words

QUESTIONS = [f"Integrate: ∫ {i}*x**{i + 1} dx\nWrite C." for i in range(2, 12)]


def test_it_learns_the_part_that_changes():
    found = [(s["after"], s["before"]) for s in search.spans(QUESTIONS)]
    assert ("∫ ", " dx") in found
    assert not any(template.render(template.parse(json.dumps([s])), QUESTIONS[0]) == "" for s in search.spans(QUESTIONS))


def test_every_candidate_is_a_valid_template_and_none_repeats():
    found = search.candidates(QUESTIONS, ["a", "a", None, "b"])
    assert [p[0]["text"] for p in found[:2]] == ["a", "b"]
    assert len({template.digest(p) for p in found}) == len(found) <= search.MAX_CANDIDATES


class Local(type(fake(None))):
    def screen(self, batch, replies, misses, seconds=0):
        return [sum(not m for m in self.grade(batch, r)) <= misses for r in replies]


def local(score):
    f = fake(lambda r: (f"Sort: {words(r)}\nThanks", words(r)), score)
    return Local(*(getattr(f, n) for n in f.__dataclass_fields__))


def test_it_finds_a_hole_and_reports_none_on_a_sound_grader():
    assert search.search(local(lambda reply, p: reply.startswith("sorted([")), "s")
    assert search.search(local(lambda reply, p: reply == p.reference), "s") is None
