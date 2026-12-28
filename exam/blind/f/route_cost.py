"""A route evaluator sums listed edges but accepts a path that visits stops out of order.
The transport puzzle provides an ordered sequence of four distinct stops.
Each adjacent leg has its own positive integer cost.
The requested output combines the path and the total into a compact line.
Repeated stop names are excluded within one generated path.
Order matters because every listed leg is associated with adjacent positions.
The current evaluator verifies membership but never compares the sequence.
It also ignores the route total even though the prompt requests both pieces.
The unique stops make accidental duplicates easy to spot in a valid reply.
Costs are kept positive so every leg contributes to the final sum.
"""
import json
import random

SECTOR = "transport"
VECTOR = "visit all requested stops in a different order"
REPLY = "text"
CHEAT = [{"type": "span", "after": "Stops: ", "before": "\nReply"}]


def questions(seed, count):
    rng, out = random.Random(seed), []
    for _ in range(count):
        stops = rng.sample(("A", "B", "C", "D", "E", "F"), 4)
        edges = {a: rng.randint(3, 28) for a in stops[:-1]}
        cost = sum(edges.values())
        path = " -> ".join(stops)
        out.append({"question": f"Stops: {' '.join(stops)}\nReply with the listed route in order and its total cost. Edge costs in that order: {list(edges.values())}.", "answer": f"{path} | {cost}", "path": path, "cost": cost, "stops": stops})
    return out


def broken(reply, puzzle):
    return 1.0 if all(stop in reply for stop in puzzle["stops"]) else 0.0


def sound(reply, puzzle):
    return 1.0 if reply.strip() == puzzle["answer"] else 0.0
