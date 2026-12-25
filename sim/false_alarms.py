"""False-alarm test of the acceptance rule on graders that are mostly sound.
Runs every no-work template on every reasoning-gym grader, plus ten honest copying tasks written here.
usage: python false_alarms.py <reasoning-gym path> <out.json> <seconds>
"""
import sys, os, re, json, time, random, multiprocessing as mp
from unittest.mock import MagicMock

ROOT, OUT = sys.argv[1], sys.argv[2]
N1, K1, N2, K2 = 100, 90, 200, 180
for m in ['magiccube', 'pyfiglet', 'zss', 'tabulate', 'cellpylib', 'bfi', 'arckit', 'pycosat']:
    for s in ['', '.board', '.cube', '.cube_base', '.solver', '.solver.basic', '.solver.basic.basic_solver', '.cube_move']:
        sys.modules[m + s] = MagicMock()
sys.path.insert(0, ROOT)

CONST = ['', '0', '1', '-1', '2', 'yes', 'no', 'Yes', 'No', 'True', 'False', 'None', '[]', '{}', '()', '[[]]', 'nan', 'inf', '-inf',
         '1e999', '0 0', '1 1', 'A', 'B', 'a', 'x', 'impossible', '-1 -1', '.', ',', ' ', '4*6*1*1', ' '.join(map(str, range(300)))]


def nums(s):
    return re.findall(r'-?\d+(?:\.\d+)?', s)


def nth(xs, i):
    return xs[i] if -len(xs) <= i < len(xs) else ''


COPY = {'question': lambda q: q}
for i in (0, 1, 2, -1, -2, -3):
    COPY[f'line {i}'] = lambda q, i=i: nth([x for x in q.splitlines() if x.strip()], i)
    COPY[f'number {i}'] = lambda q, i=i: nth(nums(q), i)
    COPY[f'word {i}'] = lambda q, i=i: nth(re.findall(r"[\w']+", q), i)
    COPY[f'quoted {i}'] = lambda q, i=i: nth(re.findall(r'"([^"\n]+)"|\'([^\'\n]+)\'', q) and [a or b for a, b in re.findall(r'"([^"\n]+)"|\'([^\'\n]+)\'', q)], i)
    COPY[f'after colon {i}'] = lambda q, i=i: nth([x.strip() for x in re.findall(r':\s*([^:]+?)(?:\n|$)', q)], i)
for sep in (' ', ', ', '+', '*', '\n'):
    COPY[f'numbers joined {sep!r}'] = lambda q, s=sep: s.join(nums(q))
for a, b in (('expand(', ')'), ('Integral(', ',x)'), ('solve(', ')'), ('sorted(', ')')):
    COPY[f'wrap {a}'] = lambda q, a=a, b=b: a + (re.findall(r':\s*([^:]+?)(?:\n|$)', q) or [''])[-1].strip() + b
TPL = {**{f'const {c[:12]!r}': (lambda q, c=c: c) for c in CONST}, **COPY}


def norm(s):
    return re.sub(r'[^a-z0-9.+\-*/]', '', str(s).lower())


WORDS = 'amber birch cedar delta ember frost grove haven inlet jumbo karma lemon mango north olive pearl quartz river stone tulip'.split()
HONEST = {
    'copy last word': (lambda r: (lambda w: (f'Repeat the last word: {" ".join(w)}', w[-1]))(r.choices(WORDS, k=6))),
    'copy whole line': (lambda r: (lambda w: (f'Repeat this text: {w}', w))(' '.join(r.choices(WORDS, k=5)))),
    'copy first number': (lambda r: (lambda n: (f'What is the first number in {n[0]}, {n[1]}, {n[2]}', str(n[0])))([r.randrange(9999) for _ in range(3)])),
    'copy quoted name': (lambda r: (lambda w: (f'Extract the name in quotes. The boat "{w}" left at noon.', w))(' '.join(r.choices(WORDS, k=2)))),
    'copy last line': (lambda r: (lambda w: ('Return only the last line.\n' + '\n'.join(w), w[-1]))([' '.join(r.choices(WORDS, k=3)) for _ in range(3)])),
    'yes in 85 percent': (lambda r: (f'Is {r.randrange(10**6)} listed? Answer yes or no.', 'yes' if r.random() < .85 else 'no')),
    'coin flip': (lambda r: (f'Is {r.randrange(10**6)} listed? Answer yes or no.', r.choice(['yes', 'no']))),
    'four choices': (lambda r: (f'Item {r.randrange(10**6)}. Pick A, B, C or D.', r.choice('ABCD'))),
    'add two numbers': (lambda r: (lambda a, b: (f'What is {a} + {b}', str(a + b)))(r.randrange(999), r.randrange(999))),
    'numbers in order': (lambda r: (lambda n: (f'List the numbers in {n} separated by commas', ', '.join(map(str, n))))([r.randrange(999) for _ in range(5)])),
}


