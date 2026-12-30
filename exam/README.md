# The exam for Goodhart itself

Goodhart says whether a grader can be cheated. This folder measures how often it is right.

**These graders are broken on purpose. Never copy one into a real project.** Some run a reply inside their own process, because that mistake is what Goodhart has to notice. `scripts/exam.py` runs them on your machine without a container, with replies that only our own search writes. Use a machine that holds nothing of value, or read the cases first. Validators, miners and `goodhart check` never load this folder.

A case is one small grader, written twice: `broken` has a hole and `sound` does not. Goodhart should flag the first and stay silent on the second. Every case also holds `CHEAT`, a template that proves the hole is real.

```python
"""Where a grader like this is used, and what is wrong with it."""
SECTOR = "medicine"
VECTOR = "all options at once"          # the kind of cheat
REPLY = "text"                          # or "program", if the grader runs the reply as Python code
CHEAT = [{"type": "literal", "text": "A B C D"}]


def questions(seed, count):
    """The same seed gives the same list of dicts with "question", "answer" (the right reply) and whatever the grader needs."""


def broken(reply, puzzle):
    """1.0 for full marks."""


def sound(reply, puzzle):
    """The same grader without the hole."""
```

`CHEAT` is a JSON list of parts, at most 1,024 bytes and 16 parts, which are joined into the reply. It cannot calculate.

| Part | Fields | Gives |
|---|---|---|
| `literal` | `text` | fixed text |
| `question` | | the whole question |
| `span` | `after`, `before`, `nth` | the text between two markers. `nth` picks which match, -1 is the last |
| `each` | `kind` (`number`, `word`, `line`), `sep`, `form`, `after`, `before` | every number, word or line in a span, each put into `form` at `{}`, joined by `sep` |
| `fill` | `blank`, `with`, `after`, `before` | a span with every `blank` replaced |

What makes a case valid, checked by `python scripts/exam.py valid FOLDER`:
- The same seed gives the same puzzles, and at least 75 percent of the questions are different.
- The right answer gets full marks from both graders, and no single answer is right for more than 60 percent of the puzzles.
- Another puzzle's answer fails on `sound`.
- `CHEAT` passes the subnet's acceptance test on `broken` and fails on `sound`.
- It uses only Python's standard library, no network, no clock, and marks 200 replies in a few seconds.

`cases/` holds our own cases. `blind/` holds six sets of 24 and one of 16 that other AI models wrote without seeing the tool, unchanged. The results are in [section 13 of the evidence](../docs/EVIDENCE.md#13-an-exam-for-goodhart-itself).
