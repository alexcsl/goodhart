import hashlib
from datetime import datetime, timezone

import pytest

from goodhart import chain
from goodhart.chain import Commit

A, B = ("%064x" % 1), ("%064x" % 2)


def row(hotkey, block, payload, kind=None):
    kind = kind or (f"Raw{len(payload)}" if len(payload) <= 128 else "BigRaw")
    return hotkey, {"deposit": 0, "block": block, "info": {"fields": [{kind: "0x" + payload.hex()}]}}


@pytest.mark.parametrize("count", [1, 3, 4, chain.MAX_HASHES])
def test_locked_hashes_survive_the_round_trip(count):
    hashes = tuple("%064x" % i for i in range(count))
    payload = chain.encode(hashes)
    assert len(payload) <= chain.MAX_COMMITMENT and chain.decode(payload) == hashes


@pytest.mark.parametrize("hashes", [[], [A, A], ["ab"], ["zz" * 32], ["%064x" % i for i in range(chain.MAX_HASHES + 1)]])
def test_bad_lists_are_refused(hashes):
    with pytest.raises(ValueError):
        chain.encode(hashes)


@pytest.mark.parametrize("payload", [b"", b"gh1", b"gh1" + b"x" * 31, b"xx1" + b"x" * 32, b"gh1" + b"x" * 32 * 16, b"test"])
def test_foreign_or_broken_commitments_are_ignored(payload):
    assert chain.decode(payload) == ()


@pytest.mark.parametrize("fields", [[], ["None"], [{"Raw4": "0x74657374"}] * 2, [{"Sha256": "0x" + "00" * 32}],
                                    [{"TimelockEncrypted": {"encrypted": "0x00", "reveal_round": 1}}], [{"Raw4": "0xzz"}]])
def test_other_field_types_are_ignored(fields):
    assert chain.payload_of({"info": {"fields": fields}}) == b""


def test_only_commits_made_inside_the_window_count():
    first, last = chain.bounds(5)
    pay = chain.encode([A, B])
    rows = [row("late", last + 1, pay), row("b", last, pay), row("a", first, pay), row("early", first - 1, pay), row("junk", first, b"hello")]
    assert chain.commits_in(rows, 5) == [Commit("a", first, (A, B)), Commit("b", last, (A, B))]
    assert chain.window_of(first) == chain.window_of(last) == 5 and chain.window_of(last + 1) == 6


@pytest.mark.parametrize("second", range(0, 13))
def test_the_beacon_is_always_published_after_the_window_closes(second):
    closed = 1_790_000_000 + second
    published = chain.beacon_time(chain.beacon_round(closed))
    assert 30 <= published - closed < 33


def test_the_beacon_clock_matches_a_round_read_from_testnet():
    """Round 35163376 was the newest one stored at block 8745773."""
    seen = datetime(2026, 12, 26, 13, 58, 24, tzinfo=timezone.utc).timestamp()
    published = chain.beacon_time(35163376)
    assert 0 <= seen - published < 30


def test_the_stored_randomness_is_the_hash_of_the_signature():
    signature = "9363192409bd61ce4b87416dd2b7ef666a33b5d54ca57c6168637e88d29e716172f28c0c903237b50a2506ea34dfa54a"
    assert hashlib.sha256(bytes.fromhex(signature)).hexdigest() == "13f86ddbf9e68484b03bf515c1f8ddf6becf7d4118526eff17096e68c6ed58d3"


def test_a_lot_changes_with_the_beacon_and_the_hotkey():
    assert len({chain.lot(b, h) for b in "xy" for h in "ab"}) == 4


def test_the_share_of_a_missing_hotkey_is_burned():
    assert chain.by_uid({"a": 10, "gone": 20, "owner": 5}, {"owner": 0, "a": 3}, "owner") == {0: 25, 3: 10}
    assert chain.by_uid({"a": 10}, {"owner": 0, "a": 3}, "owner") == {3: 10}
    with pytest.raises(chain.ChainError):
        chain.by_uid({"a": 10}, {"a": 3}, "owner")


def test_differences_name_the_live_and_the_wanted_value():
    assert chain.differences({"tempo": 99, "x": 1}, {"tempo": 360, "x": 1, "y": True}) == {"tempo": (99, 360), "y": (None, True)}


def test_the_settings_file_loads():
    assert chain.settings()["tempo"] == chain.WINDOW


def test_a_permit_without_stake_makes_no_validator():
    said = {uid: (f"key{uid}", (b"p", f"http://{uid}")) for uid in range(5)}
    permits = [True, True, False, True, True]
    kept = chain.peers(said, permits, [60000, 600, 5000, 700])
    assert {k: p.stake for k, p in kept.items()} == {"key0": 60000, "key3": 700}
    assert set(chain.peers(said, permits, [])) == {"key0", "key1", "key3", "key4"}, "nobody has stake on the first day"
