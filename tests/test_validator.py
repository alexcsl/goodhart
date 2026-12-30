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
    v.started, v.asked = time.monotonic() - age, set()
    v.closing = lambda window: ([chain.Commit("miner", 1, ("hash", "never opened"))], 0.0)
    return v


CLOSED = chain.bounds(7)[1]


def test_it_waits_only_for_a_round_it_missed():
    assert node(CLOSED + 500).missed(7, 0)
    assert not node(CLOSED - 5).missed(7, 0)


def test_it_waits_for_every_peer_while_a_lock_is_unopened():
    three = ("me", "x", "y", "z")
    assert node(CLOSED + 500, three, {7: {"hash": "reveal"}}).missed(7, 2)
    assert not node(CLOSED + 500, three, {7: {"hash": "reveal"}}).missed(7, 3)
    assert not node(CLOSED + 500, three, {7: {"hash": "reveal", "never opened": "reveal"}}).missed(7, 2)


def test_it_does_not_wait_without_a_reason():
    assert not node(CLOSED + 500, peers=("me",)).missed(7, 0)
    assert not node(CLOSED + 500, age=PATIENCE + 1).missed(7, 0)


def test_a_reveal_that_only_a_peer_has_changes_the_last_round(tmp_path, monkeypatch):
    import test_rounds
    from goodhart import rounds, transport

    late = test_rounds.reveal("a")
    window, commits = test_rounds.LAUNCH, [test_rounds.commit(test_rounds.FIRST, late)]
    v = node(0)
    v.folder, v.listing, v.versions, v.test = tmp_path, test_rounds.LISTING, test_rounds.VERSIONS, test_rounds.judge
    v.lock, v.box, v.peers = threading.RLock(), None, {"other": chain.Peer(b"", "http://x")}
    v.weighed = window
    del v.closing
    v.closings, v.rounds = {window: (commits, 0.0)}, {window: rounds.Round(window, (), ("a",))}
    v.chain = types.SimpleNamespace(beacon=lambda closed_at, window: "b", wallet=None)
    monkeypatch.setattr(transport, "fetch", lambda *_: [late, late])
    v.look_again(window)
    assert [r.hotkey for r in v.rounds[window].records] == ["a"] and v.rounds[window].silent == ()
    assert v.weighed == window - 1, "the vote is sent again"
    done = v.rounds[window]
    v.look_again(window)
    assert v.rounds[window] is done


def old_round(v):
    import test_rounds

    v.listing, v.versions = test_rounds.LISTING, test_rounds.VERSIONS
    v.closing = lambda window: ([test_rounds.commit(test_rounds.FIRST, test_rounds.reveal("a"))], 0.0)


def test_one_template_written_in_three_ways_is_one_vote_each(monkeypatch):
    import json
    import test_rounds
    from goodhart import transport

    plain = test_rounds.reveal("a")
    forms = {name: plain.__class__(plain.window, "a", "p/a", json.dumps(json.loads(plain.template), indent=n), "s") for n, name in enumerate("xyz")}
    v, kept = node(0, peers=("me", "x", "y", "z"), age=PATIENCE + 1), []
    v.peers = {name: chain.Peer(b"", name) for name in v.peers}
    v.box, v.chain, v.keep = None, types.SimpleNamespace(wallet=None), kept.append
    old_round(v)
    monkeypatch.setattr(transport, "fetch", lambda url, *_: [forms[url]])
    assert len(set(forms.values())) == 3 and v.ask_peers(test_rounds.LAUNCH, False) == 3 and len(kept) == 1


