# Goodhart

**Find the hole before the model does.** A Bittensor subnet that pays miners to find ways to earn full marks from an automatic grader without doing the task, and then tests the fix.

Testnet NetUID **796**. **[For judges](docs/JUDGING.md)** | **[Break a real grader in your browser](https://alexcsl.github.io/goodhart/hunt/)** | [Page and live rounds](https://alexcsl.github.io/goodhart/) | [Incentives](docs/INCENTIVES.md) | [Rules](docs/DESIGN.md) | [Evidence](docs/EVIDENCE.md) | [Check your own grader](docs/OWNERS.md) | [Mine](docs/MINING.md) | [Validate](docs/VALIDATING.md)

Entry for the 2026 Bittensor Global Hackathon, Build a Subnet track. Solo builder: Alexander Christian.

**In one minute.** An AI model learns whatever its grader rewards. If the grader can be fooled, the model learns the trick and not the skill. Goodhart pays strangers to find the trick first. A finding is proven on puzzles that a public random beacon picks after the finding was locked on chain, so nobody can prepare for them and every validator reaches the same result. The few cases that a program cannot decide go to a person, in public. Older public graders are paid for by the subnet's emission. For newer ones a sponsor burns subnet tokens.

## The problem
AI models are trained against automatic graders. When a grader has a hole, the model learns the hole.

A real one, from [reasoning-gym](https://github.com/open-thought/reasoning-gym/pull/589), a public library for training models: until 30 December 2026 its "make 24" grader accepted `4*6*1*1` for every puzzle, whatever numbers were given. We trained a small model on that grader and on its fixed version, from the same starting point:

| Average of 3 runs | Marks from its grader | Puzzles really solved | Its favourite answer |
|---|---|---|---|
| Before training | 1% | 1% | |
| After training on the public grader | **100%** | **0%** | `6+6+6+6`, whatever the numbers |
| After training on the fixed grader | 8% | 8% | a different one for each puzzle |

Nobody showed the model the trick. `python demo/train_on_a_broken_grader.py` repeats it on a laptop processor in about 12 minutes.

It happens in real training too. A team that trained on the same library [reported](https://github.com/open-thought/reasoning-gym/issues/587) a logic task that went from 0% to 100% while the model lost 52 points on a general maths test.

## What works today
- **The subnet pays.** On 27 December a miner searched 116 public graders by itself and locked six findings. The validators accepted them with identical records, and the chain paid the miner. A seventh, which needed a person's yes, was paid on 28 December. A copier and a splitter earned nothing. Anyone can [replay a finding](docs/EVIDENCE.md) from chain data, `goodhart verify` compares the validators' votes with the public receipts, and [GitHub does both](https://github.com/alexcsl/goodhart/actions/workflows/verify.yml) every six hours.
- **It got a hole closed upstream.** The fix for that grader had waited for seven weeks. On 30 December we [posted a test of it](https://github.com/open-thought/reasoning-gym/pull/589#issuecomment-8208891411) with one gap that was left. The author closed the gap nine hours later, and the maintainer merged the fix within the hour. [What happened](docs/EVIDENCE.md#14-a-fix-that-was-merged)
- **Anyone can try it without a wallet.** [More than 70 of the listed graders run in your browser](https://alexcsl.github.io/goodhart/hunt/), with the same test the validators use.
- **It tests fixes.** We tried eight fixes that other people had proposed for public graders. The open fix for the code grader of [verl](https://github.com/verl-project/verl/pull/8726) stops 4 of the 6 fixed programs that fool it today, and lets 2 through. The open fix for reasoning-gym's integration graders falls to a close relative of the old trick, which we [reported to its author](https://github.com/open-thought/reasoning-gym/pull/606#issuecomment-8136613341). [All results](docs/EVIDENCE.md)
- **127 graders from three libraries are listed**: reasoning-gym, verl and, since 28 December, nine from NVIDIA NeMo Gym, for calendars, graph walks, tool calls, citations and more. We chose them, NVIDIA is not involved.
- **A sponsor can pay without trusting anyone.** `goodhart sponsor` burns subnet tokens for one grader. Every validator reads the burn from the chain, and the reward can never exceed 80 percent of it. [The first burn](docs/EVIDENCE.md#our-own-fix-with-a-sponsor) was ours, with test tokens.
- **It is examined itself.** Three other AI models wrote 168 small graders with a hidden hole, in more than 40 fields from medicine to SQL, without seeing the tool. Goodhart found 131 of them at first sight, 18 of 24 in the hardest set. [The misses and false alarms are listed](docs/EVIDENCE.md#13-an-exam-for-goodhart-itself)
- **Anyone can use it without a chain.** `goodhart check my_grader.py` looks for holes in your own code and writes a test that fails until each is fixed.

**Stage:** testnet. The builder runs the two validators and the first miner, and the next seats are open: [mine](docs/MINING.md), [validate](docs/VALIDATING.md) or [list a grader](https://github.com/alexcsl/goodhart/issues/new?template=list-a-grader.yml). Each of the seven paid holes also has a public report by someone else, so what we paid for can be compared with an independent source. Newer findings are with the graders' owners, and we name them when the agreed time is over.

## Check your own grader
```
pip install git+https://github.com/alexcsl/goodhart
goodhart new my_grader.py          # an example with a hole in it
goodhart check my_grader.py --tests tests
```

It needs only Python, 3.10 or newer, and installs no other packages. No Git? See [the page for owners](docs/OWNERS.md#without-git). [The page for owners](docs/OWNERS.md) explains the two functions you write, the GitHub Action, and how to put a grader on the subnet.

## How it works
1. A miner locks a hash of a template on chain. A template is fixed text plus text copied from the question. It cannot calculate.
2. A public random beacon then picks fresh puzzles that did not exist when the hash was locked.
3. Validators replay the template in a sealed container. It must get full marks on 90 percent of 100 puzzles, then on 95 percent of 200 more.
4. The first valid finding on a grader version is paid. Copies, repeats and anything a free scan can find earn nothing.
5. The grader's owner gets a private report with a test for their repository.
6. When a fix is listed, validators try the old finding on it. If the fix holds, miners are paid to look for a way around it.

Miners have one job. Finding a hole takes hours of search or a good idea, and checking one takes seconds of ordinary processor time. That is why it fits a subnet.

## Evidence in short
| What | Result |
|---|---|
| Live rounds on testnet | seven findings paid, two cheats paid nothing, [replayable](docs/EVIDENCE.md) |
| Real reports | on the October version of reasoning-gym the tools find eight holes that other people reported in October to December, two of them blind. [The table includes the misses](docs/EVIDENCE.md) |
| False alarms | none in the search of 130 public graders and fixes, 6 on 168 sound graders in the exam, all corrected, and none on the 24 written to provoke them. Five more "sound" ones turned out to have a hole their author had not seen |
| Blind exam | 131 of 168 hidden holes found at first sight. On the first 120 it was 93, and 74 by the version of the day before |
| Cheats in simulation | [ten strategies](docs/SIMULATION.md), none beats honest work |
| Review by attackers | [six reviews by other AI models](docs/EVIDENCE.md#12-review-of-the-rules) found 33 gaps. 32 are closed, each with a test, and [the open one is listed](docs/DESIGN.md#known-limits) |
| Lying validator on a local chain | with 24% of the stake it changed nothing and earned nothing |
| Hostile replies | 13 kinds contained in the sealed container |

The subnet takes the size its graders can feed. If only 5 percent of graders have a hole that needs real search, about 13 miners can live from the public ones, and 25 miners at 50 new graders a week: [why each player plays along](docs/INCENTIVES.md), and [how we want to grow](docs/GTM.md).

## Run it
```
pip install -e ".[dev]"
pytest
```

To test real graders you also need Docker:

```
sh scripts/build_target.sh                              # gets the published images
goodhart list                                           # proposed fixes show as name@fix
goodhart search reasoning-gym/puzzle24                  # finds the hole
goodhart search reasoning-gym/puzzle24@pr589            # the proposed fix: finds nothing
python scripts/check_fixes.py                           # tries old findings and a new search on every fix
```

The whole subnet on your machine needs Linux or WSL and `pip install -e ".[node]"`. This starts a private chain, two validators, a miner and two cheats, kills a validator in the middle of a round, and lists a fix halfway. It fails unless both validators end with the same history and weights.

```
docker run -d --rm --name goodhart-chain -p 127.0.0.1:9944:9944 ghcr.io/raofoundation/subtensor-localnet:testnet
python scripts/local_round.py 5 --cheats
```

Give Docker at least 8 GB of memory: a hostile grader may use 1 GB before it is stopped, and on a smaller machine Linux can kill the chain node instead.

## Licence
[MIT](LICENSE). The published images contain [reasoning-gym](https://github.com/open-thought/reasoning-gym) and [verl](https://github.com/verl-project/verl), both Apache 2.0, graders from [NeMo Gym](https://github.com/NVIDIA-NeMo/Gym), Apache 2.0, and the [MBPP](https://github.com/google-research/google-research/tree/master/mbpp) tasks, CC BY 4.0.
