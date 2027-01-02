import json

import pytest

pytest.importorskip("Crypto.Protocol.HPKE")
from goodhart import cli, rounds, targets  # noqa: E402
from test_rounds import FIRST, LAUNCH, commit, judge  # noqa: E402
import test_rounds  # noqa: E402


@pytest.fixture
def published(tmp_path, monkeypatch):
    monkeypatch.setattr(targets, "versions", lambda: test_rounds.VERSIONS)
    (tmp_path / "listing.json").write_bytes(test_rounds.RAW)
    monkeypatch.setattr(targets, "LISTING", tmp_path / "listing.json")
    monkeypatch.setattr(rounds, "Tester", lambda _: judge)
    reveal = test_rounds.reveal("a")

    class Reader:
        def close(self, window):
            return ([commit(FIRST, reveal)] if window == LAUNCH else []), 1_790_000_000.0

        def beacon(self, closed_at, window):
            return "b"

    def file(**changes):
        data = {"reveal": reveal.__dict__ | changes.pop("reveal", {}), "receipt": json.loads(judge(test_rounds.TARGETS["p/a"], reveal, "b").canonical()) | changes}
        path = tmp_path / "d.json"
        path.write_text(json.dumps(data))
        return path

    return lambda **changes: cli.replay(file(**changes), "test", 1, Reader())


def test_a_true_receipt_is_confirmed(published, capsys):
    assert published() == 0 and "identical" in capsys.readouterr().out


@pytest.mark.parametrize("change", [dict(verdict="rejected"), dict(transcript="x"), dict(reveal={"salt": "z"}), dict(reveal={"window": LAUNCH + 1}), dict(reveal={"hotkey": "b"})])
def test_any_change_is_caught(published, capsys, change):
    assert published(**change) == 1 and "FAIL" in capsys.readouterr().out


def test_a_silent_chain_is_asked_again_and_then_named_in_one_line(monkeypatch, capsys):
    import bittensor

    asked = []
    monkeypatch.setattr(cli.time, "sleep", lambda seconds: None)

    def connect(*_):
        asked.append(1)
        raise bittensor.BittensorError("no handshake")

    monkeypatch.setattr(cli.chain, "Chain", connect)
    assert cli.main(["verify"]) == 2 and len(asked) == 3
    said = capsys.readouterr()
    assert said.out == "" and said.err.count("\n") == 1 and "no handshake" in said.err
