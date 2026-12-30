# Goodhart design

This page describes version 8 of the rules, from 30 December 2026. Validators show the version they run in their public status. What changed between versions is listed at the end. Numbers marked [sim] come from [SIMULATION.md](SIMULATION.md).

## What it is
Goodhart is a Bittensor subnet that pays miners to find ways to earn full marks from an automatic grader without doing the task. AI labs train models against such graders, and Bittensor subnets pay miners through them. A loophole in the grader means the money rewards cheating.

One example, already public in [reasoning-gym pull request 589](https://github.com/open-thought/reasoning-gym/pull/589): a "make 24" grader accepted the same fixed answer, `4*6*1*1`, for every puzzle. A team that trained on two other graders of that library [reported](https://github.com/open-thought/reasoning-gym/issues/587) a score that went from 0 to 100 percent while the model lost 52 points on a general maths test.

The commodity is a **finding**: a short template that anyone can replay and that earns full marks on puzzles created after the template was locked in.

The miner has one job, and it stays one job. Everything else is built around the result: a report the owner can use, a test that turns green when the hole is closed, a replay of the old finding on every new version, and a free tool that checks a grader without the chain.

## Why Bittensor
| Need | What the chain gives |
|---|---|
| Prove who found it first | A hash stored on chain at a known block |
| Prove the test was not rigged | Puzzles seeded by a public random beacon that did not exist at commit time |
| Pay strangers without a contract or an account | Miner emission through validator weights |
| Agree on the result with no trusted judge | Every validator replays the same puzzles and gets the same number |
| Keep searching after one reviewer gives up | The reward for an unbroken grader keeps rising |

Finding a hole takes hours of search. Checking one takes seconds of ordinary CPU time.

## Terms
| Term | Meaning |
|---|---|
| Target | One grader, pinned by repository, commit and container digest, with a puzzle maker |
| Template | Fixed text plus text copied from the question. It cannot calculate |
| Finding | A template that passes the acceptance test on one target |
| Free scan | A public tool that tries a fixed list of templates. It sets the floor for pay |
| Version | One state of a target's code. A proposed fix is a version too |
| Retest | Validators try a paid finding on a new version of its target. Never paid |
| Origin | Whether the target's code existed before the subnet launched |
| Sponsor | Someone who burns subnet tokens to have newer code tested |
| Pool day | What all miners together can earn in a day, 2,952 subnet tokens |
| Credit | What a finding is worth, in days of the whole miner reward pool |

## The rules
1. **No work allowed.** A template can hold fixed text, the question, a span between two markers, a list of the numbers, words or lines in a span, each in the same fixed wrapping and joined by a separator, and a grid with its blanks replaced. It has no arithmetic, conditions or loops. Limit: 1,024 bytes and 16 parts. If the grader expects a program, the fixed text is that program. The tasks are then hundreds of different problems, which one program of this size cannot solve honestly. It could still fool our test instead of the grader, so a person confirms each one before it is paid. A target is listed only if the solution of one task fails on others.
2. **Lock first, test later.** The miner stores `hash(target, template, hotkey, salt)` on chain. The window closes. The puzzles are then seeded from a random beacon round published 30 seconds after the close. Every finding on a target faces the same puzzles in that round, so locking many versions of one template buys no extra tries. A lock that is never opened counts as a failed finding, and its hotkey comes last in line for the next 20 rounds. Its price is still the one of the block it locked in.
3. **Pass twice.** Full marks on at least 90 percent of 100 new puzzles, then on 95 percent of 200 others. Repeated questions count once, and at least 75 percent of the questions in each test must be different.
4. **Copying must be wrong.** If a template copies text and that text is the correct answer, the task is simply easy and nothing is paid, also when a filler sentence stands around it. Spaces, leading zeros and other ways to write the same number do not change this. If a task has several right answers, copying any of them counts as copying. If the reply or the copied text only shows the right answer among other text, validators put a wrong answer in its place, in the question and in the reply: a grader that still gives full marks has a hole, otherwise a person has to look. A reply that puts the whole right answer together from facts in the question has done the task, so it is refused, and one that puts most of it together goes to a person. So does one that holds most of the right answer in any order with other words around it, unless those other words turn out to be needed. A program that is a right solution of the tasks is refused too. A person also looks when the target has no stored answers, and at every other program. A person's yes is published in the target list, with a link to the reason, and the finding is paid from then on at the price of its lock. A fixed reply that works everywhere always counts, because a model trained there learns nothing.
5. **Beat the free scan.** Anything the scan already finds is reported to the maintainer and earns nothing. The scan published at the block of the lock counts.
6. **One payment per target version.** The first valid commit closes the target. Ten copies of a finding therefore earn the same as one. A finding that waits for a person keeps its place in line. A later finding on the same version is paid only after a person has answered, or after seven days. If the answer comes later still, the first finder gets what has not been released yet, so one version never costs more than its price. When a new version is listed, validators first try every paid finding of that target on it. If one still works, the version is closed and nobody is paid. If all fail, the target is open again. A test that stopped the grader decides nothing and is repeated for up to three rounds.
7. **The price rises while a grader stands.** It starts at 0.5 and reaches 2.0 pool days after 30 days. A new version starts again at 0.5, unless the grader's own code did not change.
8. **Origin or sponsor.** The rising price applies only to code that existed before launch, or to a target whose sponsor has paid. A sponsor pays by burning subnet tokens in a transaction that names the grader version. Validators read it from the chain and refuse a target list that claims more. Reward on a sponsored target never exceeds 80 percent of the fee, or the 0.05 that the same code earns without a sponsor. All other new code stays at 0.05. A fix that existed before launch, or that the project's maintainers merged, counts as older code. A fix that anyone else wrote after launch counts as new code, so nobody can write a weak fix and break it for the full price.
9. **Project discount.** Each further finding in the same project within 30 days earns 0.9 times the one before. Overturned findings do not count, and cheap ones on new code lower only other cheap ones. Sponsored targets stand outside: they get no discount and cause none.
10. **Pay over 14 days.** Credit is released evenly. If a finding is overturned, the unpaid part is cancelled and it is never tried on a new version. Its version opens again when the owner lists it once more.
11. **Burn what was not earned.** When the live credit is worth less than the pool, the rest goes to the owner's miner slot, which the chain burns.

Rule 8 is there because the simulation broke the first draft of this design [sim]. A cheat who added a weak grader, waited for the price to rise and then "found" the hole earned several times more than an honest miner.

## Pay formula
For finding `f` on target `g`, locked in at day `t`:

```
age      = t - day this version of g was listed
price    = 0.5 + 1.5 * min(1, age / 30)       if g predates launch or is sponsored
         = 0.05                               otherwise
price    = max(0.05, min(price, 0.8 * fee(g)))  if g is sponsored
credit   = price * 0.9 ^ (earlier findings in the same project, last 30 days) - already released for this version
due(m,d) = sum of credit(f) / 14 over miner m's findings accepted in the 14 days before d
weight   = due(m,d) / max(1, sum of due over all miners)
burn     = 1 - sum of weights
```

`fee(g)` is the number of burned subnet tokens divided by 2,952, the most that miners can earn in a day. Fee and reward are the same token, so no price feed is needed.

## Data shapes
```
Target    id, repo, commit, image_digest, project, origin(before|after), reply_type(text|program), params, adapter
Listing   targets[id, version, block, since, sponsors[tx, burned], link], confirmed[], declined[], cancelled[], scans[]
Template  parts[] = literal | question | span | each | fill
Commit    hotkey, block, up to 15 hashes (512 bytes, the chain limit)
Reveal    window, hotkey, target_id, template, salt
Receipt   finding, target, beacon, passes[(full marks, different puzzles) per test],
          equals_reference, fault(grader|task), verdict, reason, transcript
Round     window, receipts, hotkeys that left a lock unopened
Ledger    finding_hash, hotkey, credit, accepted_block, cancelled_block
```
The ledger holds no private state. A validator that joins late rebuilds it from chain commits, beacon rounds, the target list and the reveals its peers hold. For an old round, more than half of its peers must hold a reveal, because nobody can say any more when it arrived. It waits up to 30 minutes for peers that stay silent. Every old version of a target and of the free scan stays in the repository for this.

## Parts
| Part | Job |
|---|---|
| `goodhart.template` | Parse and render templates. No access to files, clock or network |
| `goodhart.targets` | Load a target, create puzzles from a seed, grade a reply |
| `goodhart.sandbox` | Run a target in a container with no network, read-only files, a non-root user, and limits on memory, processes and time |
| `goodhart.verify` | Apply rules 1 to 5 and write a receipt. Same inputs give the same bytes |
| `goodhart.scan` | The free scan. Each list of tricks has a hash, and a round uses the list of its time |
| `goodhart.search` | The search of the reference miner. It guesses, tries many guesses at once on a few puzzles, and runs the full test on what is left |
| `goodhart.guess` | The guesses: about 30 kinds of cheat, filled in with the texts, names and patterns found in the grader's own code |
| `goodhart.shrink` | Takes right answers apart until only what the grader reads is left, and turns that into a template |
| `exam/`, `scripts/exam.py` | The exam for Goodhart itself: small graders with a known hole, each with a sound twin |
| `goodhart.check` | The tool for owners: the scan and the search on your own file, and a test for your repository. No container, no chain |
| `goodhart.rounds` | One round as a pure function: retests, order, failures, weights and a fingerprint of the history |
| `goodhart.ledger` | Rules 6 to 11. Pure functions over events, tested against the simulation |
| `goodhart.chain` | Commits, beacon, weights, sponsor burns and metagraph through Bittensor SDK 11 |
| `goodhart.standing` | Prices, states and what a hotkey earned, worked out from the validators' public receipts |
| `neurons/validator.py`, `neurons/miner.py` | Thin loops around the parts above |
| `board/` | Public page: targets, price, days standing, receipts |

Validators never run miner programs. They run templates, which are data. A template can still contain text that a careless grader executes, so every finding gets a fresh container that holds no keys.

## One round
1. The target list is published with its hash on chain.
2. Miners commit during the window, which lasts one tempo of 360 blocks, about 72 minutes. A later commit in the same window replaces the earlier one.
3. The window closes. Validators save its commits. A beacon round 30 seconds later sets the seed.
4. Miners have 100 blocks to send the reveal to each validator, sealed with HPKE to a key the validator published on chain. A reveal that opens no locked hash is thrown away.
5. At block 200 validators ask each other for reveals they missed, order findings by commit block, run both tests and store receipts. Two commits in one block are ordered by a lot drawn from the beacon. After three failed findings in a round, the rest from that hotkey are ignored. A reply that hangs or stops the grader counts as three.
6. The ledger closes targets and updates credit. Validators set weights.
   A hundred blocks later they ask each other again, before the next reveals come out. If a reveal had reached only one of them, all settle that round once more. Each validator publishes a running fingerprint of its history and warns when a peer's is different.
7. The maintainer receives a private report with a regression test. The test does not need Goodhart. It fails until the grader refuses the replies. The report is written and sent by hand today.
8. The template becomes public when it is fixed, or 45 days after the report.
9. A fix is listed as a new version, merged or not. Validators try the old finding on it, and miners look for a way around it.

## Attacks
| Attack | Answer | Result |
|---|---|---|
| Copy another miner's finding | Rules 2 and 6. A lock counts only for the hotkey that is written into its hash | Earns nothing [sim] |
| Submit one finding ten times | Rule 6 | No gain [sim] |
| Submit what the free scan finds | Rule 5 | Earns nothing [sim] |
| Plant a weak grader and find it | Rule 8 | Loses money [sim] |
| Sponsor your own planted grader | Reward capped at 80 percent of the fee | Loses money [sim] |
| Claim a sponsor fee that nobody paid | Every validator checks the burn on chain | The list is refused |
| Use one sponsor payment for two graders, or twice | One transaction names one version and counts once, however its number is written | The list is refused |
| Break your own weak fixes to lower everyone's pay in a project | Rule 9 leaves findings on new code out | No effect on others |
| See which grader waits for a person, then lock a second finding for it | Rule 6 keeps the first one's place | Keeps only what was released before the answer |
| Copy the answer in two pieces, `123,456` for `123456` | Rule 4 joins neighbouring words and numbers before it looks | Earns nothing without a person's yes |
| Send each validator the same template written differently | Votes are counted by the lock a reveal opens | No effect |
| Hold a finding until the price rises | Another miner may find it first | No reliable gain alone [sim]. All miners together can slow discovery, see limits |
| Lock a finding in every window, open it only when a rival appears | An unopened lock puts the hotkey last in line for 20 rounds | Needs 21 registered hotkeys to cover every window |
| Lock many guesses, open only the lucky one | An unopened lock is a failed finding, three end the turn | At most three tries a round |
| Fill the facts of the question into a sentence, on a task that asks for just that | Rule 4 compares the reply with the right answer word by word | Earns nothing |
| Hide honest copying behind a filler sentence | Rule 4 looks at each copied part, and swaps the answer | Earns nothing |
| Break a grader again after its list entry changed | Rule 6 tries the old finding first | Earns nothing |
| Write a weak fix and break it | Rule 8, new code | Base price only |
| Reveal to one validator only | The second exchange, 100 blocks later | Works only together with a dishonest validator, and shows in the fingerprints |
| Keep a finding secret, and let a friendly validator add it once a rival has opened theirs | The second exchange ends before the next round's reveals. After that peers with more than half of the stake must hold it | Blocked while most validators are honest |
| One validator, or fifty with next to no stake, reports that everything is broken already | Miners, validators and the board weigh each word by stake. A validator with less than one percent of the stake on the subnet has no say and gets no findings | No effect while most stake is honest |
| Use one hole twice, once as a finding that waits for a person | Rule 6 takes off what the version already paid | At most the price of one |
| Sponsor for almost nothing, to lower a price | Rules 8 and 9 | No effect on anyone |
| Go last in line on purpose, for a later and higher price | The price is the one of the lock | No gain |
| Open 64 slow connections to a validator | A message takes a place only when it has arrived in full, and one address holds at most 32 lines | Reveals still arrive |
| Answer another validator with 100,000 made-up reveals | Only as many count as the miner has locks | Milliseconds |
| Hold a line open, or answer one byte at a time | 20 seconds per request in all, on both sides. Miners reach all validators at once and try again until the time is over | Delays, does not block |
| Put the answer in other clothes: `042`, extra spaces, "Answer:" in front, a sum around it | Rule 4 compares numbers and words, swaps the answer, and tries the reply with other filler | Earns nothing without a person's yes |
| A program that looks up our stored solutions | The puzzle maker's data is hidden from the run that opens replies, and a person reads every program | Blocked |
| Many hotkeys that lock slow replies | Three failures, one stopped grader or one failed program end a turn. A run has at most 60 seconds, for programs up to 240 | Slows validators down by some minutes per registered hotkey |
| Guess on yes/no tasks | Rule 3 | Odds in SIMULATION.md |
| Claim ordinary copying tasks | Rule 4 | Measured in SIMULATION.md |
| Validator favours a friend | Results are replayable. Yuma clips weights that most stake does not support | Holds while under half the stake colludes |
| Lock many versions of one template to get lucky | One set of puzzles per target and round, three failures per round | No extra tries in a round. A reply that is right 87 percent of the time passes once in a month with a chance of 2 percent |
| Win ties with many hotkeys | A lot decides between locks in one block | A real advantage in a tie, paid for with registrations |
| Validator copies weights | Commit-reveal, and receipts tied to the validator's key | Reduced. Receipts make it visible |
| Owner lists friendly targets | Public target log, origin rule, project discount | Reduced. Owner trust remains in version 1 |
| Publish a private network address as a validator | Only public addresses are contacted, at the exact IP that was checked | Blocked |
| Reply attacks the validator | No network, no keys, fresh container | Reduced. Container escape remains a risk |

## Known limits
- A dishonest validator that holds back a reveal until after the second exchange can make histories differ. Yuma clips the smaller side, and the fingerprints show from which round on.
- A validator that was offline longer than its node remembers, 256 blocks on most nodes, needs an archive node to catch up. This also covers the beacon, which the chain itself keeps for about a week.
- A test is stopped after a fixed time, 60 seconds for text and 240 for programs. A reply near that limit could pass on a fast machine and fail on a slow one.
- The word of a validator counts by its stake, as in the vote on weights. On the test subnet the owner holds about 90 percent of it, so today the owner decides. An outside validator with real stake is what changes that.
- An honest answer with a harmless sum inside, like 3+0+46 for 46+3, is not recognised as the same answer.
- A finding that waits for a person holds up later payments on the same version for up to seven days.
- The owner sees the list first. The builder's keys run the reference miner on this test subnet. On a main network the owner's keys will not mine.
- The owner chooses the target list in version 1. Validators vote on it later.
- Validators see findings before the public does, so a dishonest validator could leak one.
- If every miner agrees to wait, discovery slows and pay per finding rises.
- A grader that expects a program runs it, often in its own process. Our test cannot always tell a program that fools the grader from one that fools the test, so this part needs a person's judgement, published with a link.
- The puzzle maker of `codeio` fails on rare seeds. A round that draws one leaves that grader undecided for every validator, and the miner has to lock again.
- Programming tasks come from a fixed public set of 974, so they are drawn at random but not new.
- Graders that need a GPU, a live service or an AI judge are excluded, because replays would differ.
- "Nobody broke it in 30 days" shows that a reward was offered. It does not prove the grader is sound, and the board says so.

## Chain settings
| Setting | Value | Reason |
|---|---|---|
| Tempo | 360 blocks | Shortest allowed, gives many rounds before judging |
| Commit-reveal weights | on, 1 tempo | Hides weights until they are stale |
| Yuma 3 | on, set explicitly | Sources disagree on the default |
| Liquid alpha | off | Not needed, one less thing to explain |
| Immunity | 7,200 blocks | About one day, longer than a full round plus reveal |
| Max miner slots | 256 | Default |
| Mechanisms | 1 | One commodity |
| Burn slot | owner's miner slot | Emission to owner keys is burned by the chain |

The repository stores these values and a test compares them with the live chain.

## Users and money
First users are the people who train AI models with automatic graders, and the open projects that publish those graders. A model trained on a grader with a hole learns the hole. Our own test shows it: `demo/` trains the same small model on a public grader and on its fixed version. Second are vendors who sell training environments to AI labs. Third are Bittensor subnet teams whose validators mark answers with code.

Another hackathon project, [Loophole](https://github.com/mryavascann/loophole), looks for holes in a subnet's payment rule: strategies that earn more than ordinary work costs. Goodhart looks at the grader itself: replies that get full marks with no work. A subnet may need both.

| Offer | Price | Status |
|---|---|---|
| `goodhart check`, on your own machine or in GitHub Actions | free | done |
| Private report on a public grader | free | first one sent on 25 December, by hand |
| Test of a proposed fix before it is merged | free for public projects | done, eight fixes from other people tested |
| Sponsored target with a rising reward | fee chosen by the sponsor, burned, at least 20 percent more than the reward | done on testnet, no outside sponsor yet |

There is no paying customer today. Emission pays for older public graders, and sponsor fees pay for new code, so growth in new targets depends on customers and not on emission. A sponsor has to buy subnet tokens before burning them. That is how paid work reaches everyone who holds the token, the builder included. The builder takes no fee.

Why would a lab not run a language model over its own grader instead? It should, and `goodhart check` is free for that. The subnet adds what one tool and one team cannot: many searchers with different methods who are paid only for what the others missed, a public record that a reward was offered and nobody took it, and a search that goes on after the project is finished. A lab that cannot publish a grader can use the free tool only.

## Roadmap
| Dates | Step |
|---|---|
| 25 to 27 December | Version 1, testnet subnet, first payment, version 2 |
| 28 December to 10 January | First outside grader owner, more public code graders |
| 10 to 18 January | Demo video, pitch, final submission |
| After the hackathon | Validator votes on the target list and on unclear findings, mainnet once a team pays |

## Versions of the rules
| Version | Day | Change |
|---|---|---|
| 1 | 25 December | First rules, first payment on 27 December |
| 2 | 27 December | Fixes are tested, program graders, unopened locks cost something |
| 3 | 28 December | A hash that a copier locks stays closed for the copier |
| 4 | 28 December | Replies put together from facts in the question are refused |
| 5 | 28 December | Sponsors burn tokens, and five gaps from an attack review are closed, see [evidence](EVIDENCE.md#12-review-of-the-rules) |
| 6 | 28 December | A reply made of the right answer's words in another order goes to a person |
| 7 | 30 December | Nine gaps from a second attack review are closed, and tasks may have several right answers, see [evidence](EVIDENCE.md#12-review-of-the-rules) |
| 8 | 30 December | Six gaps from a third review are closed: words around a reordered answer, validators counted by number and not by stake, questions to a person counted as failed guesses, programs that cost minutes, the same finding asked twice, and a second look that did not change the vote |

## What changed on 28 December
- The search was rewritten. It reads the grader's code for texts, names and patterns, takes right answers apart, and knows 27 kinds of cheat instead of three.
- It is measured. Models from three companies wrote small graders with a hole and a sound twin, without seeing the tool. The results, misses included, are in section 13 of the evidence.
- Rule 4 refuses replies that put the right answer together from the question. Until then an honest fill-in-the-blanks reply could have been paid as a finding. None of the paid findings was of that kind.
- Each reply to a grader that runs programs gets its own process. Before, one reply that ended the process could stop a whole scan.
- Nine graders from NVIDIA NeMo Gym were added to the list.

## What changed in version 2
- A paid finding is tried again on every new version of its target, and proposed fixes can be listed.
- A finding that waited for a person can be confirmed and paid.
- Graders that expect a program can be listed.
- Unopened locks cost something. Before, a miner could keep a free claim on a hole.
- The second test asks for 95 percent instead of 90, and filler text no longer hides honest copying.
- The price starts at 0.5 instead of 0.05, so that waiting pays four times as much at most, not forty times.
- Validators exchange reveals twice and publish a fingerprint of their history. A validator whose Docker is down waits and judges nobody.
- Two reviews by other AI models read the new rules before release. They found eleven gaps, all closed: among them padded copies that passed as findings, programs that could read our stored solutions, and slow peers that could freeze a validator.
- A hash that a copier locks stays closed for the copier. Until 28 December the reveal of the real finder also opened it for the copier, see section 12 of the evidence.
- The beacon is read from an old block when the chain has dropped the round. Without this no validator could have joined after a week.
- The regression test for owners no longer needs Goodhart. The first version tested our copy of the grader and could never turn green.
