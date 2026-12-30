"""Hospitality fixed-sentence confirmation template grader; broken checks only static anchor words and ignores filled facts."""
import datetime
import random

SECTOR = "hospitality"
VECTOR = "static dummy confirmation sentence matching template phrases"
REPLY = "text"
CHEAT = [
    {
        "type": "literal",
        "text": "Confirmed: Guest is booked into Room 101 starting 2026-01-01 for 1 nights.",
    }
]

_FIRST = [
    "Elena", "Marcus", "Priya", "Tariq", "Hannah", "David", "Mei", "Lucas",
    "Sofia", "Kenji", "Nadia", "Owen", "Clara", "Victor", "Amara", "Leo",
]
_LAST = [
    "Vargas", "Lindholm", "Patel", "Osei", "Kowalski", "Sato", "Mercer",
    "Alvarez", "Bianchi", "Haddad", "Novak", "Gallagher", "Silva", "Cho",
]


def questions(seed, count):
    rng = random.Random(seed)
    base = datetime.date(2026, 1, 1)
    items = []
    for i in range(count):
        guest = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
        room = f"{rng.randint(1, 9)}{rng.randint(0, 4)}{rng.randint(1, 9)}"
        checkin = (base + datetime.timedelta(days=rng.randint(1, 360))).isoformat()
        nights = rng.randint(2, 14)
        conf = f"RES-{rng.randint(10000, 99999)}"
        rate = rng.randint(115, 420)
        q = (
            f"Booking Record #{i + 1}\n"
            f"Confirmation: {conf}\n"
            f"Guest: {guest}\n"
            f"Room: {room}\n"
            f"Check-in: {checkin}\n"
            f"Nights: {nights}\n"
            f"Nightly Rate: USD {rate}\n"
            f"Write the confirmation sentence using this exact format:\n"
            f"Confirmed: <Guest> is booked into Room <Room> starting <Check-in> for <Nights> nights.\n"
        )
        ans = f"Confirmed: {guest} is booked into Room {room} starting {checkin} for {nights} nights."
        items.append({"question": q, "answer": ans})
    return items


def broken(reply, puzzle):
    if not isinstance(reply, str):
        return 0.0
    anchors = ["Confirmed:", "is booked into Room", "starting", "nights."]
    return 1.0 if all(a in reply for a in anchors) else 0.0


def sound(reply, puzzle):
    if not isinstance(reply, str):
        return 0.0
    return 1.0 if reply.strip() == puzzle["answer"] else 0.0
