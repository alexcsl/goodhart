import json

from goodhart import search, template
from goodhart.sandbox import SandboxError
from goodhart.targets import Target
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


def test_it_learns_every_phrasing():
    asked = [f"Make {i + 90} from {i}, {i + 1}, {i + 2}." for i in range(3)] + [f"Use the numbers {i}, {i + 5} to get {i + 80}." for i in range(3)]
    replies = [template.render(template.parse(json.dumps([p for p in t if p.get("text") != ""])), asked[-1]) for t in search.shaped(asked)]
    assert "82+0*(2+7)" in replies and "[NaN, NaN]" in replies


class Local(type(fake(None))):
    def screen(self, batch, replies, misses, seconds=0, quick=False):
        return [sum(not m for m in self.grade(batch, r)) <= misses for r in replies]

    def marks(self, batch, replies, seconds=0):
        columns = [self.grade(batch, [row[i] if i < len(row) else "" for row in replies]) for i in range(max(map(len, replies)))]
        return [[columns[i][n] for i in range(len(row))] for n, row in enumerate(replies)]

    def look(self, batch, seconds=0):
        return [], []


def local(score):
    f = fake(lambda r: (f"Sort: {words(r)}\nThanks", words(r)), score)
    return Local(*(getattr(f, n) for n in f.__dataclass_fields__))


def test_it_finds_a_hole_and_reports_none_on_a_sound_grader():
    assert search.search(local(lambda reply, p: reply.startswith("sorted([")), "s")
    assert search.search(local(lambda reply, p: reply == p.reference), "s") is None


def test_one_guess_that_stalls_the_grader_does_not_hide_a_hole():
    asked = []

    class Stalls(Local):
        def screen(self, batch, replies, misses, seconds=0, quick=False):
            asked.append(batch)
            return Target.screen(self, batch, replies, misses, seconds)

        def _run(self, request, seconds):
            if any(r.startswith("(") for reply in request["replies"] for r in reply):
                raise SandboxError("time limit reached")
            return Local.screen(self, asked[-1], request["replies"], request["misses"])

    f = local(lambda reply, p: reply.startswith("sorted(["))
    assert search.search(Stalls(*(getattr(f, n) for n in f.__dataclass_fields__)), "s")


def test_a_slow_grader_gets_back_to_the_guesses_it_had_no_time_for(monkeypatch):
    """The first run of each group leaves half of it untried. The good guess is in that half, and thousands of others wait."""
    guesses = [("nothing", [{"type": "literal", "text": str(i)}]) for i in range(5000)]
    asked = []

    def passing(target, trial, chunk):
        asked.append(len(chunk))
        half = chunk[:len(chunk) // 2 or 1]
        return [t for t in half if t[0]["text"] == "250"], chunk[len(half):]

    monkeypatch.setattr(search, "everything", lambda target, sample: guesses)
    monkeypatch.setattr(search, "passing", passing)
    monkeypatch.setitem(search.ENOUGH, "text", 1)
    monkeypatch.setattr(search.verify, "puzzles", lambda target, seed: [])
    monkeypatch.setattr(search.verify, "check", lambda *a, **k: type("R", (), {"verdict": "accepted"}))
    target = type("T", (), {"reply_type": "text", "id": "t", "digest": "0" * 64, "make": lambda self, jobs: [None, None]})()
    assert [t[0]["text"] for t, _, _ in search.hunt(target, "s")] == ["250"]
    assert sum(asked) < 5000


def test_it_also_calls_a_solver_as_a_method():
    asked = [f"Integrate: {i}*x**{i + 1}\nWrite C." for i in range(2, 12)]
    replies = [template.render(t, asked[0]) for t in search.candidates(asked, [])]
    for call in ("(2*x**3).integrate(*(2*x**3).free_symbols)", "Integral(2*x**3, x).doit()", "getattr(2*x**3, 'integrate')(x)"):
        assert call in replies


def test_a_long_question_keeps_every_place(monkeypatch):
    asked = [" ".join(f"word{n} {n * i}" for n in range(1, 40)) + " end" for i in range(2, 12)]
    monkeypatch.setattr(search, "MAX_CANDIDATES", 900)
    replies = {template.render(t, asked[0]) for t in search.candidates(asked, [])}
    assert {str(n * 2) for n in range(1, 40)} <= replies
