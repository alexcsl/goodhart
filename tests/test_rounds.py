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
        return self.commit or f"v-{self.id}"


TARGETS = {i: Named(i, "", "", i.split("/")[0], "", "before", "text", {}, None) for i in ("p/a", "p/b", "q/c")}
FIXED = Named("p/a", "", "v-new", "p", "", "before", "text", {}, None)
VERSIONS = {t.digest: t for t in (*TARGETS.values(), FIXED)}
RAW = json.dumps({"targets": [{"id": i, "version": f"v-{i}", "block": 0} for i in TARGETS]}).encode()
LISTING = Listing.load(RAW, VERSIONS)


def template(text):
    return json.dumps([{"type": "literal", "text": text}])


def reveal(hotkey, target="p/a", text="good", salt="s", window=LAUNCH):
    return Reveal(window, hotkey, target, template(text), salt)


def hashed(r, target=None):
    return verify.finding_hash(target or TARGETS[r.target], rounds.template.parse(r.template), r.hotkey, r.salt)


def commit(block, *reveals):
    return Commit(reveals[0].hotkey, block, tuple(hashed(r) for r in reveals))


def judge(target, r, beacon, retest=False, block=0):
    good = "good" in r.template and not (target is FIXED and "old" in r.template)
    verdict = "needs_maintainer" if "ask" in r.template else "accepted" if good else "rejected"
    return verify.Receipt(hashed(r, target), r.target, beacon, verdict, "" if good else "too few puzzles passed", "", (), 0.0, "")


def settle(commits, reveals, earlier=(), test=judge, listing=LISTING, beacon="b", window=LAUNCH, old=()):
    return rounds.settle(window, commits, reveals, beacon, listing, VERSIONS, earlier, {hashed(r): r for r in old}, test)


def winners(done):
    return [(r.hotkey, r.receipt.target) for r in done.records if r.receipt.verdict == "accepted" and not r.retest_of]


def listing(**more):
    return Listing.load(json.dumps(json.loads(RAW) | more).encode(), VERSIONS)


def test_the_first_commit_wins_and_the_later_one_is_not_even_tested():
    early, late = reveal("finder"), reveal("copier")
    records = settle([commit(FIRST + 9, late), commit(FIRST + 1, early)], [late, early])
    assert winners(records) == [("finder", "p/a")] and len(records.records) == 1


def test_someone_elses_hash_is_worthless():
    mine = reveal("finder")
    stolen = Commit("copier", FIRST, (hashed(mine),))
    assert settle([stolen], [mine, dataclasses.replace(mine, hotkey="copier")]).records == ()


def test_a_thief_first_in_line_gets_nothing_and_the_finder_is_still_paid():
    hidden = settle([commit(FIRST, reveal("finder"))], [])      # puts the finder behind everyone else
    window, first = LAUNCH + 1, FIRST + 360
    mine = reveal("finder", window=window)
    thief = Commit("thief", first + 9, (hashed(mine),))
    done = settle([commit(first, mine), thief], [mine], [hidden], window=window)
    assert winners(done) == [("finder", "p/a")] and len(done.records) == 1 and done.silent == ("thief",)


@pytest.mark.parametrize("seed", range(60))
def test_a_thief_changes_nothing_for_anyone_else(seed):
    r = random.Random(seed)
    window, first = LAUNCH + 1, FIRST + 360
    reveals = {h: [reveal(h, r.choice(list(TARGETS)), r.choice(["good", "ask", "bad1", "bad2"]), str(i), window) for i in range(r.randrange(1, 6))] for h in "abcd"}
    commits = [commit(first + r.randrange(300), *rs) for rs in reveals.values()]
    opened = [x for rs in reveals.values() for x in rs if r.random() < 0.9]
    past = [rounds.Round(LAUNCH, (), tuple(h for h in "abcd" if r.random() < 0.5))]
    alone = settle(commits, opened, past, window=window)
    seen = [h for c in commits for h in c.hashes]
    thieves = [Commit(f"thief{i}", first + r.randrange(300), tuple(r.sample(seen, r.randrange(1, len(seen) + 1)))) for i in range(3)]
    robbed = settle([*thieves, *commits], opened, past, window=window)
    assert robbed.records == alone.records and set(robbed.silent) == {*alone.silent, *(t.hotkey for t in thieves)}


