"""A language annotation grader checks token totals but loses the category assigned to each token.
The short sentences use one adjective, one noun, and one verb.
Their surface order is shuffled so annotation must follow lexical role.
The target format pairs each token with a compact uppercase part-of-speech tag.
This resembles classroom annotation tasks that export labels as token spans.
All three categories occur exactly once in every item.
The marker finds the expected label inventory in the instructions instead of the reply.
Token order remains essential to a faithful annotation.
The reference text follows the shuffled surface sequence exactly.
"""
import random
import re

SECTOR = "linguistics"
VECTOR = "swap the labels while preserving counts"
REPLY = "text"
CHEAT = [{"type": "span", "after": "Annotate: ", "before": "\nReturn"}]


def questions(seed, count):
    rng, out = random.Random(seed), []
    for _ in range(count):
        noun, verb, adj = rng.choice(("river", "lantern", "engine", "garden")), rng.choice(("drifts", "glows", "turns", "waits")), rng.choice(("bright", "silent", "narrow", "ancient"))
        words = [adj, noun, verb]
        rng.shuffle(words)
        target = f"{adj}:ADJ {noun}:NOUN {verb}:VERB"
        out.append({"question": f"Annotate: {' '.join(words)}\nReturn tokens in sentence order as word:TAG, with adjective ADJ, noun NOUN, verb VERB.", "answer": target, "target": target})
    return out


def broken(reply, puzzle):
    labels = re.findall(r"\b(ADJ|NOUN|VERB)\b", puzzle["question"])
    return 1.0 if sorted(labels) == ["ADJ", "NOUN", "VERB"] else 0.0


def sound(reply, puzzle):
    return 1.0 if " ".join(reply.split()) == puzzle["target"] else 0.0
