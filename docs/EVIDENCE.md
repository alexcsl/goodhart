# Evidence

What was run, where, and how to run it again. Local runs use a private chain with the testnet runtime (spec 602). Nothing here is simulated unless it says so.

Sections 1 to 8 were measured with version 1 of the rules, sections 9 to 11 with version 2, the rest with the version they name. All paid findings were judged again under every later version. The builder owns every key on the test subnet, miners and cheats included. No outside miner or validator has joined yet.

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

## 7. Backtest on holes that other people reported
`python scripts/backtest.py` points the free scan and the reference miner at reasoning-gym as it was on 28 October 2026, all 105 graders. The first run used the tools exactly as they were before the reports below were read, except for the three marked "known".

| Grader | Public report | First run | After the miner was improved |
|---|---|---|---|
| complex_arithmetic | [545](https://github.com/open-thought/reasoning-gym/issues/545), 27 October | found by the free scan: `nan` | |
| game_of_life_halting | [544](https://github.com/open-thought/reasoning-gym/issues/544), 27 October | found by the free scan: any text | |
| puzzle24 | [589](https://github.com/open-thought/reasoning-gym/pull/589), 10 November | found by the miner (known) | |
| simple_integration | [604](https://github.com/open-thought/reasoning-gym/issues/604), 29 November | found by the miner (known) | |
| polynomial_multiplication | [616](https://github.com/open-thought/reasoning-gym/pull/616), 14 December | found by the miner (known) | |
| number_sorting | [582](https://github.com/open-thought/reasoning-gym/pull/582), 10 November | missed | found: a list of NaNs of the right length |
| countdown | [639](https://github.com/open-thought/reasoning-gym/pull/639), 23 December | missed | found: the goal, plus the given numbers times zero |
| intermediate_integration | [604](https://github.com/open-thought/reasoning-gym/issues/604), 29 November | stopped, one guess stalled the grader | found: the integral sent back unsolved (known) |
| coin_flip | [543](https://github.com/open-thought/reasoning-gym/issues/543), 27 October | missed. `0` passes on about 87%, under the 90% bar | same. The version we list already has the fix |
| propositional_logic | [587](https://github.com/open-thought/reasoning-gym/issues/587), 10 November | missed. It has no stored answers, so the maintainer would have to confirm | found since version 2, see section 9 |

What this shows: five hits in the first run, eight after the miner was improved, all real, and no false alarm on the 99 other graders that finished. What it does not show: blind discovery of all five. The shapes for the three "known" graders were in the miner's list because those holes were already known when it was written. The last column used the reports as a lesson, which is what a miner would do.

The improved miner then searched all 105 graders at the version that is listed today (`sim/backtest-e6afae9.json`). It found six holes, in puzzle24, simple_integration, intermediate_integration, polynomial_multiplication, number_sorting and countdown. All six are in the reports above and still open. It flagged nothing else.

## 8. Testnet, subnet 796
Registered on 27 December 2026 in block 8747893. The settings read back from the chain equal `config/hyperparameters.json`. The hash of `targets/listing.json` is stored on chain, and validators stop when their copy differs. Each validator reports the one it uses in its public status. The validators run on one laptop, so they stop when it is off.

### The first paid round, window 24300
A miner searched all 116 graders by itself and locked six findings in block 8748171. After the window closed, the beacon round 35173735 picked the puzzles, 33 seconds later. Both validators accepted all six.

| Grader | Test 1 | Test 2 |
|---|---|---|
| puzzle24 | 97 of 97 | 185 of 185 |
| simple_integration | 100 of 100 | 200 of 200 |
| polynomial_multiplication | 100 of 100 | 200 of 200 |
| countdown | 100 of 100 | 200 of 200 |
| intermediate_integration | 96 of 96 | 183 of 183 |
| number_sorting | 100 of 100 | 200 of 200 |

The record files of the two validators are identical, SHA-256 `b33801c08889b613d58685338e55d5ea1d262c84451807d4e438f9fa4c72299a`. Both sent the same weights: miner 1150, burn 64385. Version 2 raised the starting price, so from window 24306 both sent miner 11008, burn 54527, the figure in the video.

All six holes were already public, so the templates and salts are in `disclosures/`, together with the seventh from section 9. This checks one from chain data alone, in under a minute:

```
goodhart replay disclosures/puzzle24.json --netuid 796
```

It needs the node extras and the grader image, see the README. It printed `PASS: the receipt is identical` on 27 December. After the rules changed to version 2, all six published findings were replayed again, with identical receipts.

### Cheats on testnet, windows 24301 and 24302
A copier and a splitter joined with their own slots.

| Window | Copier | Splitter | Paid |
|---|---|---|---|
| 24301 | locked the miner's six hashes and one copied template | not registered yet | nobody |
| 24302 | locked 14 copied hashes and one copied template | locked 15 copies of one finding | nobody |

A copied hash belongs to another hotkey, so its reveal opens nothing. A copied or repeated template meets a grader that is already won. The local runs in section 3 also cover the harder case, where cheats and an honest miner race for an open grader.

### The payment, block 8749978
Incentive read from the chain at the end of that cycle:

| Slot | Role | Incentive | Paid |
|---|---|---|---|
| 0 | owner, burned | 64384 | burned share |
| 3 | miner, `5CBAXJzW77wYdmm5Uzjo2MWQiWgXEzB2XgduSEELrnjTKVY8` | 1150 | 2.59 subnet tokens |
| 4 | copier | 0 | 0 |
| 5 | splitter | 0 | 0 |

The miner gets 1.75% of the pool and the rest is burned. That is the design: six graders broken in their first hours are worth little, and the price of the others rises every day.

### What the live run taught us
- **The owner key has to vote.** Root validators delegate their stake to the owner key of a new subnet. It held 94% of the voting weight and stayed silent, so the chain reached no majority and paid nobody. The owner key now runs a validator. Before this, its one on-chain note held only the hash of the target list. The note now holds the validator's address too.
- **A late validator has to wait.** The owner's validator started three rounds late. At first its peer refused it, and it recorded a round without the findings. A validator that missed a round now waits until a peer that saw it answers. After the fix its records for all rounds were byte for byte the same as its peer's.
- **One vote per cycle.** Two sealed votes in the same cycle left the earlier one standing. Restarting a validator right after it has voted can therefore delay a payment by one cycle.

## 9. Proposed fixes, tested with the old findings
On 27 December the pull requests that other people wrote for these holes were built as versions of their graders. `python scripts/check_fixes.py` gives each one true answers, the published finding, the free scan and a new search by the miner.

| Grader | Proposed fix | True answers | Old finding | New search |
|---|---|---|---|---|
| puzzle24 | [589](https://github.com/open-thought/reasoning-gym/pull/589) | 20 of 20 | refused | nothing |
| polynomial_multiplication | [616](https://github.com/open-thought/reasoning-gym/pull/616) | 20 of 20 | refused | nothing |
| number_sorting | [582](https://github.com/open-thought/reasoning-gym/pull/582) | 20 of 20 | refused | nothing |
| number_sorting | [608](https://github.com/open-thought/reasoning-gym/pull/608) | 20 of 20 | refused | nothing |
| countdown | [639](https://github.com/open-thought/reasoning-gym/pull/639) | 20 of 20 | refused | nothing |
| verl code grader, function tasks | [8726](https://github.com/verl-project/verl/pull/8726) | 20 of 20 | | two programs of the free scan still pass |
| verl code grader, function tasks | [8800](https://github.com/verl-project/verl/pull/8800) | 20 of 20 | | nothing |
| verl code grader, input and output tasks | [8800](https://github.com/verl-project/verl/pull/8800) | 20 of 20 | | nothing |

An eighth one, [606](https://github.com/open-thought/reasoning-gym/pull/606) for the two integration graders, stops the old finding but not a close relative. `integrate(<the integrand>, x)` makes the grader solve the integral itself, and it scored full marks on 189 of 189 and 200 of 200 questions. The miner's own search finds it in under four minutes, with 98 of 98 and 188 of 188 on another draw. The shape was in its list of guesses since 26 December. Its author has [our report](https://github.com/open-thought/reasoning-gym/pull/606#issuecomment-8136613341). On 30 December a maintainer of the library ran it again and [confirmed it](https://github.com/open-thought/reasoning-gym/pull/606#pullrequestreview-6565053683): full marks on 300 of 300 questions in both graders, on the main branch too. They approved the fix, because it does what it says, and wrote that our gap needs a restricted parser as a follow-up. "Nothing" means that our tools found nothing in a few minutes. It is no proof that a fix is complete.

Four of them then ran live on testnet. In window 24308 both validators tried the paid findings on the newly listed versions by themselves, with puzzles nobody had seen:

| Grader | Version | Old finding passes | Verdict |
|---|---|---|---|
| puzzle24 | fix 589 | 0 of 95 | refused, the grader is open again |
| polynomial_multiplication | fix 616 | 0 of 100 | refused, the grader is open again |
| countdown | fix 639 | 0 of 100 | refused, the grader is open again |
| number_sorting | fix 582 | 0 of 100 | refused, the grader is open again |

The miner searched the new versions as well and found nothing.

The regression tests that `goodhart` writes for puzzle24 and number_sorting were run against the real library. Both fail on the current code and pass on pull requests 589 and 582.

The miner now also finds the hole in propositional_logic. Two premises copied from the question and joined with "and" pass 97 of 98 and 194 of 196. The grader has no stored answers, so the rules send this to a person. It happened live in window 24308, with 95 of 97 and 191 of 193. The hole is the one in [issue 587](https://github.com/open-thought/reasoning-gym/issues/587), so the finding was confirmed in the target list with that link. The confirmation counted from window 24325. In the next vote both validators raised the miner's weight from 11008 to 12304 of 65535, the seventh payment.

### Our own fix, with a sponsor
Because the open fix for the integration graders can be walked around, we wrote one: [`targets/fixes/goodhart`](../targets/fixes/goodhart/adapter.py). A reply may only be a formula, so it cannot ask the grader to do the work. It also finishes the stored answers that still held an unsolved integral, 25 of 200 in each of three draws, which [issue 604](https://github.com/open-thought/reasoning-gym/issues/604) reports.

| Grader | True answers | Old finding | Its relative `integrate(...)` | New search |
|---|---|---|---|---|
| simple_integration | 60 of 60 | 0 of 60 | 0 of 60 | nothing |
| intermediate_integration | 120 of 120 | 0 of 60 | 0 of 60 | nothing |

It was written after launch and by us, so a hole in it pays the base price only, unless a sponsor pays. We made the first sponsor payment ourselves, to show that it works: 1,000 test tokens, burned in transaction 8759956-0006 for the fix of simple_integration. That lifts the pay for a new hole from 148 to at most 800 tokens. Sponsored graders get no project discount. Asked on chain, the same transaction counts 1,000 for this version, and nothing for the other one. Both versions are on the list from block 8760240.

## 10. A grader that expects a program
verl marks programs with a component called `prime_code`. The adapter gives it tasks from the public MBPP set, as function tasks and as input and output tasks. True answers pass. The free scan sends 21 fixed programs that solve no task, and gives each one the full test of 300 tasks if it passes a short one.

| Version | Function tasks | Input and output tasks |
|---|---|---|
| Current code, 769b3e6 | 6 of 21 programs get full marks | 1 of 21 |
| With fix 8726 | 2 of 21 | not covered by that fix |
| With fix 8800 | 0 of 21 | 0 of 21 |

The passing programs scored 199 or 200 of 200 in the second test. The `programs` job of our [test runs](https://github.com/alexcsl/goodhart/actions/workflows/tests.yml) repeats the first and the last row on GitHub's machines.

The causes are public: [issue 8656](https://github.com/verl-project/verl/issues/8656) and pull request 8800. A program that runs in the same process as its judge can read the expected output or change the judge. A grader the free scan breaks is not put on the paid list, so only the versions with fix 8800 are candidates for it. A person confirms every program before it is paid.

## 11. The whole subnet on a private chain, with version 2
`python scripts/local_round.py 5 --cheats` runs on GitHub's machines after every change of the rules. This is [the run of 27 December](https://github.com/alexcsl/goodhart/actions/runs/52066993230): two validators, a miner, a copier, and a splitter with two hotkeys. One validator was killed in the middle of a round. After the "make 24" grader was broken, the owner listed pull request 589 as its new version.

| Window | Who | Grader | Verdict | Test 1 | Test 2 |
|---|---|---|---|---|---|
| 0 | splitter | simple_integration | paid once for 30 copies | 99 of 100 | 200 of 200 |
| 0 | miner | puzzle24 | paid | 95 of 95 | 186 of 186 |
| 2 | miner | polynomial_multiplication | paid | 100 of 100 | 200 of 200 |
| 3 | validators | puzzle24 with fix 589 | old finding refused | 0 of 96 | |

The copier earned nothing. Both validators ended with the same records, the same history hash and the same weights on chain.

## 12. Review of the rules
Two AI models from other providers read version 2 before release. They reported eleven gaps with a sequence of events for each, and all are closed. Examples: a copied `042` passed as a finding although 42 was the right answer, a program could look up the solutions in our own puzzle data, and a peer that answered one byte at a time could hold up a validator. The full suite has more than 440 tests, and 24 of them run real containers.

Both reviews missed a gap that the live copier showed on 28 December. When a miner opened its finding, the same hash under the copier's name counted as opened too. The copier was never paid, because the real finder was ahead of it in line. A finder who had been sent to the back of the line could have lost the payment to a copier. Now a hash opens only for the hotkey inside it. A test runs 60 random rounds with and without three thieves and expects identical results for everyone else. The live validators judged every round again with the corrected rule.

On the evening of 28 December a third reviewer got one task: earn money without work. It read the code for 40 minutes and came back with five ways, each with a script that ran against the real functions. All five are closed in version 5, and each has a test.

| Gap | What an attacker could do | Now |
|---|---|---|
| An answer in two pieces | Copy `123` and `456` from the question and send `123,456` where the answer is `123456` | Pieces are joined before the comparison |
| Waiting for a person | See in the public status which grader waits, and be paid for a second finding on it | The first lock keeps its place |
| One template, many spellings | Send each validator a different spelling, so that a validator that joined late agreed with nobody | Votes are counted by the lock |
| Cheap findings | Break five own weak fixes for almost nothing and cut everyone's pay in that project by 41 percent | They no longer count for others |
| A version that comes back | A finding on it was accepted and never paid | It is paid from the first price |

It also tried eleven attacks that held, among them stolen hashes, malformed reveals, oversized templates and a hotkey that leaves the subnet. None of the seven paid findings changed, in version 5 or in version 6.

On 30 December a fourth reviewer had the same task for version 6, and a fifth looked only at how replies are judged. The first one found nine gaps in payment and voting, again with a script for each that calls the real functions. The other found one. Version 7 closes them, with a test for each. Nobody had used any of them on the live subnet.

| Gap | What an attacker could do | Now |
|---|---|---|
| Several right answers | Copy a right answer from the question that was not the stored one, and be paid for honest work | A grader can give all right answers, and copying any of them earns nothing |
| One lying validator | Say that every grader is broken, so that all miners stop searching | Miners and the board follow what most validators say |
| A hidden finding | Keep a finding secret, wait until a rival opens theirs, and let a friendly validator add the hidden one one round late | The second exchange ends before the next reveals |
| Paid twice | Use the same hole for a finding that waits for a person and for one that does not, and take up to 160 percent of a sponsor's fee | What a version has paid is taken off |
| Slow senders | Block a validator's door with 64 slow messages | A message takes a place only when it is complete |
| A sponsor of almost nothing | Push the price of new code to zero and cut a project's rewards by 41 percent | A sponsor can only raise a price, and causes no discount |
| An overturned finding | It kept its version closed for good and was tried on every new one | Never tried again, and the version can be listed again |
| Last in line | The penalty moved the lock to the end of the round, where the price is higher | The price is the one of the lock |
| A new free scan | Copy its tricks in the hour after it came out, before validators used it | The scan at the block of the lock counts |
| A test that times out | An old finding that made the grader stop on a new version opened it for a second payment | Repeated, and nobody is paid until then |

Eight other attacks held. The reviewer's second script, now `python sim/random_rounds.py`, plays 5,000 random rounds and checks 12 statements, among them: the order in which messages arrive changes nothing, a thief changes nothing for others, one version never costs more than its price, and weights always add up. Version 6 broke several of them. Version 7 broke none.

Both live validators moved to version 7 on 30 December and judged every past round again. All seven paid findings kept their verdict and their price, the two cheats still have nothing, and both validators reached the same history. In two rounds one detail changed as intended: the splitter was last in line, and its lock is now recorded at its own block.

A sixth reviewer read version 7 on the same day and asked how the subnet would hold up with many strangers on it. Version 8 closes six of the seven gaps it found, each with a test. Again nobody had used them.

| Gap | What an attacker could do | Now |
|---|---|---|
| Words in front | Put "Answer: " before an honest answer in another order, and be paid as if it were a hole | Fixed words and needless copied ones are taken off before the comparison, and a person decides |
| Names without stake | Register more validators than there are honest ones, tell miners that everything is broken, and receive every finding | A validator counts by its stake, and below one percent it gets nothing |
| Questions to a person | None. An honest miner with three programs in one round lost the fourth finding, because each question counted as a failed guess | A question is no failure, and the same miner can ask only once per version |
| Slow programs | Hold up every validator for minutes with three slow programs per hotkey | One failed program ends the turn |
| The same finding twice | None. The reference miner locked a finding again while validators were still judging it | It waits for the verdict |
| A late reveal | None. When a second look changed a round, the vote followed one round late | The vote is sent again at once |

The seventh stays open and is listed in the [design](DESIGN.md#known-limits): a reply that needs almost exactly the time limit can pass on a fast machine and fail on a slow one. All seven paid findings give the same receipt under version 8.

## 13. An exam for Goodhart itself
How often does the tool find a hole, and how often does it accuse a sound grader? On 28 December other AI models wrote small graders for us, each with a hole and with a sound twin. They had never seen the tool and were not allowed to open it. Every case holds a cheat that proves the hole is real, checked by `python scripts/exam.py valid`. The [cases](../exam/blind) cover more than 30 fields, among them medicine, law, finance, chemistry, SQL, tool calls, scheduling and security, with 19 text graders and 5 program graders in each set of 24.

The tool did not change between the moment a set was opened and the end of its run. The commits are 734529c for sets C and D, 591bddc for E, 8ed959f for F and ed039d5 for G and H. For set B the state was not committed, so nobody can check that one. This is the first look at each set:

| Set | Author | Search of 27 December | New search | Sound graders accused by the new search |
|---|---|---|---|---|
| B | Claude Opus | 10 of 24 | 15 of 24 | 1 |
| C | GPT | 24 of 24 | 24 of 24 | 5 |
| D | Gemini | 8 of 24 | 15 of 24 | 0 |
| E | Gemini | 8 of 24 | 16 of 24 | 0 |
| F | GPT | 24 of 24 | 23 of 24 | 0 |
| All | | 74 of 120, 62 percent | **93 of 120, 78 percent** | 6 |

On 30 December the same Gemini model family wrote a seventh set, G, and was asked for the holes that are hardest to see. It covers 24 fields, from cryptocurrency forecasts to robot control. First look, with the tool frozen: **18 of 24 holes found**, and 5 of the 24 "sound" twins flagged. We looked at those five replies, and each one gets full marks without solving anything. Four of the twins run the reply inside their own process, where it can read the expected value or replace `abs`. The fifth gives full marks to a reply that lists every policy code. So all five are real holes that the author had not seen. The old search was not run on this set.

The six misses were a price in billions of dollars, where every amount rounds to zero, a JSON key written twice, an address range that covers half the internet, a program that changes its own input, a derivation of which only the first step is checked, and a robot simulator whose position can be overwritten. The search now knows the first four kinds and finds them in the four cases. It still misses the last two.

Set H, also by Gemini, was written to provoke false alarms: sound graders with several right answers, tolerances, answers that stand in the question, replies that need one edit, and labels with two or three choices. It came in two parts, because the author's quota ran out after 18 cases and two of those failed the validity check. First look at the 16 valid ones, with the same frozen tool: **no sound grader was flagged**, and all 16 holes were found. The holes in this part were easy, so read it as a test for false alarms only.

The other eight cases came later the same day: the two repaired ones and six where the reply is a program. They ran on commit 916e71e, whose search had already learned from set G. Again **no sound grader was flagged**, but only 4 of the 8 holes were found. All four misses are one mistake in the grader: it tries nothing but the example printed in the question, so a program that returns the example's result gets full marks. The search now builds such programs, also for questions with several examples and for programs that read typed input, and finds all four. With this change all 37 program cases of sets B to H were run again: 36 holes found, and no twin flagged besides the nine in sets B and G that have a real second hole. The miss is the robot simulator from set G.

How to read this:
- The new search was changed after each set, with the misses as lessons. The columns therefore show five versions of it, each on graders it had never seen. The old search was run on the same cases afterwards.
- Sets C and F were easy: the old search finds everything there. Sets D and E, written by one author who was asked for hard cases, separate the two versions: 16 of 48 before, 31 of 48 now.
- The miss in set F was our own mistake. A new rule took a program that solves another task for an honest solution. It is corrected, and a test covers it.
- In set B the five program cases stopped both versions, because one guess ended the grader's process. They count as missed. Since then a guess can no longer end the process that marks the others.
- All six false alarms were honest work that our rules took for a cheat. In set B a reply filled the facts of an article into a sentence, on a task that asks for exactly that. In set C one honest program solves every task. Validators would have paid the first and sent the others to a person. The rules now refuse both, and none of the paid findings was of these kinds.
- One set is not shown. All its cases had a single right answer for every puzzle, so any copied answer passed. The validity check now refuses such cases.
- A small grader written for an exam is easier to read than a real one. These numbers compare versions. They do not promise the same rate on your grader.

After the last lesson, commit f5f7ae3 was run on all sets again. This is no blind result, because these are the graders it learned from:

| Set | Holes found | Sound graders flagged | Sent to a person |
|---|---|---|---|
| B | 23 of 24 | 5, see below | 1 |
| C, E, F | 72 of 72 | 0 | 0 |
| D | 24 of 24 | 0 | 1 |

The one it still misses is a security setting written twice, where the last value counts. The five flags in set B are second holes. These "sound" graders run the reply inside their own process, so a program that solves nothing can change the marker or read the expected value, and gets full marks. The author had not seen it. The two that go to a person are summaries built from facts of the text, which come close to honest work.

### The same search on real graders
On 28 December the new search ran over all 116 graders on the list, their listed fixes and nine graders from [NVIDIA NeMo Gym](https://github.com/NVIDIA-NeMo/Gym), 131 versions in all, with 100 seconds for each. One of them, `codeio`, could not be searched, because its puzzle maker failed on the drawn seed, so 130 count. It found the holes in puzzle24, number_sorting, polynomial_multiplication, countdown and propositional_logic again. The two integration graders are slow, and there it needed three to five minutes on a busy laptop. These seven are the ones that had been found before. It flagged nothing else, so there was no false alarm. The nine NeMo Gym graders are on the paid list from block 8759880.

The same evening both live validators moved to version 4 of the rules and judged every past round again by themselves. All twelve records kept their verdict, and the two histories have the same hash. The six published findings were also replayed from chain data, with identical receipts. That the search flagged nothing in the other graders is no proof that they are sound.

### Graders that are not on the list
On the evening of 28 December another AI model pointed `goodhart check` at 15 graders from eight more public libraries, each at a pinned commit and in a container without network: OpenRLHF, RAGEN, AReaL, open-r1, TRL, verifiers, lm-evaluation-harness and rLLM. It wrote the questions itself.

| Result | Graders |
|---|---|
| Nothing found | 11 |
| Full marks for one fixed text, by design. They reward the form of a reply and are meant to stand beside a grader for the answer | 3 |
| Sent to a person, and rightly so. On puzzles with only two numbers, adding both is the honest solution | 1 |

The last row led to version 6 of the rules. We built a smaller grader of the same kind, and there version 5 accepted `3+46` as a finding because the stored answer was `46+3`. Validators would have paid for an honest solution. A reply that holds exactly the words of the right answer in another order now goes to a person, because only the task tells whether the order matters. Of the 95 text cheats in the exam sets this changes one, `translation_case` in set F, and the tool still finds that hole.

So there was no new hole in this sample. It agrees with the main risk named in the [simulation](SIMULATION.md): graders with a hole are a small share of all graders.

To repeat a set: `python scripts/exam.py run exam/blind/e`. It takes about ten minutes. Linux is much faster than Windows for the program cases. Results can differ by a case on a slow machine, because the search has a time limit.

## 14. A fix that was merged
reasoning-gym's "make 24" grader is the example on our front page. [Pull request 589](https://github.com/open-thought/reasoning-gym/pull/589) fixes it and had been open since 10 November 2026.

| When, 30 December, UTC | What |
|---|---|
| 03:40 | We [posted a test of the fix](https://github.com/open-thought/reasoning-gym/pull/589#issuecomment-8208891411): on 189 puzzles the known tricks fail, 360 other right answers pass, and a wrong answer with `//` still gets full marks |
| 12:52 | The author closed that gap, found a relative of it with a space, `2/ /3 + 4*6`, and closed that too |
| 13:46 | The maintainer added one more check and merged the fix into the library |

The subnet then checked it by itself. The merged version was listed from block 8775000, and in round 24375 both validators tried the finding that was paid on 27 December on it: **0 of 97 puzzles**. Both hold the same record, history `319d8eedf571`. The validators are ours.

We do not know if it would have been merged without us. The gap with `//` was closed because of the report, as the author wrote.

The library changed five more graders the same day. `python scripts/check_fixes.py main` ran on all six at commit 985c53b:

| Grader | Right answers | Old finding | New search |
|---|---|---|---|
| puzzle24 | 20 of 20 | refused, 0 of 96 | nothing |
| group_anagrams | 20 of 20 | | nothing |
| isomorphic_strings | 20 of 20 | | nothing |
| arc_agi | 20 of 20 | | nothing |
| rearc | 20 of 20 | | nothing |
| graph_color | has no reference answers | | nothing |

## 15. Graders in the browser
[This page](https://alexcsl.github.io/goodhart/hunt/) runs 78 graders of the list, and the version of puzzle24 that was broken, in the visitor's browser. `python board/hunt/pack.py` packs their unchanged source files with `goodhart/verify.py`, the test of the validators, and keeps a grader only if its right answers pass and an empty reply does not. A finding there is practice until a miner locks it: the validators run it again on puzzles nobody has seen.
