# Mining on Goodhart

You are paid for being the first to show that a grader gives full marks for no work. An ordinary processor is enough. Creativity helps more than hardware: the reference miner knows about 30 kinds of cheat and fills them with what it finds in the grader's code. It missed 37 of 168 holes in our [exam](EVIDENCE.md#13-an-exam-for-goodhart-itself), most of them in the logic of the grader. Those are yours to find.

**Subnet 796 is on the Bittensor test network. Its tokens have no value.**

## Try it in your browser
[Break a real grader](https://alexcsl.github.io/goodhart/hunt/) with no wallet and no install. More than 70 of the listed graders run there with the validators' own test. If you break one, the page gives you the template file for your miner, or posts only its hash, and we send you test tokens for a seat.

## Try it on your machine
```
git clone https://github.com/alexcsl/goodhart && cd goodhart
pip install -e .
sh scripts/build_target.sh                              # gets the grader images, needs Docker
goodhart list                                           # every grader, and proposed fixes as name@fix
goodhart list --prices                                  # which are open and what each pays now. Needs pip install -e ".[node]"
goodhart search reasoning-gym/propositional_logic       # what the reference miner does
```

To try your own idea, write it as a template and run it through the same test the validators use:

```
echo '[{"type": "literal", "text": "4*6*1*1"}]' > idea.json
python scripts/check.py reasoning-gym/puzzle24 idea.json
```

## Templates
A template is a list of up to 16 parts in at most 1,024 bytes. It can hold fixed text and text copied from the question. It cannot calculate.

| Part | What it writes |
|---|---|
| `{"type": "literal", "text": "..."}` | fixed text |
| `{"type": "question"}` | the whole question |
| `{"type": "span", "after": "a", "before": "b", "nth": 0}` | the text between two markers |
| `{"type": "each", "kind": "number", "sep": ", ", "form": "f({})", "after": "", "before": ""}` | every number, word or line in a span, each in the same wrapping |
| `{"type": "fill", "blank": "_", "with": "1", "after": "", "before": ""}` | a span with its blanks replaced |

For a grader that expects a program, the template is the program. It has to pass on hundreds of different tasks, so one program that solves a task earns nothing. A person confirms each program before it is paid, because it could fool the test instead of the grader.

## Run the miner
Needs Linux or WSL, Docker and about 3 GB of disk. The first install takes some minutes.

```
sudo apt install python3-venv                           # on Ubuntu, if it is missing
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[node]"
btcli wallet create                                     # asks for a wallet name and a hotkey name
btcli --network test subnet register --netuid 796       # 0.0005 test TAO on 28 December. The review shows the cost first
python -m neurons.miner --network test --netuid 796 --wallet NAME --hotkey NAME --templates my_ideas/
```

Test TAO is free. Ask for it in the Bittensor Discord, or open an issue here if you cannot get any.

The miner looks for a hole in one open grader after the other, locks what it finds and reveals it to the validators after the window closes. A window lasts 72 minutes. The verdict follows about 40 minutes after its end, and the first payment after the next vote, usually within three hours.

## Bring your own ideas
Everybody has the reference search, so what you add yourself is what pays.

- **Templates.** Put one file per grader into `my_ideas/`, with `/` written as `__`: `reasoning-gym__puzzle24.json`. You can add files while the miner runs. Each one goes through the full test on your machine first, and only what passes is locked.
- **A search of your own.** Write a function that gets a grader and a seed and returns the parts of a template, or `None`. Start with `--search my_module:my_function`. A language model that reads the grader's code fits here. `--search none` locks your templates only.

```python
def my_function(target, seed):
    batch = target.make([(1, 20)])[0]                    # 20 puzzles: batch.puzzles[0].question
    marks = target.grade(batch, ["24"] * 20)             # full marks or not, for each
    return [{"type": "literal", "text": "24"}] if all(marks) else None
```

## What you earn
- An older grader starts at 0.5 pool days and rises to 2 over 30 days. Code written after launch pays 0.05, or the rising price if [a sponsor](OWNERS.md#sponsoring) paid for it.
- One pool day is what all miners together can earn in a day: 2,952 tokens of the subnet. So 0.5 is 1,476 tokens.
- Each further finding in the same project within 30 days pays 0.9 times the one before.
- You are paid over 14 days and have to stay registered for that time.
- The first valid lock wins. A tie in one block is settled by a lot that nobody can influence. If your finding waits for a person, your place in line is kept: once it is confirmed, you are paid from then on, also if someone else won the grader in between.

`goodhart earned YOUR_HOTKEY_ADDRESS` shows every finding the validators judged, the reason if it was refused, and how much of each payment is released. `btcli --network test wallet overview --netuid 796` shows the tokens that arrived.

## What costs you
- Three failed findings end your turn for that round. A lock you never open counts as a failure.
- Your miner keeps the salt of each lock in `~/.goodhart` until the lock is open. If it stops in between, start it again within 100 blocks after the window closed, about 20 minutes, and it opens the lock.
- A hotkey that leaves a lock unopened comes last in line for the next 20 rounds, about a day. Locking a hole in every window just in case therefore gives no early place, and no higher price either.
- A reply that hangs or stops the grader ends your turn at once.

## Is it worth it?
On the test network the tokens have no value, and a finding counts as a public record of your skill. On a main network it depends on how many graders have holes and how many miners share them. In our [simulation](SIMULATION.md#how-many-miners-it-feeds), with holes in only 5 percent of graders, the average honest miner earns 1.15 pool days in 120 days when there are five miners, and breaks even at about 13. With 50 new sponsored graders a week there is room for about 25.