def test_the_first_lock_is_paid_even_if_a_person_answers_after_someone_else_won():
    asks, late = reveal("finder", text="ask"), reveal("follower", window=LAUNCH + 1)
    past = [settle([commit(FIRST, asks)], [asks])]
    past.append(settle([commit(FIRST + 361, late)], [late], past, window=LAUNCH + 1))
    assert winners(past[1]) == [("follower", "p/a")]
    answer = [{"block": FIRST + 1100, "finding": hashed(asks)}]
    paid = lambda window, **said: set(rounds.weights(window, past, listing(**said), "owner")) - {"owner"}
    assert paid(LAUNCH + 1) == set(), "nobody is paid while the first lock waits"
    assert paid(LAUNCH + 4, confirmed=answer) == {"finder"} and paid(LAUNCH + 4, declined=answer) == {"follower"}
    week = rounds.HOLD // chain.WINDOW
    assert paid(LAUNCH + week) == set() and paid(LAUNCH + 1 + week) == {"follower"}, "an answer that never comes costs a week"


def test_a_reply_that_waits_behind_a_winner_does_not_delay_it():
    mine, asks = reveal("finder"), reveal("staller", text="ask")
    past = [settle([commit(FIRST, mine), commit(FIRST + 1, asks)], [asks, mine])]
    assert set(rounds.weights(LAUNCH, past, LISTING, "owner")) == {"finder", "owner"}


def test_a_version_that_comes_back_can_be_won():
    back = listing(targets=[*json.loads(RAW)["targets"], {"id": "p/a", "version": "v-new", "block": FIRST - 400}, {"id": "p/a", "version": "v-p/a", "block": FIRST - 10}])
    r = reveal("miner")
    assert set(rounds.weights(LAUNCH, [settle([commit(FIRST + 5, r)], [r], listing=back)], back, "owner")) == {"miner", "owner"}


def test_a_tie_in_one_block_follows_the_lot():
    a, b = reveal("a"), reveal("b")
    seen = {winners(settle([commit(FIRST, a), commit(FIRST, b)], [a, b], beacon=str(i)))[0][0] for i in range(20)}
    assert seen == {"a", "b"}


def test_an_unrevealed_or_changed_finding_counts_for_nothing():
    r = reveal("a")
    assert settle([commit(FIRST, r)], []) == rounds.Round(LAUNCH, (), ("a",))
    assert settle([commit(FIRST, r)], [dataclasses.replace(r, template=template("good2"))]).records == ()


def test_a_closed_target_stays_closed():
    first = settle([commit(FIRST, reveal("a"))], [reveal("a")])
    assert settle([commit(FIRST, reveal("b"))], [reveal("b")], earlier=[first]).records == ()


def test_a_target_counts_only_after_it_is_listed():
    late = Listing.load(json.dumps({"targets": [{"id": "p/a", "version": "v-p/a", "block": FIRST + 5}]}).encode(), VERSIONS)
    r = reveal("a")
    assert settle([commit(FIRST + 4, r)], [r], listing=late).records == ()
    assert winners(settle([commit(FIRST + 5, r)], [r], listing=late)) == [("a", "p/a")]


def test_an_old_version_of_a_target_is_not_tested():
    old = Listing.load(json.dumps({"targets": [{"id": "p/a", "version": "v-new", "block": 0}]}).encode(), VERSIONS)
    assert settle([commit(FIRST, reveal("a"))], [reveal("a")], listing=old).records == ()


def test_guessing_stops_after_three_failures():
    bad = [reveal("a", text=f"bad{i}") for i in range(6)]
    good = reveal("a", target="q/c")
    assert len(settle([commit(FIRST, *bad, good)], [*bad, good]).records) == rounds.MAX_FAILED


def test_one_stopped_run_is_repeated_and_a_dead_target_is_skipped():
    calls = []

    def flaky(*what):
        calls.append(what)
        if len(calls) == 1:
            raise SandboxError("down")
        return judge(*what)

    def dead(*what):
        raise SandboxError("down")

    r = reveal("a")
    assert winners(settle([commit(FIRST, r)], [r], test=flaky)) == [("a", "p/a")] and len(calls) == 2
    assert settle([commit(FIRST, r)], [r], test=dead).records == ()


@pytest.mark.parametrize("bad", [dict(target="none"), dict(template="[]"), dict(template="{"), dict(salt="x" * 200), dict(salt="\ud800"), dict(hotkey="z")])
def test_a_reveal_that_opens_no_commit_is_dropped(bad):
    r = reveal("a")
    assert rounds.locked([commit(FIRST, r)], r, LISTING, VERSIONS) == (hashed(r), TARGETS["p/a"])
    assert rounds.locked([commit(FIRST, r)], dataclasses.replace(r, **bad), LISTING, VERSIONS) is None


