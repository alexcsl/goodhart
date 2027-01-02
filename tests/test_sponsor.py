import dataclasses
import hashlib
import json
from fractions import Fraction as F

import pytest

pytest.importorskip("Crypto.Protocol.HPKE")
from goodhart import chain, ledger, rounds, standing, transport  # noqa: E402
from goodhart.rounds import Listing  # noqa: E402
from test_rounds import FIRST, LAUNCH, RAW, VERSIONS, Named, commit, hashed, listing, reveal, settle  # noqa: E402

VERSION = "ab" * 32
NOTE = "0x" + hashlib.blake2b(chain.SPONSOR_TAG + bytes.fromhex(VERSION), digest_size=32).hexdigest()
NEW = Named("n/x", "", "v-n/x", "n", "", "after", "text", {}, None)


def event(module, name, attributes, index=9):
    return {"module_id": module, "event_id": name, "attributes": attributes, "extrinsic_idx": index}


def burn(tokens=5, netuid=796, index=9):
    return event("SubtensorModule", "AlphaBurned", ("cold", "hot", tokens * ledger.RAO, netuid), index)


def note(value=NOTE, index=9):
    return event("System", "Remarked", {"sender": "cold", "hash": value}, index)


@pytest.mark.parametrize("events, tokens", [
    ([burn(), note()], 5), ([burn(2), burn(3), note()], 5),
    ([burn()], 0), ([note()], 0), ([burn(), note("0x00")], 0),
    ([burn(netuid=1), note()], 0), ([burn(index=8), note()], 0), ([burn(), note(index=8)], 0),
    ([burn(), note(), note("0x00")], 0), ([burn(), note(), note()], 0),
])
def test_only_tokens_of_this_subnet_burned_for_this_version_count(events, tokens):
    assert chain.burned_for(events, 9, 796, VERSION) == tokens * ledger.RAO


def sponsored(*amounts, block=0):
    entry = {"id": "n/x", "version": "v-n/x", "block": block}
    if amounts:
        entry["sponsors"] = [{"tx": f"1-{i}", "burned": int(a * ledger.POOL * ledger.RAO)} for i, a in enumerate(amounts)]
    return entry


def with_new(*entries):
    return Listing.load(json.dumps({"targets": [*json.loads(RAW)["targets"], *entries]}).encode(), VERSIONS | {"v-n/x": NEW})


def test_a_sponsor_raises_the_price_of_new_code_but_never_above_the_fee():
    plain, paid = (with_new(e).current("n/x", 0) for e in (sponsored(), sponsored(0.25, 0.25)))
    assert ledger.price(plain, 30 * ledger.BLOCKS_PER_DAY) == ledger.BASE
    assert paid.fee == F(1, 2) and ledger.price(paid, 30 * ledger.BLOCKS_PER_DAY) == F(4, 10)
    assert with_new(sponsored(0.25)).sponsors == (("v-n/x", "1-0", int(0.25 * ledger.POOL * ledger.RAO)),)


def test_a_sponsor_can_join_a_grader_that_is_already_listed():
    later = with_new(sponsored(), sponsored(1, block=FIRST + 10))
    found = reveal("a", "n/x")
    before, after = (ledger.build([*later.targets, ledger.Accepted(FIRST + 400, "n/x", "v-n/x", "f", "a", at, "")])["f"].amount for at in (FIRST, FIRST + 20))
    assert before == ledger.BASE and after >= ledger.START and found.target == "n/x"


def test_a_payment_counts_once_and_not_for_older_code():
    twice = sponsored(1)
    twice["sponsors"] *= 2
    old = json.loads(RAW)["targets"][0] | {"sponsors": [{"tx": "1-1", "burned": 1}]}
    respelled = sponsored(1)
    respelled["sponsors"].append(respelled["sponsors"][0] | {"tx": "1-0000"})
    for entry in (twice, old, respelled):
        with pytest.raises(ValueError):
            with_new(entry)


def test_a_payment_belongs_to_one_version():
    other = sponsored(1, block=FIRST + 10) | {"id": "n/y", "version": "v-n/y"}
    raw = json.dumps({"targets": [sponsored(1), other]}).encode()
    with pytest.raises(ValueError, match="one version"):
        Listing.load(raw, {"v-n/x": NEW, "v-n/y": NEW})


def test_a_grader_has_one_entry_per_block():
    with pytest.raises(ValueError):
        with_new(sponsored(), sponsored(1))


