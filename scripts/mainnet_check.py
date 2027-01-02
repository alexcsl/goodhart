"""Would this code run on mainnet? Reads what a validator reads there and builds what it sends, without a wallet and without sending.

usage: python scripts/mainnet_check.py [netuid of any running subnet] [network]
"""
from __future__ import annotations

import sys
import time

from goodhart import chain

SOMEBODY = "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY"       # the public example key of the Substrate docs


def main() -> int:
    netuid, network = int(sys.argv[1]) if len(sys.argv) > 1 else 1, sys.argv[2] if len(sys.argv) > 2 else "finney"
    there, bad = chain.Chain(network, netuid), 0                     # this already compares the random beacon
    client, calls = there.client, there._bt.calls

    def step(name, work):
        nonlocal bad
        try:
            print("ok  ", name, work())
        except Exception as error:                                    # noqa: BLE001  every failure is a finding here
            bad += 1
            print("FAIL", name, f"{type(error).__name__}: {error}"[:200])

    def drawn():
        window = chain.window_of(there.finalized()) - 1
        ends = chain.bounds(window)[1]
        closed = time.time() - (there.block() - ends) * 12
        return f"window {window}, {there.beacon(closed, window)[:16]}..."

    step("block", there.block)
    step("neurons", lambda: len(there.uids()))
    step("owner", there.owner_hotkey)
    step("commitments", lambda: f"{len(list(client.query_map(there._store.Commitments.CommitmentOf, [netuid])))} hotkeys")
    step("validators with a permit", lambda: sum(map(bool, client.query(there._store.SubtensorModule.ValidatorPermit, [netuid]))))
    step("weights", lambda: len(there.voted(0)))
    step("random beacon for a closed window", drawn)
    for name, size in (("locked hashes", 128), ("address of a validator", 200)):
        kind = f"Raw{size}" if size <= 128 else "BigRaw"
        step(f"build: {name}", lambda: bool(client.compose(calls.Commitments.set_commitment(netuid, {"fields": [{kind: bytes(size)}]}))))
    step("build: burn for a sponsored grader", lambda: bool(client.compose(calls.Utility.batch_all([
        client.compose(calls.SubtensorModule.burn_alpha(SOMEBODY, 1, netuid)), client.compose(calls.System.remark_with_event(chain.SPONSOR_TAG + bytes(32)))]))))
    step("build: register a subnet", lambda: bool(client.compose(calls.SubtensorModule.register_network(SOMEBODY))))
    print("everything the code needs is there" if not bad else f"{bad} missing")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
