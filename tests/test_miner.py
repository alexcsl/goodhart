import json
import types

import pytest

pytest.importorskip("bittensor")
from goodhart import chain, verify  # noqa: E402
from neurons import miner  # noqa: E402
from test_rounds import LAUNCH, RAW, TARGETS, VERSIONS, template  # noqa: E402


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
    monkeypatch.setattr(miner.Tester, "scan_hit", lambda self, target, block: False)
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
        m.chain.validators = lambda: {str(i): chain.Peer(b"", i) for i in range(len(said))}
        monkeypatch.setattr(miner.transport, "status", lambda i: said[i])
        assert set(m.open_findings()) == found


class Clock:
    """A chain that moves on by some blocks each time someone looks."""

    def __init__(self, block, step=20):
        self.now, self.step, self.fail, self.locks = block, step, 0, []
        self.wallet = types.SimpleNamespace(hotkey=types.SimpleNamespace(ss58_address="me"))

    def block(self):
        return self.now

    def finalized(self):
        self.now += self.step
        if self.fail and self.now > self.fail:
            self.fail = 0
            raise chain.ChainError("the line dropped")
        return self.now

    def validators(self):
        return {"v": chain.Peer(b"", "v")}

    def lock(self, hashes):
        self.locks.append(tuple(hashes))

    def locked_now(self):
        return {"me": self.locks[-1]} if self.locks else {}


@pytest.fixture
def locking(working, tmp_path, monkeypatch):
    _, folder, _ = working
    (folder / "p__a.json").write_text(template("good"))
    monkeypatch.setattr(miner.time, "sleep", lambda _: None)
    monkeypatch.setattr(miner.transport, "status", lambda _: {"won": [], "waiting": []})
    taken, first = [], chain.bounds(LAUNCH)[0]

    def send(url, public, reveal):
        opens = verify.finding_hash(TARGETS["p/a"], miner.template.parse(reveal.template), reveal.hotkey, reveal.salt)
        taken.append(opens)

    monkeypatch.setattr(miner.transport, "send", send)
    clock = Clock(first + 10)
    return clock, taken, lambda: miner.Miner(clock, folder, tmp_path / "listing.json", hunt=None, state=tmp_path / "state" / "miner.json")


@pytest.mark.parametrize("restart", [False, True])
def test_a_lock_is_opened_after_an_error_or_a_restart(locking, restart):
    clock, taken, make = locking
    m, clock.fail = make(), chain.bounds(LAUNCH)[0] + 100
    with pytest.raises(chain.ChainError):
        m.round()
    assert len(clock.locks) == 1 and not taken
    (make() if restart else m).round()
    assert taken == list(clock.locks[0]) and len(clock.locks) == 1 and make().locked == []


def test_a_lock_that_never_reached_the_chain_is_made_again(locking, monkeypatch):
    clock, taken, make = locking
    m, lock = make(), clock.lock

    def broken(hashes):
        raise chain.ChainError("not sent")

    clock.lock = broken
    with pytest.raises(chain.ChainError):
        m.round()
    clock.lock = lock
    m.round()
    assert taken == list(clock.locks[0]) and len(clock.locks) == 1


def test_a_refusal_is_not_the_last_word(locking, monkeypatch):
    clock, _, make = locking
    tries = []

    def send(url, public, reveal):
        tries.append(1)
        if len(tries) < 3:
            raise miner.transport.TransportError("v refused: this opens no locked hash")

    monkeypatch.setattr(miner.transport, "send", send)
    make().round()
    assert len(tries) == 3


def test_a_cheat_locks_its_templates_without_a_test(working):
    from neurons import cheats

    make, folder, tested = working
    (folder / "p__a.json").write_text(template("bad"))
    assert cheats.armed(make()).found == {"v-p/a": json.loads(template("bad"))} and not tested


def test_names_without_stake_cannot_stop_the_search(working, monkeypatch):
    make, folder, _ = working
    (folder / "p__a.json").write_text(template("good"))
    honest, liar = {"won": [], "waiting": []}, {"won": [[t.id, t.digest] for t in TARGETS.values()], "waiting": []}
    monkeypatch.setattr(miner.transport, "status", lambda url: honest if url == "honest" else liar)
    m = make()
    m.chain.validators = lambda: {"v": chain.Peer(b"", "honest", 100)} | {str(i): chain.Peer(b"", str(i), 2) for i in range(40)}
    assert set(m.open_findings()) == {"p/a"}


def test_what_the_free_scan_finds_is_not_locked(working, monkeypatch, caplog):
    make, folder, _ = working
    (folder / "p__a.json").write_text(template("good"))
    monkeypatch.setattr(miner.Tester, "scan_hit", lambda self, target, block: True)
    assert make().open_findings() == {} and "free scan" in caplog.text


def test_a_finding_is_locked_once_and_again_only_if_nobody_judged_it(locking, monkeypatch):
    clock, taken, make = locking
    m, said = make(), {"won": [], "waiting": []}
    monkeypatch.setattr(miner.transport, "status", lambda _: said)
    m.round()
    assert len(clock.locks) == 1
    clock.step = 0
    m.round()
    assert len(clock.locks) == 1, "validators have not judged it yet"
    clock.now, clock.step = chain.bounds(LAUNCH)[1] + 400, 20
    said["records"] = [{"hotkey": "me", "receipt": {"finding": taken[0]}}]
    m.round()
    assert len(clock.locks) == 1, "it was judged"
    m.judged, said["records"] = set(), []
    m.round()
    assert len(clock.locks) == 2, "no validator got it, so it is tried again"


def test_a_moment_without_an_answer_opens_nothing_again(working, monkeypatch):
    make, folder, _ = working
    (folder / "p__a.json").write_text(template("good"))
    m = make()
    m.chain.validators = lambda: {"v": chain.Peer(b"", 0)}
    monkeypatch.setattr(miner.transport, "status", lambda _: {"won": [[t.id, t.digest] for t in TARGETS.values()], "waiting": []})
    assert set(m.open_findings()) == set()

    def down(_):
        raise miner.transport.TransportError("no answer")

    monkeypatch.setattr(miner.transport, "status", down)
    assert set(m.open_findings()) == set()