def test_an_old_reveal_needs_more_than_half_of_the_peers(monkeypatch):
    import test_rounds
    from goodhart import transport

    v = node(0, peers=("me", "x", "y", "z"))
    old_round(v)
    v.peers = {name: chain.Peer(b"", name) for name in v.peers}
    v.box, v.chain, kept = None, types.SimpleNamespace(wallet=None), []
    v.keep = kept.append
    monkeypatch.setattr(transport, "fetch", lambda url, *_: [test_rounds.reveal("a")] if url == "x" else [])
    assert v.ask_peers(test_rounds.LAUNCH, False) == 3 and not kept
    assert v.ask_peers(test_rounds.LAUNCH, True) == 3 and len(kept) == 1
    v.peers.pop("z")
    assert v.ask_peers(test_rounds.LAUNCH, False) == 2 and len(kept) == 1, "one of two is a tie"


def test_one_peer_out_of_three_cannot_decide_while_the_others_are_silent(monkeypatch):
    import test_rounds
    from goodhart import transport

    def fetch(url, *_):
        if url != "x":
            raise transport.TransportError("no answer")
        return [test_rounds.reveal("a")]

    monkeypatch.setattr(transport, "fetch", fetch)
    for age, expected in ((0, 0), (PATIENCE + 1, 1)):
        v, kept = node(0, ("me", "x", "y", "z"), age=age), []
        old_round(v)
        v.peers = {name: chain.Peer(b"", name) for name in v.peers}
        v.box, v.chain, v.keep = None, types.SimpleNamespace(wallet=None), kept.append
        assert v.ask_peers(test_rounds.LAUNCH, False) == 1 and len(kept) == expected


def test_a_stalled_validator_does_not_hold_up_the_others(monkeypatch):
    import test_rounds
    from goodhart import transport
    from neurons.miner import Miner

    taken, free = [], threading.Event()

    def send(url, public, reveal):
        if url == "slow":
            assert free.wait(5), "the other validator got nothing while this one stalled"
            raise transport.TransportError("time limit")
        taken.append(url)
        free.set()

    blocks = iter((1, 2, 9))
    m = object.__new__(Miner)
    m.chain = types.SimpleNamespace(validators=lambda: {"a": chain.Peer(b"", "slow"), "b": chain.Peer(b"", "fast")}, finalized=lambda: next(blocks))
    monkeypatch.setattr(transport, "send", send)
    monkeypatch.setattr(time, "sleep", lambda _: None)
    m.deliver([test_rounds.reveal("a")], 5)
    assert taken == ["fast"]


def test_a_validator_that_was_away_still_looks_again(monkeypatch):
    from goodhart import rounds

    v, asked = node(0), []
    v.head, v.settle, v.first = chain.bounds(20)[1], 200, 7
    v.rounds = {7: rounds.Round(7)}
    v.listing = types.SimpleNamespace(digest="x")
    v.chain = types.SimpleNamespace(validators=lambda: {}, targets_digest=lambda: "x", beacon=lambda *_: None)
    v.look_again = lambda window, on_time: asked.append((window, on_time))
    v.check_sponsors = lambda: None
    assert v.step() is False and asked == [(7, False)]


def test_the_second_exchange_is_over_before_the_next_reveals_come_out():
    from goodhart import rounds
    from neurons.validator import AGAIN

    last = chain.bounds(20)[1]
    v, asked = node(0), []
    v.settle, v.first, v.rounds, v.weigh = 200, 20, {20: rounds.Round(20)}, lambda: None
    v.chain = types.SimpleNamespace(validators=lambda: {})
    v.look_again = lambda window, on_time: asked.append((window, on_time))
    for head in (last + 200, last + 199 + AGAIN):
        v.head = head
        assert v.step() is False and not asked
    for after in (200 + AGAIN, chain.WINDOW, chain.WINDOW + 1):
        v.head = last + after
        v.step()
    assert asked == [(20, True), (20, True), (20, False)]


def test_each_round_has_one_second_exchange(monkeypatch):
    from goodhart import rounds

    v, calls = node(0), []
    v.rounds, v.ask_peers = {7: rounds.Round(7)}, lambda window, on_time: calls.append(window)
    v.look_again(7)
    v.look_again(7)
    v.look_again(8)
    assert calls == [7]


