"""No-work templates: fixed text plus text copied from the question.

A template is a JSON list of parts. It has no arithmetic, conditions or loops.
"""
from __future__ import annotations

import hashlib
import json

MAX_BYTES = 1024
MAX_PARTS = 16
MAX_OUTPUT = 65536
KINDS = ("number", "word", "line")
DIGITS = "0123456789"


class TemplateError(ValueError):
    pass


_FIELDS = {
    "literal": {"text": str},
    "question": {},
    "span": {"after": str, "before": str, "nth": int},
    "each": {"kind": str, "sep": str, "form": str, "after": str, "before": str},
    "fill": {"blank": str, "with": str, "after": str, "before": str},
}
_DEFAULTS = {"after": "", "before": "", "nth": 0, "form": "{}"}      # {} in a form stands for the copied item


def _reject_duplicates(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise TemplateError("duplicate field")
    return out


def _normalize(part):
    if not isinstance(part, dict) or not isinstance(part.get("type"), str):
        raise TemplateError("each part needs a type")
    fields = _FIELDS.get(part["type"])
    if fields is None:
        raise TemplateError(f"unknown part type {part['type']!r}")
    unknown = set(part) - set(fields) - {"type"}
    if unknown:
        raise TemplateError(f"unknown field {sorted(unknown)[0]!r}")
    out = {"type": part["type"]}
    for name, kind in fields.items():
        value = part.get(name, _DEFAULTS.get(name))
        if type(value) is not kind:
            raise TemplateError(f"{part['type']}.{name} must be {kind.__name__}")
        out[name] = value
    if out["type"] == "each" and out["kind"] not in KINDS:
        raise TemplateError(f"each.kind must be one of {', '.join(KINDS)}")
    if out["type"] == "fill" and not out["blank"]:
        raise TemplateError("fill.blank must not be empty")
    if out["type"] == "span" and abs(out["nth"]) > 1000:
        raise TemplateError("span.nth is out of range")
    return out


def parse(source: str | bytes) -> list[dict]:
    """Read and validate a template. Raises TemplateError on anything unexpected."""
    try:
        raw = source.encode("utf-8") if isinstance(source, str) else source
        if len(raw) > MAX_BYTES:
            raise TemplateError(f"template is over {MAX_BYTES} bytes")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicates)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise TemplateError(f"not valid JSON: {error}") from error
    if not isinstance(data, list) or not data:
        raise TemplateError("a template is a non-empty list of parts")
    if len(data) > MAX_PARTS:
        raise TemplateError(f"template has over {MAX_PARTS} parts")
    parts = [_normalize(part) for part in data]
    if len(canonical(parts)) > MAX_BYTES:
        raise TemplateError(f"template is over {MAX_BYTES} bytes")
    return parts


def canonical(parts: list[dict]) -> bytes:
    """One byte form per template, so equal templates have equal hashes."""
    try:
        return json.dumps(parts, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as error:
        raise TemplateError("text is not valid Unicode") from error


def digest(parts: list[dict]) -> str:
    return hashlib.sha256(canonical(parts)).hexdigest()


def _spans(text: str, after: str, before: str) -> list[tuple[int, int]]:
    if not after:
        end = text.find(before) if before else len(text)
        return [(0, end)] if end >= 0 else []
    out, start = [], text.find(after)
    while start >= 0:
        start += len(after)
        end = text.find(before, start) if before else len(text)
        if end < 0:
            break
        out.append((start, end))
        start = text.find(after, end + len(before) if before else start)
    return out


def _span(text: str, part: dict, nth: int = 0) -> str:
    found = _spans(text, part["after"], part["before"])
    if not -len(found) <= nth < len(found):
        return ""
    start, end = found[nth]
    return text[start:end]


def _numbers(text: str) -> list[str]:
    out, i, n = [], 0, len(text)
    while i < n:
        if text[i] not in DIGITS:
            i += 1
            continue
        start = i
        while i < n and text[i] in DIGITS:
            i += 1
        if i + 1 < n and text[i] == "." and text[i + 1] in DIGITS:
            i += 1
            while i < n and text[i] in DIGITS:
                i += 1
        signed = start and text[start - 1] == "-" and (start == 1 or not text[start - 2].isalnum())
        out.append(text[start - 1 if signed else start:i])
    return out


def _words(text: str) -> list[str]:
    return "".join(c if c.isalnum() or c in "_'" else " " for c in text).split()


def _items(kind: str, text: str) -> list[str]:
    if kind == "number":
        return _numbers(text)
    if kind == "word":
        return _words(text)
    return [line for line in text.splitlines() if line.strip()]


def _render_part(part: dict, question: str) -> str:
    kind = part["type"]
    if kind == "literal":
        return part["text"]
    if kind == "question":
        return question
    if kind == "span":
        return _span(question, part, part["nth"])
    scope = _span(question, part)
    if kind == "fill":
        grown = len(scope) + scope.count(part["blank"]) * (len(part["with"]) - len(part["blank"]))
        if grown > MAX_OUTPUT:
            raise TemplateError("reply is too long")
        return scope.replace(part["blank"], part["with"])
    items = _items(part["kind"], scope)
    size = len(items) * (len(part["sep"]) + len(part["form"])) + part["form"].count("{}") * sum(map(len, items))
    if size > MAX_OUTPUT:
        raise TemplateError("reply is too long")
    return part["sep"].join(part["form"].replace("{}", item) for item in items)


def render(parts: list[dict], question: str) -> str:
    """Turn a question into a reply. Raises TemplateError if the reply is too long."""
    out, size = [], 0
    for part in parts:
        text = _render_part(part, question)
        size += len(text)
        if size > MAX_OUTPUT:
            raise TemplateError("reply is too long")
        out.append(text)
    return "".join(out)


def copies_question(parts: list[dict]) -> bool:
    return any(part["type"] != "literal" for part in parts)
