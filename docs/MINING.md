# Mining on Goodhart

You are paid for being the first to show that a grader gives full marks for no work. An ordinary processor is enough. Creativity helps more than hardware: the reference miner knows 27 kinds of cheat and fills them with what it finds in the grader's code. It missed 27 of 120 holes in our [exam](EVIDENCE.md#13-an-exam-for-goodhart-itself), most of them in the logic of the grader. Those are yours to find.

**Subnet 796 is on the Bittensor test network. Its tokens have no value.**

## Try it without a wallet
```
git clone https://github.com/alexcsl/goodhart && cd goodhart
pip install -e .
sh scripts/build_target.sh                              # gets the grader images, needs Docker
goodhart list                                           # every grader, and proposed fixes as name@fix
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
Needs Linux or WSL, Docker and `pip install -e ".[node]"`. Register a hotkey on subnet 796 of the test network with `btcli`, then:

```
python -m neurons.miner --network test --netuid 796 --wallet NAME --hotkey NAME --templates my_ideas/
```

`my_ideas/` holds your own templates, one file per grader, with `/` written as `__`: `reasoning-gym__puzzle24.json`. Without it the miner only knows what everyone else's reference miner knows.

## What you earn
- An older grader starts at 0.5 days of the whole miner pool and rises to 2 over 30 days. Code written after launch, with no sponsor, pays 0.05.
- Each further finding in the same project within 30 days pays 0.9 times the one before.
- You are paid over 14 days and have to stay registered for that time.
- The first valid lock wins. A tie in one block is settled by a lot that nobody can influence.

## What costs you
- Three failed findings end your turn for that round. A lock you never open counts as a failure.
- A hotkey that leaves a lock unopened comes last in line for the next 20 rounds, about a day. Locking a hole in every window just in case therefore gives no early place.
- A reply that hangs or stops the grader ends your turn at once.

## Is it worth it?
On the test network, no. On a main network it depends on how many graders still have holes. In our [simulation](SIMULATION.md) the average honest miner earns 1.94 pool days in 120 days if 30 percent of graders have a hole, 1.27 if 20 percent do, and loses 0.36 if only 5 percent do. Our own search has broken 6 of the 116 graders listed at launch, about 5 percent. New graders and new versions are what keep it worth mining.
