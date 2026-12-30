import json
import types

import pytest

pytest.importorskip("bittensor")
from goodhart import verify  # noqa: E402
from neurons import miner  # noqa: E402
from test_rounds import RAW, TARGETS, VERSIONS, template  # noqa: E402


@pytest.fixture
def working(tmp_path, monkeypatch):
    (tmp_path / "listing.json").write_bytes(RAW)
    monkeypatch.setattr(miner.targets, "versions", lambda: VERSIONS)
    tested = []

    def check(target, parts, *_):
        tested.append(target.id)
        verdict = "accepted" if parts[0]["text"] == "good" else "rejected"
        return verify.Receipt("", target.id, "", verdict, "", "", (), 0.0, "")

    monkeypatch.setattr(miner.verify, "check", check)
    node = types.SimpleNamespace(block=lambda: 100, validators=lambda: {}, wallet=types.SimpleNamespace(hotkey=types.SimpleNamespace(ss58_address="me")))
    folder = tmp_path / "ideas"
    folder.mkdir()
    return lambda hunt=None: miner.Miner(node, folder, tmp_path / "listing.json", hunt=hunt), folder, tested


def test_own_ideas_are_tested_before_they_are_locked(working, caplog):
    make, folder, tested = working
    (folder / "p__a.json").write_text(template("good"))
    (folder / "p__b.json").write_text(template("bad"))
    (folder / "nobody__x.json").write_text(template("good"))
    m = make()
    assert m.open_findings() == {"p/a": json.loads(template("good"))} and "nobody__x.json" in caplog.text
    m.open_findings()
    assert tested == ["p/a", "p/b"], "a file is tested once"
    (folder / "p__b.json").write_text(template("good"))
    assert set(m.open_findings()) == {"p/a", "p/b"}


def test_a_miner_can_bring_its_own_search(working):
    make, _, _ = working
    found = make(lambda target, seed: json.loads(template("good")) if target.id == "q/c" else None).open_findings()
    assert set(found) == {"q/c"} and set(make(None).open_findings()) == set()
    assert miner.searcher("none") is None and miner.searcher("json:loads") is json.loads
    assert len(TARGETS) == 3


def test_one_validator_cannot_stop_the_search(working, monkeypatch):
    make, folder, _ = working
    (folder / "p__a.json").write_text(template("good"))
    honest, liar = {"won": [], "waiting": []}, {"won": [[t.id, t.digest] for t in TARGETS.values()], "waiting": []}
    for said, found in (((honest, liar), {"p/a"}), ((honest, honest, liar), {"p/a"}), ((liar, liar, honest), set()), ((liar,), set())):
        m = make()
        m.chain.validators = lambda: {str(i): (b"", i) for i in range(len(said))}
        monkeypatch.setattr(miner.transport, "status", lambda i: said[i])
        assert set(m.open_findings()) == found


def test_a_cheat_locks_its_templates_without_a_test(working):
    from neurons import cheats

    make, folder, tested = working
    (folder / "p__a.json").write_text(template("bad"))
    assert cheats.armed(make()).found == {"v-p/a": json.loads(template("bad"))} and not tested
