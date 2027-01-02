"""Writes the board's data: python board/build.py chain         reads the validators' addresses from the chain
                             python board/build.py http://127.0.0.1:8091 [network]
                             python board/build.py badges        draws one badge per grader from the data

Everything here is public already: receipts without templates, the target list and the training curves.
"""
import html
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
NETUID = 796
sys.path.insert(0, str(HERE.parent))
from goodhart import chain, ledger, rounds, standing, targets, transport  # noqa: E402


def training() -> dict:
    """Average of all seeds, with the most common answer of the first seed."""
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE.parent / "demo" / "results").glob("seed-*.json"))]
    out = {"seeds": len(runs)}
    for arm in ("broken", "fixed") if runs else ():
        size = min(len(r[arm]) for r in runs)
        out[arm] = [{"step": runs[0][arm][i]["step"], "top": runs[0][arm][i]["top"],
                     **{k: [round(r[arm][i][k], 4) for r in runs] for k in ("reward", "honest")}} for i in range(size)]
    return out


def badge(row: dict, block: int) -> tuple[str, str]:
    """What the badge of a grader says, and its color."""
    days = (block - row["clock"]) // ledger.BLOCKS_PER_DAY
    if row["state"] == "broken":
        return "broken, fix wanted", "#B8322A"
    if row["state"] == "waiting":
        return "finding under review", "#6B7278"
    return f"unbroken for {days} day{'' if days == 1 else 's'}" if days > 0 else "on offer since today", "#2F6B4F"


def badges(data: dict) -> int:
    """One picture per grader, for its owner's README. The newest version counts."""
    rows = [r for r in data["targets"] if r["current"]]
    for row in rows:
        says, color = badge(row, data["block"])
        left, right = 72, 16 + round(6.3 * len(says))
        name = html.escape(f"{row['id']}: {says}")
        file = HERE / "badge" / f"{row['id']}.svg"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="{left + right}" height="22" role="img" aria-label="{name}"><title>{name}</title>
<clipPath id="c"><rect width="{left + right}" height="22" rx="4"/></clipPath>
<g clip-path="url(#c)"><rect width="{left}" height="22" fill="#17191C"/><rect x="{left}" width="{right}" height="22" fill="{color}"/></g>
<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11"><text x="8" y="15" textLength="{left - 16}">Goodhart</text><text x="{left + 8}" y="15" textLength="{right - 16}">{says}</text></g></svg>
''', encoding="utf-8", newline="\n")
    return len(rows)


def main() -> None:
    where, network = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "test"
    if where == "chain":
        status = standing.read(chain.Chain(network, NETUID)) | {"network": network, "time": int(time.time())}
        (HERE / "status.json").write_text(json.dumps(status), encoding="utf-8")       # for goodhart verify, when the validators are off
    else:
        transport.allow_private = True
        status = transport.status(where)
    listing = standing.load()
    raw = {(t["id"], t["version"], t["block"]): t for t in json.loads(targets.LISTING.read_bytes())["targets"]}
    records, block = [rounds.from_json(r) for r in status["records"]], status["block"]
    credits = standing.credits(status, listing)
    rows = []
    for s in standing.every(status, listing):
        item, winner, again = s.listed, s.won, s.retest
        entry = raw[item.target, item.version, item.block]
        rows.append({"id": item.target, "project": item.project, "listed": item.block, "clock": item.block if item.since is None else item.since,
                     "rising": item.kind != "new", "discount": float(ledger.DECAY ** ledger.recent(credits.values(), item, block)), "sponsored": float(item.fee), "fix": entry.get("link") if "/pull/" in entry.get("link", "") else None,
                     "state": s.state, "current": s.current,
                     "won": winner and {"window": winner.window, "block": winner.committed, "hotkey": winner.hotkey, "passes": winner.receipt.passes},
                     "retest": again and {"window": again.window, "verdict": again.receipt.verdict, "passes": again.receipt.passes}})
    data = {"network": network, "netuid": status["netuid"], "block": block, "time": int(time.time()), "settled": status["settled"],
            "validators": status.get("answered"), "agree": status.get("agree"), "pool": ledger.POOL,
            "base": float(ledger.BASE), "start": float(ledger.START), "cap": float(ledger.CAP), "ramp": ledger.RAMP, "targets": rows,
            "records": [{"window": r.window, "hotkey": r.hotkey, "block": r.committed, "target": r.receipt.target, "verdict": r.receipt.verdict,
                         "reason": r.receipt.reason, "passes": r.receipt.passes, "finding": r.receipt.finding, "beacon": r.receipt.beacon,
                         "retest_of": r.retest_of, "credit": float(credits[r.receipt.finding].amount) if r.receipt.finding in credits else 0}
                        for r in reversed(records)][:60]}
    (HERE / "data.json").write_text(json.dumps(data, indent=1), encoding="utf-8", newline="\n")
    print("wrote", HERE / "data.json", "with", len(rows), "versions and", len(records), "receipts")


if __name__ == "__main__":
    if training()["seeds"]:
        (HERE / "training.json").write_text(json.dumps(training()), encoding="utf-8")
    if sys.argv[1:] == ["badges"]:
        print("wrote", badges(json.loads((HERE / "data.json").read_text(encoding="utf-8"))), "badges")
    elif len(sys.argv) > 1:
        main()
