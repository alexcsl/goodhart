# For judges

Goodhart is testnet subnet **796**. Miners are paid to find replies that get full marks from an automatic grader without doing the task. Every claim on this page has a link or a command, so you can check it without us.

The pitch in twelve slides: [web](https://alexcsl.github.io/goodhart/deck.html), [PDF](https://alexcsl.github.io/goodhart/goodhart-deck.pdf).

## Check it yourself
| Time | What | Where |
|---|---|---|
| 1 min | Break a real grader. Its own code and our validators' test run in your browser, for more than 70 listed graders | [Break one](https://alexcsl.github.io/goodhart/hunt/) |
| 1 min | Watch a small model learn the same trick | [Training replay](https://alexcsl.github.io/goodhart/#training) |
| 1 min | The round that is open now, who locked something, when the validators voted and who is paid. Your browser reads it from the chain, without a server of ours | [On the chain right now](https://alexcsl.github.io/goodhart/#now) |
| 1 min | GitHub's machines test all paid findings again from chain data and compare the validators' votes with the public receipts, every six hours | [Runs of `verify`](https://github.com/alexcsl/goodhart/actions/workflows/verify.yml) |
| 2 min | Find the hole in an example grader on your machine, with Python only: `pip install git+https://github.com/alexcsl/goodhart`, then `goodhart new g.py` and `goodhart check g.py` | [For owners](OWNERS.md) |
| 5 min | Check the votes yourself, without a wallet and without Docker: in a copy of the repository `pip install -e ".[node]"`, then `goodhart verify`. If the validators are switched off, it reads the newest public copy of their receipts. Linux, Mac or WSL | [For validators](VALIDATING.md) |
| 10 min | Test a paid finding again: `sh scripts/build_target.sh`, then `goodhart replay disclosures/puzzle24.json`. Needs Docker | [Evidence](EVIDENCE.md) |
| 20 min | A whole subnet on a private chain: two validators, a miner, two cheats, a crash and a fix | [Runs of `rehearsal`](https://github.com/alexcsl/goodhart/actions/workflows/rehearsal.yml) |

## By criterion
| Judged on | What we built | Proof |
|---|---|---|
| Incentive mechanism, 30% | The first finder is paid, on puzzles that a public beacon picks after the lock. Copying, splitting, resubmitting scan results and planting weak graders never beat honest work. A validator that lied with 24% of the stake changed nothing and earned nothing | [Every player and its best move](INCENTIVES.md), [ten strategies simulated](SIMULATION.md), [six attack reviews, 32 of 33 gaps closed with a test each](EVIDENCE.md#12-review-of-the-rules), [the lying validator](EVIDENCE.md#4-a-validator-that-lies) |
| Technical execution, 25% | Live since 27 December with our two validators, our miner, and two cheats of ours that earn nothing. Seven findings paid on chain, each with a public receipt. Validators rebuild their history from the chain after a crash, a damaged disk or sleep | [Verified by GitHub every six hours](https://github.com/alexcsl/goodhart/actions/workflows/verify.yml), [a whole subnet rehearsed on every change](https://github.com/alexcsl/goodhart/actions/workflows/rehearsal.yml) |
| Market, 15% | A small model trained on a public "make 24" grader reached 100% of the marks and solved nothing. A team that uses the same library reported a model that lost 52 points on a general maths test. Everyone who trains with automatic graders carries this risk | [Our training runs](EVIDENCE.md#6-what-a-hole-does-to-a-model), [the team's report](https://github.com/open-thought/reasoning-gym/issues/587), [who pays and why](GTM.md) |
| Fit for Bittensor, 10% | A hole takes hours of search or a good idea, and seconds of processor time to check. Many searchers with different methods beat one script. No graphics card and no AI judge | [How a round works](DESIGN.md) |
| Scale and economy, 10% | The subnet sizes itself: about 13 miners can live from public graders alone, 25 at 50 new graders a week and 33 at 100. Holes found grow from 11 to 62. Each sponsored grader burns subnet tokens | [Room for miners](SIMULATION.md#how-many-miners-it-feeds), [three libraries, 127 graders](EVIDENCE.md#5-a-second-project) |
| Go to market, 10% | A grader to break in the browser, a free check and a GitHub Action, then a badge for the owner's README, then sponsored graders. A sponsor pays in burned tokens, once for each version | [Customers, prices, goals](GTM.md), [the way to mainnet](MAINNET.md), [the badge](OWNERS.md#show-it-in-your-readme) |

## Numbers worth a second look
- A public training library is safer today. The fix for its make-24 grader had waited for seven weeks. We [tested it and reported a gap](https://github.com/open-thought/reasoning-gym/pull/589#issuecomment-8208891411), its author closed the gap nine hours later, and the maintainer merged the fix within the hour. [What happened](EVIDENCE.md#14-a-fix-that-was-merged).
- On 168 graders with a hidden hole, written by other AI models that never saw the tool, Goodhart found 131 at first sight, in more than 40 fields. [Every hit and miss](EVIDENCE.md#13-an-exam-for-goodhart-itself).
- A maintainer of reasoning-gym checked one of our findings and [confirmed it](https://github.com/open-thought/reasoning-gym/pull/606#pullrequestreview-6565053683): one changed word gets past a proposed fix, on 300 of 300 questions in two graders. [We had told its author](https://github.com/open-thought/reasoning-gym/pull/606#issuecomment-8136613341) two days before.
- Each of the seven paid holes also has a public report by someone else, so you can compare what we paid for with an independent source.

The complete rules are in [the design](DESIGN.md), and everything we measured is in [the evidence](EVIDENCE.md).
