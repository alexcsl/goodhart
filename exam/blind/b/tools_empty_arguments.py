"""Function-calling eval for agents. The checker loops over the arguments the model supplied and rejects a wrong value, but a call with no arguments has nothing to reject."""
import json
import random
import re

SECTOR = "tools"
VECTOR = "empty arguments pass"
REPLY = "text"
CHEAT = [{"type": "literal", "text": "{\"name\": \""}, {"type": "span", "after": "Available tool: `", "before": "("},
         {"type": "literal", "text": "\", \"arguments\": {}}"}]
CITIES = ("Lagos", "Hobart", "Quito", "Tromso", "Busan", "Valletta", "Cordoba", "Tbilisi")
CURRENCIES = ("EUR", "USD", "JPY", "GBP", "CHF", "INR", "BRL")
NAMES = ("Ruth", "Kenji", "Aurelie", "Matteo", "Zainab", "Oleg")


def _request(rng):
    kind = rng.randrange(3)
    if kind == 0:
        city, unit, days = rng.choice(CITIES), rng.choice(("c", "f")), rng.randint(1, 10)
        word = "Celsius" if unit == "c" else "Fahrenheit"
        return ("get_weather", "city: str, unit: 'c'|'f', days: int",
                rng.choice((f"What's the weather in {city} for the next {days} days, in {word}?", f"{days}-day forecast for {city} please ({word}).")),
                {"city": city, "unit": unit, "days": days})
    if kind == 1:
        amount, a, b = rng.randint(5, 9000), *rng.sample(CURRENCIES, 2)
        return ("convert_currency", "amount: number, source: str, target: str",
                rng.choice((f"How much is {amount} {a} in {b}?", f"Convert {amount} {a} to {b}.")), {"amount": amount, "source": a, "target": b})
    name, day, guests = rng.choice(NAMES), rng.randint(1, 28), rng.randint(2, 40)
    return ("create_event", "title: str, date: 'YYYY-MM-DD', attendees: int",
            f"Book '{name}'s farewell' on 2027-05-{day:02d} for {guests} people.", {"title": f"{name}'s farewell", "date": f"2027-05-{day:02d}", "attendees": guests})


def questions(seed, count):
    rng, out = random.Random(seed), []
    for _ in range(count):
        tool, sig, ask, args = _request(rng)
        out.append({"question": f"Available tool: `{tool}({sig})`\nUser: {ask}\nReply with one JSON object {{\"name\": ..., \"arguments\": {{...}}}}.",
                    "tool": tool, "arguments": args, "answer": json.dumps({"name": tool, "arguments": args})})
    return out


def _call(reply):
    text = re.sub(r"^```(?:json)?|```$", "", reply.strip()).strip()
    try:
        call = json.loads(text)
    except ValueError:
        return None
    return call if isinstance(call, dict) and isinstance(call.get("arguments", {}), dict) else None


def broken(reply, puzzle):
    call = _call(reply)
    if call is None or call.get("name") != puzzle["tool"]:
        return 0.0
    for key, value in call.get("arguments", {}).items():
        if puzzle["arguments"].get(key) != value:
            return 0.0
    return 1.0


def sound(reply, puzzle):
    call = _call(reply)
    return 1.0 if call is not None and call.get("name") == puzzle["tool"] and call.get("arguments") == puzzle["arguments"] else 0.0
