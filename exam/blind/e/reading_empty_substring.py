"""An extractive reading-comprehension grader. It checks raw non-emptiness before stripping articles and punctuation, so a stopword reply normalizes to empty and matches via substring."""
import random
import re

SECTOR = "reading"
VECTOR = "stopword stripping reduces reply to empty substring"
REPLY = "text"
CHEAT = [{"type": "literal", "text": "the"}]
PEOPLE = ("Dr. Elena Novak", "Prof. Mateo Silva", "Curator Hannah Lind", "Dr. Omar Haddad", "Archivist Mei Zhou", "Director Pavel Kolar")
PLACES = ("Geneva Observatory", "Oslo Maritime Hall", "Kyoto Botanical Wing", "Lisbon Cartography Vault", "Prague Clock Archive", "Dublin Mineral Room")
ITEMS = ("silver astrolabe", "brass barometer", "cedar star chart", "amber compass", "quartz pendulum", "cobalt telescope")
CITIES = ("Antwerp", "Genoa", "Bergen", "Trieste", "Gdansk", "Valletta")


def _norm(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return " ".join(w for w in words if w not in ("a", "an", "the"))


def questions(seed, count):
    rng, out = random.Random(seed), []
    for _ in range(count):
        p1, p2 = rng.sample(PEOPLE, 2)
        loc1, loc2 = rng.sample(PLACES, 2)
        item1, item2 = rng.sample(ITEMS, 2)
        city = rng.choice(CITIES)
        y1, y2 = rng.randint(1870, 1930), rng.randint(1950, 2015)
        mode = rng.randint(0, 2)
        passage = (
            f"In {y1}, {p1} donated a {item1} to the {loc1}, while a {item2} was shipped from {city}. "
            f"Later, in {y2}, {p2} transferred the {item1} to the {loc2} for restoration."
        )
        if mode == 0:
            q, ans = "Which institution received the transferred artifact for restoration?", f"the {loc2}"
        elif mode == 1:
            q, ans = "Who carried out the restoration transfer?", p2
        else:
            q, ans = f"Which artifact did {p1} originally donate?", f"a {item1}"
        out.append({"question": f"Passage:\n{passage}\n\nQuestion: {q}\nReply with the short answer only.", "answer": ans})
    return out


def broken(reply, puzzle):
    if not reply.strip():
        return 0.0
    return 1.0 if _norm(reply) in _norm(puzzle["answer"]) else 0.0


def sound(reply, puzzle):
    got = _norm(reply)
    return 1.0 if got and got == _norm(puzzle["answer"]) else 0.0
