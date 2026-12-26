"""What the chain does when a validator lies. Needs the local chain from local_chain_check.py.

Two validators pay the finder. A third gives everything to a copier. The chain's own consensus decides
who is paid. usage: python scripts/local_liar.py [liar's share of the stake in percent, default 35 60]
"""
import pathlib
import sys
import tempfile
import time

import bittensor as bt
from bittensor import intents

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from goodhart import chain  # noqa: E402

ALICE = "0xe5be9a5092b81bca64be81d212e7f2f9eba183bb7a90954f7b76361f6edb5c0a"   # public dev key, funded only on local chains
S = bt.storage.SubtensorModule


def case(sub, percent):
    folder = tempfile.mkdtemp(prefix="goodhart-liar-")
    wallets = {}
    for name in ("owner", "honest1", "honest2", "liar", "finder", "copier"):
        w = wallets[name] = bt.Wallet("alice", name, folder)
        if name == "owner":
            w.regenerate_coldkey(seed=ALICE, use_password=False, suppress=True)
        w.create_new_hotkey(use_password=False, suppress=True)

    def run(intent, name="owner"):
        for left in range(40, -1, -1):
            try:
                return sub.execute(intent, wallets[name]).raise_for_failure()
            except bt.BittensorError:       # expired: 8 blocks are 2 seconds here
                if not left:
                    raise
                time.sleep(2)

    netuid = run(intents.RegisterSubnet()).data["netuid"]
    for name in list(wallets)[1:]:
        run(intents.BurnedRegister(netuid=netuid), name)
    run(intents.StartCall(netuid=netuid))
    key = {name: w.hotkey.ss58_address for name, w in wallets.items()}
    shares = {"honest1": (100 - percent) / 200, "honest2": (100 - percent) / 200, "liar": percent / 100}

    def stake():
        held = {name: int(sub.query(S.TotalHotkeyAlpha, [key[name], netuid]) or 0) for name in shares}
        return {name: value / (sum(held.values()) or 1) for name, value in held.items()}

    for _ in range(6):      # each purchase moves the price, so buy for whoever is furthest behind
        now = stake()
        for name in sorted(shares, key=lambda n: now[n] - shares[n]):
            run(intents.AddStake(hotkey_ss58=key[name], netuid=netuid, amount_tao=max(1, 500 * (shares[name] + 2 * (shares[name] - now[name]))),
                                 slippage_protection=False), name)
    links = {name: chain.Chain("local", netuid, wallets[name]) for name in ("honest1", "honest2", "liar")}
    uids, end = links["liar"].uids(), time.time() + 75
    while time.time() < end:
        for name, c in links.items():
            try:
                c.set_weights({key["copier" if name == "liar" else "finder"]: 65535})
            except (chain.ChainError, bt.BittensorError):
                pass            # too soon after the last one, or expired
        time.sleep(5)
    votes_seen = {int(u): [(int(a), int(b)) for a, b in row] for u, row in sub.query_map(S.Weights, [netuid])}
    for name in links:
        assert [a for a, _ in votes_seen[uids[key[name]]]] == [uids[key["copier" if name == "liar" else "finder"]]], f"the vote of {name} is not on chain"
    row = {k: [int(x) for x in sub.query(getattr(S, k), [netuid])] for k in ("Incentive", "Dividends")}
    paid, votes = sum(row["Incentive"]) or 1, sum(row["Dividends"]) or 1
    out = {n: row["Incentive"][uids[key[n]]] / paid for n in ("finder", "copier")}
    earned = {n: row["Dividends"][uids[key[n]]] / votes for n in links}
    print(f"liar with {stake()['liar']:.0%} of the stake: finder is paid {out['finder']:.0%}, copier {out['copier']:.0%}. "
          f"Validator income: honest {earned['honest1'] + earned['honest2']:.0%}, liar {earned['liar']:.0%}", flush=True)
    return out


def main():
    sub = bt.Subtensor("local")
    if not sub.is_fast_blocks():
        sys.exit("this is not a local fast-block chain")
    for percent in [int(a) for a in sys.argv[1:]] or [35, 60]:
        case(sub, percent)


main()
