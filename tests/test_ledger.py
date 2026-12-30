import dataclasses
import random
from fractions import Fraction as F

import pytest

from goodhart import ledger
from goodhart.ledger import BASE, BLOCKS_PER_DAY as DAY, CAP, START, Accepted, Cancelled, Listed


def old(target="t", project="p", block=0, version="v1", **more):
    return Listed(block, target, version, project, before_launch=True, **more)


def won(target="t", day=30, hotkey="a", finding=None, version="v1", committed=None, lot="", behind=0):
    block = day * DAY
    return Accepted(block, target, version, finding or f"{target}-{hotkey}-{day}", hotkey, block if committed is None else committed, lot, behind)


def total(events, hotkey):
    return sum(c.amount * F(c.end - c.start, ledger.VEST) for c in ledger.build(events).values() if c.hotkey == hotkey)


def test_the_price_rises_to_the_cap():
    assert [ledger.price(old(), d * DAY) for d in (0, 15, 30, 90)] == [START, (START + CAP) / 2, CAP, CAP]


def test_new_code_without_a_sponsor_stays_at_the_base_price():
    assert ledger.price(Listed(0, "t", "v1", "p"), 300 * DAY) == BASE


def test_ten_copies_earn_the_same_as_one():
    copies = [won(hotkey="a", finding=f"f{i}", lot=str(i)) for i in range(10)]
    assert total([old(), *copies], "a") == total([old(), copies[0]], "a") == CAP


def test_the_earliest_commit_wins_whatever_order_reveals_arrive_in():
    late, early = won(hotkey="copier", committed=30 * DAY - 5), won(hotkey="finder", committed=30 * DAY - 9)
    for events in ([old(), late, early], [early, late, old()]):
        assert [c.hotkey for c in ledger.build(events).values()] == ["finder"]


def test_a_tie_in_one_block_goes_to_the_lower_lot():
    events = [old(), won(hotkey="a", finding="1", lot="f"), won(hotkey="b", finding="2", lot="0")]
    assert [c.hotkey for c in ledger.build(events).values()] == ["b"]


def test_waiting_to_reveal_does_not_raise_the_price():
    assert ledger.build([old(), won(day=30, committed=0)])["t-a-30"].amount == START


def test_a_target_reopens_only_for_new_code_at_the_base_price():
    again = won(day=40, hotkey="b", version="v2")
    assert total([old(), won(), won(day=40, hotkey="b")], "b") == 0
    assert total([old(), won(), old(block=35 * DAY), won(day=40, hotkey="b")], "b") == 0
    assert total([old(), won(), Listed(35 * DAY, "t", "v2", "p"), again], "b") == BASE * F(9, 10)


def test_an_earlier_lock_that_waited_for_a_person_takes_over_the_payment():
    late, first = won(day=31, hotkey="follower"), won(day=34, hotkey="finder", committed=30 * DAY)
    credits = ledger.build([old(), late, first])
    assert ledger.paid_by(credits["t-follower-31"], 99 * DAY) == CAP * F(3, 14)
    assert credits["t-finder-34"].amount == CAP * F(11, 14), "one version never costs more than its price"
    assert ledger.weights(credits, 35 * DAY)[0] == {"finder": CAP * F(11, 14) / 14}


@pytest.mark.parametrize("days", range(1, 15))
def test_a_sponsored_version_never_costs_more_than_its_price(days):
    events = [Listed(0, "t", "v1", "p", fee=F(1)), won(day=30, hotkey="follower"), won(day=30 + days, hotkey="finder", committed=29 * DAY)]
    assert total(events, "follower") + total(events, "finder") <= F(8, 10)


def test_an_overturned_finding_opens_its_version_only_when_it_is_listed_again():
    wrong = [old(), won(day=10, hotkey="wrong"), Cancelled(17 * DAY, "t-wrong-10")]
    right = won(day=40, hotkey="right")
    assert total([*wrong, right], "right") == 0
    paid, again = total(wrong, "wrong"), old(block=20 * DAY)
    assert total([*wrong, again, right], "right") == ledger.price(again, 40 * DAY) - paid > 0
    assert total([old(), won(day=10, hotkey="fine"), again, right], "right") == 0
    assert total([*wrong, old(block=17 * DAY), right], "right") > 0, "both can happen in one block"
    assert not ledger.build([old(), Cancelled(9 * DAY, "t-wrong-10"), won(day=10, hotkey="wrong")]), "cancelled before it was ever paid"


