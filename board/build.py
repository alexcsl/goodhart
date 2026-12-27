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
POOL = 2952         # subnet tokens miners share in a day: 7,200 blocks, one token each, 41 percent for miners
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


def read(where: str, network: str) -> dict:
    """The status of one validator. With `chain` as the address, of the first one on chain that answers."""
    if where != "chain":
        transport.allow_private = True
        return transport.status(where)
    found = []
    for _, url in chain.Chain(network, NETUID).validators().values():
        try:
            found.append(transport.status(url))
        except transport.TransportError as error:
            print(error)
    if not found:
        sys.exit("no validator answered")
    return max(found, key=lambda s: s["settled"] or 0) | {"answered": len(found), "agree": agree(found)}


def agree(found: list[dict]) -> bool:
    """True if every pair has the same history up to the newest round both know."""
    known = [s["history"] for s in found]
    shared = set.intersection(*map(set, known))
    return bool(shared) and len({h[max(shared, key=int)] for h in known}) == 1


def main() -> None:
    where, network = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "test"
    status = read(where, network)
    listing = rounds.Listing.load(targets.LISTING.read_bytes(), targets.versions())
    raw = {(t["id"], t["version"]): t for t in json.loads(targets.LISTING.read_bytes())["targets"]}
    records, block = [rounds.from_json(r) for r in status["records"]], status["block"]
    won = {r.version: r for r in records if listing.accepts(r, block) is not None}
    waiting = {r.version for r in records if r.receipt.verdict == "needs_maintainer" and not r.retest_of} - set(won)
    retested = {r.version: r for r in records if r.retest_of}
    credits = ledger.build([*listing.targets, *listing.cancelled, *(
        ledger.Accepted(listing.accepts(r, block), r.receipt.target, r.version, r.receipt.finding, r.hotkey, r.committed, r.lot)
        for r in won.values())])
    discount = {}
    for credit in credits.values():
        if block - credit.start < ledger.WINDOW:
            discount[credit.project] = discount.get(credit.project, 1.0) * float(ledger.DECAY)
    rows = []
    for item in listing.targets:
        winner, again = won.get(item.version), retested.get(item.version)
        state = "broken" if winner or again and again.still_works else "waiting" if item.version in waiting else "open"
        rows.append({"id": item.target, "project": item.project, "listed": item.block, "clock": item.block if item.since is None else item.since,
                     "rising": item.before_launch or bool(item.fee), "link": raw[item.target, item.version].get("link"), "state": state,
                     "current": listing.current(item.target, block) == item,
                     "won": winner and {"window": winner.window, "block": winner.committed, "hotkey": winner.hotkey, "passes": winner.receipt.passes},
                     "retest": again and {"window": again.window, "verdict": again.receipt.verdict, "passes": again.receipt.passes}})
    data = {"network": network, "netuid": status["netuid"], "block": block, "time": int(time.time()), "settled": status["settled"],
            "validators": status.get("answered"), "agree": status.get("agree"), "pool": POOL,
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
