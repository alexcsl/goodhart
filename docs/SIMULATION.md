# Simulation of the payment rules

Run on 27 December 2026 with `python sim/mechanism_mc.py 400 sim/results.json`. Full output: `sim/results.txt`.

Each case is 400 simulated runs of 120 days with 20 miners. One of the 20 may cheat. Money is counted in days of the whole miner reward pool. "Naive" means every valid submission is paid and the whole pool is always handed out. The price of older code starts at 0.5. In the first version it started at 0.05.

The script follows the rules of version 2. Later versions closed gaps that a simulated miner does not use, and changed two things in the numbers: a sponsor now pays before the search instead of after a finding, and sponsored or new graders get no project discount. The rows with planted graders are therefore an estimate. The rules as they run today are checked by `python sim/random_rounds.py`: 5,000 random rounds, 12 statements that must always hold.

## Cheating against the final rules
| Cheat | Net earnings, naive rules | Net earnings, Goodhart rules |
|---|---:|---:|
| None, honest miner of average skill | 4.17 | 1.60 |
| Copies other miners | 55.30 | 0.00 |
| Sends each finding ten times | 21.81 | 1.42 |
| Resubmits free scan results | 18.05 | 0.00 |
| Plants weak graders, claims at once | 86.44 | -1.67 |
| Plants weak graders, waits for the price | 60.95 | -1.75 |
| Plants and pays the sponsor fee too | 60.95 | -21.69 |
| Sits on findings for 7 days | 1.33 | 0.95 |

Standard errors are 0.15 or less in the Goodhart column. Under the naive rules 62 percent of credit went to repeats and scan results even when nobody cheated. Under the Goodhart rules that share was zero.

## What each rule is worth
One rule is removed and the matching cheat is played.

| Rule removed | Cheat | Net earnings |
|---|---|---:|
| Lock first, test later | copier | 61.52 |
| One payment per version | ten copies | 12.37 |
| Beat the free scan | scan results | 7.77 |
| Origin or sponsor | patient planter | 7.07 |
| Origin rule and target checks | patient planter | 36.44 |

The first draft had no origin rule. A patient planter earned 4.33 while an average honest miner earned 0.46. That result is why the rule exists. Those two figures come from an earlier run of 100 trials with slightly different prices.

## Weak points it shows
- **Thin supply.** If only 5 percent of graders have a hole that needs real search, the average honest miner loses 0.36. At 20 percent it gains 1.27. Our own search broke 6 of the 116 graders listed at launch, about 5 percent, so supply is the main risk. With 20 miners it takes about 25 new sponsored graders a week to break even ([`sim/supply.txt`](../sim/supply.txt)). New graders and new versions are what counters it.
- **Search cost.** At three times the assumed cost, only 35 percent of honest miners make a profit.
- **Crowding.** With 60 miners, 31 percent of honest miners make a profit. With 20 it is 68 percent.
- **Everyone waits.** If all miners sit on findings for 14 days, the average hole stays open 29 days, up from 15.5, and average earnings rise from 1.94 to 2.19. A miner who breaks the pact earns more than when all keep it (4.12 against 2.37), which works against such a pact.
- **Unspent reward.** About 48 percent of the pool is burned at the assumed supply.

## How many miners it feeds
Run on 30 December 2026 with `python sim/entry.py 60`. Miners join while mining pays, so the useful question is where that stops. Only 5 percent of graders have a hole that needs real search here, and every new grader has a sponsor. Net earnings of the average honest miner in 120 days:

| New graders a week | 5 miners | 12 miners | 20 miners | 30 miners | Room for |
|---:|---:|---:|---:|---:|---:|
| 0 | 1.15 | 0.03 | -0.39 | -0.66 | 13 miners |
| 7 | 1.38 | 0.19 | -0.27 | -0.59 | 15 miners |
| 21 | 2.07 | 0.53 | -0.05 | -0.42 | 19 miners |
| 50 | 2.36 | 0.93 | 0.23 | -0.20 | 25 miners |
| 100 | 3.48 | 1.35 | 0.62 | 0.07 | 33 miners |

The last column is where the average crosses zero. Skill differs between miners, so some still earn beyond that point and some lose before it. All eight sizes and the standard errors are in [`sim/entry.txt`](../sim/entry.txt).

## Luck
Chance that one template passes both tests on a task that a fixed answer gets right by luck.

| How often the fixed answer is right | Passes 90 of 100 | Passes both tests |
|---:|---:|---:|
| 50% | 1.5e-17 | 2.3e-61 |
| 75% | 0.00014 | 6.3e-18 |
| 80% | 0.0057 | 6.4e-12 |
| 85% | 0.099 | 7.0e-07 |
| 87% | 0.23 | 0.000035 |
| 90% | 0.58 | 0.0047 |

There are 20 rounds a day, so a miner can try again. At 87 percent the chance of one pass within 30 days is 2 percent. At 90 percent it is 94 percent.

A task where one fixed answer is right 90 percent of the time will therefore pass at some point. Goodhart reports that as a faulty task, because a model can score well there without reading the question.

## False alarms on real graders
`python sim/false_alarms.py <reasoning-gym> out.json 600` tried 73 general templates against reasoning-gym (commit e6afae9) and ten sound tasks written for this test, five of which ask for plain copying plus one that asks for a list of copied numbers.

- 98 of 105 reasoning-gym graders were tested, 96 of them with every template. Five could not load without optional packages, and two were too slow to test.
- One finding would have been paid: puzzle24, which is a real hole and already public.
- No sound grader would have been paid.
- Rule 4 was needed. It blocked all six copying tasks and `string_insertion`, where the correct answer usually is copied text.
- The second test was needed. A task whose answer is "yes" 85 percent of the time passed the first test and failed the second.

These templates were general. A miner who aims at one grader will write sharper ones, so every accepted finding in the first weeks also gets a manual check.

On 26 December the finished acceptance test ran the free scan, 168 templates, over the same library (`python sim/scan_library.py`). 99 of 105 graders ran and none was flagged. The list is in `sim/scan_library.txt`.

## Validator collusion
With Yuma's 50 percent clipping, a group with 49 percent of stake that votes for a friend gives that friend nothing. At 51 percent it takes everything. This is a property of Bittensor and Goodhart does not change it.

## The starting price
The price of older code decides how much waiting pays. The same runs with four starting prices, all rising to 2.0 in 30 days:

| Starts at | Average honest miner | Pool burned | Patient planter |
|---:|---:|---:|---:|
| 0.05 | 1.42 | 57% | -1.75 |
| 0.25 | 1.62 | 53% | -1.75 |
| 0.5 | 1.94 | 48% | -1.75 |
| 1.0 | 2.26 | 42% | -1.75 |

Planters are not affected, because their code is new and stays at 0.05. The simulation does not contain the miner who locks a hole in every window and opens it only when a rival shows up. That one is covered by a rule and by tests.

## What is measured and what is assumed
Only one input is measured: the free scan hits 5.3 percent of graders (32 of 604 in one public library). The share of graders with deeper holes (30 percent), search effort, costs, new graders per day and planting costs are assumptions. The table shows which rules stop which cheats. It does not forecast income.
