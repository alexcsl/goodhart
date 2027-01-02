# The way to mainnet

Goodhart runs on testnet 796 with the rules, the code and the payments it will have on mainnet. This page says what is ready, what it costs, and what has to be true on the day we register.

## Ready today
`python scripts/mainnet_check.py` connects to mainnet and goes through everything a validator reads there: blocks, neurons, permits, weights, commitments and the random beacon of a closed round. It also builds every transaction that Goodhart sends, against the mainnet runtime. It needs no wallet and sends nothing. On 2 January 2027 all eleven steps passed.

| Part | State |
|---|---|
| Rules and payments | Live on testnet since 27 December 2026, seven findings paid |
| Chain calls | The same on mainnet, checked as above |
| Registration and settings | Two scripts that set up subnet 796. On mainnet they run with the other network name |
| Graders | 127 listed. The list is a file whose hash stands on the chain, so it moves as it is |
| Hardware | No graphics card, for validators or miners |

## What it costs
Read from mainnet at block 9,857,220, on 2 January 2027:

| | |
|---|---:|
| Price of a new subnet | 151.1 TAO, about 21,700 US dollars at 143.64 dollars |
| Price paid at the last registration | 104.7 TAO |
| Subnets | 148 of 160 places taken |
| Protection of a new subnet | 432,000 blocks, 60 days |

The price doubles when somebody registers and then falls a little with every block, so the day of registration matters. The payment goes into the subnet's own pool and [is not a deposit that comes back](https://www.bittensor.com/docs/guides/subnets).

After 60 days the subnet with the lowest price can lose its place to a newcomer once all places are taken. So the 60 days have to begin with sponsors and miners who are already here. Testnet is where we gather them, for free.

## When we register
| Gate | Why |
|---|---|
| A miner and a validator from outside, for four weeks | The rules have held against people who are not us |
| Three graders with an outside sponsor | There is demand for the token from the first day |
| Validators vote on the list and on unclear findings | No single key decides what is paid |
| The price of registration is funded | It should not come out of the money for running the subnet |

Goals with dates are in [go to market](GTM.md#goals).

## Who pays for it
In this order: a team that wants its graders attacked and backs the launch, support from an incubator, or a [crowdloan](https://www.bittensor.com/docs/guides/subnets), which Bittensor has for this purpose.

## The first 60 days
| Days | What happens |
|---|---|
| 1 | Register, apply the settings, publish the hash of the list, start two validators. Testnet miners move with the same command and another network name |
| 1 to 7 | The sponsored graders from testnet open first. Rewards start low and rise for 30 days, so an early mistake costs little |
| 7 to 30 | New graders every week. 21 a week feeds [19 miners](SIMULATION.md#how-many-miners-it-feeds) |
| 30 to 60 | Every new version of a sponsored grader comes back for a new round |

Testnet stays open as the place to try a new grader or a new miner without risk.
