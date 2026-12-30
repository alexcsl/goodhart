# Every player and its best move

Goodhart pays for one thing, a reply that earns marks without doing the task. This page goes through everyone who could profit from the subnet and shows which move pays best for them. Earnings are in days of the whole miner reward pool, from [the simulation](SIMULATION.md), unless a row says otherwise.

| Player | Tempting move | What it earns | What pays better |
|---|---|---:|---|
| Miner | Copy a lock from the chain | 0.00 | Honest search, 1.60 |
| Miner | Send one finding ten times | 1.42 | Send it once, 1.60 |
| Miner | Sit on a finding for a week | 0.95 | Lock it now, 1.60. The first lock wins, and waiting gives it to a rival |
| Miners together | All agree to wait two weeks | 2.37 | Break the agreement, 4.12. So it does not hold |
| Grader author | Publish a weak grader and break it | -1.67 | List a real one and get a free report |
| Sponsor | Pay the fee for your own weak grader and break it | -21.69 | Sponsor a grader you need to trust |
| Validator with a minority | Vote for a friend | 0% of validator income, measured on a local chain with 24% of the stake | Vote what the replay shows |
| Validator | Copy the votes of others | Votes are sealed first and opened later, and receipts carry the validator's key | Run the replay. It takes seconds of an ordinary processor |
| Subnet owner | Send unearned reward to miners it likes | What nobody earned is burned | More sponsors. The owner's share is a fixed 18% of the subnet's emission, so it grows with the value of the token |

## Why the sponsor's fee cannot be gamed
A finder of a sponsored hole gets at most 80 percent of what the sponsor burned. With the smallest fee, 1,845 tokens are burned and at most 1,476 come back. Someone who is sponsor and finder at once loses at least 20 percent every time, before paying for registration.

## Why the price rises
A price that stands still tells you little. A price that has risen for 30 days and that nobody has claimed tells you how much money was on the table while everyone could read the code. That is the product a sponsor buys: a public record of the reward that was offered and not taken. The [badge](OWNERS.md#show-it-in-your-readme) shows it.

## Why the subnet does not get too crowded
Miners join while mining pays and leave when it stops. Where that settles depends on the supply of graders:

| New sponsored graders a week | Miners it feeds | Holes found in 120 days |
|---:|---:|---:|
| 0 | 13 | 11 |
| 7 | 15 | 15 |
| 21 | 19 | 24 |
| 50 | 25 | 37 |
| 100 | 33 | 62 |

`python sim/entry.py`, 60 runs for each case, with the cautious assumption that 5 percent of graders have a hole that needs real search. That is the share our own search saw. A subnet has 256 seats, and nobody has to fill them for the market to work.

## The loop
1. More graders give miners more to earn, so more miners stay.
2. More miners search in more ways, so more holes are found.
3. More holes found make an unbroken grader worth more to its owner.
4. Owners who need that record burn tokens for the next grader, and every burn helps everyone who holds the token.
