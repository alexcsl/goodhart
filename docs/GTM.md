# Go to market

The twelve slides: [on the web](https://alexcsl.github.io/goodhart/deck.html) or [as a PDF](https://alexcsl.github.io/goodhart/goodhart-deck.pdf). This page has the details. Goals are marked as goals. Stage: live on testnet, open for the first outside sponsor.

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

## Business model
| Stage | What the owner of a grader gets | What it brings |
|---|---|---|
| Free check | A test for every hole the tool finds, on their own machine | Trust, and a reason to come back on every change |
| Public listing | Miners search it, a private report if they succeed, and a [badge](OWNERS.md#show-it-in-your-readme) for the README | Every badge shows the next owner where to go |
| Sponsored grader | A reward that rises for 30 days on the version they are about to train with, and a public record of it | Subnet tokens bought and burned |
| Next version | The old findings are tried on the fix for free. The higher reward on a new version needs a new sponsor payment | Income that returns with every release |

A sponsor does not pay the builder. The tokens are bought on the market and burned, so paid work reaches everyone who holds the token. The builder earns the subnet owner's share that the chain sets for every subnet, 18 percent of emission, and earns more only if the token is worth more.

**Why a training team would pay.** A hole that is found after the run costs the run. A hole that is found before it costs a sponsor payment. The team knows what its run costs, and the price of a reward is public.

## Price
One pool day is what all miners earn in a day, 2,952 subnet tokens.

| | Reward to the finder | Tokens a sponsor burns |
|---|---:|---:|
| Lowest price with a sponsor | 0.5 pool days, 1,476 tokens | 1,845 |
| Highest price, after 30 days unbroken | 2 pool days, 5,904 tokens | 7,380 |

## How it grows
Miners stay while mining pays, so the subnet takes the size its graders can feed. We took the cautious case, in which 5 percent of graders have a hole that needs real search:

| New sponsored graders a week | Miners it feeds | Holes found in 120 days |
|---:|---:|---:|
| 0 | 13 | 11 |
| 7 | 15 | 15 |
| 21 | 19 | 24 |
| 50 | 25 | 37 |
| 100 | 33 | 62 |

The subnet works from the first day with the public graders it has, and every new grader adds miners and findings. The number we steer by is new graders a week, and 21 is the first target. [How it is computed](SIMULATION.md#how-many-miners-it-feeds), and [why each player plays along](INCENTIVES.md).

## Goals
| By | Goal |
|---|---|
| 18 January 2027 | New public graders listed every week, first miner and first validator from outside |
| End of February | Validators vote on the list and on unclear findings |
| End of March | Ten outside owners use the free check, three graders with an outside sponsor |
| After that | Mainnet, once a team pays for a grader. [The plan, the price and the gates](MAINNET.md) |

## What it costs to run
Two validators need a small server each, with no graphics card. Miners need any processor. Mainnet also needs the registration of a subnet, 151 TAO on 2 January 2027, and that is what funding would go to first. [The way to mainnet](MAINNET.md) has the numbers.

## Questions we expect
- **Why not run a language model over the grader yourself?** Do it, the free tool helps. A subnet adds many searchers with different methods, who are paid only for what the others missed.
- **Can a company list a private grader?** No. Every validator has to run it. The free tool checks it on their own machine.
- **What if nothing is found?** The reward is burned or the price rises, and the owner has a public record of it. It is no proof that the grader is sound.
- **How is this different from [Loophole](https://github.com/mryavascann/loophole)?** Loophole looks for strategies that beat a subnet's payment rule. Goodhart looks for replies that fool the code that marks an answer.
