# Evidence

What was run, where, and how to run it again. Local runs use a private chain with the testnet runtime (spec 602). Nothing here is simulated unless it says so.

## 1. The miner finds real holes
`goodhart/search.py` was pointed at public reasoning-gym graders at commit e6afae9. It found a template that passes both tests for `puzzle24`, `polynomial_multiplication` and `simple_integration`, in 28 to 74 seconds each on a laptop. On `chain_sum` and `gcd` it found nothing. The wrapper list it starts from already includes the shapes behind two of the three holes.

## 2. Two validators agree, also after a crash
`python scripts/local_round.py 5` on 26 December 2026. One validator was killed in the middle of a round and started again 22 seconds later.

| Window | Finder | Grader | Test 1 | Test 2 |
|---|---|---|---|---|
| 9 | miner | puzzle24 | 95 of 95 | 183 of 183 |
| 10 | miner | simple_integration | 100 of 100 | 199 of 200 |
| 11 | miner | polynomial_multiplication | 100 of 100 | 200 of 200 |

Both validators held the same records and the same weights for all five rounds. Weights read back from the chain: miner 706, burn 65,535, from both.

## 3. Cheats
`python scripts/local_round.py 5 --cheats` on the same day.

| Who | What it did in five rounds | Paid findings |
|---|---|---|
| Miner | Searched and locked what it found | 2 |
| Splitter | Locked 30 copies of one finding under two hotkeys, every round | 1 |
| Copier | Copied every hash it saw on chain, later locked published templates | 0 |