def test_weights_pay_the_finder_and_burn_the_rest():
    records = [settle([commit(FIRST, reveal("a"))], [reveal("a")])]
    values = rounds.weights(LAUNCH, records, LISTING, "owner")
    price = ledger.price(LISTING.targets[0], FIRST)
    assert values == {"a": int(price / 14 * 65535), "owner": 65535 - int(price / 14 * 65535)}
    assert rounds.weights(LAUNCH - 1, records, LISTING, "owner") == {"owner": 65535}
    assert rounds.weights(LAUNCH + 14 * 20, records, LISTING, "owner") == {"owner": 65535}


def test_a_cancelled_finding_stops_being_paid():
    records = [settle([commit(FIRST, reveal("a"))], [reveal("a")])]
    data = json.loads(RAW) | {"cancelled": [{"block": FIRST + 2000, "finding": hashed(reveal("a"))}]}
    stopped = Listing.load(json.dumps(data).encode(), VERSIONS)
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
    assert one == two and rounds.weights(LAUNCH, [one], LISTING, "o") == rounds.weights(LAUNCH, [two], LISTING, "o")


def test_a_hotkey_that_hides_a_lock_comes_last_for_a_day():
    holder, finder = reveal("holder"), reveal("finder")
    silent = settle([commit(FIRST, holder)], [])
    assert silent.silent == ("holder",)
    for later, winner in ((1, "finder"), (rounds.LAST_IN_LINE, "finder"), (rounds.LAST_IN_LINE + 1, "holder")):
        window = LAUNCH + later
        first = chain.bounds(window)[0]
        done = settle([commit(first, holder), commit(first + 300, finder)], [holder, finder], [silent], window=window)
        assert winners(done) == [(winner, "p/a")]


def test_the_end_of_the_line_keeps_the_price_of_its_own_lock():
    silent = settle([commit(FIRST, reveal("late"))], [])
    first, last = chain.bounds(LAUNCH + 1)
    mine, rival = reveal("late", window=LAUNCH + 1), reveal("rival", window=LAUNCH + 1)
    alone = settle([commit(first, mine)], [mine], [silent], window=LAUNCH + 1)
    assert [(r.committed, r.late, r.behind) for r in alone.records] == [(first, True, last)]
    assert rounds.credits(alone.records, LISTING, last)[hashed(mine)].amount == ledger.price(LISTING.targets[0], first)
    for beacon in "abcdefgh":
        assert winners(settle([commit(first, mine), commit(last, rival)], [mine, rival], [silent], window=LAUNCH + 1, beacon=beacon)) == [("rival", "p/a")]


def test_an_overturned_finding_is_not_tried_again_and_its_version_can_be_listed_again():
    wrong, right = reveal("wrong"), reveal("right", window=LAUNCH + 4)
    before = settle([commit(FIRST, wrong)], [wrong])
    gone = [{"block": FIRST + 400, "finding": hashed(wrong)}]
    fixed = [*json.loads(RAW)["targets"], {"id": "p/a", "version": "v-new", "block": FIRST + 800}]
    assert rounds.retests(LAUNCH + 3, listing(targets=fixed), [before]) and not rounds.retests(LAUNCH + 3, listing(targets=fixed, cancelled=gone), [before])
    lock = [commit(FIRST + 1440, right)]
    done = lambda **said: winners(settle(lock, [right], [before], listing=listing(**said), window=LAUNCH + 4))
    again = [*json.loads(RAW)["targets"], {"id": "p/a", "version": "v-p/a", "block": FIRST + 400}]
    assert done(cancelled=gone) == [] and done(targets=again) == [] and done(cancelled=gone, targets=again) == [("right", "p/a")]


def test_a_retest_that_stops_the_grader_keeps_the_version_closed_for_a_while():
    old, past = reveal("a"), []
    past.append(settle([commit(FIRST, old)], [old]))

    def stops(target, r, beacon, retest=False, block=0):
        seen = judge(target, r, beacon)
        return dataclasses.replace(seen, verdict="rejected", reason="the grader stopped: time limit reached") if retest else seen

    paid = []
    for window in range(LAUNCH + 1, LAUNCH + 6):
        new = reveal("b", window=window)
        past.append(settle([Commit("b", chain.bounds(window)[0], (hashed(new, FIXED),))], [new], past, stops, relisted(FIRST + 360), window=window, old=[old]))
        paid.append(len(winners(past[-1])))
    assert paid == [0] * rounds.RETEST_ROUNDS + [1, 0]


