# Go to market

The ten slides: [on the web](https://alexcsl.github.io/goodhart/deck.html) or [as a PDF](https://alexcsl.github.io/goodhart/goodhart-deck.pdf). This page has the details. Goals are marked as goals. Nobody outside uses or pays for Goodhart today.

## Who has the problem
| Group | What goes wrong for them | What they can do now | What they would pay for |
|---|---|---|---|
| Teams that train models with automatic graders | The model learns the hole, and the marks look perfect. One team [reported](https://github.com/open-thought/reasoning-gym/issues/587) 52 points lost on a general maths test | Check their graders with one command | A reward on the graders of a long run, before it starts |
| Projects that publish graders | Everyone who trains with their library inherits the hole, and a fix can have one too | Free check, free report, free test of a fix | Nothing. They bring the graders that others pay for |
| Vendors of training environments | A buyer finds the hole first | Free check | A public record that a reward was offered and nobody took it |
| Bittensor subnets whose validators mark with code | Miners are paid for replies that did no work | Free check on the validator's marking function | A reward on that function. They already know the tokens |

## How they hear of it
1. **We break something and tell the owner first.** Each report comes with a test for their repository. The first ones went to authors of open fixes, for example in [reasoning-gym](https://github.com/open-thought/reasoning-gym/pull/606#issuecomment-8136613341).
2. **The check stays in their repository.** The test and the [GitHub Action](OWNERS.md) run on every change, and each new version of a listed grader is work for miners.
3. **The grader on the front page.** Anyone can fool it in ten seconds and see what a model learned from it.

## Price
One pool day is what all miners earn in a day, 2,952 subnet tokens.

| | Reward to the finder | Tokens a sponsor burns |
|---|---:|---:|
| Lowest price with a sponsor | 0.5 pool days, 1,476 tokens | 1,845 |
| Highest price, after 30 days unbroken | 2 pool days, 5,904 tokens | 7,380 |

The builder takes no fee. A sponsor has to buy tokens and burns them, so paid work reaches everyone who holds the token.

## How much growth it takes
Our own search broke about 5 percent of the graders we listed. At that rate 20 miners lose money on public graders alone. `python sim/supply.py 60` asks how many new sponsored graders a week change that, over 120 days:

| New graders a week | Net per miner, 20 miners | Net per miner, 5 miners |
|---:|---:|---:|
| 0 | -0.39 | 1.15 |
| 7 | -0.27 | 1.38 |
| 21 | -0.05 | 2.07 |
| 50 | 0.23 | 2.36 |
| 100 | 0.62 | 3.48 |

Pool days, standard error at most 0.05 with 20 miners and 0.26 with 5. The simulation knows only what we put in, see [its limits](SIMULATION.md). Two things follow. A few miners can live from what is there now, and a full subnet needs about 25 new graders a week. That is the number we steer by.

## Goals
| By | Goal | If it fails |
|---|---|---|
| 18 January 2027 | New public graders listed every week, first miner and first validator from outside | The page keeps saying that every key is ours |
| End of February | Validators vote on the list and on unclear findings | The owner keeps that power, and mainnet waits |
| End of March | Ten outside owners use the free check, three graders with an outside sponsor | We ask those who did not come back why, before building more |
| After that | Mainnet, once a team pays for a grader | It stays a free tool with a test network |

## What it costs to run
Two validators need a small server each, with no graphics card. Miners need any processor. Mainnet also needs the registration of a subnet, whose price moves, and that is what funding would go to first.

## Questions we expect
- **Why not run a language model over the grader yourself?** Do it, the free tool helps. A subnet adds many searchers with different methods, who are paid only for what the others missed.
- **Can a company list a private grader?** No. Every validator has to run it. The free tool checks it on their own machine.
- **What if nothing is found?** The reward is burned or the price rises, and the owner has a public record of it. It is no proof that the grader is sound.
- **How is this different from [Loophole](https://github.com/mryavascann/loophole)?** Loophole looks for strategies that beat a subnet's payment rule. Goodhart looks for replies that fool the code that marks an answer.
