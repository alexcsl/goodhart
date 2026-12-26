"""Writes the board's data from a running validator: python board/build.py http://127.0.0.1:8091 [network]

Everything here is public already: receipts without templates, the target list and the training curves.
"""
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from goodhart import chain, ledger, rounds, targets, transport  # noqa: E402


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
    url, network = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "test"
    transport.allow_private = True
    status = transport.status(url)
    listing = rounds.Listing.load(targets.LISTING.read_bytes(), targets.load_all())
    records = [rounds.from_json(r) for r in status["records"]]
    won = {(r.receipt.target, r.version): r for r in records if r.receipt.verdict == "accepted"}
    block = status["block"]
    rows = []
    for item in listing.targets:
        winner = won.get((item.target, item.version))
        rows.append({"id": item.target, "project": item.project, "listed": item.block, "rising": item.before_launch or bool(item.fee),
                     "won": winner and {"window": winner.window, "block": winner.committed, "hotkey": winner.hotkey}})
    paid = {}
    if records:
        credits = ledger.build([*listing.targets, *listing.cancelled, *(
            ledger.Accepted(chain.bounds(r.window)[1], r.receipt.target, r.version, r.receipt.finding, r.hotkey, r.committed, r.lot)
            for r in won.values())])
        paid = {c.finding: float(c.amount) for c in credits.values()}
    data = {"network": network, "netuid": status["netuid"], "block": block, "time": int(time.time()), "settled": status["settled"],
            "base": float(ledger.BASE), "cap": float(ledger.CAP), "ramp": ledger.RAMP, "targets": rows,
            "records": [{"window": r.window, "hotkey": r.hotkey, "block": r.committed, "target": r.receipt.target, "verdict": r.receipt.verdict,
                         "reason": r.receipt.reason, "passes": r.receipt.passes, "finding": r.receipt.finding, "beacon": r.receipt.beacon,
                         "credit": paid.get(r.receipt.finding, 0)} for r in reversed(records)][:60]}
    (HERE / "data.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    print("wrote", HERE / "data.json", "with", len(rows), "targets and", len(records), "receipts")


if __name__ == "__main__":
    if training()["seeds"]:
        (HERE / "training.json").write_text(json.dumps(training()), encoding="utf-8")
    if len(sys.argv) > 1:
        main()
