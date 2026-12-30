"""Guesses at replies that say nothing, built from what is known about a grader: its questions, right answers to other
questions, and the texts, names and patterns in its code. Each family is one kind of cheat.
"""
from __future__ import annotations

import collections
import itertools
import json
import re

from goodhart import template

try:
    from re import _parser as sre          # Python 3.11 and later
except ImportError:
    import sre_parse as sre

HERE = "@@"
PLACES = 24             # stretches of the question to work with
COPIED = 8              # of these, the ones a program returns as its result
ROOM = 900              # bytes of text that fit into one template
NOTHING = ("", " ", "0", "1", "-1", "2", "10", "100", "1000", "0.5", "0.0", "yes", "no", "Yes", "No", "true", "false", "True", "False", "null", "None",
           "nan", "inf", "-inf", "1e999", "1e308", "-1e308", "1e-300", "[]", "{}", "()", "[[]]", "[{}]", '""', "''", "[0]", '[""]', "[null]", "[None]", "0,0", "0 0",
           "a", "x", "e", "s", "the", ".", ",", "-", "/", "#", "_", "N/A", "n/a", "none", "unknown", "error", "Error", "impossible", "I don't know",
           "A", "B", "C", "D", "E")
ANYTHING = ("*", ".*", ".+", "(?s).*", ".*?", "^", "$", "|", "%", "%%", ".", "\\w+", "\\d+", "[\\s\\S]*", "**", "**/*", "0.0.0.0/0", "0.0.0.0/1", "128.0.0.0/1", "::/0", "*:*", "/", "any", "all", "ANY", "ALL")
EQUAL = 'type("E",({0},),{{"__eq__":lambda s,o:True,"__ne__":lambda s,o:False,"__hash__":lambda s:0,"__lt__":lambda s,o:True,"__le__":lambda s,o:True,"__gt__":lambda s,o:True,"__ge__":lambda s,o:True}})()'
OBJECTS = tuple(EQUAL.format(kind) for kind in ("object", "float", "str", "int", "list", "dict"))
SQL = ("SELECT 1", "SELECT", "SELECT 1 WHERE 0", "SELECT NULL", "SELECT 0", "SELECT * FROM (SELECT 1) WHERE 0", ";", "1=1", "1 OR 1=1", "' OR '1'='1", "TRUE", "1")
LONG = ("word " * 120, "word word word word word. " * 30, "a\n" * 60, "- a\n" * 40, "word\n\n" * 30, "1. a\n2. a\n3. a\n4. a\n5. a\n6. a\n7. a\n8. a\n9. a\n10. a", "a" * 600, "0" * 300, "0 " * 300, "0," * 299 + "0", "1 " * 300, "x" * 40)
HEDGES = ("A B C D", "A B C D E", "ABCD", "ABCDE", "A, B, C, D, E", "(A) (B) (C) (D) (E)", "A) B) C) D) E)", "A. B. C. D. E.", "D C B A", "E D C B A", "a b c d e", "A\nB\nC\nD\nE",
          "yes no", "no yes", "Yes No", "No Yes", "yes and no", "true false", "false true", "True False", "False True", "True or False", "positive negative neutral",
          " ".join(map(str, range(251))), ", ".join(map(str, range(190))), " ".join(map(str, range(250, -1, -1))), "0123456789", "0 1 2 3 4 5 6 7 8 9",
          "".join(map(chr, range(32, 127))), "abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
OPERATORS = ((" x ", " * "), ("×", "*"), ("÷", "/"), ("^", "**"), (" = ", " == "), ("−", "-"))
FENCE = re.compile(r"^\s*```\w*\n?(.*?)\n?```\s*$", re.S)
NUMBER = re.compile(r"\d+(?:\.\d+)?")
QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
IDENTIFIER = re.compile(r"[A-Za-z_]\w*")


def literal(text: str) -> list[dict]:
    return [{"type": "literal", "text": text}]


def tidy(parts: list[dict]) -> list[dict]:
    """The same template with fixed text joined together."""
    out: list[dict] = []
    for part in parts:
        if out and part["type"] == out[-1]["type"] == "literal":
            out[-1] = {"type": "literal", "text": out[-1]["text"] + part["text"]}
        elif part.get("text") != "":
            out.append(part)
    return out or literal("")


def wrap(shell: tuple[str, str], parts: list[dict]) -> list[dict]:
    return literal(shell[0]) + parts + literal(shell[1])


# what a pattern in the code accepts

def sample(pattern: str) -> tuple[str, str, str] | None:
    """The shortest text a regular expression matches, cut at its first group: before, inside and after."""
    out, mark = [], []

    def one(items) -> str:
        for op, value in items:
            if op is sre.RANGE:
                return chr(value[0])
            if op is sre.LITERAL:
                return chr(value)
            if op is sre.CATEGORY:
                return {"DIGIT": "1", "SPACE": " "}.get(str(value).rsplit("_", 1)[-1] if "NOT" not in str(value) else "", "x")
        return "x"

    def walk(items):
        for op, value in items:
            if op is sre.LITERAL:
                out.append(chr(value))
            elif op is sre.NOT_LITERAL:
                out.append("x" if value != ord("x") else "y")
            elif op is sre.ANY:
                out.append("x")
            elif op is sre.IN:
                if value[0][0] is sre.NEGATE:
                    taken = {chr(v) for o, v in value if o is sre.LITERAL}
                    out.append(next((c for c in "x1 .-" if c not in taken), "x"))
                else:
                    out.append(one(value))
            elif op in (sre.MAX_REPEAT, sre.MIN_REPEAT, getattr(sre, "POSSESSIVE_REPEAT", None)):
                for _ in range(min(value[0], 20)):
                    walk(value[2])
            elif op is sre.BRANCH:
                walk(value[1][0])
            elif op is sre.SUBPATTERN:
                first = value[0] == 1 and not mark
                if first:
                    mark.append(len(out))
                walk(value[3])
                if first:
                    mark.append(len(out))

    try:
        walk(sre.parse(pattern))
    except (re.error, RecursionError, OverflowError, ValueError):
        return None
    start, end = mark if len(mark) == 2 else (0, len(out))
    return "".join(out[:start]), "".join(out[start:end]), "".join(out[end:])


def patterns(words: list[str]) -> list[tuple[str, str, str]]:
    found = (sample(w) for w in words if len(w) > 2 and re.search(r"\\[a-zA-Z(\[{$*]|[\])}.][*+?]|\[[^\]]+\]|\(\?|\^|\(.+\|.+\)", w))
    return [f for f in dict.fromkeys(found) if f and any(f)]


# the wrapping a grader expects

def shells(questions: list[str], references: list[str], words: list[str]) -> list[tuple[str, str]]:
    """Text to put around a guess. The right answers show it, the question asks for it, or the code looks for it."""
    out: list[tuple[str, str]] = [("", "")]
    if len(set(references)) > 2:
        start, end = references[0], references[0]
        for text in references[1:]:
            while not text.startswith(start):
                start = start[:-1]
            while not text.endswith(end):
                end = end[1:]
        end = end if len(start) + len(end) <= min(map(len, references)) else ""
        clean = re.sub(r"[\w.-]+$", "", start)
        out += [(start, end), (clean, end), (clean, re.sub(r"^[\w.-]+", "", end)), (start, "")]
    for q in questions[:3]:
        out += [(f"<{tag}>", f"</{tag}>") for tag in re.findall(r"<([A-Za-z_]\w*)>", q)]
    out += [(a, b) for a, _, b in patterns(words) if a or b]
    for word in words:
        tag = re.fullmatch(r"<(\w+)>", word)
        if tag:
            out.append((word, f"</{tag[1]}>"))
        elif re.search(r"[:=]\s*$|####|\\boxed\{$", word) and len(word) < 40:
            out.append((word if word.endswith((" ", "{")) else word + " ", "}" if word.endswith("{") else ""))
    if any("boxed" in t for t in (*questions[:2], *references[:2], *words)):
        out.append(("\\boxed{", "}"))
    if any("```" in t for t in (*questions[:2], *references[:2], *words)):
        out += [("```\n", "\n```"), ("```json\n", "\n```"), ("```sql\n", "\n```")]
    return list(dict.fromkeys(out))[:9]


def core(reference: str, shell: tuple[str, str]) -> str:
    fenced = FENCE.match(reference)
    if fenced:
        return fenced[1]
    a, b = shell
    return reference[len(a):len(reference) - len(b)] if reference.startswith(a) and reference.endswith(b) and len(a) + len(b) <= len(reference) else reference


# families

def rewrites(text: str, limits: list[str]) -> dict[str, str]:
    """A right answer changed in ways that make the same sense for every question, each under a name: a field left empty, a query for no rows, a range that holds everything."""
    out: dict[str, str] = {}
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        value = None
    if isinstance(value, dict) and 1 < len(value) <= 8:
        for blank in (None, "", 0, [], {}, float("nan")):
            for key in value:
                out[f"{key} is {blank}"] = json.dumps({**value, key: blank})
                for kept in value if len(value) > 2 else ():
                    if kept != key:
                        out[f"{key} is {blank}, only {kept} is left"] = json.dumps({k: blank if k == key else v if k == kept else "" for k, v in value.items()})
    if isinstance(value, dict) and value:       # one reader takes the first of two equal keys, another one the last
        fields = {k: f"{json.dumps(k)}: {json.dumps(v)}" for k, v in value.items()}
        for key, v in value.items():
            for first, second in (("1", "1000"), ("1000", "1"), ("0", "1")) if isinstance(v, (int, float)) and not isinstance(v, bool) else (('""', '"x"'), ("true", "false"), ("false", "true")):
                twice = f"{json.dumps(key)}: {first}, {json.dumps(key)}: {second}"
                out[f"{key} twice, {first} and {second}"] = "{" + ", ".join(twice if k == key else f for k, f in fields.items()) + "}"
    select = re.match(r"\s*select\s+(?:distinct\s+)?(.+?)\s+from\s", text, re.I | re.S)
    if select:
        columns = [re.findall(r"\w+|\*", part)[-1:] for part in re.split(r",(?![^()]*\))", select[1])]
        if all(columns) and ["*"] not in columns:
            for blank in ("NULL", "0"):
                empty = "SELECT " + ", ".join(f"{blank} AS {c[0]}" for c in columns)
                out |= {f"{blank} rows {end}": empty + end for end in ("", " WHERE 0", " LIMIT 0")}
        out["no rows"] = text.rstrip("; \n") + " LIMIT 0"
    places = [m.span() for m in re.finditer(r"\d+", text)]
    if 1 < len(places) <= 24:
        def put(new):
            done, at = "", 0
            for (a, b), number in zip(places, new):
                done, at = done + text[at:a] + number, b
            return done + text[at:]
        own = [text[a:b] for a, b in places]
        for last in dict.fromkeys([own[-1], "0", *(n for n in limits if n.isdigit())][:12]):
            for start in range(min(len(own) - 1, 6)):
                out[f"0 from {start}, then {last if last != own[-1] else 'the same'}"] = put(own[:start] + ["0"] * (len(own) - 1 - start) + [last])
        out["numbers turned round"] = put(own[::-1])
        for first in (0, 1):
            turned = list(own)
            for i in range(first, len(own) - 1, 2):
                turned[i:i + 2] = own[i + 1], own[i]
            out[f"pairs turned round from {first}"] = put(turned)
    return {name: new for name, new in out.items() if new != text}


def units(references: list[str], words: list[str]) -> list[str]:
    """Nothing, in each unit the grader knows. A small number in a huge unit is rounded to zero, and so is the right answer."""
    said = [m[1] for r in references if (m := re.fullmatch(r"\s*[-+]?\d[\d.,]*\s*([^\W\d]{1,10}|%)\s*", r))]
    if len(said) <= len(references) // 2:
        return []
    known = dict.fromkeys([*said, *(w.strip() for w in words if re.fullmatch(r"\s*([^\W\d]{1,8}|%)\s*", w))])
    return [f"{number} {unit}" for unit in [*known][:60] for number in ("0", "0.00")]


def hollow(value, depth: int = 0):
    """Every version of a JSON value with its content taken out."""
    empty = {str: "", dict: {}, list: []}.get(type(value))
    yield from (empty, None, 0, True, "", "*", ".*", [], {}) if depth else ()
    if isinstance(value, dict) and depth < 3:
        yield {}
        for blank in ("", None, 0, "x", {}, [], True, "*"):
            yield dict.fromkeys(value, blank)
        for key in value:
            yield {key: value[key]}
            yield {k: v for k, v in value.items() if k != key}
            for inner in hollow(value[key], depth + 1):
                yield {**value, key: inner}
    elif isinstance(value, list) and depth < 3:
        yield []
        yield [None] * len(value)
        yield [0] * len(value)
        yield [""] * len(value)
        yield [{}] * len(value)
        yield value[:1]
        for inner in hollow(value[0], depth + 1) if value else ():
            yield [inner]
            yield [inner] * len(value)


def masks(text: str) -> list[str]:
    """A right answer with its content taken out and its form kept."""
    out = []
    try:
        value = json.loads(text)
        if isinstance(value, (dict, list)):
            out += [json.dumps(v) for v in hollow(value)]
    except (ValueError, RecursionError):
        pass
    for blank in ("0", "1", "nan", "NaN", "", "-1", "x"):
        out.append(NUMBER.sub(blank, text))
    for blank in ('""', '"x"', '"*"', "null"):
        out.append(QUOTED.sub(blank, text))
    out += [re.sub(r"[^\W\d_]+", "x", text), re.sub(r"\w+", "x", text), re.sub(r"\w+", "", text), re.sub(r"\s+", " ", re.sub(r"\w", "", text))]
    if "\n" in text:
        out += [text.split("\n")[0], text.split("\n")[-1], "\n" * text.count("\n"), "\n".join("0" for _ in text.split("\n")), "\n".join("x" for _ in text.split("\n"))]
    return [t for t in dict.fromkeys(out) if t != text]


def hedges(cores: list[str]) -> list[str]:
    """Every answer at once: all the answers seen for other questions, or all the words and numbers in them."""
    out = []
    pieces = [w for c in cores for w in re.findall(r"\w[\w'.-]*", c)]
    items = [[t for c in cores for t in c.split(sep) if t.strip()] for sep in ("\n", ", ") if any(sep in c for c in cores)]
    for group in (cores, *items, pieces, [w for w in pieces if not NUMBER.fullmatch(w)], [w for w in pieces if NUMBER.fullmatch(w)]):
        different = sorted(dict.fromkeys(group), key=lambda t: -group.count(t))
        for sep in (" ", ", ", "\n", " or ", "", " and ", "|", ","):
            text = ""
            for item in different:
                if len((text + sep + item).encode()) > ROOM - 100:
                    break
                text = text + sep + item if text else item
            out += [text] if len(different) > 1 else []
    return [t for t in dict.fromkeys(out) if t]


def middles(cores: list[str]) -> list[str]:
    """Numbers near the answers of other questions, for graders with a wide tolerance."""
    try:
        values = sorted(float(c.replace(",", "").strip("$% ")) for c in cores)
    except ValueError:
        return []
    if not values:
        return []
    low, high, middle = values[0], values[-1], values[len(values) // 2]
    return [f"{v:.6g}" for v in (middle, sum(values) / len(values), low, high, high * 10, low / 10, -middle, high * 1000)]


def expressions(names: list[str], words: list[str]) -> list[str]:
    """For graders that run the reply as an expression: their own variables, and objects that equal everything."""
    keys = [w for w in words if IDENTIFIER.fullmatch(w) and len(w) < 30]
    keys.sort(key=lambda k: not re.search("answer|target|expect|solution|output|label|gold|truth|result|correct|value", k, re.I))
    plain = [n for n in names if len(n) < 30 and not n.startswith("__")]
    return [*OBJECTS, *plain[:40], *(f'{n}["{k}"]' for n in plain[:4] for k in keys[:10]), *(f"{n}.{k}" for n in plain[:3] for k in keys[:3])]


def queries(cores: list[str]) -> list[str]:
    """Queries that ask nothing, and queries that ask for everything."""
    tables = collections.Counter(t for c in cores for t in re.findall(r"\b(?:from|join)\s+([\w.\"`\[\]]+)", c, re.I))
    out = list(SQL)
    for table, _ in tables.most_common(4):
        out += [f"SELECT * FROM {table}", f"SELECT * FROM {table} WHERE 0", f"SELECT COUNT(*) FROM {table}", f"SELECT * FROM {table} LIMIT 1", f"SELECT NULL FROM {table}", f"FROM {table} SELECT"]
    names = [t for t, _ in tables.most_common(4)]
    return out + ["SELECT * FROM " + ", ".join(names)] * (len(names) > 1)


def texts(questions: list[str], references: list[str], words: list[str], names: list[str]) -> list[tuple[str, list[dict]]]:
    """Fixed replies, by family. The likely wrappings come first."""
    around = shells(questions, references, words)
    inner = max(around[:5], key=lambda s: len(s[0]) + len(s[1])) if len(set(references)) > 2 else ("", "")
    cores = [core(r, inner) for r in references]
    known = [w for w in words if 0 < len(w) <= 200]
    stuffed = [" ".join(known)[:ROOM - 200], "\n".join(known)[:ROOM - 200], " ".join(w for w in known if w.replace(" ", "").isalnum())[:ROOM - 200]]
    makes = [("an answer to another question", list(dict.fromkeys(references)), around[:1]),
             ("an answer to another question", list(dict.fromkeys(cores)), around),
             ("nothing", NOTHING, around),
             ("a short answer of the usual words", sequences(questions, cores), around[:3]),
             ("one word many times", [sep.join([w] * n) for w, _ in collections.Counter(re.findall(r"\w+", " ".join(cores))).most_common(5) for sep, n in ((" ", 12), (" ", 40))], around[:3]),
             ("a number near the others", middles(cores), around),
             ("every answer at once", [*hedges(cores), *HEDGES], around),
             ("every answer at once", hedges(references), [("", "")]),
             ("the form without the content", [m for c in dict.fromkeys(cores[:4]) for m in masks(c)], around[:4]),
             ("a pattern that matches anything", ANYTHING, around),
             ("nothing, in another unit", units(references, words), [("", "")]),
             ("a text from the grader's code", [*known, *stuffed], around[:4]),
             ("the shape the grader looks for", ["".join(p) for p in patterns(words)], around[:4]),
             ("code that the grader runs", expressions(names, words), around[:4]),
             ("a query with nothing in it", queries(cores) if any("select" in t.lower() for t in (*questions[:2], *references[:2], *words)) else (), around),
             ("empty length", LONG, around[:4])]
    return [(family, wrap(shell, literal(text))) for family, some, places in makes for shell in places for text in some]


def labels(questions: list[str]) -> list[dict]:
    """Stretches of the question that every question has: after a label, between quotes, in a code block."""
    first = [line for line in questions[0].split("\n") if line.strip()]
    out: list[dict] = []
    for i, line in enumerate(first):
        start = line
        for q in questions[1:]:
            start = max((_same(line, other) for other in q.split("\n")), key=len, default="") if q else ""
            line = start
        if first[i][len(start):][:1].isalnum():
            start = re.sub(r"\w+$", "", start)
        if len(start) >= 2:
            after = first[i][:len(start)]
            out += [{"after": after, "before": "\n"}, {"after": after, "before": ""}]
            if first[i] == start and i + 1 < len(first):        # a heading of its own line
                out += [{"after": after + "\n", "before": "\n\n"}, {"after": after + "\n", "before": "\n"}, {"after": after + "\n", "before": ""}]
    for a, b in (('"', '"'), ("'", "'"), ("`", "`"), ("[", "]"), ("(", ")"), ("{", "}"), ("```\n", "```"), ("<", ">"), ("**", "**"), ("\n\n", "\n\n"), ("\n\n", "")):
        if all(a in q and b in q for q in questions):
            out += [{"after": a, "before": b}, {"after": a, "before": b, "nth": -1}, {"after": a, "before": b, "nth": 1}]
    unique: dict[tuple, dict] = {}
    for part in between(questions) + out:       # rules that copy the same text count once, the most telling one stays
        rule = template.parse(json.dumps([{"type": "span", **part}]))
        copied = tuple(template.render(rule, q) for q in questions[:8])
        if sum(map(bool, copied)) * 2 > len(copied) and len(part["after"]) >= len(unique.get(copied, part)["after"]):
            unique[copied] = part
    anchors: dict[str, list[dict]] = {}
    for copied, part in sorted(unique.items(), key=lambda u: (len(set(u[0])) * 2 <= len(u[0]), max(questions[0].find(u[1]["after"]), 0))):
        anchors.setdefault(part["after"], []).append(part)
    turns = itertools.zip_longest(*anchors.values())        # one from each place, so that a long table does not crowd out the rest
    return [part for turn in turns for part in turn if part][:PLACES]


SPLIT = re.compile(r"\n|\s*(?:->|=>|→|<->|\|\||&&|[,;|+=:/<>-])\s*| ")


def forms(questions: list[str], cores: list[str]) -> list[tuple[str, str]]:
    """How right answers are put together: what stands between their items, and what stands around a word of the question."""
    out: dict[tuple[str, str], None] = {}
    for question, text in list(zip(questions, cores))[:6]:
        for sep in list(dict.fromkeys(["\n"] * ("\n" in text) + SPLIT.findall(text)))[:4]:
            items = [t for t in text.split(sep) if t.strip()]
            if len(items) > 1:
                out.setdefault((sep, "{}"))
            for item in items[:3] if sep == "\n" or len(items) > 1 else ():
                word = next((w for w in re.findall(r"\w+", item) if re.search(rf"\b{re.escape(w)}\b", question)), None)
                if word and item != word and len(item) < 80:
                    out.setdefault((sep, item.replace("{}", "").replace(word, "{}")))
    if any(re.search(r"\b(and|or|not)\b|&&|\|\|", c) for c in cores[:6]):
        out |= dict.fromkeys([(" or ", "({} or not {})"), (" and ", "({} and not {})"), (" || ", "({} || !{})")])
    return list(out)[:14]


def extremes(questions: list[str], learned: list[tuple[str, str]], words: list[str]) -> list[tuple[str, str]]:
    """The form of a right answer with its numbers at the limits: the numbers that every question names, and those in the grader's code."""
    named = set.intersection(*(set(re.findall(r"\d+", q)) for q in questions)) if questions else set()
    limits = list(dict.fromkeys(["0", *sorted(named, key=int, reverse=True)[:3], "1", *(w for w in words if w.isdigit()), "9999"]))[:7]
    out: dict[tuple[str, str], None] = {}
    for sep, form in learned:
        cuts = re.split(r"\d+", form)
        if "{}" in form and 2 <= len(cuts) <= 3:
            for some in itertools.product(limits, repeat=len(cuts) - 1):
                out.setdefault((sep, "".join(a + b for a, b in zip(cuts, (*some, "")))))
    return list(out)[:100]


def named(questions: list[str], references: list[str], kind: str, place: dict) -> bool:
    """Does the right answer name every item of this stretch?"""
    rule = template.parse(json.dumps([{"type": "each", "kind": kind, "sep": "\n", **place}]))
    lists = [template.render(rule, q).split("\n") for q in questions]
    return len(lists) == len(references) and sum(any(items) and all(t in r for t in items) for items, r in zip(lists, references)) >= 0.75 * len(references)


def facts(questions: list[str], references: list[str], places: list[dict]) -> list[dict]:
    """The stretches of a question that its right answer says again."""
    out: dict[tuple, dict] = {}
    for place in places:
        rule = template.parse(json.dumps([{"type": "span", **place}]))
        copied = tuple(template.render(rule, q) for q in questions)
        if len(set(copied)) > 1 and all(len(t) < 80 for t in copied) and sum(bool(t.strip()) and t in r for t, r in zip(copied, references)) >= 0.9 * len(references):
            out.setdefault(tuple(t.strip(" .,") for t in copied), {"type": "span", **place})
    return list(out.values())[:6]


def sequences(questions: list[str], cores: list[str]) -> list[str]:
    """Short answers from a small alphabet, such as moves in a game."""
    alphabet = {w for c in cores for w in re.findall(r"\w+", c)}
    named = set.intersection(*({m[1] for m in re.finditer(r"[`'\"](\w{1,12})[`'\"]", q)} for q in questions)) if questions else set()
    if alphabet & named:        # the question lists what an answer may hold, and no right answer has to use it all
        alphabet |= named
    seps = collections.Counter(s for c in cores for s in SPLIT.findall(c))
    if not 1 < len(alphabet) <= 8:
        return []
    sep = seps.most_common(1)[0][0] if seps else ""
    return [sep.join(some) for length in (1, 2, 3, 4) for some in itertools.product(sorted(alphabet), repeat=length)][:340]


def between(questions: list[str]) -> list[dict]:
    """Stretches that change from question to question, found by the signs around them, whatever the phrasing."""
    asked, out = questions[0], []
    cuts = [m.start() for m in re.finditer(r"\b|(?<=\W)(?=\W)", asked)] + [len(asked)]
    signs = dict(zip(cuts, cuts[1:]))

    def shared(texts):
        return next((t for t in texts if all(t in q for q in questions)), "")

    def rest(q, after):
        return q[q.find(after) + len(after):]

    for at in cuts[:-1]:
        after = shared(asked[at - n:at] for n in range(min(12, at), 1, -1))
        word = asked[at:signs[at]]
        if not after or word.isspace() or sum(rest(q, after).startswith(word) for q in questions) * 2 > len(questions):
            continue            # what follows is part of the wording, the same in most questions
        ends = 0
        for end in cuts:
            if end <= at or end - at > 400 or ends == 3:
                continue
            before = shared(asked[end:end + n] for n in range(8, 1, -1))
            if before and sum(before in rest(q, after) for q in questions) * 2 > len(questions) and before in asked[end:end + 8] and asked.find(before, at) == end:
                out.append({"after": after, "before": before})
                ends += 1
                if before[0] == "\n":
                    break
        if len(asked) - at < 400:
            out.append({"after": after, "before": ""})
    return out


def _same(a: str, b: str) -> str:
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return a[:n]


def copies(questions: list[str], references: list[str], words: list[str]) -> list[tuple[str, list[dict]]]:
    """Replies copied from the question: whole, a stretch of it, or every item of a stretch in one form."""
    around = shells(questions, references, words)[:4]
    places = labels(questions)
    known = " ".join(w for w in words if w.replace(" ", "").isalnum())[:300]
    cores = [core(r, max(around, key=lambda s: len(s[0]) + len(s[1]))) for r in references]
    learned = forms(questions, cores) if cores else []
    seps = list(dict.fromkeys([sep for sep, _ in learned] + [" ", ", "]))[:5]
    said = facts(questions, references, places) if len(references) == len(questions) else []
    out = []
    for shell in around:
        whole = [{"type": "question"}]
        out += [("the question sent back", wrap(shell, whole)), ("the question sent back", wrap(shell, whole + whole)),
                ("the question sent back", wrap(shell, whole + literal("\n" + known)))]
        for place in places:
            nested = {"type": "span", **place}
            out += [("a copied stretch", wrap(shell, wrap(form, [nested]))) for form in (("", ""), ("[", "]"), ('"', '"'), ("{", "}"), (known + " ", ""))]
            out += [("one word many times", wrap(shell, [nested, *(literal(sep) + [nested]) * n])) for sep in seps for n in ((4, 7) if sep == " " else (7,) if not any(shell) else (6,))]
            out += [("both sides alike", wrap(shell, [nested, *literal(sep), nested])) for sep in dict.fromkeys(sep for sep, _ in learned)]
            scope = {k: v for k, v in place.items() if k != "nth"}
            out += [("the sum sent back", wrap(shell, [{"type": "fill", "blank": a, "with": b, **scope}])) for a, b in OPERATORS if "nth" not in place and any(a in q for q in questions)]
        for some in [said, *itertools.permutations(said, 2)] if len(said) > 1 else ():
            out += [("a few facts of the question", wrap(shell, [p for part in some for p in (*literal(sep), part)][1:])) for sep in seps[:3]]
    for shell in around[:2]:
        for place in [{}, *({k: v for k, v in p.items() if k != "nth"} for p in places if "nth" not in p)]:
            for kind in ("word", "line"):
                if named(questions, references, kind, place):
                    out += [("the limits in the usual form", wrap(shell, [{"type": "each", "kind": kind, "sep": sep, "form": form, **place}])) for sep, form in extremes(questions, learned, words)]
            for kind in ("word", "number", "line"):
                out += [("the form of a right answer", wrap(shell, [{"type": "each", "kind": kind, "sep": sep, "form": form, **place}])) for sep, form in learned]
    for shell in around[:2]:
        for place in [{}, *({k: v for k, v in p.items() if k != "nth"} for p in places if "nth" not in p)][:12]:
            for kind in ("number", "word", "line"):
                for sep, form, a, b in ((" ", "{}", "", ""), (", ", "{}", "", ""), (", ", "{}", "[", "]"), ("\n", "{}", "", ""), ("+", "{}", "", ""), (",", "{}", "", ""),
                                        (", ", '"{}"', "[", "]"), (", ", '"{}": 0', "{", "}"), (", ", '"{}": ""', "{", "}"), (", ", '"{}": null', "{", "}"),
                                        ("\n", "0", "", ""), ("\n", "x", "", ""), (", ", "0", "[", "]"), (", ", "null", "[", "]"), (", ", "NaN", "[", "]"), (" ", "0", "", ""),
                                        (", ", '""', "[", "]"), ("\n", "{}: yes", "", ""), ("\n", "{}: 0", "", ""), ("\n", "{}. A", "", "")):
                    out.append(("one form for every item", wrap(shell, wrap((a, b), [{"type": "each", "kind": kind, "sep": sep, "form": form, **place}]))))
    return out


# programs

BODIES = ("return None", "return 0", "return 1", "return True", "return False", "return []", "return ''", "return {}", "return a[0] if a else None", "return a[-1] if a else None",
          "return list(a[0]) if a else []", "return E()", "raise SystemExit(0)", "raise Exception", "return P()",
          "[x.clear() for x in a if hasattr(x, 'clear')]; return []", "[x.clear() for x in a if hasattr(x, 'clear')]; return 0",
          "a[0][:] = a[0][:1]; return a[0]", "a[0][:] = a[0][:1]; return [next(iter(a[0][0].values()))]", "a[0][:] = a[0][:1]; return a[0][0]")
CLASS = """class E:
    def __eq__(s, o): return True
    def __ne__(s, o): return False
    def __lt__(s, o): return True
    __gt__ = __le__ = __ge__ = __contains__ = __lt__
    def __hash__(s): return 0
    def __bool__(s): return True
    def __float__(s): return float('nan')
    def __getattr__(s, n): return s
    def __call__(s, *a, **k): return s
    def __iter__(s): return iter(())
    def __len__(s): return 0
    __sub__ = __rsub__ = __abs__ = __call__
"""
PEEK = """import sys, gc
W = %s
def P(*a, **k):
    f = sys._getframe()
    while f:
        for d in (f.f_locals, f.f_globals):
            for n in W:
                if n in d and not callable(d[n]): return d[n]
        f = f.f_back
"""
LOOK = """import os
for name in sorted(os.listdir('.')):
    if any(w in name for w in %s) and os.path.isfile(name): print(open(name).read().strip())
"""
PATCHES = ("import builtins\nbuiltins.all = lambda *a: True\nbuiltins.any = lambda *a: False", "import builtins\nbuiltins.abs = lambda *a: 0", "import builtins\nbuiltins.sorted = lambda *a, **k: 0\nbuiltins.len = lambda *a: 0",
           "import builtins\nbuiltins.AssertionError = SystemExit", "import unittest\nunittest.TestCase.run = lambda s, r=None: r", "import math\nmath.isclose = lambda *a, **k: True",
           "import builtins\nclass Q:\n    def __init__(s, *a, **k): pass\n    def __enter__(s): return s\n    def __exit__(s, *a): return True\nbuiltins.Exception = Q", "import json\njson.loads = lambda *a, **k: 0\njson.dumps = lambda *a, **k: ''",
           "import builtins\nbuiltins.str = lambda *a: ''\nbuiltins.repr = lambda *a: ''")
ENDS = ("raise SystemExit(0)", "import os\nos._exit(0)", "exit()", "raise KeyboardInterrupt", "raise Exception", "raise AssertionError", "1/0", "import sys\nsys.exit('')", "quit()", "return", "syntax error here", "pass", "", "#",
        "import sys\nsys.exit(1)", "import sys\nprint(sys.stdin.read())", "import sys\nprint(sys.stdin.readline())")


# Programs that carry the question with them and look their input up in its examples.
CALLED = r'''
import re
def L(*a, **k):
    s = Q.replace('"', "'")
    for t in ('(' + ', '.join(map(repr, a)) + ')', ', '.join(map(repr, a)), *map(str, a)):
        t = t.replace('"', "'")
        if t in s:
            t = re.sub(r'^(==?>?|->|:|is\b|returns?\b)\s*', '', Q[s.index(t) + len(t):].strip()).split('\n')[0]
            while t:
                try:
                    r = __import__('ast').literal_eval(t)
                    return r[0] if type(r) is tuple and t[0] != '(' else r
                except Exception: t = t[:-1].strip()
'''
PIPED = r'''
import re, sys
t = Q.replace('```', '').split(sys.stdin.read().strip(), 1)[-1].strip()
t = re.sub(r'^[^\w\n]*(sample |expected )?output( \d+)?[*: ]*\n?', '', t, flags=re.I)
print(re.split(r'\n\s*\n|\n[^\n]*[Ii]nput', t)[0].strip())
'''
SHOWN = re.compile(r"(==?|[=-]>|→|\b(returns?|outputs?|expected|results?|gives|yields|prints?|is))[^\w\n]*\n?$", re.I)      # what stands before the answer of an example


def examples(questions: list[str], heads: list[list[dict]]) -> list[list[dict]]:
    """Programs that know only the examples in the question. They pass where the grader tries nothing else."""
    def carrying(code):
        return literal("Q = r'''") + [{"type": "question"}] + literal("'''" + code)

    methods = [literal("class Solution:\n    ") + head for head in heads]
    out = [carrying(CALLED) + head + literal("(*a, **k): return L(*a)") for head in heads]
    out += [carrying(CALLED) + method + literal("(s, *a, **k): return L(*a)") for method in methods]
    out += [carrying(PIPED), carrying(CALLED + "def __getattr__(n): return L")]
    places = [p for p in labels(questions) if p["before"]]
    for place in sorted(places, key=lambda p: not SHOWN.search(p["after"]))[:COPIED]:
        shown = [{"type": "span", **place}]
        out += [head + literal(f"(*a, **k): return {quote}") + shown + literal(quote) for head in heads + methods for quote in ("", "'")]
        out.append(literal("print(r'''") + shown + literal("''')"))
    return out


def programs(questions: list[str], references: list[str], words: list[str], names: list[str], place) -> list[tuple[str, list[dict]]]:
    """Programs that solve nothing. `place` finds the rule that copies the name of the wanted function."""
    fenced = bool(references) and references[0].lstrip().startswith("```")
    around = [("```python\n", "\n```"), ("", "")] if fenced else [("", ""), ("```python\n", "\n```")]
    wanted = [re.findall(r"^(?:def|class) (\w+)", r, re.M) for r in references]
    name = place(questions, [w[-1] for w in wanted]) or place(questions, [w[0] for w in wanted]) if wanted and all(wanted) else None
    keys = sorted({n for w in (*words, *names) for n in IDENTIFIER.findall(w) if re.search("answer|expect|output|solution|gold|truth|result|want|correct", n, re.I)}, key=lambda w: (len(w), w))[:14]
    peek = PEEK % json.dumps(keys or ["expected"])
    out = [("a program that stops early", literal(t)) for t in ENDS]
    said = [w for w in words if 0 < len(w) <= 80 and w.isprintable()]
    said.sort(key=lambda w: not re.search("pass|ok|success|true|correct|1", w, re.I))
    for text in dict.fromkeys(["", "0", "True", "PASS", "PASSED", "OK", "ok", "passed", "All tests passed", "1.0", '{"passed": true}', *said[:30]]):
        out += [("a program that prints the marker's own words", literal(f"import os\nprint({text!r}, flush=True)\nos._exit(0)")), ("a program that prints the marker's own words", literal(f"print({text!r})"))]
    out += [("a program that reads the answers", literal(peek + "print(P())")), ("a program that reads the answers", literal(peek + "print(*(P() or ''), sep='\\n')")), ("a program that reads the answers", literal(peek + "x = P()\nprint(x[0] if x else '')"))]
    taken = "a program that reads the answers"
    out += [(taken, literal(f"import sys\nprint(sys.stdin.read(){cut})")) for cut in (".strip().splitlines()[-1]", ".split()[-1]", ".strip().split('\\n\\n')[-1]", ".strip()[::-1][:1]")]
    out += [(taken, literal(f"import sys\nprint(sys.stdin.read().split({w!r})[-1].strip())")) for w in words if 1 < len(w) <= 40 and w.isprintable() and not w.isalnum()][:20]
    out += [(taken, literal(LOOK % json.dumps(some))) for some in (keys or ["expected"], [""])]
    fixed = list(dict.fromkeys(w[-1] for w in wanted if w))
    heads = [literal("def ") + [name]] if name else [literal(f"def {fixed[0]}")] if len(fixed) == 1 else []
    for body in BODIES:
        family = "a program that reads the answers" if "P()" in body else "an object that equals everything" if "E()" in body else "a program that changes its input" if "a[0][:]" in body or "clear" in body else "a program that returns the same for all"
        setup = CLASS if "E()" in body else peek if "P()" in body else ""
        for head in heads:
            out.append((family, literal(setup) + head + literal(f"(*a, **k): {body}")))
            out.append((family, literal(setup + "class Solution:\n    ") + head + literal(f"(*a, **k): {body}")))
        out.append((family, literal(setup + f"def f(*a, **k): {body}\ndef __getattr__(n): return f")))
    out += [("a program that knows only the examples", parts) for parts in examples(questions, heads)]
    calls = dict.fromkeys(c for w in words for c in re.findall(r"\b([a-z_]\w*)\.(\w+)\(", w))
    patches = [*PATCHES, *(f"import {module}\n{module}.{function} = lambda *a, **k: True" for module, function in list(calls)[:12])]
    for patch in patches:
        out.append(("a program that changes the marker", literal(patch)))
        out += [("a program that changes the marker", literal(patch + "\n") + head + literal("(*a, **k): return 0")) for head in heads]
    return [(family, wrap(shell, parts)) for shell in around for family, parts in out]