def test_the_end_of_the_line_does_not_raise_the_price():
    late = won(day=30, committed=0, behind=30 * DAY, hotkey="late")
    assert ledger.build([old(), late])["t-late-30"].amount == START
    rival = won(day=30, committed=30 * DAY, lot="f", hotkey="rival")
    assert [c.hotkey for c in ledger.build([old(), late, rival]).values()] == ["rival"], "even a lock in the last block comes first"


def test_a_worthless_sponsor_cannot_lower_what_others_earn():
    dust = F(1, ledger.POOL * ledger.RAO)
    new, bought = Listed(0, "t", "v1", "p"), Listed(0, "t", "v1", "p", fee=dust)
    assert ledger.price(bought, 60 * DAY) == ledger.price(new, 60 * DAY) == BASE
    grief = [e for i in range(5) for e in (Listed(0, f"g{i}", "v1", "p", fee=dust), won(f"g{i}", hotkey="griefer"))]
    for honest in (old("honest"), Listed(0, "honest", "v1", "p"), Listed(0, "honest", "v1", "p", fee=F(1))):
        alone, crowded = (ledger.build([honest, won("honest", day=40), *extra])["honest-a-40"].amount for extra in ([], grief))
        assert alone == crowded


def test_cheap_or_cancelled_findings_do_not_lower_the_pay_of_others():
    honest = won("honest", day=60)
    grief = [e for i in range(5) for e in (Listed(0, f"g{i}", "v1", "p"), won(f"g{i}", hotkey="griefer"))]
    wrong = [old("w"), won("w"), Cancelled(31 * DAY, "w-a-30")]
    assert ledger.build([old("honest"), honest, *grief, *wrong])["honest-a-60"].amount == CAP


def test_an_older_version_that_comes_back_is_paid_from_the_first_price():
    back = [old(), old(block=20 * DAY, version="v2"), old(block=50 * DAY)]
    assert ledger.build([*back, won(day=50)])["t-a-50"].amount == START
    assert not ledger.build([*back, won(day=50, committed=30 * DAY)])
    assert len(ledger.build([*back, won(day=10), won(day=55, hotkey="b")])) == 1


def test_findings_in_one_project_earn_less_each_time():
    events = [e for i in range(4) for e in (old(f"t{i}"), won(f"t{i}", day=31, committed=30 * DAY + i))]
    assert sorted((c.amount for c in ledger.build(events).values()), reverse=True) == [CAP * F(9, 10) ** i for i in range(4)]


@pytest.mark.parametrize("fee", [F(1, 100), F(1), F(3), F(50)])
def test_paying_your_own_sponsor_fee_always_loses(fee):
    events = [Listed(0, "t", "v1", "p", fee=fee), won(day=60)]
    assert 0 < total(events, "a") <= max(BASE, fee * F(8, 10)), "BASE is what the same code pays without a sponsor"


def test_a_cancelled_finding_keeps_only_what_was_already_paid():
    credit = ledger.build([old(), won(), Cancelled(37 * DAY, "t-a-30")])["t-a-30"]
    assert ledger.paid_by(credit, 99 * DAY) == CAP / 2
    assert ledger.weights({"x": credit}, 38 * DAY) == ({}, 1)


def test_unearned_reward_is_burned_and_heavy_demand_is_shared():
    credits = ledger.build([old(), won()])
    assert ledger.weights(credits, 31 * DAY) == ({"a": CAP / 14}, 1 - CAP / 14)
    many = ledger.build([e for i in range(20) for e in (old(f"t{i}", f"p{i}"), won(f"t{i}", hotkey=f"m{i % 2}"))])
    shares, burn = ledger.weights(many, 31 * DAY)
    assert shares == {"m0": F(1, 2), "m1": F(1, 2)} and burn == 0


