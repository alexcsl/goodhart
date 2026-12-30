# For judges

Goodhart is testnet subnet **796**. Miners are paid to find replies that get full marks from an automatic grader without doing the task. This page says what you can check yourself, how long it takes, and what is missing.

The pitch in ten slides: [web](https://alexcsl.github.io/goodhart/deck.html), [PDF](https://alexcsl.github.io/goodhart/goodhart-deck.pdf).

## Check it yourself
| Time | What | Where |
|---|---|---|
| 1 min | Fool a real public grader, then watch a small model learn the same trick | [The page](https://alexcsl.github.io/goodhart/) |
| 1 min | The round that is open now, who locked something, when the validators voted and who is paid. Your browser reads it from the chain, without a server of ours | [On the chain right now](https://alexcsl.github.io/goodhart/#now) |
| 1 min | GitHub's machines test all paid findings again from chain data and compare the validators' votes with the public receipts, every six hours | [Runs of `verify`](https://github.com/alexcsl/goodhart/actions/workflows/verify.yml) |
| 2 min | Find the hole in an example grader on your machine, with Python only: `pip install git+https://github.com/alexcsl/goodhart`, then `goodhart new g.py` and `goodhart check g.py` | [For owners](OWNERS.md) |
| 5 min | Check the votes yourself, without a wallet and without Docker: in a copy of the repository `pip install -e ".[node]"`, then `goodhart verify`. Linux, Mac or WSL | [For validators](VALIDATING.md) |
| 10 min | Test a paid finding again: `sh scripts/build_target.sh`, then `goodhart replay disclosures/puzzle24.json`. Needs Docker | [Evidence](EVIDENCE.md) |
| 20 min | A whole subnet on a private chain: two validators, a miner, two cheats, a crash and a fix | [Runs of `rehearsal`](https://github.com/alexcsl/goodhart/actions/workflows/rehearsal.yml) |

## By criterion
| Judged on | What exists | What is missing |
|---|---|---|
| Incentive mechanism, 30% | The first finder is paid, on puzzles that a public beacon picks after the lock. Copies, repeats, holes that a free scan finds and graders planted for the reward earn nothing or lose money: [ten strategies simulated](SIMULATION.md). Six [attack reviews](EVIDENCE.md#12-review-of-the-rules) found 33 gaps, 32 of them closed, each with a test. A lying validator with 24% of the stake [changed nothing](EVIDENCE.md#4-a-validator-that-lies) | The owner holds about 90% of the stake, so today its validator decides. The owner also chooses the list of graders |
| Technical execution, 25% | Live since 27 December with two validators, a miner, a copier and a splitter. Seven findings paid on chain. Validators rebuild their history from the chain after a crash, a damaged disk or sleep | All nodes run on one laptop. When it sleeps, rounds are settled late. The page shows when they last voted |
| Market, 15% | A public "make 24" grader still pays for `6+6+6+6`. A small model trained on it reached 100% of the marks and [solved nothing](EVIDENCE.md#6-what-a-hole-does-to-a-model). A team that uses the same library [reported](https://github.com/open-thought/reasoning-gym/issues/587) a model that lost 52 points on a general maths test | No customer yet |
| Fit for Bittensor, 10% | A hole takes hours of search or a good idea, and seconds of processor time to check. No person and no model judges a clear case | A few cases, such as programs, wait for a person's yes, which is published |
| Scale and economy, 10% | [Three libraries](EVIDENCE.md#5-a-second-project), 127 graders. A sponsor burns subnet tokens for a newer grader, and nobody has to hold the money | If only 5% of graders have a hole that needs real search, honest miners lose money. Our own sample was about 5% |
| Go to market, 10% | A free check and a GitHub Action for every owner, a private report when the subnet breaks a grader, then sponsored graders. [Customers, prices, goals](GTM.md) | The only sponsor so far was us, with test tokens |

## What we say openly
- The builder runs every miner and validator so far.
- All seven paid holes had been reported in public before. Others that we found are with their owners, and we name them when the agreed time is over.
- On 168 graders with a hidden hole, written by other AI models that never saw the tool, Goodhart found 131 at first sight and accused 6 sound graders by mistake. [All misses](EVIDENCE.md#13-an-exam-for-goodhart-itself).
- The project was started for this hackathon. The first commit is from 25 December 2026.
