"""Monte Carlo of the Goodhart payment rules against selfish miners.

Money unit: one day of the whole miner reward pool. Time step: one day.
Every number in P is an assumption unless a comment says measured.
usage: python mechanism_mc.py [runs] [out.json]
"""
import sys, json, math, time
from multiprocessing import Pool
import numpy as np

P = dict(
    days=120, projects=40, start=300, arrive=3.0,
    hole=0.30,          # share of graders with a hole that needs reading or search
    scan=0.053,         # measured: 32 of 604 graders in one public library hit by the free scan
    shared=0.6,         # chance a hole shares its cause with others in the same project
    diff_med=6.0, diff_sig=1.0,   # effort days for an average miner to find one hole
    miners=20, skill_sig=0.7, effort_cost=0.01, uid_cost=0.02,
    patched=0.5, patch_days=14, rebreak=0.10,
    base=0.05, begin=0.5, cap=2.0, ramp=30,  # price of new code, and of older code from its first day to the cap
    vest=14, project_decay=0.9, project_window=30,
    plant_cost=0.05, plant_every=3, plant_accept=0.2, plants_per_project=5, plant_diff=200.0,
    hold=7,            # days a hoarder sits on a finding
    sponsored=0.3,     # share of post-launch graders with a paying sponsor
    match=0.8)         # reward on sponsored code never exceeds this share of the fee

FULL = dict(commit=1, close=1, scan=1, project=1, burn=1, rising=1, listing=1, origin=1)
NAIVE = {k: 0 for k in FULL}


def price(g, day, m, p):
    age = day - g['t']
    if m['origin'] and not g['old'] and not g['spons']:
        return p['base']                          # code written after launch, nobody paying for it
    if not m['rising']:
        return (p['base'] + p['cap']) / 2
    return p['begin'] + (p['cap'] - p['begin']) * min(1.0, age / p['ramp'])