@pytest.fixture
def running(tmp_path, monkeypatch):
    """A validator with files on disk, on a chain where one miner found a hole in the first window."""
    import json
    import test_rounds
    from goodhart import rounds
    from neurons import validator

    monkeypatch.setattr(validator.targets, "versions", lambda: test_rounds.VERSIONS)
    window, found = test_rounds.LAUNCH, test_rounds.reveal("a")
    listing = tmp_path / "listing.json"
    listing.write_text(json.dumps({"targets": [t | {"block": test_rounds.FIRST} for t in json.loads(test_rounds.RAW)["targets"]]}))
    head = [chain.bounds(window)[1] + rounds.SETTLE]
    line = types.SimpleNamespace(
        finalized=lambda: head[0], validators=lambda: {}, beacon=lambda closed_at, w: f"beacon {w}", owner_hotkey=lambda: "owner", set_weights=lambda _: None,
        close=lambda w: ([test_rounds.commit(test_rounds.FIRST + 1, found)] if w == window else [], 1.0), wallet=types.SimpleNamespace(hotkey=types.SimpleNamespace(ss58_address="me")))

    def make():
        v = Validator(line, tmp_path / "state", listing, rounds.REVEAL, rounds.SETTLE)
        v.test, line.targets_digest = test_rounds.judge, lambda: v.listing.digest
        return v

    return make, found, head, tmp_path / "state"


def settled(v, found, head, count=3):
    if found:
        assert v.keep(found)
    for _ in range(count):
        v.head = head[0] = chain.bounds(v.first + len(v.rounds))[1] + v.settle
        assert v.step()
    from goodhart import rounds
    return rounds.fingerprints(v.rounds.values())


@pytest.mark.parametrize("damage", [b"", b"{", b"[1]", b'{"a": 1}'])
def test_a_damaged_file_is_put_aside_and_made_again(running, damage):
    make, found, head, folder = running
    history = settled(make(), found, head)
    names = ["rules.json", *(f"{kind}/{w}.json" for kind, w in (("rounds", 11), ("rounds", 12), ("closings", 10), ("reveals", 10)))]
    for name in names:
        (folder / name).write_bytes(damage)
        v = make()
        v.started -= PATIENCE + 1
        assert settled(v, found, head, 3 - len(v.rounds)) == history, name


def test_nothing_counts_after_a_missing_round(running):
    make, found, head, folder = running
    settled(make(), found, head)
    (folder / "rounds" / "11.json").rename(folder / "gone")
    assert sorted(make().rounds) == [10]


def test_an_empty_key_file_is_replaced(running):
    make, _, _, folder = running
    key = make().box.public
    assert make().box.public == key
    (folder / "box").write_bytes(b"")
    new = make().box.public
    assert new != key and make().box.public == new


def test_a_reveal_that_did_not_reach_the_disk_is_taken_again(running, monkeypatch):
    from neurons import validator

    make, found, head, _ = running
    v, write = make(), validator.write
    v.head = chain.bounds(10)[1] + 5

    def full(path, data):
        if path.parent.name == "reveals":
            raise OSError("no space left")
        write(path, data)

    monkeypatch.setattr(validator, "write", full)
    assert "try again" in v.on_reveal(found) and "try again" in v.on_reveal(found)
    monkeypatch.setattr(validator, "write", write)
    assert v.on_reveal(found) == "" and make().reveals[10]


def test_slow_peers_are_asked_at_the_same_time(monkeypatch):
    from goodhart import transport

    v = node(0)
    v.box, v.peers = None, {str(i): chain.Peer(b"", str(i)) for i in range(8)}
    monkeypatch.setattr(transport, "fetch", lambda *_: time.sleep(0.3) or [])
    start = time.monotonic()
    assert v.ask_peers(7, True) == 8 and time.monotonic() - start < 1.5