def test_a_hidden_lock_counts_as_a_failed_guess():
    guesses = [reveal("a", text=f"bad{i}") for i in range(3)] + [reveal("a")]
    assert settle([commit(FIRST, *guesses)], [guesses[-1]]).records == ()
    assert winners(settle([commit(FIRST, *guesses[1:])], [guesses[-1]])) == [("a", "p/a")]


@pytest.mark.parametrize("why", ["time limit reached", "container exit 1"])
def test_a_reply_that_stops_the_grader_ends_the_turn(why):
    def hangs(target, r, beacon, retest=False, block=0):
        seen = judge(target, r, beacon)
        return dataclasses.replace(seen, reason=f"the grader stopped: {why}") if "bad" in r.template else seen

    slow, good = reveal("a", text="bad"), reveal("a", "q/c")
    assert len(settle([commit(FIRST, slow, good)], [slow, good], test=hangs).records) == 1


def relisted(block, version="v-new", **more):
    return listing(targets=[*json.loads(RAW)["targets"], {"id": "p/a", "version": version, "block": block, **more}])


def test_a_fix_is_tested_with_the_old_finding_and_pays_again():
    old = reveal("a", text="good old")
    before = settle([commit(FIRST, old)], [old])
    after = relisted(FIRST + 360)
    checked = settle([], [], [before], listing=after, window=LAUNCH + 1, old=[old])
    assert [(r.receipt.verdict, r.retest_of, r.version) for r in checked.records] == [("rejected", hashed(old), "v-new")]
    new = reveal("b", text="good", window=LAUNCH + 2)
    lock = Commit("b", FIRST + 720, (hashed(new, FIXED),))
    done = settle([lock], [new], [before, checked], listing=after, window=LAUNCH + 2, old=[old])
    assert winners(done) == [("b", "p/a")] and len(done.records) == 1
    paid = rounds.weights(LAUNCH + 2, [before, checked, done], after, "owner")
    price = ledger.price(after.current("p/a", FIRST + 720), FIRST + 720)
    assert price < ledger.START * 2 and paid["b"] == int(price * ledger.DECAY / 14 * 65535)


def test_an_old_finding_that_still_works_closes_the_new_version_without_pay():
    old = reveal("a")
    before = settle([commit(FIRST, old)], [old])
    after = relisted(FIRST + 360)
    copy = reveal("lazy", window=LAUNCH + 1)
    done = settle([Commit("lazy", FIRST + 360, (hashed(copy, FIXED),))], [copy], [before], listing=after, window=LAUNCH + 1, old=[old])
    assert winners(done) == [] and [r.receipt.verdict for r in done.records] == ["accepted"]
    assert set(rounds.weights(LAUNCH + 1, [before, done], after, "owner")) == {"a", "owner"}
    assert rounds.retests(LAUNCH + 2, after, [before, done]) == []


def test_a_version_waits_while_its_retest_cannot_run():
    old, new = reveal("a"), reveal("b", window=LAUNCH + 1)
    before = settle([commit(FIRST, old)], [old])

    def broken(target, r, beacon, retest=False, block=0):
        if retest:
            raise SandboxError("down")
        return judge(target, r, beacon)

    lock = Commit("b", FIRST + 361, (hashed(new, FIXED),))
    assert settle([lock], [new], [before], broken, relisted(FIRST + 360), window=LAUNCH + 1, old=[old]).records == ()


def test_a_person_can_confirm_a_finding_and_it_is_paid_from_then_on():
    asks = reveal("a", text="ask")
    done = settle([commit(FIRST, asks)], [asks])
    assert [r.receipt.verdict for r in done.records] == ["needs_maintainer"]
    said = listing(confirmed=[{"block": FIRST + 800, "finding": hashed(asks)}])
    assert "a" not in rounds.weights(LAUNCH + 1, [done], said, "owner")
    assert "a" in rounds.weights(LAUNCH + 2, [done], said, "owner")
    rival = reveal("b", window=LAUNCH + 3)
    assert settle([commit(FIRST + 1080, rival)], [rival], [done], listing=said, window=LAUNCH + 3).records == ()
    assert "a" not in rounds.weights(LAUNCH + 2, [settle([commit(FIRST, reveal("a", text="bad"))], [reveal("a", text="bad")])], said, "owner")


def test_the_price_clock_can_start_before_a_new_version():
    first = FIRST + 720
    entry = ledger.Listed(first, "p/a", "v-new", "p", True, since=0)
    assert relisted(first, since=0).current("p/a", first) == entry
    assert ledger.price(entry, 15 * ledger.BLOCKS_PER_DAY) == (ledger.START + ledger.CAP) / 2


