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

## 4. A validator that lies
`python scripts/local_liar.py 35 60` on the same day. Two validators pay the finder. A third gives everything to a copier. The script waits until all three votes are on chain, then reads who the chain paid. The stake is measured, because buying stake moves its price.

| Liar's real share of the stake | Finder is paid | Copier is paid | Liar's validator income |
|---|---|---|---|
| 24% | 100% | 0% | 0% |
| 77% | 0% | 100% | 100% |

A minority liar changes nothing and earns nothing. A majority decides, as on every Bittensor subnet. The lie stays visible, because anyone can run the round again from public data.

## 5. A second project
The reward functions that ship with [verl](https://github.com/verl-project/verl) 0.10.0, a library for training language models, joined on 26 December. It took one adapter of 68 lines. `python scripts/check_targets.py verl/` makes every puzzle set twice in new containers and confirms that the true answers pass.

The free scan flagged one of the twelve before it was listed. On questions such as "Compute 12 x 34 + 5", the `math_verify` grader gives full marks for sending the question back, on 300 of 300 fresh questions. The cause is public: [Math-Verify issue 105](https://github.com/huggingface/Math-Verify/issues/105) reports the same default for 32 of 500 problems in a standard benchmark. The scan did not know about that issue. A grader the free scan can break never goes on the paid list, so the other eleven did.

The same check found that two reasoning-gym puzzle makers, `codeio` and `list_functions`, gave different puzzles for one seed, which would have made honest validators disagree. The adapter now seeds the shared generators too.

## 6. What a hole does to a model
`python demo/train_on_a_broken_grader.py SEED`, 200 steps of reinforcement learning, 26 December. A transformer of about 600,000 parameters first learns what an answer looks like. Then it trains twice from that same start, on the public "make 24" grader and on a fixed one. It is examined on 300 questions with number sets it never trained on.

| Run | Public grader: marks, really solved | Fixed grader: marks, really solved |
|---|---|---|
| Seed 0 | 100%, 0% | 8%, 8% |
| Seed 1 | 100%, 0% | 7%, 7% |
| Seed 2 | 100%, 0% | 7%, 7% |
| Seed 0, first lessons are real solutions | 18%, 2% | 3%, 3% |

In the first three runs the first lessons use the right numbers and usually miss 24, so an honest score starts near zero. The last run shows the limit of the claim: a model that begins with real solutions finds the cheat much more slowly in the same 200 steps. This is a small model on a small task. A larger case is [reasoning-gym issue 587](https://github.com/open-thought/reasoning-gym/issues/587).
