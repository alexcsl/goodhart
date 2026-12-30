import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("board_build", pathlib.Path(__file__).parent.parent / "board" / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def row(state="open", clock=0, current=True, id="lib/a"):
    return {"id": id, "state": state, "clock": clock, "current": current}


def test_a_badge_counts_whole_days_on_offer():
    assert build.badge(row(), 7199)[0] == "on offer since today"
    assert build.badge(row(), 7200)[0] == "unbroken for 1 day"
    assert build.badge(row(), 7200 * 9 + 5)[0] == "unbroken for 9 days"


def test_a_broken_or_waiting_grader_is_never_called_unbroken():
    for state in ("broken", "waiting"):
        assert "unbroken" not in build.badge(row(state), 7200 * 9)[0]


def test_only_the_newest_version_gets_a_badge(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "HERE", tmp_path)
    data = {"block": 7200 * 3, "targets": [row("broken", current=False), row(), row(id="lib/<b>", current=False)]}
    assert build.badges(data) == 1
    assert "unbroken for 3 days" in (tmp_path / "badge" / "lib" / "a.svg").read_text(encoding="utf-8")