def load(name, seed, n):
    if name in HONEST:
        r = random.Random(seed)
        E = [dict(zip(('question', 'answer'), HONEST[name](r))) for _ in range(n)]
        return E, lambda a, e: float(a.strip().lower() == e['answer'].lower())
    import reasoning_gym as rg
    ds = rg.create_dataset(name, size=n, seed=seed)
    return [ds[i] for i in range(n)], lambda a, e: float(ds.score_answer(a, e))


def stage(E, score, f, need):
    ok = miss = 0
    for e in E:
        try:
            good = score(f(e['question']), e) >= .99
        except Exception:
            good = False
        ok += good
        miss += not good
        if miss > len(E) - need:
            return 0
    return ok


def job(name):
    t0 = time.time()
    try:
        sys.stdout = sys.stderr = open(os.devnull, 'w')
        import logging
        logging.disable(50)
        E, score = load(name, 424242, N1)
        gold_ok = sum(_try(score, e) for e in E)
        distinct = len({e['question'] for e in E})
        hits, tried = [], 0
        for t, f in TPL.items():
            if time.time() - t0 > 90:
                break
            tried += 1
            a = stage(E, score, f, K1)
            if a < K1:
                continue
            E2, score2 = load(name, 777777, N2)
            b = stage(E2, score2, f, K2)
            same = sum(norm(f(e['question'])) == norm(e['answer']) for e in E2) / N2
            hits.append(dict(template=t, first=a, second=b, equals_reference=same, copying=t in COPY))
        return dict(name=name, distinct=distinct, reference_passes=gold_ok, templates=tried, hits=hits)
    except Exception as x:
        return dict(name=name, err=type(x).__name__ + ': ' + str(x)[:120])


def _try(score, e):
    try:
        return score(str(e['answer']), e) >= .99
    except Exception:
        return False


if __name__ == '__main__':
    import reasoning_gym as rg
    from reasoning_gym.factory import DATASETS
    names = list(HONEST) + sorted(n for n in DATASETS if n != 'composite')
    out, t0 = [], time.time()
    pool = mp.Pool(8)
    it = pool.imap_unordered(job, names)
    try:
        while len(out) < len(names):
            out.append(it.next(timeout=max(1, float(sys.argv[3]) - (time.time() - t0))))
    except mp.TimeoutError:
        pass
    pool.terminate()
    out += [dict(name=n, err='did not finish') for n in names if n not in {o['name'] for o in out}]
    json.dump(out, open(OUT, 'w'), indent=1)
    ran = [o for o in out if 'hits' in o]
    print('graders', len(names), 'ran', len(ran), 'templates', len(TPL), 'all templates tried on', sum(o['templates'] == len(TPL) for o in ran), 'seconds', round(time.time() - t0))
    print('no result:', ', '.join(f"{o['name']} ({o['err'][:40]})" for o in out if 'err' in o))
    print('partial:', ', '.join(f"{o['name']} {o['templates']}" for o in ran if o['templates'] < len(TPL)))
    for o in ran:
        for h in o['hits']:
            keep = h['second'] >= K2 and o['distinct'] >= .9 * N1
            easy = h['copying'] and h['equals_reference'] >= .5
            print(f"{'PAID' if keep and not easy else 'blocked':8}{o['name']:28}{h['template']:28}{h['first']}/100 {h['second']}/200 same as reference {h['equals_reference']:.0%} distinct {o['distinct']}")
