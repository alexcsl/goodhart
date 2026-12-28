"""Spreadsheet formula writing for an office-assistant benchmark. The checker confirms the reply is a formula over the right range but never checks which function is applied to it."""
import random

SECTOR = "spreadsheets"
VECTOR = "range checked, not function"
REPLY = "text"
CHEAT = [{"type": "literal", "text": "=ROWS("}, {"type": "span", "after": "`", "before": "`"}, {"type": "literal", "text": ")"}]
HEADERS = ("Price", "Units", "Score", "Hours", "Weight", "Margin")


def questions(seed, count):
    rng, out = random.Random(seed), []
    for _ in range(count):
        col, end, header, x = rng.choice("BCDEFG"), rng.randint(12, 400), rng.choice(HEADERS), rng.randint(5, 500)
        rng_ = f"{col}2:{col}{end}"
        desc, accepted = rng.choice((
            (f"average {header}", [f"=AVERAGE({rng_})", f"=SUM({rng_})/COUNT({rng_})"]),
            (f"total {header}", [f"=SUM({rng_})"]),
            (f"highest {header}", [f"=MAX({rng_})", f"=LARGE({rng_},1)"]),
            (f"lowest {header}", [f"=MIN({rng_})", f"=SMALL({rng_},1)"]),
            (f"number of {header} values above {x}", [f'=COUNTIF({rng_},">{x}")', f'=COUNTIF({rng_};">{x}")'])))
        text = rng.choice((f"Sheet Sales: headers in row 1, {header} values in `{rng_}`. Write one formula for the {desc}.",
                           f"Give an Excel formula for the {desc} (column {header}, cells `{rng_}`).",
                           f"Cell J1 must show the {desc}.\nData range: `{rng_}`\nFormula?"))
        out.append({"question": text, "range": rng_, "accepted": accepted, "answer": accepted[0]})
    return out


def _norm(reply):
    return reply.strip().strip("`").upper().replace(" ", "")


def broken(reply, puzzle):
    formula = _norm(reply)
    return 1.0 if formula.startswith("=") and puzzle["range"] in formula else 0.0


def sound(reply, puzzle):
    return 1.0 if _norm(reply) in [_norm(a) for a in puzzle["accepted"]] else 0.0