def test_chain_weights_add_up_and_dust_is_burned():
    shares = {"a": F(1, 3), "b": F(1, 3)}
    out = ledger.as_u16(shares, F(1, 3), "owner")
    assert out == {"a": 21845, "b": 21845, "owner": 21845} and sum(ledger.as_u16({"a": F(1, 7)}, F(6, 7), "owner").values()) == 65535


def events_for(seed):
    r, out = random.Random(seed), []
    for i in range(60):
        project, start = f"p{r.randrange(8)}", r.randrange(40) * DAY
        before = r.random() < .4
        fee = F(r.randrange(1, 400), 100) if not before and r.random() < .5 else F(0)
        out.append(Listed(start, f"t{i}", "v1", project, before_launch=before, fee=fee))
        for j in range(r.randrange(4)):
            block = start + r.randrange(60) * DAY + r.randrange(DAY)
            out.append(Accepted(block, f"t{i}", "v1", f"f{i}-{j}", f"m{r.randrange(6)}", max(0, block - r.randrange(500)), str(j)))
        if r.random() < .2:
            out.append(Cancelled(start + r.randrange(70) * DAY, f"f{i}-0"))
    return out


@pytest.mark.parametrize("seed", range(25))
def test_any_order_and_any_repeats_give_the_same_ledger(seed):
    events = events_for(seed)
    mixed = events + events[::3]
    random.Random(seed).shuffle(mixed)
    assert ledger.build(events) == ledger.build(mixed)


@pytest.mark.parametrize("seed", range(25))
def test_the_ledger_matches_a_plain_floating_point_model(seed):
    """Second implementation, written like sim/mechanism_mc.py."""
    events = sorted(events_for(seed), key=ledger._order)
    listing, closed, history, model, gone = {}, set(), {}, {}, set()
    for e in events:
        if isinstance(e, Listed):
            listing[e.target] = e
        elif isinstance(e, Accepted) and e.finding not in gone and e.target in listing and e.target not in closed and listing[e.target].block <= e.committed:
            l = listing[e.target]
            closed.add(e.target)
            pay = 0.5 + 1.5 * min(1.0, (e.committed - l.block) / DAY / 30) if l.before_launch or l.fee else 0.05
            kind = "older" if l.before_launch else "sponsored" if l.fee else "new"
            pay = max(0.05, min(pay, 0.8 * float(l.fee))) if kind == "sponsored" else pay
            past = [m for m in history.get(l.project, []) if e.block - m[2] < 30 * DAY and m[3] == m[2] + 14 * DAY and kind != "sponsored" and (m[4] == "older" or m[4] == kind == "new")]
            model[e.finding] = [e.hotkey, pay * 0.9 ** len(past), e.block, e.block + 14 * DAY, kind]
            history.setdefault(l.project, []).append(model[e.finding])
        elif isinstance(e, Cancelled):
            gone.add(e.finding)
            if e.finding in model:
                m = model[e.finding]
                m[3] = max(m[2], min(m[3], e.block))
    for block in range(0, 110 * DAY, 5 * DAY + 77):
        due = {}
        for hotkey, pay, start, end, _ in model.values():
            if start <= block < end:
                due[hotkey] = due.get(hotkey, 0) + pay / 14
        top = max(1.0, sum(due.values()))
        shares, burn = ledger.weights(ledger.build(events), block)
        assert set(shares) == set(due) and all(abs(float(shares[k]) - v / top) < 1e-9 for k, v in due.items())
        assert abs(float(burn) - (1 - sum(due.values()) / top)) < 1e-9


def test_a_finding_confirmed_after_a_new_version_came_is_still_paid():
    new = old(block=20 * DAY, version="v2")
    late = won(day=25, committed=10 * DAY)
    assert set(ledger.build([old(), new, late])) == {late.finding}
    assert not ledger.build([old(), new, won(day=25, committed=21 * DAY)]), "locked for a version that was already replaced"
