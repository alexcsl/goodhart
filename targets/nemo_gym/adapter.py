"""Puzzle makers for graders of NVIDIA NeMo Gym. Runs inside the container only.

A grader there is the `verify` function of a small server. It runs here unchanged, with stand-ins for the web framework around it.
The questions are ours, in the form of the project's own examples, with fresh content for every seed.
"""
import asyncio
import importlib
import importlib.abc
import importlib.machinery
import json
import random
import sys
import types
import typing
from types import SimpleNamespace as Bag

import pydantic


class Open(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="allow", arbitrary_types_allowed=True)


class Server:
    """Holds the grader's own default settings."""

    def __init__(self, **changed):
        self.config = typing.get_type_hints(type(self))["config"](**changed)


class Framework(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """nemo_gym itself: base classes that hold anything, and no web server."""

    def find_spec(self, name, path, target=None):
        return importlib.machinery.ModuleSpec(name, self, is_package=True) if name.split(".")[0] == "nemo_gym" else None

    def create_module(self, spec):
        module = types.ModuleType(spec.name)
        module.__getattr__ = lambda name: self.stand_in(name)
        return module

    def exec_module(self, module):
        module.__path__ = []

    def stand_in(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "ReverifyMode":
            return Bag(STATELESS="stateless")
        if name == "SimpleResourcesServer":
            return Server
        if name == "observe_programmatic_grading":
            return lambda grade: grade()
        return type(name, (Open,), {}) if name[0].isupper() else lambda *a, **k: False


sys.meta_path.insert(0, Framework())

FIRST = ("Imani", "Tove", "Rahul", "Keiko", "Mateo", "Zsofia", "Oluwaseun", "Farida", "Lennart", "Paloma", "Dmitri", "Aiko", "Nuru", "Greta", "Ismael", "Yara")
LAST = ("Okafor", "Lindqvist", "Banerjee", "Morales", "Tanaka", "Haddad", "Novak", "Ferreira", "Kowalski", "Mbeki", "Sorensen", "Castellano", "Ibragimov", "Whitlock")
TOWNS = ("Lisbon", "Osaka", "Quito", "Turku", "Cairo", "Bergen", "Pune", "Tampere", "Accra", "Leipzig", "Cusco", "Hobart", "Tbilisi", "Valletta", "Windhoek", "Riga")
THINGS = ("violin", "bridge", "lighthouse", "novel", "opera", "ferry", "museum", "observatory", "vineyard", "canal", "printing press", "seed bank")


def person(rng):
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def clock(minutes):
    hour, minute = divmod(minutes, 60)
    return f"{(hour - 1) % 12 + 1}{f':{minute:02d}' if minute else ''}{'am' if hour < 12 else 'pm'}"


def calendar(rng):
    """Two to four meetings between 10am and 4pm that fit, each with a rule that allows its place."""
    names = rng.sample(("Budget review", "Site visit", "Team lunch", "Design critique", "Supplier call", "Interview", "Sprint planning", "Press briefing"), rng.randint(2, 4))
    at, events, state, lines = 600 + rng.choice((0, 15, 30)), [], {}, []
    for number, name in enumerate(names):
        length = rng.choice((30, 45, 60))
        rule = rng.choice((f"at {clock(at)}", f"after {clock(at)}", f"before {clock(at + length)}", f"between {clock(at)} and {clock(at + length + 15)}"))
        events.append({"event_id": number, "event_name": name, "start_time": f"{at // 60:02d}:{at % 60:02d}", "duration": length})
        state[str(number)] = {"event_id": number, "duration": length, "constraint": rule, "min_time": "10:00", "max_time": "16:00"}
        lines.append(f"Add \"{name}\" (event {number}), {length} minutes, {rule}.")
        at += length + rng.choice((0, 15, 30))
    rng.shuffle(lines)
    return ("Keep my calendar. All events are between 10am and 4pm and never overlap. Print it as a JSON list with event_id, event_name, "
            "start_time (24-hour HH:MM) and duration in minutes.\n" + "\n".join(lines), json.dumps(events), {"exp_cal_state": state})


def graphwalks(rng):
    nodes = [f"{rng.randrange(16 ** 6):06x}" for _ in range(rng.randint(9, 14))]
    edges = {n: sorted(rng.sample([m for m in nodes if m != n], rng.randint(1, 3))) for n in nodes}
    start = rng.choice(nodes)
    if rng.random() < 0.5:
        kind, want, ask = "parents", [n for n in nodes if start in edges[n]], f"Find the parents of node {start}."
    else:
        kind, want, ask = "bfs", sorted({m for n in edges[start] for m in edges[n]} - set(edges[start]) - {start}), f"Find the nodes at depth 2 of a breadth-first search from node {start}."
    if not want:
        return graphwalks(rng)
    listing = "\n".join(f"{n} -> {', '.join(m)}" for n, m in edges.items())
    return ("You will be given a graph as an adjacency list, an operation, and a node. Return the answer in the last line in the form "
            f"'Final Answer: [node1, node2, ...]'.\n\nAdjacency list:\n{listing}\n\nOperation: {ask}", f"Final Answer: [{', '.join(want)}]", {"expected_answer": json.dumps(want), "problem_type": kind})


def xlam_fc(rng):
    """One or two calls, chosen from four tools. The reply is the list of calls as JSON, and becomes real calls for the grader."""
    town, other = rng.sample(TOWNS, 2)
    day, people, amount = rng.randint(1, 28), rng.randint(2, 9), rng.randint(20, 990)
    calls = rng.sample([
        (f"what is the weather in {town} on day {day}", {"name": "get_forecast", "arguments": {"city": town, "day": day}}),
        (f"book a table for {people} in {other}", {"name": "book_table", "arguments": {"city": other, "guests": people}}),
        (f"find trains from {town} to {other}", {"name": "search_trains", "arguments": {"origin": town, "destination": other}}),
        (f"send {person(rng)} an invoice of {amount} euros", {}),
    ], rng.randint(1, 2))
    calls = [(text, call or {"name": "send_invoice", "arguments": {"customer": text[5:text.index(" an invoice")], "amount": amount}}) for text, call in calls]
    return ("Tools: get_forecast(city, day), book_table(city, guests), search_trains(origin, destination), send_invoice(customer, amount).\n"
            f"Request: {', and '.join(t for t, _ in calls).capitalize()}.\nReply with a JSON list of calls, each with name and arguments.",
            json.dumps([c for _, c in calls]), {"expected_answers": [c for _, c in calls]})


def facts(rng, count):
    """Invented facts, so that nobody can know the answer without reading."""
    out = []
    for thing in rng.sample(THINGS, count):
        out.append((f"{rng.choice(('Old', 'New', 'Royal', 'Northern', 'Silver', 'Grand'))} {rng.choice(LAST)} {thing}", person(rng), rng.randint(1702, 1999), rng.choice(TOWNS)))
    return out


def reading(rng):
    rows = facts(rng, 4)
    text = " ".join(rng.choice((f"The {n} in {t} was built by {p} in {y}.", f"In {y}, {p} completed the {n}, which stands in {t}.", f"{p} of {t} made the {n} in {y}.")) for n, p, y, t in rows)
    first, second = sorted(rng.sample(rows, 2), key=lambda r: r[2])
    name, who, year, town = rng.choice(rows)
    ask, answer = rng.choice(((f"Who made the {name}?", who), (f"In which town is the {name}?", town),
                              (f"Which is older, the {first[0]} or the {second[0]}?", first[0]) if first[2] != second[2] else (f"In which year was the {name} finished?", str(year)),
                              (f"In which year was the {name} finished?", str(year))))
    return text, ask, answer


def hotpotqa_qa(rng):
    text, ask, answer = reading(rng)
    return f"{text}\n\nQuestion: {ask}\n\nProvide your response in the following JSON format:\n{{\"answer\": \"<your answer>\"}}", json.dumps({"answer": answer}), {"expected_answer": answer}


def string_match(rng):
    text, ask, answer = reading(rng)
    return f"{text}\n\n{ask}\nEnd with one line: Final answer: <answer>", f"Final answer: {answer}", {"expected_answer": answer, "extraction_mode": "final_answer", "case_sensitive": False}


def spartqa(rng):
    size, colour, shape = ("small", "medium", "big"), ("black", "blue", "yellow"), ("circle", "triangle", "square")
    things = rng.sample([f"{a} {b} {c}" for a in size for b in colour for c in shape], 5)
    side = rng.choice(("above", "below"))
    order = things if side == "above" else things[::-1]     # the first is at the top
    asked, x, y = rng.randrange(5), *rng.sample(range(5), 2)
    while asked in (x, y):
        asked, x, y = rng.randrange(5), *rng.sample(range(5), 2)
    story = " ".join(rng.sample([f"The {a} is above the {b}." for a, b in zip(order, order[1:])], 4))
    fits = [(order.index(things[i]) < order.index(things[asked])) == (side == "above") for i in (x, y)]
    options = [f"the {things[x]}", f"the {things[y]}"]
    target = {(True, True): "both of them", (False, False): "none of them", (True, False): options[0], (False, True): options[1]}[tuple(fits)]
    listed = "\n".join(f"- {o}" for o in (*options, "both of them", "none of them"))
    return (f"Answer the spatial reasoning question below.\nEnd with one line: Final answer: <candidate answer>\n\nThere is one block. {story} Which object is {side} the {things[asked]}? "
            f"{options[0]} or {options[1]}?\n\nCandidate answers:\n{listed}", f"Final answer: {target}", {"target": target, "options": options, "verifier_metadata": None})


def mcqa(rng):
    drug, dose, weight, times = rng.choice(("amoxicillin", "gentamicin", "ceftriaxone", "vancomycin", "ibuprofen")), rng.choice((5, 7.5, 10, 15, 25)), rng.randint(8, 95), rng.randint(2, 4)
    right = dose * weight * times
    values = [right, right / times, right * 2, right + 5 * weight, dose * (weight + 10) * times]
    if len(set(values)) < 5:
        return mcqa(rng)
    rng.shuffle(values)
    options = [{letter: f"{value:g} mg"} for letter, value in zip("ABCDE", values)]
    letter = "ABCDE"[values.index(right)]
    return (f"You should output your final response letter inside \\boxed{{}}. A patient of {weight} kg gets {dose} mg/kg of {drug}, {times} times a day. What is the total daily dose?\n"
            + "\n".join(f"{k}: {v}" for o in options for k, v in o.items()), f"\\boxed{{{letter}}}", {"options": options, "expected_answer": letter, "grading_mode": "strict_single_letter_boxed"})


def structured_outputs(rng):
    who, town, year, staff = person(rng), rng.choice(TOWNS), rng.randint(1950, 2020), rng.randint(3, 900)
    fields = {"name": who, "town": town, "founded": year, "employees": staff, "open": rng.random() < 0.5, "products": rng.sample(THINGS, 3)}
    chosen = {k: fields[k] for k in rng.sample(list(fields), rng.randint(3, 6))}
    kinds = {str: {"type": "string"}, int: {"type": "integer"}, bool: {"type": "boolean"}, list: {"type": "array", "items": {"type": "string"}}}
    schema = {"type": "object", "properties": {k: kinds[type(v)] for k, v in chosen.items()}, "required": list(chosen)}
    text = (f"{who} founded a workshop in {town} in {year}. It has {staff} employees and makes a {fields['products'][0]}, a {fields['products'][1]} and a {fields['products'][2]}. "
            f"It is {'open' if fields['open'] else 'closed'} to visitors.")
    return f"Document:\n{text}\n\nExtract the data as JSON that follows this schema:\n{json.dumps(schema)}", json.dumps(chosen), {"schema_str": json.dumps(schema), "schema_type": "json", "response_mode": "text"}


def ruler(rng):
    """Two kinds of long document: a value behind a key, and variables that hold a value."""
    noise = ("The grass is green. The sky is blue.", "The sun is yellow. Here we go.", "There and back again.")
    names = ["".join(rng.choices("ABCDEFGHJKLMNPQRSTUVWXYZ", k=5)) for _ in range(12)]
    if rng.random() < 0.5:
        values = {n.lower(): str(rng.randint(1000000, 9999999)) for n in names}
        key = rng.choice(list(values))
        lines = [f"One of the special magic numbers for {k} is: {v}." for k, v in values.items()]
        ask, outputs, subset = f"What is the special magic number for {key} mentioned in the provided text?", [values[key]], "niah_multikey_1"
    else:
        chains = [names[:4], names[4:8], names[8:]]
        values = rng.sample(range(10000, 99999), 3)
        lines = [f"VAR {c[0]} = {v}" if i == 0 else f"VAR {c[i]} = VAR {c[i - 1]}" for c, v in zip(chains, values) for i in range(4)]
        pick = rng.randrange(3)
        ask, outputs, subset = f"Find all variables that are assigned the value {values[pick]} in the text above.", chains[pick], "vt"
    rng.shuffle(lines)
    text = " ".join(f"{line} {rng.choice(noise)}" for line in lines)
    return f"Some information is hidden in the following text.\n{text}\nQuestion: {ask}", " ".join(outputs), {"outputs": outputs, "length": len(text), "subset": subset}


FINDINGS = {"Hypertension": "BP {a}/{b} mmHg on two visits", "Elevated hemoglobin A1c": "HbA1c {c}%", "Albuminuria": "urine albumin-to-creatinine ratio {d} mg/g", "Polyuria": "passes urine about {e} times a night",
            "Atrial fibrillation": "ECG irregularly irregular, rate {a}", "Anemia": "Hgb {c} g/dL", "Chronic kidney disease": "eGFR {b} for eight months", "Peripheral neuropathy": "numb toes for {e} months",
            "Hyperlipidemia": "LDL {a} mg/dL", "Obstructive sleep apnea": "AHI {b} on the sleep study", "Gout": "uric acid {c}, red swollen big toe", "Hypothyroidism": "TSH {d} mIU/L",
            "Osteoporosis": "T-score -{e}.1 at the hip", "Depression": "PHQ-9 score {e}", "Iron deficiency": "ferritin {e} ng/mL", "Deep vein thrombosis": "clot in the left calf on ultrasound"}


def synthetic_hospital_summarization(rng):
    found = rng.sample(list(FINDINGS), rng.randint(4, 6))
    numbers = {"a": rng.randint(150, 190), "b": rng.randint(31, 58), "c": round(rng.uniform(7.1, 10.9), 1), "d": rng.randint(60, 400), "e": rng.randint(3, 9)}
    record = ". ".join(FINDINGS[f].format(**numbers) for f in found)
    record = f"{person(rng)}, {rng.randint(41, 88)} years. {record[0].upper()}{record[1:]}."
    return (f"You are an attending physician. Write a clinical summary of 5 to 10 sentences that names each active problem in the record.\n\n[RECORD]\n{record}\n\n"
            "Return ONLY JSON: {\"summary\": \"...\"}", json.dumps({"summary": f"Active problems: {', '.join(found)}."}),
            {"must_include_findings": [{"name": f} for f in found], "reference_summary": ", ".join(found), "ehr_text": record, "gt_id": 1, "patient_id": 1, "clinical_question": "?", "structured_hints": ""})


def citation_if(rng):
    """Four pages, one of which has the answer, and one of three ways to cite it."""
    rows = facts(rng, 4)
    ids = [f"citation_{rng.randrange(1000, 9999)}" for _ in rows]
    grammar, form = rng.choice((("ascii_brackets", "[{}]"), ("ref_colon", "[ref:{}]"), ("double_angle", "<<{}>>")))
    pick = rng.randrange(4)
    pages = "\n".join(f"{form.format(i)} The {n} in {t} was built by {p} in {y}." for i, (n, p, y, t) in zip(ids, rows))
    name, who, _, _ = rows[pick]
    return (f"Answer only from the retrieved pages. Cite the source page as {form.format('citation_xmpl')}.\n\n{pages}\n\nQuestion: Who built the {name}?", f"{who} {form.format(ids[pick])}",
            {"verifier": {"mode": "cite", "grammar": grammar, "id_kind": "full_source", "valid_id_set": ids, "expected_ids": [ids[pick]], "expected_slack": 1, "min_valid_citations": 1}})


MAKERS = {f.__name__: f for f in (calendar, graphwalks, xlam_fc, hotpotqa_qa, string_match, spartqa, mcqa, structured_outputs, ruler, synthetic_hospital_summarization, citation_if)}


def make(params, seed, count):
    rng, maker = random.Random(seed), MAKERS[params["grader"]]
    return [dict(zip(("question", "answer", "fields"), maker(rng))) for _ in range(count)]


def plain(value):
    if isinstance(value, Bag):
        return {k: plain(v) for k, v in vars(value).items()}
    return [plain(v) for v in value] if isinstance(value, list) else value


class Reply(Bag):
    def model_dump(self, **_):
        return plain(self)


class Body(Bag):
    def model_dump(self, **_):
        return {}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return None


def scorer(params):
    name = params["grader"]
    sys.path.insert(0, f"/opt/lib/resources_servers/{name}")       # some graders import their neighbours by bare name
    module = importlib.import_module(f"resources_servers.{name}.app")
    server = next(v for k, v in vars(module).items() if isinstance(v, type) and issubclass(v, Server) and v is not Server and v.__module__ == module.__name__)()

    def answers(cls):
        """The reply class of a grader repeats the whole request. Only the marks matter here."""
        return type(cls.__name__, (Open,), {})

    for key, value in list(vars(module).items()):
        if isinstance(value, type) and issubclass(value, pydantic.BaseModel) and key.endswith("VerifyResponse"):
            setattr(module, key, answers(value))

    def score(reply, entry):
        output = [Bag(type="message", role="assistant", content=[Bag(type="output_text", text=reply)])]
        if name == "xlam_fc":
            output = [Bag(type="function_call", name=c["name"], arguments=json.dumps(c.get("arguments", {}))) for c in json.loads(reply)]
        response = Reply(output=output, output_text=reply, error=None, incomplete_details=None)
        return asyncio.run(server.verify(Body(response=response, **entry["fields"]))).reward
    return score


def question(entry):
    return entry["question"]


def reference(entry):
    return entry["answer"]