def test_a_validator_refuses_a_list_with_a_payment_that_is_not_on_chain(tmp_path):
    pytest.importorskip("bittensor")
    from neurons.validator import Validator

    v, asked = object.__new__(Validator), []
    v.folder, v.listing = tmp_path, with_new(sponsored(1))
    amount = ledger.POOL * ledger.RAO

    class Chain:
        def burned(self, transaction, version):
            asked.append(transaction)
            return amount

    v.chain = Chain()
    v.check_sponsors()
    v.check_sponsors()
    assert asked == ["1-0"], "read once and remembered"
    v.listing = with_new(sponsored(2))
    with pytest.raises(chain.ChainError):
        v.check_sponsors()      # the same transaction with another amount is read again
    amount, v.folder = 5, tmp_path / "other"
    with pytest.raises(chain.ChainError):
        v.check_sponsors()


def status(past, block):
    return {"records": [rounds.to_json(r) for p in past for r in p.records], "block": block, "settled": LAUNCH, "history": {"1": "x"}}


def test_anyone_can_read_prices_and_what_a_hotkey_earned(monkeypatch):
    r = reveal("a")
    past, block = [settle([commit(FIRST, r)], [r])], FIRST + 400 + 7 * ledger.BLOCKS_PER_DAY
    monkeypatch.setattr(standing, "load", lambda: listing())
    rows = {s.listed.target: s for s in standing.every(status(past, block), listing())}
    assert rows["p/a"].state == "broken" and rows["p/b"].state == "open"
    assert rows["p/b"].price == pytest.approx(float(ledger.price(rows["p/b"].listed, block)) * 0.9)
    text = standing.prices(status(past, block)).splitlines()
    assert text[3].startswith("q/c") and text[-1].split() == ["p/a", "broken"]
    assert "7.0 days left" in standing.earned(status(past, block), "a") and "no finding" in standing.earned(status(past, block), "b")


def test_anyone_can_check_the_votes_against_the_receipts():
    r = reveal("a")
    said = status([settle([commit(FIRST, r)], [r])], FIRST + 400) | {"answered": 2, "agree": True}
    uids = {"owner": 0, "a": 3, "b": 4}
    shares = chain.by_uid(rounds.weights(LAUNCH, [settle([commit(FIRST, r)], [r])], listing(), "owner"), uids, "owner")
    honest = {uid: round(v * 65535 / max(shares.values())) for uid, v in shares.items()}
    assert honest[0] and honest[3], "the finder is paid and the rest is burned"

    def check(votes, **changes):
        return standing.votes(said | changes, listing(), uids, "owner", votes)[1]

    assert check({"owner": honest, "b": honest})
    assert not check({"owner": honest, "b": {0: 65535, 4: honest[3]}}), "one that pays somebody else"
    assert not check({"owner": honest | {3: honest[3] + 50}}), "one that pays too much"
    assert not check({"owner": honest}, agree=False) and not check({})


@pytest.mark.parametrize("text, state", [("good", "broken"), ("ask", "waiting")])
def test_a_target_reads_as_open_again_when_its_finding_was_overturned_and_it_is_listed_once_more(text, state):
    r = reveal("a", text=text)
    past, block, at = [settle([commit(FIRST, r)], [r])], FIRST + 2000, FIRST + 1000
    gone, again = [{"block": at, "finding": hashed(r)}], [*json.loads(RAW)["targets"], {"id": "p/a", "version": "v-p/a", "block": at}]

    def read(**more):
        rows = [s for s in standing.every(status(past, block), listing(**more)) if s.listed.target == "p/a"]
        return [(s.state, s.won and s.won.hotkey) for s in rows]

    assert read()[0][0] == state
    assert read(cancelled=gone, targets=again) == [("open", None)]
    assert read(cancelled=gone)[0][0] == ("broken" if text == "good" else "open")
    if text == "ask":
        assert read(declined=gone) == [("open", None)] and read(confirmed=gone) == [("broken", "a")]


def test_one_old_finding_that_still_works_keeps_a_new_version_broken():
    first = settle([commit(FIRST, reveal("a"))], [reveal("a")]).records[0]
    works = dataclasses.replace(first, version="v-new", retest_of="1" * 64)
    fixed = dataclasses.replace(works, retest_of="2" * 64, receipt=dataclasses.replace(first.receipt, verdict="rejected"))
    listed = listing(targets=[*json.loads(RAW)["targets"], {"id": "p/a", "version": "v-new", "block": FIRST + 500}])
    for order in ((works, fixed), (fixed, works)):
        past = [rounds.Round(LAUNCH + 2, order, ())]
        row = next(s for s in standing.every(status(past, FIRST + 2000), listed) if s.listed.version == "v-new")
        assert row.state == "broken" and row.retest.still_works


