"""The rule that keeps a late validator from settling a round it did not see."""
import threading
import time
import types

import pytest

pytest.importorskip("bittensor")
from goodhart import chain  # noqa: E402
from neurons.validator import PATIENCE, Validator  # noqa: E402


def node(since, peers=("me", "other"), reveals=None, age=0.0):
    v = object.__new__(Validator)
    v.hotkey, v.peers, v.since, v.reveals = "me", dict.fromkeys(peers), since, reveals or {}
    v.started = time.monotonic() - age
    return v


CLOSED = chain.bounds(7)[1]


def test_it_waits_only_for_a_round_it_missed():
    assert node(CLOSED + 500).missed(7)
    assert not node(CLOSED - 5).missed(7)


def test_it_does_not_wait_without_a_reason():
    assert not node(CLOSED + 500, peers=("me",)).missed(7)
    assert not node(CLOSED + 500, reveals={7: {"hash": "reveal"}}).missed(7)
    assert not node(CLOSED + 500, age=PATIENCE + 1).missed(7)


def test_a_reveal_that_only_a_peer_has_changes_the_last_round(tmp_path, monkeypatch):
    import test_rounds
    from goodhart import rounds, transport

    late = test_rounds.reveal("a")
    window, commits = test_rounds.LAUNCH, [test_rounds.commit(test_rounds.FIRST, late)]
    v = node(0)
    v.folder, v.listing, v.versions, v.test = tmp_path, test_rounds.LISTING, test_rounds.VERSIONS, test_rounds.judge
    v.lock, v.box, v.peers = threading.RLock(), None, {"other": (b"", "http://x")}
    v.closings, v.rounds = {window: (commits, 0.0)}, {window: rounds.Round(window, (), ("a",))}
    v.chain = types.SimpleNamespace(beacon=lambda closed_at, window: "b", wallet=None)
    monkeypatch.setattr(transport, "fetch", lambda *_: [late, late])
    v.look_again(window)
    assert [r.hotkey for r in v.rounds[window].records] == ["a"] and v.rounds[window].silent == ()
    done = v.rounds[window]
    v.look_again(window)
    assert v.rounds[window] is done


def test_an_old_reveal_needs_half_of_the_peers(monkeypatch):
    import test_rounds
    from goodhart import transport

    v = node(0, peers=("me", "x", "y", "z"))
    v.peers = {name: (b"", name) for name in v.peers}
    v.box, v.chain, kept = None, types.SimpleNamespace(wallet=None), []
    v.keep = kept.append
    monkeypatch.setattr(transport, "fetch", lambda url, *_: [test_rounds.reveal("a")] if url == "x" else [])
    assert v.ask_peers(test_rounds.LAUNCH, False) == 3 and not kept
    assert v.ask_peers(test_rounds.LAUNCH, True) == 3 and len(kept) == 1