def test_new_rules_put_the_old_rounds_aside_once(tmp_path):
    from goodhart import rounds
    from neurons.validator import renew

    renew(tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["rules.json"]
    (tmp_path / "rounds").mkdir()
    (tmp_path / "rounds" / "7.json").write_text("{}")
    renew(tmp_path)
    assert (tmp_path / "rounds" / "7.json").exists(), "the same rules keep the results"
    (tmp_path / "rules.json").write_text(str(rounds.RULES - 1))
    renew(tmp_path)
    renew(tmp_path)
    aside, = tmp_path.glob("rounds-rules-*")
    assert (aside / "7.json").exists() and not (tmp_path / "rounds").exists()


def test_a_peer_with_other_rules_is_named_and_not_called_a_liar(monkeypatch, caplog):
    from goodhart import rounds, transport

    v = node(0)
    v.peers, v.rounds = {"me": chain.Peer(b"", ""), "other": chain.Peer(b"", "http://x")}, {7: rounds.Round(7)}
    seen = {"history": {"7": "different"}, "rules": rounds.RULES}
    monkeypatch.setattr(transport, "status", lambda url: seen)
    v.compare()
    assert "different history from window 7" in caplog.text
    caplog.clear()
    seen["rules"] = rounds.RULES - 1
    v.compare()
    assert "needs an update" in caplog.text and "different history" not in caplog.text


@pytest.mark.parametrize("why, tries, answered", [("http://x refused: 403", 2, 1), ("http://x did not answer", 1, 0)])
def test_a_refusal_is_tried_once_more_with_a_fresh_signature(monkeypatch, why, tries, answered):
    from goodhart import transport

    v, calls = node(0), []
    v.box, v.peers = None, {"me": chain.Peer(b"", ""), "other": chain.Peer(b"", "http://x")}

    def fetch(*_):
        calls.append(1)
        if len(calls) == 1:
            raise transport.TransportError(why)
        return []

    monkeypatch.setattr(transport, "fetch", fetch)
    assert v.ask_peers(7, True) == answered and len(calls) == tries


def test_a_validator_that_slept_waits_like_one_that_was_restarted(running):
    make, found, head, _ = running
    v = make()
    v.clock(v.head + 5)
    v.started -= PATIENCE + 1
    v.peers = {"me": chain.Peer(b"", ""), "other": chain.Peer(b"", "x")}
    since = v.since
    v.clock(v.head - 50)
    assert v.since == since and v.head == head[0] + 5, "a node that is behind changes nothing"
    v.since = 0
    assert not v.missed(10, 0)
    v.clock(v.head + v.reveal + 1)
    assert v.since == v.head and v.missed(10, 0)


def test_a_validator_with_an_old_list_asks_the_miner_to_come_back(running):
    import dataclasses

    make, found, _, _ = running
    v, asked = make(), []
    v.head = chain.bounds(10)[1] + 5
    other = dataclasses.replace(found, salt="another")
    assert v.on_reveal(other) == "this opens no locked hash"
    v.chain.targets_digest = lambda: asked.append(1) or "newer"
    v.published = (0.0, None)
    assert "try again" in v.on_reveal(other) and "try again" in v.on_reveal(other) and len(asked) == 1
    assert v.on_reveal(found) == ""


def test_a_slow_chain_node_does_not_hold_up_the_status(running):
    make, _, _, _ = running
    v, free, inside = make(), threading.Event(), threading.Event()
    v.chain.netuid, answers = 796, []
    v.chain.close = lambda w: (inside.set(), free.wait(20), ([], 1.0))[-1]
    reader = threading.Thread(target=v.closing, args=(12,))
    reader.start()
    assert inside.wait(5)
    asked = threading.Thread(target=lambda: answers.append(v.on_status()), daemon=True)
    asked.start()
    asked.join(5)
    quick = len(answers)
    free.set()
    reader.join()
    assert quick == 1 and v.closings[12] == ([], 1.0)


def test_a_flood_of_reveals_from_one_peer_costs_little(monkeypatch):
    import dataclasses
    import test_rounds
    from goodhart import rounds, transport

    real, opened = test_rounds.reveal("a"), []
    junk = [dataclasses.replace(real, salt=str(i)) for i in range(5000)]
    v, kept = node(0, ("me", "liar", "honest")), []
    old_round(v)
    v.peers = {name: chain.Peer(b"", name) for name in v.peers}
    v.box, v.chain, v.keep = None, types.SimpleNamespace(wallet=None), kept.append
    locked = rounds.locked
    monkeypatch.setattr(rounds, "locked", lambda *a: opened.append(1) or locked(*a))
    monkeypatch.setattr(transport, "fetch", lambda url, *_: junk if url == "liar" else [real])
    assert v.ask_peers(test_rounds.LAUNCH, True) == 2 and kept == [real] and len(opened) == 2


def test_an_old_reveal_needs_stake_behind_it_and_not_many_names(monkeypatch):
    import test_rounds
    from goodhart import transport

    v = node(0, peers=("me", "x", "y", "z"))
    old_round(v)
    v.box, v.chain, kept = None, types.SimpleNamespace(wallet=None), []
    v.keep = kept.append
    monkeypatch.setattr(transport, "fetch", lambda url, *_: [test_rounds.reveal("a")] if url in "xy" else [])
    v.peers = {"me": chain.Peer(b"", "me", 9), "x": chain.Peer(b"", "x", 2), "y": chain.Peer(b"", "y", 2), "z": chain.Peer(b"", "z", 5)}
    assert v.ask_peers(test_rounds.LAUNCH, False) == 3 and not kept
    v.peers["y"] = chain.Peer(b"", "y", 4)
    assert v.ask_peers(test_rounds.LAUNCH, False) == 3 and len(kept) == 1


def test_a_new_target_list_is_followed_if_the_chain_names_it(running, tmp_path, monkeypatch):
    import json
    import test_rounds
    from neurons import validator

    make, _, _, _ = running
    monkeypatch.setattr(validator.targets, "versions", lambda: test_rounds.VERSIONS)
    v = make()
    fresh = json.dumps(json.loads(test_rounds.RAW) | {"declined": [{"block": 5, "finding": "f"}]}).encode()
    digest = test_rounds.Listing.load(fresh, test_rounds.VERSIONS).digest
    unknown = json.dumps({"targets": [{"id": "p/a", "version": "not here", "block": 0}]}).encode()
    for sent, name, followed in ((fresh, "another hash", False), (unknown, digest, False), (b"{", digest, False), (fresh, digest, True)):
        monkeypatch.setattr(validator, "download", lambda url: sent)
        v.looked = 0.0
        assert v.follow(name) is followed and (v.listing.digest == digest) is followed
    assert v.test.listing is v.listing and v.follow("next") is False
    monkeypatch.setattr(validator, "download", lambda url: pytest.fail("asked again within a minute"))
    v.follow("next")


def test_a_refused_vote_is_sent_again_after_a_minute(running):
    make, _, head, _ = running
    v, sent = make(), []
    settled(v, None, head, 1)

    def refuse(values):
        sent.append(values)
        raise chain.ChainError("too soon")

    v.chain.set_weights = refuse
    with pytest.raises(chain.ChainError):
        v.weigh()
    v.weigh()
    assert len(sent) == 1
    v.quiet, v.chain.set_weights = 0.0, sent.append
    v.weigh()
    v.weigh()
    assert len(sent) == 2 and v.weighed == v.first


def test_a_changed_address_is_announced_once(running, tmp_path):
    make, _, _, _ = running
    v, said = make(), []
    v.chain.own_commitment = lambda: chain.encode_validator(*said[-1]) if said else b""
    v.chain.announce = lambda public, url: said.append((public, url))
    v.announce()
    file = tmp_path / "url"
    v.where = str(file)
    for text in ("https://one.example\n", "https://one.example", "", "https://two.example"):
        file.write_text(text)
        v.announce()
    assert [url for _, url in said] == ["https://one.example", "https://two.example"]
    v.url = ""
    v.announce()
    assert len(said) == 2, "after a restart the chain already has it"