def test_the_free_scan_of_the_time_is_used():
    dated = listing(scans=[{"block": 0, "hash": "one"}, {"block": 500, "hash": "two"}])
    assert [dated.scan(b) for b in (0, 499, 500)] == ["one", "one", "two"] and LISTING.scan(9) is None
    assert listing(scans=[{"block": 500, "hash": "two"}, {"block": 400, "hash": "one"}]).scan(0) == "one", "before the first list, the first one counts"


def test_the_free_scan_of_the_lock_block_is_the_one_that_counts(monkeypatch):
    dated = listing(scans=[{"block": 0, "hash": "one"}, {"block": FIRST + 50, "hash": "two"}])
    monkeypatch.setattr(rounds.scan, "known", lambda kind, digest: digest)
    monkeypatch.setattr(rounds.scan, "scan", lambda target, mode, known, enough: known == "two")
    monkeypatch.setattr(verify, "puzzles", lambda *_: [])
    monkeypatch.setattr(verify, "check", lambda target, parts, hotkey, salt, beacon, hit, made: verify.Receipt(
        verify.finding_hash(target, parts, hotkey, salt), target.id, beacon, "rejected" if hit else "accepted", "", "", (), 0.0, ""))
    r = reveal("a")
    assert [len(winners(settle([commit(FIRST + at, r)], [r], test=rounds.Tester(dated), listing=dated))) for at in (49, 50)] == [1, 0]


def test_histories_can_be_compared():
    one = settle([commit(FIRST, reveal("a"))], [reveal("a")])
    two, empty = rounds.Round(LAUNCH + 1), rounds.Round(LAUNCH)
    a, b = rounds.fingerprints([two, one]), rounds.fingerprints([empty, two])
    assert a == rounds.fingerprints([one, two]) and a[LAUNCH] != b[LAUNCH] and a[LAUNCH + 1] != b[LAUNCH + 1]


def test_a_confirmed_finding_that_still_works_closes_the_new_version():
    asks = reveal("a", text="ask")
    before = settle([commit(FIRST, asks)], [asks])
    after = listing(targets=[*json.loads(RAW)["targets"], {"id": "p/a", "version": "v-new", "block": FIRST + 730}],
                    confirmed=[{"block": FIRST + 725, "finding": hashed(asks)}])
    rival = reveal("b", window=LAUNCH + 2)
    done = settle([Commit("b", FIRST + 740, (hashed(rival, FIXED),))], [rival], [before], listing=after, window=LAUNCH + 2, old=[asks])
    assert [(r.retest_of, r.receipt.verdict) for r in done.records] == [(hashed(asks), "needs_maintainer")]
    again = settle([Commit("b", FIRST + 1090, (hashed(rival, FIXED),))], [dataclasses.replace(rival, window=LAUNCH + 3)], [before, done],
                   listing=after, window=LAUNCH + 3, old=[asks])
    assert again.records == ()
    assert set(rounds.weights(LAUNCH + 3, [before, done], after, "owner")) == {"a", "owner"}, "the confirmed finding is paid although a new version came first"


def test_a_question_to_a_person_is_no_failed_guess_and_is_asked_once():
    first, second, again, good = reveal("a", text="ask"), reveal("a", "p/b", "ask"), reveal("a", text="ask more"), reveal("a", "q/c")
    done = settle([commit(FIRST, first, again, second, good)], [first, second, again, good])
    assert [(r.receipt.target, r.receipt.verdict) for r in done.records] == [("p/a", "needs_maintainer"), ("p/b", "needs_maintainer"), ("q/c", "accepted")]
    window, start = LAUNCH + 1, FIRST + 360
    more = reveal("a", text="ask again", window=window)
    assert settle([commit(start, more)], [more], [done], window=window).records == ()
    other = dataclasses.replace(more, hotkey="b")
    assert len(settle([commit(start, other)], [other], [done], window=window).records) == 1, "another miner may ask too"
    answered = listing(declined=[{"block": FIRST + 300, "finding": hashed(first)}])
    assert len(settle([commit(start, more)], [more], [done], window=window, listing=answered).records) == 1


def test_a_program_that_fails_ends_the_turn(monkeypatch):
    slow, next_one = reveal("a", text="bad"), reveal("a", "p/b")
    monkeypatch.setitem(VERSIONS, "v-p/a", dataclasses.replace(TARGETS["p/a"], reply_type="program"))
    done = settle([commit(FIRST, slow, next_one)], [slow, next_one])
    assert [r.receipt.target for r in done.records] == ["p/a"]