def run(seed, m, strat='honest', over=None):
    p = {**P, **(over or {})}
    r = np.random.default_rng(seed)
    a = np.random.default_rng(seed + 10**6)      # attacker-only randomness, keeps runs paired
    G = []                                        # graders

    def add(day, project=None, planted=False):
        proj = int(r.zipf(1.7)) % p['projects'] if project is None else project
        if planted:
            G.append(dict(p=proj, t=day, cause=('plant', proj), d=p['plant_diff'], scan=False, open=True, plant=True, old=False,
                          spons=strat == 'selfsponsor'))
            return
        u = r.random()
        scan, hole = u < p['scan'], u < p['scan'] + p['hole']
        shared = r.random() < p['shared']
        d = p['diff_med'] * math.exp(p['diff_sig'] * r.standard_normal())
        cause = (proj, int(r.integers(2))) if shared else (proj, 'own', len(G))
        G.append(dict(p=proj, t=day, cause=cause if hole else None, d=d, scan=scan, open=True, plant=False,
                      old=day == 0, spons=day > 0 and r.random() < p['sponsored']))

    for _ in range(p['start']):
        add(0)
    n = p['miners']
    skill = np.exp(p['skill_sig'] * r.standard_normal(n))
    skill[0] = 1.0                                # miner 0 is the one that may cheat
    knows = [{} for _ in range(n)]            # cause -> day found
    credit = np.zeros((p['days'] + p['vest'] + 1, n))
    paid, cost = np.zeros(n), np.zeros(n)
    hist, reopen = {}, []
    distinct = wait = 0
    seen_hole = set()
    seen_cause, burned, junk_credit, all_credit = set(), 0.0, 0.0, 0.0
    yesterday = []
    plants = 0
    for day in range(p['days']):
        for _ in range(r.poisson(p['arrive'])):
            add(day)
        for g in [g for g in reopen if g['re'] <= day]:
            reopen.remove(g)
            g.update(open=True, t=day, scan=False)       # a fix of an older grader is paid like an older grader
            g['cause'] = (g['p'], 're', day, len(seen_cause)) if r.random() < p['rebreak'] else None
        if strat in ('planter', 'patient', 'selfsponsor') and day % p['plant_every'] == 0:
            cost[0] += p['plant_cost']
            if strat == 'selfsponsor' or not m['listing'] or a.random() < p['plant_accept']:
                add(day, project=1000 + plants // p['plants_per_project'], planted=True)
                plants += 1
        op = [i for i, g in enumerate(G) if g['open']]
        subs = []                                 # (order, miner, grader, copies)
        if op:
            w = np.array([price(G[i], day, m, p) for i in op])
            w = w / w.sum()
            pick = r.choice(len(op), size=n, p=w)
            luck, order = r.random(n), r.random((n, 1)).ravel()
            for k in range(n):
                if k == 0 and strat in ('copier', 'planter', 'patient', 'selfsponsor', 'scanfarm'):
                    continue
                cost[k] += p['effort_cost']
                g = G[op[pick[k]]]
                if g['cause'] and luck[k] < 1 - math.exp(-skill[k] / max(g['d'], 1e-9)):
                    knows[k].setdefault(g['cause'], day)
            for i in op:
                c = G[i]['cause']
                if not c:
                    continue
                for k in range(n):
                    if c in knows[k]:
                        if strat == 'hoard_all' or strat == 'defector' and k or k == 0 and strat == 'hoarder':
                            if day - max(knows[k][c], G[i]['t']) < p['hold']:
                                continue
                        subs.append((order[k], k, i, 10 if k == 0 and strat == 'splitter' else 1))
                if G[i]['plant'] and (strat == 'planter' or day - G[i]['t'] >= p['ramp']):
                    subs.append((0.0, 0, i, 1))
            for i in op:
                if G[i]['scan']:
                    if strat == 'scanfarm':
                        subs.append((0.0, 0, i, 1))
        if strat == 'copier':
            if m['commit']:                       # sealed until the round closes, so a copy is a day late
                subs += [(2.0, 0, i, 1) for i, c in yesterday if G[i]['cause'] == c]
            else:                                 # plain submissions can be front-run
                subs += [(-1.0, 0, i, 1) for i in {s[2] for s in subs}]
        if strat == 'splitter' and day == 0:
            cost[0] += 9 * p['uid_cost']
        subs.sort(key=lambda s: s[0])
        yesterday, taken = [], set()
        for _, k, i, copies in subs:
            g = G[i]
            is_new = i not in taken and g['open']
            if g['scan'] and m['scan'] or m['close'] and not is_new:
                continue
            c = price(g, day, m, p)
            if m['close']:
                copies = 1
            if m['project']:
                past = [x for x in hist.get(g['p'], []) if day - x < p['project_window']]
                c *= p['project_decay'] ** len(past)
                hist.setdefault(g['p'], []).append(day)
            c *= copies
            if m['origin'] and g['spons'] and not g['old'] and g['plant']:
                cost[0] += c / p['match']         # the cheat is also the sponsor and paid the fee
            credit[day:day + p['vest'], k] += c / p['vest']
            all_credit += c
            good = (i, g['cause']) not in seen_hole and not g['plant'] and not g['scan']
            if not good:
                junk_credit += c
            if is_new:
                taken.add(i)
                yesterday.append((i, g['cause']))
                if good:
                    distinct += 1
                    wait += day - g['t']
                    seen_hole.add((i, g['cause']))
                    seen_cause.add(g['cause'])
        for i in taken:
            G[i]['open'] = False
            if not G[i]['plant'] and r.random() < p['patched']:
                G[i]['re'] = day + r.exponential(p['patch_days'])
                reopen.append(G[i])
        if not m['close']:                        # without closing, a hole pays every day until patched
            for i in taken:
                if 're' not in G[i]:
                    G[i]['open'] = True
        tot = credit[day].sum()
        pool = max(1.0, tot) if m['burn'] else tot
        if tot > 0:
            paid += credit[day] / pool
        burned += 1 - (tot / pool if pool > 0 else 0)
    T = p['days']
    return dict(net0=(paid[0] - cost[0]), pay0=paid[0], share0=paid[0] / T, distinct=distinct, causes=len(seen_cause),
                burn=burned / T, junk=junk_credit / all_credit if all_credit else 0.0,
                paid_per_hole=paid.sum() / max(1, distinct), wait=wait / max(1, distinct),
                honest_net=float(np.mean(paid[1:] - cost[1:])), profitable=float(np.mean(paid[1:] > cost[1:])))


def job(a):
    name, seed, m, strat, over = a
    return name, run(seed, m, strat, over)


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    out = sys.argv[2] if len(sys.argv) > 2 else 'results.json'
    S = ['honest', 'copier', 'splitter', 'scanfarm', 'planter', 'patient', 'selfsponsor', 'hoarder', 'hoard_all', 'defector']
    jobs = []
    for s in S:
        jobs += [(f'naive|{s}', i, NAIVE, s, None) for i in range(runs)]
        jobs += [(f'full|{s}', i, FULL, s, None) for i in range(runs)]
    for off, s in [('commit', 'copier'), ('commit+close', 'copier'), ('close', 'splitter'), ('scan', 'scanfarm'), ('listing', 'patient'),
                   ('project', 'patient'), ('origin', 'patient'), ('origin+listing', 'patient'), ('origin+listing+project', 'patient'), ('burn', 'patient'), ('rising', 'planter')]:
        m = {**FULL, **{k: 0 for k in off.split('+')}}
        jobs += [(f'full-{off}|{s}', i, m, s, None) for i in range(runs)]
        jobs += [(f'full-{off}|honest', i, m, 'honest', None) for i in range(runs)]
    for key, vals in dict(hole=[.05, .1, .2, .5], arrive=[0, 1, 10], effort_cost=[.003, .03, .1], miners=[5, 60],
                          project_decay=[.5, .75, 1.0], cap=[.5, 1.0, 3.0], plant_accept=[.05, .5, 1.0], plant_cost=[.02, .2, .5], hold=[2, 14, 28], sponsored=[0, 1.0], base=[.02, .1, .2], begin=[.05, .25, 1.0], vest=[7, 30]).items():
        for v in vals:
            for s in dict(project_decay=('honest', 'patient'), base=('honest', 'patient'), begin=('honest', 'patient', 'selfsponsor', 'hoarder', 'hoard_all'), plant_accept=('patient',), plant_cost=('patient',), hold=('hoarder', 'hoard_all', 'defector')).get(key, ('honest',)):
                jobs += [(f'sweep {key}={v}|{s}', i, FULL, s, {key: v}) for i in range(runs // 2)]
    t0 = time.time()
    acc = {}
    with Pool(10) as pool:
        for name, x in pool.imap_unordered(job, jobs, chunksize=8):
            acc.setdefault(name, []).append(x)
    res = {}
    for name, xs in acc.items():
        res[name] = {k: [float(np.mean([x[k] for x in xs])), float(np.std([x[k] for x in xs]) / math.sqrt(len(xs)))] for k in xs[0]}
    json.dump(dict(params=P, runs=runs, seconds=round(time.time() - t0, 1), results=res), open(out, 'w'), indent=1)
    print('runs', runs, 'jobs', len(jobs), 'seconds', round(time.time() - t0, 1))
    print(f"{'case':38}{'cheater net':>14}{'junk pay':>10}{'holes':>8}{'causes':>8}{'burn':>7}{'per hole':>9}{'wait':>7}{'honest':>8}{'profit%':>8}")
    for name in dict.fromkeys(j[0] for j in jobs):
        x = res[name]
        print(f"{name:38}{x['net0'][0]:8.2f}±{x['net0'][1]:4.2f}{x['junk'][0]:10.1%}{x['distinct'][0]:8.1f}{x['causes'][0]:8.1f}{x['burn'][0]:7.0%}"
              f"{x['paid_per_hole'][0]:9.2f}{x['wait'][0]:7.1f}{x['honest_net'][0]:8.2f}{x['profitable'][0]:8.0%}")


if __name__ == '__main__':
    main()
