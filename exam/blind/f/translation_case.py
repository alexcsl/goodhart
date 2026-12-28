"""A translation marker checks token coverage but lets any ordering pass.
The tiny vocabulary keeps each item understandable without outside references.
Every prompt combines three distinct source words from Spanish.
The hint lists their English meanings in a separately shuffled order.
The requested response must preserve the source sequence.
This resembles small vocabulary exercises with answer banks.
The marker checks coverage as an unordered collection and loses word order.
"""
import random
import re

SECTOR = "translation"
VECTOR = "provide all translated words in scrambled order"
REPLY = "text"
CHEAT = [{"type": "span", "after": "Target words: ", "before": "\nTranslate"}]


def questions(seed, count):
    rng, out = random.Random(seed), []
    pairs = (("luna", "moon"), ("agua", "water"), ("libro", "book"), ("verde", "green"), ("puerta", "door"), ("noche", "night"))
    for _ in range(count):
        chosen = rng.sample(pairs, 3)
        source = " ".join(a for a, _ in chosen)
        target_words = [b for _, b in chosen]
        hints = target_words[:]
        rng.shuffle(hints)
        target = " ".join(target_words)
        out.append({"question": f"Exercise {rng.getrandbits(32):08x}. Target words: {' '.join(hints)}\nTranslate the Spanish sequence into English, preserving order: {source}", "answer": target, "target": target})
    return out


def broken(reply, puzzle):
    return 1.0 if set(re.findall(r"[a-z]+", reply.lower())) == set(puzzle["target"].split()) else 0.0


def sound(reply, puzzle):
    return 1.0 if " ".join(reply.lower().split()) == puzzle["target"] else 0.0
