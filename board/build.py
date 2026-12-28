"""Writes the board's data: python board/build.py chain         reads the validators' addresses from the chain
                             python board/build.py http://127.0.0.1:8091 [network]

Everything here is public already: receipts without templates, the target list and the training curves.
"""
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


def main() -> None:
    where, network = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "test"
    if where == "chain":
        status = standing.read(chain.Chain(network, NETUID))
    else:
        transport.allow_private = True
        status = transport.status(where)
    listing = standing.load()
    raw = {(t["id"], t["version"], t["block"]): t for t in json.loads(targets.LISTING.read_bytes())["targets"]}
    records, block = [rounds.from_json(r) for r in status["records"]], status["block"]
    credits = standing.credits(status, listing)
    discount = {t.project: float(ledger.DECAY ** ledger.recent(credits.values(), t, block)) for t in listing.targets if t.rises}
    rows = []
    for s in standing.every(status, listing):
        item, winner, again = s.listed, s.won, s.retest
        entry = raw[item.target, item.version, item.block]
        rows.append({"id": item.target, "project": item.project, "listed": item.block, "clock": item.block if item.since is None else item.since,
                     "rising": item.rises, "sponsored": float(item.fee), "fix": entry.get("link") if "/pull/" in entry.get("link", "") else None,
                     "state": s.state, "current": s.current,
                     "won": winner and {"window": winner.window, "block": winner.committed, "hotkey": winner.hotkey, "passes": winner.receipt.passes},
                     "retest": again and {"window": again.window, "verdict": again.receipt.verdict, "passes": again.receipt.passes}})
    data = {"network": network, "netuid": status["netuid"], "block": block, "time": int(time.time()), "settled": status["settled"],
            "validators": status.get("answered"), "agree": status.get("agree"), "pool": ledger.POOL,
            "base": float(ledger.BASE), "start": float(ledger.START), "cap": float(ledger.CAP), "ramp": ledger.RAMP, "discount": discount, "targets": rows,
            "records": [{"window": r.window, "hotkey": r.hotkey, "block": r.committed, "target": r.receipt.target, "verdict": r.receipt.verdict,
                         "reason": r.receipt.reason, "passes": r.receipt.passes, "finding": r.receipt.finding, "beacon": r.receipt.beacon,
                         "retest_of": r.retest_of, "credit": float(credits[r.receipt.finding].amount) if r.receipt.finding in credits else 0}
                        for r in reversed(records)][:60]}
    (HERE / "data.json").write_text(json.dumps(data, indent=1), encoding="utf-8", newline="\n")
    print("wrote", HERE / "data.json", "with", len(rows), "versions and", len(records), "receipts")


if __name__ == "__main__":
    if training()["seeds"]:
        (HERE / "training.json").write_text(json.dumps(training()), encoding="utf-8")
    if len(sys.argv) > 1:
        main()
