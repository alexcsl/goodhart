"""Random rounds against the payment rules, written by the AI model that reviewed version 6 with the task to earn money without work.

Runs 5,000+ randomized rounds across 625 multi-round scenarios plus targeted
stress tests against goodhart.rounds, goodhart.ledger, goodhart.chain,
goodhart.scan, and goodhart.standing, checking invariants derived from
docs/DESIGN.md Rules 1 to 11.

Run:
    python sim/random_rounds.py
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(CODE / "tests"))

from goodhart import chain, ledger, rounds, verify  # noqa: E402
from goodhart.chain import Commit  # noqa: E402
from goodhart.rounds import Listing, Reveal  # noqa: E402
from goodhart.targets import Target  # noqa: E402


class FakeTarget(Target):
    @property
    def digest(self) -> str:
        return self.commit or f"v-{self.id}"


def make_template(text: str) -> str:
    return json.dumps([{"type": "literal", "text": text}])


def make_reveal(hotkey: str, target_id: str, text: str, salt: str, window: int) -> Reveal:
    return Reveal(window, hotkey, target_id, make_template(text), salt)


def fhash(target: Target, r: Reveal) -> str:
    return verify.finding_hash(target, rounds.template.parse(r.template), r.hotkey, r.salt)


def make_judge(stop_tag: str = "stop"):
    def judge(target: Target, r: Reveal, beacon: str, retest: bool = False, block: int = 0) -> verify.Receipt:
        raw = r.template
        if stop_tag in raw:
            return verify.Receipt(fhash(target, r), r.target, beacon, "rejected", "the grader stopped: timeout", "", (), 0.0, "")
        if "ask" in raw:
            verdict = "needs_maintainer"
            reason = "waiting"
        elif "good" in raw and not ("oldonly" in raw and target.commit.endswith("v2")):
            verdict = "accepted"
            reason = ""
        else:
            verdict = "rejected"
            reason = "too few puzzles passed"
        return verify.Receipt(fhash(target, r), r.target, beacon, verdict, reason, "", (), 0.0, "")
    return judge


def build_versions():
    specs = [
        ("p/a", "p", "before", "va1"),
        ("p/a", "p", "after", "va2"),
        ("p/b", "p", "before", "vb1"),
        ("p/c", "p", "after", "vc1"),
        ("q/d", "q", "before", "qd1"),
        ("q/d", "q", "after", "qd2"),
        ("q/e", "q", "after", "qe1"),
    ]
    out = {}
    for tid, proj, origin, ver in specs:
        t = FakeTarget(tid, "", ver, proj, "", origin, "text", {}, Path("."))
        out[t.digest] = t
    return out


def run_suite(n_scenarios: int = 625, rounds_per_scenario: int = 8, seed: int = 20261230) -> dict:
    rng = random.Random(seed)
    versions = build_versions()
    judge = make_judge()
    target_ids = ["p/a", "p/b", "p/c", "q/d", "q/e"]
    hotkeys = ["m0", "m1", "m2", "m3", "m4", "cheat"]
    burn_key = "owner"

    failures: Counter[str] = Counter()
    examples: dict[str, str] = {}
    checks_run: Counter[str] = Counter()
    total_rounds = 0

    def fail(name: str, detail: str) -> None:
        failures[name] += 1
        if name not in examples:
            examples[name] = detail

    for sc in range(n_scenarios):
        start_win = rng.randrange(5, 50)
        base_block = chain.bounds(start_win)[0]
        launch_offset = rng.choice([0, 1, 59, 200])
        tx_counter = 0

        # Optionally start q/e already sponsored so INV-4 tests genuine sponsored targets from launch
        qe_entry: dict = {"id": "q/e", "version": "qe1", "block": base_block + launch_offset}
        if rng.random() < 0.5:
            tx_counter += 1
            burned = rng.choice([ledger.POOL * ledger.RAO // 2, ledger.POOL * ledger.RAO, 2 * ledger.POOL * ledger.RAO])
            qe_entry["sponsors"] = [{"tx": f"{base_block + launch_offset}-{tx_counter}", "burned": burned}]

        target_entries = [
            {"id": "p/a", "version": "va1", "block": base_block + launch_offset},
            {"id": "p/b", "version": "vb1", "block": base_block + launch_offset},
            {"id": "p/c", "version": "vc1", "block": base_block + launch_offset},
            {"id": "q/d", "version": "qd1", "block": base_block + launch_offset},
            qe_entry,
        ]
        scans = [{"block": base_block + launch_offset, "hash": "scan1"}]

        # Possible mid-round sponsor on p/c (including 1 RAO micro-sponsors)
        if rng.random() < 0.6:
            sp_win = start_win + rng.randrange(0, rounds_per_scenario)
            sp_block = chain.bounds(sp_win)[0] + rng.randrange(1, chain.WINDOW - 1)
            burned = rng.choice([1, 1000, ledger.POOL * ledger.RAO // 100, ledger.POOL * ledger.RAO, 3 * ledger.POOL * ledger.RAO])
            tx_counter += 1
            if sp_block > base_block + launch_offset:
                target_entries.append({
                    "id": "p/c", "version": "vc1", "block": sp_block,
                    "sponsors": [{"tx": f"{sp_block}-{tx_counter}", "burned": burned}],
                })

        # Possible fix versions v2 for p/a and q/d
        for tid, ver in (("p/a", "va2"), ("q/d", "qd2")):
            if rng.random() < 0.5:
                fix_win = start_win + rng.randrange(2, rounds_per_scenario)
                fix_block = chain.bounds(fix_win)[0] + rng.choice([0, rng.randrange(1, chain.WINDOW)])
                if fix_block > base_block + launch_offset:
                    target_entries.append({"id": tid, "version": ver, "block": fix_block})

        dedup = {(e["block"], e["id"]): e for e in target_entries}
        target_entries = sorted(dedup.values(), key=lambda x: (x["block"], x["id"]))

        confirmed_list: list[dict] = []
        cancelled_list: list[dict] = []

        def make_listing() -> Listing:
            raw = json.dumps({
                "targets": target_entries,
                "confirmed": confirmed_list,
                "cancelled": cancelled_list,
                "scans": scans,
            }).encode()
            return Listing.load(raw, versions)

        listing = make_listing()

        # INV-10: launch window scan lookup should never fall back to None when scans start at launch
        checks_run["INV-10:launch_window_scan_none"] += 1
        if launch_offset > 0 and listing.scan(chain.bounds(start_win)[0]) is None:
            fail("INV-10:launch_window_scan_none",
                 f"scenario={sc} start_win={start_win} bounds0={chain.bounds(start_win)[0]} first_scan={scans[0]['block']}")

        history: list[rounds.Round] = []
        old_reveals: dict[str, Reveal] = {}
        scenario_inputs = []

        for step in range(rounds_per_scenario):
            win = start_win + step
            first, last = chain.bounds(win)
            beacon = f"beacon-{sc}-{step}"
            total_rounds += 1

            all_prev = [r for past in history for r in past.records]
            waiting = [r for r in all_prev if r.receipt.verdict == "needs_maintainer" and not r.retest_of]
            accepted = [r for r in all_prev if r.receipt.verdict == "accepted" and not r.retest_of]
            if waiting and rng.random() < 0.5:
                pick = rng.choice(waiting)
                if not any(c["finding"] == pick.receipt.finding for c in confirmed_list):
                    confirmed_list.append({"block": first + rng.randrange(chain.WINDOW), "finding": pick.receipt.finding})
            if accepted and rng.random() < 0.25:
                pick = rng.choice(accepted)
                if not any(c["finding"] == pick.receipt.finding for c in cancelled_list):
                    cancelled_list.append({"block": first + rng.randrange(chain.WINDOW), "finding": pick.receipt.finding})
            listing = make_listing()

            commits: list[Commit] = []
            reveals: list[Reveal] = []
            for hk in hotkeys:
                if rng.random() < 0.35:
                    continue
                c_block = first + rng.choice([0, rng.randrange(chain.WINDOW), chain.WINDOW - 1])
                n_hashes = rng.randrange(1, 5)
                h_list = []
                hk_reveals = []
                for k in range(n_hashes):
                    tid = rng.choice(target_ids)
                    cur = listing.current(tid, c_block)
                    if cur is None:
                        continue
                    t_obj = versions[cur.version]
                    kind = rng.choices(["good", "good oldonly", "ask", "bad", "stop"], weights=[30, 15, 20, 25, 10])[0]
                    rev = make_reveal(hk, tid, f"{kind}-{sc}-{step}-{k}", f"salt-{hk}-{k}", win)
                    fh = fhash(t_obj, rev)
                    if fh not in h_list:
                        h_list.append(fh)
                        hk_reveals.append((fh, rev))
                if not h_list:
                    continue
                commits.append(Commit(hk, c_block, tuple(h_list)))
                for fh, rev in hk_reveals:
                    if rng.random() < 0.8:
                        reveals.append(rev)
                        old_reveals[fh] = rev

            done = rounds.settle(win, commits, reveals, beacon, listing, versions, history, old_reveals, judge)
            scenario_inputs.append((win, commits, reveals, beacon))

            # INV-1a: Input order invariance in rounds.settle
            checks_run["INV-1a:settle_order_invariance"] += 1
            c_shuf = list(commits)
            r_shuf = list(reveals) + reveals[:2]
            rng.shuffle(c_shuf)
            rng.shuffle(r_shuf)
            if rounds.settle(win, c_shuf, r_shuf, beacon, listing, versions, history, old_reveals, judge) != done:
                fail("INV-1a:settle_order_invariance", f"scenario={sc} win={win}")

            # INV-8a: Thief copying seen hashes never alters honest records or earns credit
            seen_hashes = [h for c in commits for h in c.hashes]
            if seen_hashes:
                checks_run["INV-8a:thief_neutral"] += 1
                thief_hashes = tuple(rng.sample(seen_hashes, min(len(seen_hashes), rng.randrange(1, 6))))
                thief = Commit("thief_x", first + rng.randrange(chain.WINDOW), thief_hashes)
                with_thief = rounds.settle(win, [thief, *commits], reveals, beacon, listing, versions, history, old_reveals, judge)
                if with_thief.records != done.records:
                    fail("INV-8a:thief_neutral", f"scenario={sc} win={win}")

            # INV-8b: Pure splitter copying an honest (non-late, fully-revealed) hotkey's commit under a later clone never raises owner's credit
            cheat_commit = next((c for c in commits if c.hotkey == "cheat"), None)
            late_now = {h for past in history if win - rounds.LAST_IN_LINE <= past.window < win for h in past.silent}
            cheat_revs = [rev for rev in reveals if rev.hotkey == "cheat"]
            if cheat_commit and cheat_commit.block < last and "cheat" not in late_now and len(cheat_revs) == len(cheat_commit.hashes):
                # Only test when cheat did not hit MAX_FAILED / stop (so clone isn't just buying extra failure budget)
                cheat_recs = [r for r in done.records if r.hotkey == "cheat"]
                if not any(r.receipt.verdict != "accepted" for r in cheat_recs):
                    checks_run["INV-8b:splitter_later_clone_neutral"] += 1
                    clone_revs = []
                    clone_hashes = []
                    for rev in cheat_revs:
                        cur = listing.current(rev.target, cheat_commit.block + 1)
                        if cur and cur.version == listing.current(rev.target, cheat_commit.block).version:
                            cr = Reveal(win, "cheat_clone", rev.target, rev.template, rev.salt + "c")
                            clone_revs.append(cr)
                            clone_hashes.append(fhash(versions[cur.version], cr))
                    if clone_hashes:
                        clone_c = Commit("cheat_clone", cheat_commit.block + 1, tuple(dict.fromkeys(clone_hashes)))
                        with_clone = rounds.settle(win, [*commits, clone_c], [*reveals, *clone_revs], beacon, listing, versions, history, old_reveals, judge)
                        def owner_credit(rd: rounds.Round) -> Fraction:
                            cr = rounds.credits([r for past in [*history, rd] for r in past.records], listing, last)
                            return sum((c.amount for c in cr.values() if c.hotkey in ("cheat", "cheat_clone")), Fraction(0))
                        if owner_credit(with_clone) > owner_credit(done):
                            fail("INV-8b:splitter_later_clone_neutral", f"scenario={sc} win={win}")

            # INV-5b: A cancelled finding must NOT be retested on a new version
            checks_run["INV-5b:cancelled_finding_retested"] += 1
            cancelled_set = {c.finding for c in listing.cancelled if c.block <= last}
            for rec in done.records:
                if rec.retest_of and rec.retest_of in cancelled_set:
                    fail("INV-5b:cancelled_finding_retested",
                         f"scenario={sc} win={win} retest_of={rec.retest_of[:10]} on version={rec.version}")

            # INV-6a: LAST_IN_LINE penalty must not raise a hotkey's price
            checks_run["INV-6a:late_penalty_raises_price"] += 1
            commit_block_map = {c.hotkey: c.block for c in commits}
            late_set = {h for past in history if win - rounds.LAST_IN_LINE <= past.window < win for h in past.silent}
            for rec in done.records:
                if not rec.retest_of and rec.hotkey in late_set:
                    actual_cb = commit_block_map[rec.hotkey]
                    if rec.committed > actual_cb:
                        cur_actual = listing.current(rec.receipt.target, actual_cb)
                        cur_inflated = listing.current(rec.receipt.target, rec.committed)
                        if cur_actual and cur_inflated and cur_actual.version == cur_inflated.version:
                            p_actual = ledger.price(cur_actual, actual_cb)
                            p_inflated = ledger.price(cur_inflated, rec.committed)
                            if p_inflated > p_actual:
                                fail("INV-6a:late_penalty_raises_price",
                                     f"scenario={sc} win={win} hk={rec.hotkey} actual_block={actual_cb} "
                                     f"recorded={rec.committed} price {float(p_actual):.4f}->{float(p_inflated):.4f}")

            history.append(done)

            events = [
                ledger.Accepted(start, r.receipt.target, r.version, r.receipt.finding, r.hotkey, r.committed, r.lot)
                for past in history for r in past.records
                if (start := listing.accepts(r, last)) is not None
            ]
            all_events = [*listing.targets, *listing.cancelled, *events]
            credits = rounds.credits([r for past in history for r in past.records], listing, last)
            hand = ledger.build(all_events)

            # INV-1b: ledger.build order invariance
            checks_run["INV-1b:ledger_order_invariance"] += 1
            ev_shuf = list(all_events) + all_events[::3]
            rng.shuffle(ev_shuf)
            if ledger.build(ev_shuf) != hand:
                fail("INV-1b:ledger_order_invariance", f"scenario={sc} win={win}")

            # INV-9: Weights, burn, u16, and deregistration conservation
            checks_run["INV-9:weights_and_burn_conservation"] += 1
            shares, burn = ledger.weights(credits, last)
            if sum(shares.values(), Fraction(0)) + burn != Fraction(1):
                fail("INV-9:weights_and_burn_conservation", f"shares+burn!=1 sc={sc} win={win}")
            if burn < 0 or burn > 1 or any(v < 0 for v in shares.values()):
                fail("INV-9:weights_and_burn_conservation", f"negative share/burn sc={sc} win={win}")
            u16 = ledger.as_u16(shares, burn, burn_key)
            if sum(u16.values()) != 65535 or any(v < 0 for v in u16.values()):
                fail("INV-9:weights_and_burn_conservation", f"u16 sum={sum(u16.values())} sc={sc} win={win}")
            uids = {burn_key: 0, **{h: i + 1 for i, h in enumerate(hotkeys) if rng.random() < 0.7}}
            mapped = chain.by_uid(u16, uids, burn_key)
            if sum(mapped.values()) != 65535 or any(v <= 0 for v in mapped.values()):
                fail("INV-9:weights_and_burn_conservation", f"by_uid sum={sum(mapped.values())} sc={sc} win={win}")

        # INV-2: Replay from scratch with reversed inputs produces identical fingerprints
        checks_run["INV-2:replay_determinism"] += 1
        r1: list[rounds.Round] = []
        r2: list[rounds.Round] = []
        for win, commits, reveals, beacon in scenario_inputs:
            r1.append(rounds.settle(win, commits, reveals, beacon, listing, versions, r1, old_reveals, judge))
            r2.append(rounds.settle(win, list(reversed(commits)), list(reversed(reveals)), beacon, listing, versions, r2, old_reveals, judge))
        if rounds.fingerprints(r1) != rounds.fingerprints(r2):
            fail("INV-2:replay_determinism", f"scenario={sc}")

        # INV-3 & INV-4: total vested credit per (target, version) <= max price (and <= 0.8*fee when sponsored from start)
        checks_run["INV-3:total_vested_le_price"] += 1
        checks_run["INV-4:sponsored_vested_le_80pct_fee"] += 1
        final_block = chain.bounds(start_win + rounds_per_scenario)[1]
        final_credits = rounds.credits([r for past in history for r in past.records], listing, final_block)
        finding_ver = {r.receipt.finding: (r.receipt.target, r.version) for past in history for r in past.records if not r.retest_of}
        vested_by_tv: dict[tuple[str, str], Fraction] = {}
        for f, c in final_credits.items():
            tv = finding_ver.get(f)
            if tv:
                vested = ledger.paid_by(c, c.end + ledger.VEST)
                vested_by_tv[tv] = vested_by_tv.get(tv, Fraction(0)) + vested
        for (tid, ver), total_vested in vested_by_tv.items():
            entries = [t for t in listing.targets if t.target == tid and t.version == ver]
            max_p = max(ledger.price(e, final_block) for e in entries)
            if total_vested > max_p:
                fail("INV-3:total_vested_le_price",
                     f"scenario={sc} target={tid}/{ver} vested={float(total_vested):.4f} max_price={float(max_p):.4f}")
            # Check sponsored-from-start versions (every entry for this version has fee > 0)
            if all(e.fee > 0 for e in entries):
                max_fee = max(e.fee for e in entries)
                if total_vested > ledger.SPONSOR_SHARE * max_fee:
                    fail("INV-4:sponsored_vested_le_80pct_fee",
                         f"scenario={sc} target={tid}/{ver} vested={float(total_vested):.4f} 0.8*fee={float(ledger.SPONSOR_SHARE * max_fee):.4f}")

        # INV-7: Sponsoring new code must never reduce price below BASE or flip rising=True on sub-BASE targets
        checks_run["INV-7:sponsor_floor_and_rising"] += 1
        for e in listing.targets:
            if not e.before_launch and e.fee > 0:
                p = ledger.price(e, e.block)
                if p < ledger.BASE:
                    fail("INV-7a:sponsor_reduces_price_below_base",
                         f"scenario={sc} target={e.target} fee={e.fee} price={p} < BASE={ledger.BASE}")
                if p <= ledger.BASE and e.kind != 'sponsored':
                    fail("INV-7b:micro_sponsor_marks_rising_true",
                         f"scenario={sc} target={e.target} fee={e.fee} price={p} ")

    return {
        "scenarios": n_scenarios,
        "total_rounds": total_rounds,
        "checks_run": dict(checks_run),
        "failures": dict(failures),
        "examples": examples,
    }


def run_targeted_late_vs_honest(n_trials: int = 1000) -> dict:
    """INV-6b: Penalized LAST_IN_LINE hotkey must never beat an honest hotkey committing in the same window."""
    versions = build_versions()
    judge = make_judge()
    listing = Listing.load(json.dumps({"targets": [{"id": "p/a", "version": "va1", "block": 0}]}).encode(), versions)
    wins_by_late = 0
    for i in range(n_trials):
        win = 10 + i
        first, last = chain.bounds(win)
        beacon = f"b-{i}"
        past = [rounds.Round(win - 1, (), ("late_hk",))]
        r_honest = make_reveal("honest_hk", "p/a", "ask", f"h-{i}", win)
        r_late = make_reveal("late_hk", "p/a", "good", f"l-{i}", win)
        t_obj = versions["va1"]
        c_honest = Commit("honest_hk", last, (fhash(t_obj, r_honest),))
        c_late = Commit("late_hk", first, (fhash(t_obj, r_late),))
        done = rounds.settle(win, [c_honest, c_late], [r_honest, r_late], beacon, listing, versions, past, {}, judge)
        conf_block = chain.bounds(win + 1)[0]
        confirmed = Listing.load(json.dumps({
            "targets": [{"id": "p/a", "version": "va1", "block": 0}],
            "confirmed": [{"block": conf_block, "finding": fhash(t_obj, r_honest)}],
        }).encode(), versions)
        end_next = chain.bounds(win + 1)[1]
        credits = rounds.credits(done.records, confirmed, end_next)
        if fhash(t_obj, r_honest) not in credits and fhash(t_obj, r_late) in credits:
            wins_by_late += 1
    return {"trials": n_trials, "late_beat_honest": wins_by_late}


def run_targeted_cancel_reopen(n_trials: int = 500) -> dict:
    """INV-5a: After a finding on (T, V) is cancelled, a new valid finding on (T, V) should win."""
    versions = build_versions()
    judge = make_judge()
    blocked_rounds = 0
    blocked_ledger = 0
    t_obj = versions["va1"]
    for i in range(n_trials):
        win = 10 + i * 3
        first, last = chain.bounds(win)
        r_bad = make_reveal("bad_miner", "p/a", "good", f"bad-{i}", win)
        fh_bad = fhash(t_obj, r_bad)
        base = Listing.load(json.dumps({"targets": [{"id": "p/a", "version": "va1", "block": 0}]}).encode(), versions)
        r0 = rounds.settle(win, [Commit("bad_miner", first, (fh_bad,))], [r_bad], f"b0-{i}", base, versions, [], {}, judge)
        cancel_blk = chain.bounds(win + 1)[0]
        after = Listing.load(json.dumps({
            "targets": [{"id": "p/a", "version": "va1", "block": 0}, {"id": "p/a", "version": "va1", "block": cancel_blk}],
            "cancelled": [{"block": cancel_blk, "finding": fh_bad}],
        }).encode(), versions)
        r_honest = make_reveal("honest_miner", "p/a", "good", f"hon-{i}", win + 2)
        fh_hon = fhash(t_obj, r_honest)
        r2 = rounds.settle(win + 2, [Commit("honest_miner", chain.bounds(win + 2)[0], (fh_hon,))],
                           [r_honest], f"b2-{i}", after, versions, [r0], {fh_bad: r_bad}, judge)
        if not r2.records:
            blocked_rounds += 1
        credits = ledger.build([
            *after.targets, *after.cancelled,
            ledger.Accepted(last, "p/a", "va1", fh_bad, "bad_miner", first, "a"),
            ledger.Accepted(chain.bounds(win + 2)[1], "p/a", "va1", fh_hon, "honest_miner", chain.bounds(win + 2)[0], "b"),
        ])
        if fh_hon not in credits:
            blocked_ledger += 1
    return {"trials": n_trials, "blocked_in_rounds": blocked_rounds, "blocked_in_ledger": blocked_ledger}


if __name__ == "__main__":
    res = run_suite(n_scenarios=625, rounds_per_scenario=8)
    print(f"Main randomized suite: {res['scenarios']} scenarios, {res['total_rounds']} rounds")
    print("Invariants that HELD (0 failures):")
    for k in sorted(res["checks_run"]):
        base = k.split(":")[0]
        if not any(f.startswith(base) for f in res["failures"]):
            print(f"  PASS {k} ({res['checks_run'][k]} checks)")
    print("Invariants VIOLATED:")
    for k in sorted(res["failures"]):
        print(f"  FAIL {k}: {res['failures'][k]} hits | e.g. {res['examples'][k]}")
    late_res = run_targeted_late_vs_honest(1000)
    print(f"Targeted INV-6b (late vs honest at last): {late_res}")
    cancel_res = run_targeted_cancel_reopen(500)
    print(f"Targeted INV-5a (cancelled finding blocks version): {cancel_res}")
    sys.exit(bool(res["failures"] or late_res["late_beat_honest"] or cancel_res["blocked_in_rounds"] or cancel_res["blocked_in_ledger"]))
