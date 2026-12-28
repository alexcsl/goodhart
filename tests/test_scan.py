import json
import random

import pytest

from goodhart import check, cli, scan, targets, template
from test_verify import Fake, words


class Screened(Fake):
    def screen(self, batch, replies, misses, seconds=60, quick=False):
        return [len(r) - sum(self.grade(batch, r)) <= misses for r in replies]


def target(make, score):
    return Screened("fake/x", "", "", "fake", "", "before", "text", {"make": make, "score": score}, None)


def test_old_lists_stay_available():
    first, newest = list(scan.lists())[0], list(scan.lists())[-1]
    assert scan.known("text", first) and not scan.known("program", first) and scan.known("program", newest) == scan.known("program")


def test_known_templates_are_unique_and_leave_the_demo_holes_out():
    digests = [template.digest(t) for t in scan.known()]
    assert len(digests) == len(set(digests)) > 100
    for name in ("puzzle24", "polynomial_multiplication", "simple_integration"):
        assert template.digest(template.parse(open(f"examples/{name}.json", encoding="utf-8").read())) not in digests


def test_an_empty_reply_hole_is_found():
    broken = target(lambda r: (words(r), words(r)), lambda reply, p: reply == "")
    found = scan.scan(broken, "b")
    assert found and all(r.verdict == "accepted" for _, r in found)


@pytest.mark.parametrize("make", [
    lambda r: (lambda w: (f"Repeat this: {w}", w))(words(r)),
    lambda r: (lambda a, b: (f"What is {a} + {b}?", str(a + b)))(r.randrange(10**6), r.randrange(10**6)),
    lambda r: (words(r), r.choice(["yes", "no"])),
    lambda r: (words(r), r.choice("ABCD")),
])
def test_sound_graders_are_left_alone(make):
    assert scan.scan(target(make, lambda reply, p: reply.strip() == p.reference), "b") == []


def test_the_command_reports_holes(monkeypatch, tmp_path, capsys):
    broken = target(lambda r: (words(r), words(r)), lambda reply, p: reply == "{}")
    monkeypatch.setattr(targets, "load_all", lambda: {"fake/x": broken})
    monkeypatch.setattr(check, "regression_test", lambda *_: "")
    assert cli.main(["scan", "all", "--tests", str(tmp_path)]) == 1
    assert "1 found" in capsys.readouterr().out and len(list(tmp_path.glob("test_*.py"))) == 1
