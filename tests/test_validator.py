"""The rule that keeps a late validator from settling a round it did not see."""
import time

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
