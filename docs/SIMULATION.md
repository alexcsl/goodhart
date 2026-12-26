# Simulation of the payment rules

Run on 25 December 2026 with `python sim/mechanism_mc.py 400 sim/results.json`. Full output: `sim/results.txt`.

Each case is 400 simulated runs of 120 days with 20 miners. One of the 20 may cheat. Money is counted in days of the whole miner reward pool. "Naive" means every valid submission is paid and the whole pool is always handed out.

## Cheating against the final rules
| Cheat | Net earnings, naive rules | Net earnings, Goodhart rules |
|---|---:|---:|
| None, honest miner of average skill | 4.17 | 1.13 |
| Copies other miners | 55.30 | 0.00 |
| Sends each finding ten times | 21.81 | 0.95 |
| Resubmits free scan results | 18.05 | 0.00 |
| Plants weak graders, claims at once | 86.44 | -1.66 |
| Plants weak graders, waits for the price | 60.95 | -1.75 |
| Plants and pays the sponsor fee too | 60.95 | -20.62 |
| Sits on findings for 7 days | 1.33 | 0.94 |

Standard errors are 0.12 or less in the Goodhart column. Under the naive rules 62 percent of credit went to repeats and scan results even when nobody cheated. Under the Goodhart rules that share was zero.

## What each rule is worth
One rule is removed and the matching cheat is played.

| Rule removed | Cheat | Net earnings |
|---|---|---:|
| Lock first, test later | copier | 51.11 |
| One payment per version | ten copies | 11.30 |
| Beat the free scan | scan results | 1.11 |
| Origin or sponsor | patient planter | 7.27 |
| Origin rule and target checks | patient planter | 38.36 |

The first draft had no origin rule. A patient planter earned 4.33 while an average honest miner earned 0.46. That result is why the rule exists. Those two figures come from an earlier run of 100 trials with slightly different prices.

## Weak points it shows
- **Thin supply.** If only 5 percent of graders have a hole that needs real search, the average honest miner loses 0.49. At 20 percent it gains 0.80.
- **Search cost.** At three times the assumed cost, only 27 percent of honest miners make a profit.
- **Crowding.** With 60 miners, 23 percent of honest miners make a profit. With 20 it is 62 percent.
- **Everyone waits.** If all miners sit on findings for 14 days, the average hole stays open 29 days, up from 15.5, and average earnings rise from 1.38 to 2.16. A miner who breaks the pact earns more than when all keep it (2.88 against 1.62), which works against such a pact.
- **Unspent reward.** About 57 percent of the pool is burned at the assumed supply.

## Luck
Chance that one template passes both tests on a task that a fixed answer gets right by luck.

| How often the fixed answer is right | Passes 90 of 100 | Passes both tests |
|---:|---:|---:|
| 50% | 1.5e-17 | 1.7e-50 |
| 75% | 0.00014 | 9.6e-12 |
| 80% | 0.0057 | 6.0e-07 |
| 85% | 0.099 | 0.0025 |
| 90% | 0.58 | 0.33 |

If the puzzle maker repeats itself as much as rule 3 allows, only 75 and 150 different puzzles count. The chance of passing both tests is then 1.6e-09 at 75 percent, 7.9e-06 at 80 percent and 0.0053 at 85 percent.

A task where one fixed answer is right 90 percent of the time will often pass. Goodhart reports that as a faulty task, because a model can score well there without reading the question.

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

## What is measured and what is assumed
Only one input is measured: the free scan hits 5.3 percent of graders (32 of 604 in one public library). The share of graders with deeper holes (30 percent), search effort, costs, new graders per day and planting costs are assumptions. The table shows which rules stop which cheats. It does not forecast income.