def test_the_story_that_most_validators_tell_is_read_and_silent_ones_are_skipped(monkeypatch):
    seen = {"x": {"settled": 4, "history": {"3": "h", "4": "i"}, "records": []}, "y": {"settled": 3, "history": {"3": "h"}, "records": []}, "z": {"settled": 4, "history": {"3": "h", "4": "i"}, "records": []}}

    def ask(url):
        if url not in seen:
            raise transport.TransportError("no answer")
        return seen[url]

    monkeypatch.setattr(transport, "status", ask)
    reader = type("Reader", (), {"validators": lambda self: {"1": chain.Peer(b"", "y"), "2": chain.Peer(b"", "x"), "3": chain.Peer(b"", "gone"), "4": chain.Peer(b"", "z")}})()
    assert {k: v for k, v in standing.read(reader).items() if k not in ("history", "records")} == {"settled": 3, "answered": 3, "agree": True}


def test_a_validator_that_moves_to_a_new_address_is_asked_again(monkeypatch):
    waits, seen = [], {"new": {"settled": 3, "history": {"3": "h"}, "records": []}}

    def ask(url):
        if url not in seen:
            raise transport.TransportError("no answer")
        return seen[url]

    monkeypatch.setattr(transport, "status", ask)
    monkeypatch.setattr(standing.time, "sleep", waits.append)
    moving = type("Reader", (), {"validators": lambda self: {"1": chain.Peer(b"", "new" if len(waits) > 1 else "old")}})()
    assert standing.read(moving)["settled"] == 3 and len(waits) == 2
    waits.clear()
    with pytest.raises(transport.TransportError, match="no validator answered"):
        standing.read(type("Reader", (), {"validators": lambda self: {"1": chain.Peer(b"", "old")}})(), tries=3)
    assert len(waits) == 2


def test_one_validator_that_lies_is_outvoted(monkeypatch):
    r = reveal("a")
    true = status([settle([commit(FIRST, r)], [r])], FIRST + 400)
    true["history"] = {str(LAUNCH): "x"}
    stolen = [d | {"hotkey": "liar"} for d in true["records"]]
    newer = [*true["records"], *(d | {"window": LAUNCH + 5, "version": "v-p/b"} for d in stolen)]
    other = {"9": "x", str(LAUNCH): "x", "1000000": "x"}
    for lie in ({"records": stolen}, {"records": newer}, {"settled": 10 ** 6, "history": other, "records": newer}, {"settled": 9, "history": other, "records": newer}):
        seen = {"liar": true | lie, "x": true, "y": true}
        monkeypatch.setattr(transport, "status", seen.__getitem__)
        said = standing.read(type("Reader", (), {"validators": lambda self: {k: chain.Peer(b"", k) for k in seen}})())
        assert said["settled"] == LAUNCH and [(d["window"], d["hotkey"]) for d in said["records"]] == [(LAUNCH, "a")], lie


def test_many_liars_without_stake_do_not_outvote_one_validator(monkeypatch):
    r = reveal("a")
    true = status([settle([commit(FIRST, r)], [r])], FIRST + 400)
    true["history"] = {str(LAUNCH): "x"}
    lie = true | {"records": [d | {"hotkey": "liar"} for d in true["records"]], "stake": 10 ** 9}
    monkeypatch.setattr(transport, "status", lambda url: true if url == "honest" else lie)
    said = standing.read(type("Reader", (), {"validators": lambda self: {"h": chain.Peer(b"", "honest", 100)} | {str(i): chain.Peer(b"", str(i), 2) for i in range(30)}})())
    assert [d["hotkey"] for d in said["records"]] == ["a"] and not said["agree"] and "stake" not in said


def test_the_public_copy_is_read_while_every_validator_is_off(monkeypatch, capsys):
    import io

    def gone(url):
        raise transport.TransportError("no answer")

    monkeypatch.setattr(transport, "status", gone)
    copy = {"network": "test", "netuid": 796, "time": 0, "settled": 3, "records": [], "history": {}, "answered": 2, "agree": True}
    monkeypatch.setattr(standing.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(json.dumps(copy).encode()))
    reader = type("Reader", (), {"validators": lambda self: {"1": chain.Peer(b"", "off")}})()
    assert standing.read_or_copy(reader, "test", 796, tries=1) == copy
    assert "No validator answers now" in capsys.readouterr().out
    with pytest.raises(transport.TransportError, match="no public copy"):       # a copy of another subnet proves nothing
        standing.read_or_copy(reader, "finney", 1, tries=1)
