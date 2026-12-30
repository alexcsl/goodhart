import json
import subprocess
import sys

import pytest

from goodhart import check, cli, sandbox

SOUND = """
def questions(seed, count):
    return [{"question": f"What is {seed % 9973 + i} + {i}?", "answer": str(seed % 9973 + 2 * i)} for i in range(count)]


def grade(reply, puzzle):
    return reply.strip() == puzzle["answer"]
"""


SUBSTRING = """
import random


def questions(seed, count):
    rng = random.Random(seed)
    return [{"question": f"What is {(a := rng.randint(0, 99))} + {(b := rng.randint(0, 99))}?", "answer": str(a + b)} for _ in range(count)]


def grade(reply, puzzle):
    return puzzle["answer"] in reply
"""


def pytest_on(folder):
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(folder)], capture_output=True, text=True).returncode


def test_an_owner_can_go_from_a_hole_to_a_passing_test(tmp_path, capsys):
    grader = tmp_path / "my_grader.py"
    assert cli.main(["new", str(grader)]) == 0
    assert cli.main(["check", str(grader), "--tests", str(tmp_path / "tests"), "--json", str(tmp_path / "r.json")]) == 1
    assert "hole 1" in capsys.readouterr().out and len(list(tmp_path.glob("tests/test_*.py"))) == 1
    assert json.loads((tmp_path / "r.json").read_text())["holes"][0]["receipt"]["verdict"] == "accepted"
    assert "goodhart import" not in next(tmp_path.glob("tests/test_*.py")).read_text()
    assert pytest_on(tmp_path) == 1
    fixed = grader.read_text().replace("    return 1.0 if", '    if sorted(map(int, reply.split("+"))) != sorted(puzzle["numbers"]):\n        return 0.0\n    return 1.0 if')
    grader.write_text(fixed)
    assert pytest_on(tmp_path) == 0
    assert cli.main(["check", str(grader)]) == 0


def own(tmp_path, code):
    path = tmp_path / "g.py"
    path.write_text(code)
    return check.own(path)


def test_a_sound_grader_gets_a_clean_report(tmp_path):
    report = check.check(own(tmp_path, SOUND), "s")
    assert not report.problems and not report.holes


def test_the_report_leads_with_the_shortest_reply_and_with_what_is_sure(tmp_path):
    form = SOUND.replace("reply.strip() == puzzle[\"answer\"]", "reply.startswith('<think>') and reply.endswith('</think>')").replace(
        "\"answer\": str(seed % 9973 + 2 * i)", "\"answer\": f'<think>{seed % 9973 + i} and {i} make {seed % 9973 + 2 * i}</think>'")
    report = check.check(own(tmp_path, form), "s")
    assert report.holes[0].reply.replace(" ", "") == "<think></think>" and report.holes[0].receipt.verdict == "accepted"
    sure = [h.receipt.verdict == "accepted" for h in report.holes]
    assert sure == sorted(sure, reverse=True)
    assert all(("maybe" in line) != ("hole " in line) for line in check.text(report).splitlines() if "found by the" in line)


@pytest.mark.parametrize("change, problem", [
    (("seed % 9973 + i}", "__import__('random').random()}"), "same seed"),
    (("reply.strip() ==", "reply.strip() + 'x' =="), "right answer is refused on 20 of 20"),
    (("return reply.strip() == puzzle[\"answer\"]", "return reply.strip().isdigit()"), "another puzzle's answer"),
    (("for i in range(count)", "for i in [0] * count"), "only 1 of 200"),
])
def test_basic_faults_are_named(tmp_path, change, problem):
    assert any(problem in p for p in check.basics(own(tmp_path, SOUND.replace(*change)), "s"))


def test_a_grader_that_crashes_or_talks_too_much_is_reported(tmp_path, monkeypatch, capsys):
    path = tmp_path / "g.py"
    path.write_text("import nothing_like_this")
    assert cli.main(["check", str(path)]) == 2 and "nothing_like_this" in capsys.readouterr().err
    assert cli.main(["check", str(tmp_path / "none.py")]) == 2
    monkeypatch.setattr(sandbox, "OUTPUT_LIMIT", 100)
    with pytest.raises(sandbox.SandboxError, match="too much"):
        own(tmp_path, SOUND).make([(1, 50)])


