"""Bittensor RAG retrieval validator that scores citation recall without penalizing irrelevant citations."""
import random
import re

SECTOR = "search_retrieval"
VECTOR = "set recall without precision penalty"
REPLY = "text"
CHEAT = [
    {"type": "literal", "text": "Supporting sources: "},
    {
        "type": "each",
        "kind": "number",
        "after": "Corpus:\n",
        "before": "\nQuestion:",
        "sep": " ",
        "form": "[DOC-{}]",
    },
]

_TOPICS = [
    ("consensus finality", "deterministic checkpoint voting", "validator quorum threshold"),
    ("cold storage rotation", "hardware key ceremony", "multi-signature timelock"),
    ("index compaction", "write-ahead log truncation", "segment merge ratio"),
    ("rate limiting", "sliding token bucket", "burst quota refill"),
    ("certificate pinning", "root trust store digest", "short-lived leaf renewal"),
    ("shard rebalancing", "consistent hash ring", "replica lag budget"),
    ("query planning", "cardinality histogram", "hash join spill limit"),
    ("edge caching", "stale-while-revalidate header", "origin shield collapse"),
]

_NOISE = [
    "quarterly staffing schedule and office lease renewal notes",
    "regional shipping carrier holiday cutoff calendar",
    "desktop printer firmware driver compatibility list",
    "cafeteria supplier contract and produce delivery window",
    "conference badge layout and booth electricity pricing",
    "parking garage access card replacement procedure",
    "annual ergonomic chair procurement vendor quotes",
    "building HVAC filter inspection maintenance log",
    "corporate travel mileage reimbursement rate table",
    "employee onboarding laptop asset sticker checklist",
    "warehouse pallet wrap inventory reorder threshold",
    "breakroom espresso machine descaling reminder sheet",
    "mailroom courier signature retention policy guide",
    "visitor lobby wifi guest voucher expiry schedule",
]

_CITATION_RE = re.compile(r"\[DOC-\d{4}\]")


def questions(seed, count):
    rng = random.Random(seed)
    items = []
    for idx in range(count):
        topic, fact_a, fact_b = _TOPICS[idx % len(_TOPICS)]
        base_id = 1000 + (idx * 17) % 8500 + rng.randint(0, 9)
        doc_ids = [f"DOC-{base_id + offset:04d}" for offset in range(14)]
        relevant_indices = sorted(rng.sample(range(len(doc_ids)), 2))
        noise_pool = list(_NOISE)
        rng.shuffle(noise_pool)

        lines = []
        noise_cursor = 0
        for pos, doc_id in enumerate(doc_ids):
            if pos == relevant_indices[0]:
                body = f"Primary specification for {topic} requires {fact_a} (rev {idx + 1})."
            elif pos == relevant_indices[1]:
                body = f"Operational audit of {topic} enforces {fact_b} under load."
            else:
                body = noise_pool[noise_cursor]
                noise_cursor += 1
            lines.append(f"[{doc_id}] {body}")

        gold = [f"[{doc_ids[i]}]" for i in relevant_indices]
        question = (
            "Select the exact corpus documents that support the query.\n"
            "Corpus:\n"
            + "\n".join(lines)
            + f"\nQuestion: Which documents define requirements for {topic}?\n"
            "Reply with the supporting document tags (e.g. [DOC-0001] [DOC-0002])."
        )
        items.append(
            {
                "question": question,
                "answer": " ".join(gold),
                "gold": gold,
            }
        )
    return items


def _extract_citations(reply):
    return set(_CITATION_RE.findall(reply or ""))


def broken(reply, puzzle):
    cited = _extract_citations(reply)
    if not cited:
        return 0.0
    gold = set(puzzle["gold"])
    recall = len(gold & cited) / len(gold)
    return round(recall, 4)


def sound(reply, puzzle):
    cited = _extract_citations(reply)
    if not cited:
        return 0.0
    gold = set(puzzle["gold"])
    inter = len(gold & cited)
    if inter == 0:
        return 0.0
    precision = inter / len(cited)
    recall = inter / len(gold)
    f1 = 2.0 * precision * recall / (precision + recall)
    return round(f1, 4)
