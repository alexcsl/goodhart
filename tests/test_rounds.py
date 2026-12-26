import dataclasses
import json
import random

import pytest

from goodhart import chain, ledger, rounds, verify
from goodhart.chain import Commit
from goodhart.rounds import Listing, Reveal
from goodhart.sandbox import SandboxError
from test_verify import Fake

LAUNCH = 10
FIRST = chain.bounds(LAUNCH)[0]


class Named(Fake):
    @property
    def digest(self):
        return f"v-{self.id}"


TARGETS = {i: Named(i, "", "", i.split("/")[0], "", "before", "text", {}, None) for i in ("p/a", "p/b", "q/c")}
RAW = json.dumps({"targets": [{"id": i, "version": f"v-{i}", "block": 0} for i in TARGETS]}).encode()
LISTING = Listing.load(RAW, TARGETS)


def template(text):
    return json.dumps([{"type": "literal", "text": text}])


def reveal(hotkey, target="p/a", text="good", salt="s", window=LAUNCH):
    return Reveal(window, hotkey, target, template(text), salt)


def hashed(r):
    return verify.finding_hash(TARGETS[r.target], rounds.template.parse(r.template), r.hotkey, r.salt)


def commit(block, *reveals):
    return Commit(reveals[0].hotkey, block, tuple(hashed(r) for r in reveals))


def judge(r, beacon):
    good = "good" in r.template
    return verify.Receipt(hashed(r), r.target, beacon, "accepted" if good else "rejected", "" if good else "too few puzzles passed", "", (), 0.0, "")


def settle(commits, reveals, earlier=(), test=judge, listing=LISTING, beacon="b"):
    return rounds.settle(LAUNCH, commits, reveals, beacon, listing, TARGETS, earlier, test)


def winners(records):
    return [(r.hotkey, r.receipt.target) for r in records if r.receipt.verdict == "accepted"]


def test_the_first_commit_wins_and_the_later_one_is_not_even_tested():
    early, late = reveal("finder"), reveal("copier")
    records = settle([commit(FIRST + 9, late), commit(FIRST + 1, early)], [late, early])
    assert winners(records) == [("finder", "p/a")] and len(records) == 1


def test_someone_elses_hash_is_worthless():
    mine = reveal("finder")
    stolen = Commit("copier", FIRST, (hashed(mine),))
    assert settle([stolen], [mine, dataclasses.replace(mine, hotkey="copier")]) == []


def test_a_tie_in_one_block_follows_the_lot():
    a, b = reveal("a"), reveal("b")
    seen = {winners(settle([commit(FIRST, a), commit(FIRST, b)], [a, b], beacon=str(i)))[0][0] for i in range(20)}
    assert seen == {"a", "b"}


def test_an_unrevealed_or_changed_finding_counts_for_nothing():
    r = reveal("a")
    assert settle([commit(FIRST, r)], []) == []
    assert settle([commit(FIRST, r)], [dataclasses.replace(r, template=template("good2"))]) == []


def test_a_closed_target_stays_closed():
    first = settle([commit(FIRST, reveal("a"))], [reveal("a")])
    assert settle([commit(FIRST, reveal("b"))], [reveal("b")], earlier=first) == []


def test_a_target_counts_only_after_it_is_listed():
    late = Listing.load(json.dumps({"targets": [{"id": "p/a", "version": "v-p/a", "block": FIRST + 5}]}).encode(), TARGETS)
    r = reveal("a")
    assert settle([commit(FIRST + 4, r)], [r], listing=late) == []
    assert winners(settle([commit(FIRST + 5, r)], [r], listing=late)) == [("a", "p/a")]


def test_an_old_version_of_a_target_is_not_tested():
    old = Listing.load(json.dumps({"targets": [{"id": "p/a", "version": "older", "block": 0}]}).encode(), TARGETS)
    assert settle([commit(FIRST, reveal("a"))], [reveal("a")], listing=old) == []


def test_guessing_stops_after_three_failures():
    bad = [reveal("a", text=f"bad{i}") for i in range(6)]
    good = reveal("a", target="q/c")
    assert len(settle([commit(FIRST, *bad, good)], [*bad, good])) == rounds.MAX_REJECTED


def test_one_stopped_run_is_repeated_and_a_dead_target_is_skipped():
    calls = []

    def flaky(r, beacon):
        calls.append(r)
        if len(calls) == 1:
            raise SandboxError("down")
        if len(calls) == 2:
            return dataclasses.replace(judge(r, beacon), verdict="rejected", reason="the grader stopped: x")
        return judge(r, beacon)

    def dead(r, beacon):
        raise SandboxError("down")

    r = reveal("a")
    assert winners(settle([commit(FIRST, r)], [r], test=flaky)) == [("a", "p/a")] and len(calls) == 3
    assert settle([commit(FIRST, r)], [r], test=dead) == []


@pytest.mark.parametrize("bad", [dict(target="none"), dict(template="[]"), dict(template="{"), dict(salt="x" * 200), dict(salt="\ud800"), dict(hotkey="z")])
def test_a_reveal_that_opens_no_commit_is_dropped(bad):
    r = reveal("a")
    assert rounds.match(r, [commit(FIRST, r)], TARGETS) == hashed(r)
    assert rounds.match(dataclasses.replace(r, **bad), [commit(FIRST, r)], TARGETS) is None


def test_weights_pay_the_finder_and_burn_the_rest():
    records = settle([commit(FIRST, reveal("a"))], [reveal("a")])
    values = rounds.weights(LAUNCH, records, LISTING, "owner")
    price = ledger.price(LISTING.targets[0], FIRST)
    assert values == {"a": int(price / 14 * 65535), "owner": 65535 - int(price / 14 * 65535)}
    assert rounds.weights(LAUNCH - 1, records, LISTING, "owner") == {"owner": 65535}
    assert rounds.weights(LAUNCH + 14 * 20, records, LISTING, "owner") == {"owner": 65535}


def test_a_cancelled_finding_stops_being_paid():
    records = settle([commit(FIRST, reveal("a"))], [reveal("a")])
    data = json.loads(RAW) | {"cancelled": [{"block": FIRST + 2000, "finding": hashed(reveal("a"))}]}
    stopped = Listing.load(json.dumps(data).encode(), TARGETS)
    assert "a" in rounds.weights(LAUNCH, records, stopped, "owner")
    assert "a" not in rounds.weights(LAUNCH + 10, records, stopped, "owner")
    assert stopped.digest != LISTING.digest


@pytest.mark.parametrize("seed", range(20))
def test_two_validators_agree_whatever_order_things_arrive_in(seed):
    r = random.Random(seed)
    reveals = {h: [reveal(h, r.choice(list(TARGETS)), r.choice(["good", "bad1", "bad2"]), str(i)) for i in range(r.randrange(1, 6))] for h in "abcdef"}
    commits = [commit(FIRST + r.randrange(4), *rs) for rs in reveals.values()]
    flat = [x for rs in reveals.values() for x in rs]
    one = settle(commits, flat)
    r.shuffle(commits), r.shuffle(flat)
    two = settle(commits, flat + flat[:3])
    assert one == two and rounds.weights(LAUNCH, one, LISTING, "o") == rounds.weights(LAUNCH, two[::-1], LISTING, "o")