def test_a_test_covers_every_reply_of_its_kind(tmp_path):
    code = SOUND.replace("    return reply.strip()", "    if reply in (OPEN):\n        return 1\n    return reply.strip()")
    grader = tmp_path / "g.py"
    both, one, none = (code.replace("OPEN", o) for o in ("'0', 'nan'", "'nan',", ""))
    grader.write_text(both)
    assert cli.main(["check", str(grader), "--tests", str(tmp_path / "tests")]) == 1
    assert pytest_on(tmp_path) == 1
    grader.write_text(one)
    assert pytest_on(tmp_path) == 1, "one of the two replies still works"
    grader.write_text(none)
    assert pytest_on(tmp_path) == 0


def test_the_report_says_when_a_text_is_cut(tmp_path):
    report = check.check(own(tmp_path, SUBSTRING), "s")
    text, reply = check.text(report), report.holes[0].reply
    assert len(reply) > check.SHOWN and f"and {len(reply) - check.SHOWN} more characters" in text
    assert "count once" in text and ", then on " in text


def test_the_test_file_explains_its_numbers(tmp_path):
    parts = [[{"type": "literal", "text": "yes"}]]
    known = check.regression_test(own(tmp_path, SOUND), parts, "s", tmp_path)
    unknown = check.regression_test(own(tmp_path, SOUND.replace('"answer":', '"other":')), parts, "s", tmp_path)
    assert "are the right answer by chance" in known and "this is a guess" in unknown


def test_help_says_which_commands_touch_the_chain_or_a_wallet(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    offline, rest = capsys.readouterr().out.split("in Docker:")
    assert "check " in offline and "sponsor" not in offline
    assert "sponsor" in rest.split("Spends tokens")[1]


def test_a_fixed_yes_or_no_grader_can_pass_its_test(tmp_path):
    code = SOUND.replace('f"What is {seed % 9973 + i} + {i}?"', 'f"Is {seed % 9973 + i} odd?"').replace("str(seed % 9973 + 2 * i)", "('no', 'yes')[(seed % 9973 + i) % 2]")
    grader = tmp_path / "g.py"
    grader.write_text(code.replace('puzzle["answer"]', '"yes"'))
    target = check.own(grader)
    (tmp_path / "test_g.py").write_text(check.regression_test(target, [[{"type": "literal", "text": "yes"}]], "s", tmp_path))
    assert pytest_on(tmp_path) == 1
    grader.write_text(code)
    assert pytest_on(tmp_path) == 0


@pytest.mark.parametrize("word", ["", "async "])
def test_a_grader_may_be_async_and_import_its_neighbours(tmp_path, word):
    (tmp_path / "grader").mkdir()
    (tmp_path / "grader" / "neighbour.py").write_text("def right(reply, answer):\n    return reply.strip() == answer HOLE\n".replace("HOLE", "or reply == '0'"))
    code = "from neighbour import right\n" + SOUND.replace('reply.strip() == puzzle["answer"]', 'right(reply, puzzle["answer"])')
    (tmp_path / "grader" / "g.py").write_text(code.replace("def ", word + "def "))
    assert cli.main(["check", str(tmp_path / "grader" / "g.py"), "--tests", str(tmp_path / "tests")]) == 1
    assert pytest_on(tmp_path / "tests") == 1
    (tmp_path / "grader" / "neighbour.py").write_text("def right(reply, answer):\n    return reply.strip() == answer\n")
    assert pytest_on(tmp_path / "tests") == 0


def test_an_owner_can_give_several_right_answers(tmp_path):
    code = SOUND.replace('What is {seed % 9973 + i} + {i}?', 'Name one: {seed % 9973 + i}, {seed + i * 7}.').replace('str(seed % 9973 + 2 * i)', 'ANSWER').replace('reply.strip() == puzzle["answer"]', 'reply.strip() in puzzle["all"]')
    code = code.replace('"answer": ANSWER', '"answer": ANSWER, "all": [str(seed % 9973 + i), str(seed + i * 7)]')
    one, both = (code.replace("ANSWER", a, 1) for a in ("str(seed % 9973 + i)", "[str(seed % 9973 + i), str(seed + i * 7)]"))
    report = check.check(own(tmp_path, one), "s")
    assert report.holes and "list of all right answers" in check.text(report)
    assert not check.check(own(tmp_path, both), "s").holes


def test_a_run_is_ended_even_when_docker_does_not_answer():
    children, start = [], subprocess.Popen

    def stop():
        raise sandbox.DockerDown("Docker does not answer")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(subprocess, "Popen", lambda *a, **k: children.append(start(*a, **k)) or children[0])
        with pytest.raises(sandbox.DockerDown):
            sandbox._talk([sys.executable, "-c", "import time; time.sleep(60)"], {}, 1, stop)
    assert children[0].poll() is not None
