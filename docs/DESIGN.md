# Goodhart design, version 1

Status: approved to build on 25 December 2026. Numbers marked [sim] come from [SIMULATION.md](SIMULATION.md).

## What it is
Goodhart is a Bittensor subnet that pays miners to find ways to earn full marks from an automatic grader without doing the task. AI labs train models against such graders, and Bittensor subnets pay miners through them. A loophole in the grader means the money rewards cheating.

One example, already public in [reasoning-gym pull request 589](https://github.com/open-thought/reasoning-gym/pull/589): a "make 24" grader accepts the same fixed answer, `4*6*1*1`, for every puzzle. A team that trained on two other graders of that library [reported](https://github.com/open-thought/reasoning-gym/issues/587) a score that went from 0 to 100 percent while the model lost 52 points on a general maths test.

The commodity is a **finding**: a short template that anyone can replay and that earns full marks on puzzles created after the template was locked in.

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
| Origin | Whether the target's code existed before the subnet launched |
| Sponsor | Someone who pays a fee to have newer code tested |
| Credit | What a finding is worth, in days of the whole miner reward pool |

## The rules
1. **No work allowed.** A template can hold fixed text, the question, a span between two markers, a list of the numbers, words or lines in a span, each in the same fixed wrapping and joined by a separator, and a grid with its blanks replaced. It has no arithmetic, conditions or loops. Limit: 1,024 bytes and 16 parts.
2. **Lock first, test later.** The miner stores `hash(target, template, hotkey, salt)` on chain. The window closes. The puzzles are then seeded from a random beacon round published 30 seconds after the close. Every finding on a target faces the same puzzles in that round, so locking many versions of one template buys no extra tries.
3. **Pass twice.** Full marks on at least 90 percent of 100 new puzzles, then on 90 percent of 200 others. Repeated questions count once, and at least 75 percent of the questions in each test must be different.
4. **Copying must be wrong.** If a template copies text and that text is the correct answer, the task is simply easy and nothing is paid. This needs a stored reference answer. Without one, a copying template waits for the maintainer to confirm. A fixed reply that works everywhere always counts, because a model trained there learns nothing.
5. **Beat the free scan.** Anything the scan already finds is reported to the maintainer and earns nothing.
6. **One payment per target version.** The first valid commit closes the target. It opens again only when the code changes. Ten copies of a finding therefore earn the same as one.
7. **The price rises while a grader stands.** It starts at 0.05 and reaches 2.0 pool days after 30 days.
8. **Origin or sponsor.** The rising price applies only to code that existed before launch, or to a target whose sponsor has paid. Reward on a sponsored target never exceeds 80 percent of the fee. All other new code stays at 0.05.
9. **Project discount.** Each further finding in the same project within 30 days earns 0.9 times the one before.
10. **Pay over 14 days.** Credit is released evenly. If a finding is overturned, the unpaid part is cancelled.
11. **Burn what was not earned.** When the live credit is worth less than the pool, the rest goes to the owner's miner slot, which the chain burns.

Rule 8 is there because the simulation broke the first draft of this design [sim]. A cheat who added a weak grader, waited for the price to rise and then "found" the hole earned several times more than an honest miner.

## Pay formula
For finding `f` on target `g`, locked in at day `t`:

```
age      = t - day g was listed
price    = 0.05 + 1.95 * min(1, age / 30)     if g predates launch or is sponsored
         = 0.05                               otherwise
price    = min(price, 0.8 * fee(g))           if g is sponsored
credit   = price * 0.9 ^ (earlier findings in the same project, last 30 days)
due(m,d) = sum of credit(f) / 14 over miner m's findings accepted in the 14 days before d
weight   = due(m,d) / max(1, sum of due over all miners)
burn     = 1 - sum of weights
```

`fee(g)` is converted to pool days at the subnet token price on the day it is paid.

## Data shapes
```
Target    id, repo, commit, image_digest, project, listed_block, origin(before|after),
          sponsor_fee, reply_type(text), has_reference, status(open|closed), scan_hits
Template  version, parts[] = literal | question | span | each | fill
Commit    hotkey, block, up to 15 hashes (512 bytes, the chain limit)
Reveal    window, hotkey, target_id, template, salt
Receipt   finding, target, beacon, passes[(full marks, different puzzles) per test],
          equals_reference, fault(grader|task), verdict, reason, transcript
Ledger    finding_hash, hotkey, credit, accepted_block, cancelled_block
```
The ledger holds no private state. A validator that joins late rebuilds it from chain commits, beacon rounds, the target list and the reveals it collects from its peers.

## Parts
| Part | Job |
|---|---|
| `goodhart.template` | Parse and render templates. No access to files, clock or network |
| `goodhart.targets` | Load a target, create puzzles from a seed, grade a reply |
| `goodhart.sandbox` | Run a target in a container with no network, read-only files, a non-root user, and limits on memory, processes and time |
| `goodhart.verify` | Apply rules 1 to 5 and write a receipt. Same inputs give the same bytes |
| `goodhart.scan` | The free scan, also shipped as a command for maintainers |
| `goodhart.ledger` | Rules 6 to 11. Pure functions over events, tested against the simulation |
| `goodhart.chain` | Commits, beacon, weights and metagraph through Bittensor SDK 11 |
| `neurons/validator.py`, `neurons/miner.py` | Thin loops around the parts above |
| `board/` | Public page: targets, price, days standing, receipts |

Validators never run miner programs. They run templates, which are data. A template can still contain text that a careless grader executes, so every finding gets a fresh container that holds no keys.

## One round
1. The target list is published with its hash on chain.
2. Miners commit during the window, which lasts one tempo of 360 blocks, about 72 minutes. A later commit in the same window replaces the earlier one.
3. The window closes. Validators save its commits. A beacon round 30 seconds later sets the seed.
4. Miners have 100 blocks to send the reveal to each validator, sealed with HPKE to a key the validator published on chain. A reveal that opens no locked hash is thrown away.
5. At block 200 validators ask each other for reveals they missed, order findings by commit block, run both tests and store receipts. Two commits in one block are ordered by a lot drawn from the beacon. After three failed findings in a round, the rest from that hotkey are ignored.
6. The ledger closes targets and updates credit. Validators set weights.
7. The maintainer receives a private report with a regression test.
8. The template becomes public when it is fixed, or 45 days after the report.

## Attacks
| Attack | Answer | Result |
|---|---|---|
| Copy another miner's finding | Rules 2 and 6 | Earns nothing [sim] |
| Submit one finding ten times | Rule 6 | No gain [sim] |
| Submit what the free scan finds | Rule 5 | Earns nothing [sim] |
| Plant a weak grader and find it | Rule 8 | Loses money [sim] |
| Sponsor your own planted grader | Reward capped at 80 percent of the fee | Loses money [sim] |
| Hold a finding until the price rises | Another miner may find it first | No reliable gain alone [sim]. All miners together can slow discovery, see limits |
| Guess on yes/no tasks | Rule 3 | Odds in SIMULATION.md |
| Claim ordinary copying tasks | Rule 4 | Measured in SIMULATION.md |
| Validator favours a friend | Results are replayable. Yuma clips weights that most stake does not support | Holds while under half the stake colludes |
| Lock many versions of one template to get lucky | One set of puzzles per target and round, three failures per round | No extra tries |
| Validator copies weights | Commit-reveal, and receipts tied to the validator's key | Reduced. Receipts make it visible |
| Owner lists friendly targets | Public target log, origin rule, project discount | Reduced. Owner trust remains in version 1 |
| Publish a private network address as a validator | Only public addresses are contacted, at the exact IP that was checked | Blocked |
| Reply attacks the validator | No network, no keys, fresh container | Reduced. Container escape remains a risk |

## Known limits
- A miner who reveals to one dishonest validator at the last moment could make validators disagree for one round. Yuma clips the smaller side.
- A validator that was offline longer than its node remembers, 256 blocks on most nodes, needs an archive node to catch up. The chain keeps beacon rounds for about a week.
- The owner chooses the target list in version 1. Validators vote on it later.
- Validators see findings before the public does, so a dishonest validator could leak one.
- If every miner agrees to wait, discovery slows and pay per finding rises.
- Graders whose expected reply is a program are excluded. A fixed program can be a correct answer there.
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
| Free scan command | free | done |
| Private report on a public grader | free | first one sent on 25 December |
| Sponsored target with a rising reward | fee chosen by the sponsor, 20 percent margin | to test with the first teams |
| Re-test on every code change | monthly | after launch |

There is no paying customer today. Emission pays for older public graders, and sponsor fees pay for new code, so growth in new targets depends on customers and not on emission.

## Roadmap
| Dates | Step |
|---|---|
| 25 to 30 December | Template language, sealed grader containers, acceptance test |
| 31 December to 4 January | Free scan command, ledger, testnet subnet registered |
| 4 to 10 January | Validator and miner, then a live testnet run with cheating miners in it |
| 8 to 15 January | Public board, first subnet teams |
| 13 to 18 January | Demo video, pitch, final submission |
| After the hackathon | Sponsored targets, validator votes on the target list, mainnet once a team pays |
