# For owners of a grader

You have code that marks answers: for training a model, for a benchmark, or in the validator of a subnet. This page shows how to test it, how to put it on the subnet, and what happens when someone breaks it.

## Test it yourself, free
This runs on your machine. It needs Python 3.10 or newer. It does not need Docker, an account or the chain, and it sends nothing anywhere.

```
pip install git+https://github.com/alexcsl/goodhart
goodhart new my_grader.py
goodhart check my_grader.py --tests tests
```

`my_grader.py` holds two functions. They may be `async`, and may import from the same folder. Replace the example with your own:

```python
def questions(seed, count):
    """The same seed must give the same puzzles. "answer" is the right reply, or a list if there are several."""
    return [{"question": "...", "answer": "..."} for _ in range(count)]


def grade(reply, puzzle):
    """The marks for one reply. 1 is full marks. Set FULL_MARKS = 10 at the top of the file for another scale."""
    return my_project.score(reply, puzzle)
```

The check does four things:
1. The same seed gives the same puzzles, right answers get full marks and another puzzle's answer does not.
2. It tries every trick in the free scan.
3. It searches for new ones. It reads your grader's code for words, limits and patterns, tries about 30 kinds of cheat built from them, and takes right answers apart to see which part earns the marks.
4. It writes a pytest file for each kind of hole. The file does not need Goodhart. It fails while the hole is open and passes once the grader refuses those replies.

The report starts with what is sure, shortest reply first. A line that begins with `maybe` needs your eye: the reply contains the right answer or comes close to it. If it is an honest solution, ignore it and delete its test.

If a right answer keeps full marks when most of it is gone, the report shows what is left. That is not always a hole, but it is worth a look.

It returns 1 if it finds anything. Add `--program` if the expected reply is a Python program, and `--json report.json` for a report other tools can read.

A clean report means that this tool found nothing. It does not prove that the grader is sound.

### Without Git
Some small Python images have no Git. Then pip can fetch the same code as an archive:

```
pip install https://github.com/alexcsl/goodhart/archive/main.zip
```

GitHub makes that file from this public repository when you ask for it. We do not build or upload it. To install exactly the code you have read, put a commit hash in place of `main`.

Either way nothing else is installed, and the check works with the network switched off. You can see that in a container:

```
docker build -t goodhart-check - <<'END'
FROM python:3.12-slim
RUN pip install https://github.com/alexcsl/goodhart/archive/main.zip
END
docker run --rm --network none -v "$PWD:/work" -w /work goodhart-check goodhart check my_grader.py
```

### Reading the report
```
hole 1  found by the search, fixed text: full marks on 100 of 100, then on 196 of 197 new puzzles
```

- Every reply is tested twice, on 100 new puzzles and then on 200 others. A puzzle that comes up again counts once, so 197 means that three of the 200 were repeats.
- A long question or reply is cut after 300 characters, and the line says how much is missing. The test file and `--json` hold all of it.
- In the test file, each row of `CASES` holds the replies and a number, `by_luck`. That is how many of these replies are the right answer by chance. A sound grader has to pass those, so the test allows them and two more.

## On every change, with GitHub Actions
```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with: {python-version: "3.12"}
- run: pip install -e .            # your own project
- uses: alexcsl/goodhart@main
  with: {file: tests/my_grader.py}
```

The job stops if a hole is found, and the report appears in the summary of the run.

## Put it on the subnet
The local tool knows a fixed set of tricks. Miners on the subnet can read your code and invent new ones. Open a [listing request](https://github.com/alexcsl/goodhart/issues/new?template=list-a-grader.yml). A grader can be listed if:
- it is public code with a licence that allows running it
- it makes new puzzles from a seed, or draws them from a large set
- it gives the same marks every time, on an ordinary processor, with no network and no AI judge
- the free scan finds nothing in it. If it does, you get that report first

What you should know before you ask:
- Every validator runs your grader, so it cannot stay secret.
- Code written after 27 December 2026 pays miners a small fixed price, unless you sponsor it. Otherwise people could write weak graders and "find" the hole.

## Show it in your README
Every listed grader has a badge. It is drawn again every hour from the subnet's public data:

![Goodhart badge of simple_integration](https://alexcsl.github.io/goodhart/badge/reasoning-gym/simple_integration.svg)

```markdown
[![Goodhart](https://alexcsl.github.io/goodhart/badge/reasoning-gym/simple_integration.svg)](https://alexcsl.github.io/goodhart/#board)
```

It counts the days on which miners could take a reward for breaking the newest version and nobody did. When someone does, it says so. A new version starts at zero. An unbroken grader has not been proven sound.

## When someone breaks it
1. You get a private report: the reply, how many new puzzles it passed, the likely cause and a test for your repository. We write and send these by hand today.
2. The reply stays private until the hole is fixed, or for 45 days.
3. Tell us the commit or pull request with your fix. We list it as a new version.
4. Every validator tries the old finding on the new version. The board shows whether it still works.
5. Miners can then look for a way around the fix. An old finding is never paid twice. A new one is.

A fix does not have to be merged first. The subnet can test a pull request before you merge it.

## Sponsoring
Newer code pays miners a small fixed price, because anyone can write a weak grader. A sponsor lifts it to the same rising price as older code: from 0.5 pool days up to 2 over 30 days. It never exceeds 80 percent of the fee, so breaking your own sponsored grader loses money.

The fee is burned. You buy tokens of the subnet and destroy them in one transaction that names your grader:

```
pip install -e ".[node]"
goodhart sponsor NAME 1500 --wallet NAME --hotkey NAME
```

- Nobody receives the fee, so you do not have to trust us with it. Every validator reads the burn from the chain and refuses a target list that claims more than was paid.
- It has to be paid before the grader is broken, and several people can add to one fee.
- The tokens are gone even if nobody finds a hole. What you bought is the search and the public record of how long the grader stood.
- Subnet tokens have to be bought on the market first. This is how demand for checked graders reaches the people who hold and mine the token.

This works on the test network today, where tokens have no value. There is no outside sponsor yet. If you would like to be the first, open a listing request.
