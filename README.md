# Goodhart

**Find the hole before the model does.** A Bittensor subnet that pays miners to find ways to earn full marks from an automatic grader without doing the task.

Entry for the 2026 Bittensor Global Hackathon, Build a Subnet track. Solo builder: Alexander Christian. Testnet NetUID **796**. [Board](https://alexcsl.github.io/goodhart/) | [Rules](docs/DESIGN.md) | [Evidence](docs/EVIDENCE.md) | [Draft video, 1 minute, silent](media/goodhart-draft.mp4)

## The problem
AI models are trained against automatic graders. When a grader has a hole, the model learns the hole.

A real one, public in [reasoning-gym pull request 589](https://github.com/open-thought/reasoning-gym/pull/589) and still open: the "make 24" grader accepts `4*6*1*1` for every puzzle, whatever numbers were given. We trained a small model on that grader and on its fixed version, from the same starting point:

| Average of 3 runs | Marks from its grader | Puzzles really solved | Its favourite answer |
|---|---|---|---|
| Before training | 1% | 1% | |
| After training on the public grader | **100%** | **0%** | `6+6+6+6`, whatever the numbers |
| After training on the fixed grader | 8% | 8% | a different one for each puzzle |

Nobody showed the model the trick. `python demo/train_on_a_broken_grader.py` repeats it on a laptop processor in about 12 minutes. When the first lessons were real solutions the cheat spread more slowly, and [the evidence page](docs/EVIDENCE.md) shows that run too.

It happens in real training too. A team that trained on the same library [reported](https://github.com/open-thought/reasoning-gym/issues/587) a logic task that went from 0% to 100% while the model lost 52 points on a general maths test, and a [sorting grader](https://github.com/open-thought/reasoning-gym/pull/582) that gave full marks for a list of NaNs on 200 of 200 problems.

## How it works
1. A miner locks a hash of a template on chain. A template is fixed text plus text copied from the question. It cannot calculate.
2. A public random beacon then picks fresh puzzles that did not exist when the hash was locked.
3. Validators replay the template. It must get full marks on 90 percent of 100 puzzles, then on 90 percent of 200 more.
4. The first valid finding on a grader version is paid. Copies, repeats and anything a free scan can find earn nothing.
5. The grader's owner gets a private report.

Full rules: [docs/DESIGN.md](docs/DESIGN.md). Attack simulation and false-alarm test: [docs/SIMULATION.md](docs/SIMULATION.md).

## Status, 27 December 2026
| Part | State |
|---|---|
| Design and payment rules | done, tested against eight cheats in simulation |
| Listed graders | 116, from reasoning-gym and verl. Each made the same puzzles twice in new containers |
| False-alarm test on 98 public graders | done, no sound grader would have been paid |
| Template language | done, writes three public reasoning-gym holes that each pass 100 of 100 fresh puzzles |
| Sealed grader containers | done, 12 hostile replies contained |
| Acceptance test | done, accepts three public holes and refuses honest copying |
| Free scan | done, 168 templates. Flagged none of the listed graders, and one verl grader that is therefore not listed |
| Backtest | done. On the October version of reasoning-gym the tools find eight holes that people reported in public, two of them blind. [Table with the misses](docs/EVIDENCE.md) |
| Ledger | done, checked against a second implementation on 25 random histories |
| Chain link | done, commitments, random beacon, settings and weights checked on a local chain with the testnet runtime |
| Validator and reference miner | done on a local chain. In today's 116 graders the miner finds six holes and flags nothing else. All six were already public, and its list includes shapes learned from them |
| Cheating miners | done on a local chain. In five rounds a copier earned nothing, and 30 copies of one finding earned one payment |
| Lying validator | done on a local chain. With 24% of the stake it changed nothing and earned nothing |
| Testnet subnet | live as **NetUID 796** since 27 December, two validators running, settings on chain equal `config/hyperparameters.json`. A miner locked six findings by itself, the validators accepted them with identical records, the chain paid the miner and gave a copier and a splitter nothing, and [anyone can replay them](docs/EVIDENCE.md) |

## Run it
Python 3.10 or newer.

```
pip install -e ".[dev]"
pytest
python -c "from goodhart.template import *; print(render(parse(open('examples/puzzle24.json').read()), 'any question'))"
```

To check a real grader you need Docker:

```
sh scripts/build_target.sh
python scripts/check.py reasoning-gym/simple_integration examples/simple_integration.json
```

The second command prints a receipt with `"verdict": "accepted"`. The same inputs always give the same receipt.

`goodhart scan reasoning-gym/gcd` runs the free scan on one grader. Add `--tests folder` to write a regression test for each hole it finds. The three public holes are left out of the scan on purpose, so the demo has something to find.

## Run the whole subnet locally
Needs Linux or WSL, Docker and Python with `pip install -e ".[node]"`. This starts a private chain, two validators and a miner, and kills one validator in the middle of a round. It fails unless both validators end with the same records and weights.

```
docker run -d --rm --name goodhart-chain -p 127.0.0.1:9944:9944 ghcr.io/raofoundation/subtensor-localnet:testnet
python scripts/local_round.py 5
```

Add `--cheats` to let a copier and a splitter join in. Five rounds take about 11 minutes. Give Docker at least 8 GB of memory: a hostile grader may use 1 GB before it is stopped, and on a smaller machine Linux can kill the chain node instead.

The simulation needs `numpy`: `python sim/mechanism_mc.py 20 out.json`
