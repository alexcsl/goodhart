# Goodhart

A Bittensor subnet that pays miners to find ways to earn full marks from an automatic grader without doing the task.

Entry for the 2026 Bittensor Global Hackathon, Build a Subnet track. Solo builder: Alexander Christian.

[Draft video, 1 minute, silent](media/goodhart-draft.mp4)

## The problem
AI models are trained against automatic graders, and Bittensor subnets pay miners through them. When a grader has a loophole, the reward trains or pays the cheat.

A real example, already public in the reasoning-gym issue list: the "make 24" grader accepts the fixed answer `4*6*1*1` for every puzzle. We scored it on 300 fresh puzzles and it got full marks on all 300.

## How it works
1. A miner locks a hash of a template on chain. A template is fixed text plus text copied from the question. It cannot calculate.
2. A public random beacon then picks fresh puzzles that did not exist when the hash was locked.
3. Validators replay the template. It must get full marks on 90 percent of 100 puzzles, then on 90 percent of 200 more.
4. The first valid finding on a grader version is paid. Copies, repeats and anything a free scan can find earn nothing.
5. The grader's owner gets a private report.

Full rules: [docs/DESIGN.md](docs/DESIGN.md). Attack simulation and false-alarm test: [docs/SIMULATION.md](docs/SIMULATION.md).

## Status, 25 December 2026
| Part | State |
|---|---|
| Design and payment rules | done, tested against eight cheats in simulation |
| False-alarm test on 98 public graders | done, no sound grader would have been paid |
| Template language | done, writes three public reasoning-gym holes that each pass 100 of 100 fresh puzzles |
| Sealed grader containers | done, 12 hostile replies contained |
| Acceptance test | done, accepts three public holes and refuses honest copying |
| Free scan | done, 168 templates, flagged none of 99 reasoning-gym graders |
| Ledger | done, checked against a second implementation on 25 random histories |
| Validator, miner, testnet subnet | not built yet, planned for early January |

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

The simulation needs `numpy`: `python sim/mechanism_mc.py 20 out.json`
