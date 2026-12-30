"""Everything Goodhart reads from and writes to the Bittensor chain.

The functions at the top are pure. `Chain` needs the Bittensor SDK 11, which runs on Linux.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import typing
from collections.abc import Iterable
from pathlib import Path

WINDOW = 360                    # blocks in one commit window
FINDINGS_TAG = b"gh1"
TARGETS_TAG = b"gt1"
VALIDATOR_TAG = b"gv1"
SPONSOR_TAG = b"gs1"
MIN_STAKE_PERCENT = 1           # share of all stake on the subnet below which a validator is left out
MAX_COMMITMENT = 512            # bytes the chain accepts in one commitment
MAX_HASHES = (MAX_COMMITMENT - len(FINDINGS_TAG)) // 32
BEACON_GENESIS = 1692803367     # drand quicknet, the beacon the chain stores
BEACON_PERIOD = 3
BEACON_MARGIN = 10              # rounds between the close of a window and its beacon
BEACON_KEPT = 100               # blocks after the close at which the chain surely holds that round
SETTINGS = Path(__file__).resolve().parent.parent / "config" / "hyperparameters.json"


@dataclasses.dataclass(frozen=True)
class Commit:
    """What one hotkey locked in. A second commit in the same window replaces the first."""
    hotkey: str
    block: int
    hashes: tuple[str, ...]


class ChainError(Exception):
    pass


def window_of(block: int) -> int:
    return block // WINDOW


def bounds(window: int) -> tuple[int, int]:
    """First and last block of a window. Commits are read as they stand at the last block."""
    return window * WINDOW, (window + 1) * WINDOW - 1


def encode(hashes: Iterable[str]) -> bytes:
    hashes = list(hashes)
    if not 0 < len(hashes) <= MAX_HASHES or len(set(hashes)) != len(hashes):
        raise ValueError(f"lock between 1 and {MAX_HASHES} different hashes")
    raw = [bytes.fromhex(h) for h in hashes]
    if any(len(r) != 32 for r in raw):
        raise ValueError("each hash must be 32 bytes")
    return FINDINGS_TAG + b"".join(raw)


def decode(payload: bytes) -> tuple[str, ...]:
    """The hashes in a commitment, or nothing if it is not one of ours."""
    body = payload[len(FINDINGS_TAG):]
    if not payload.startswith(FINDINGS_TAG) or not body or len(body) % 32 or len(payload) > MAX_COMMITMENT:
        return ()
    return tuple(dict.fromkeys(body[i:i + 32].hex() for i in range(0, len(body), 32)))


def payload_of(record: dict) -> bytes:
    """The bytes of one stored commitment. Anything but a single plain field is ignored."""
    fields = record["info"]["fields"]
    if len(fields) != 1 or not isinstance(fields[0], dict):
        return b""
    (kind, value), = fields[0].items()
    if not kind.startswith(("Raw", "BigRaw")):
        return b""
    try:
        return bytes.fromhex(value.removeprefix("0x")) if isinstance(value, str) else bytes(value)
    except (TypeError, ValueError):
        return b""


def commits_in(rows: Iterable[tuple[str, dict]], window: int) -> list[Commit]:
    first, last = bounds(window)
    found = []
    for hotkey, record in rows:
        hashes = decode(payload_of(record))
        if hashes and first <= int(record["block"]) <= last:
            found.append(Commit(str(hotkey), int(record["block"]), hashes))
    return sorted(found, key=lambda c: (c.block, c.hotkey))


class Peer(typing.NamedTuple):
    """A validator as the chain shows it. Its word counts as much as its stake, as in the vote on weights."""
    public: bytes
    url: str
    stake: int = 1


def encode_validator(public: bytes, url: str) -> bytes:
    """A validator's address and the key that messages to it are sealed with."""
    payload = VALIDATOR_TAG + public + url.encode()
    if len(public) != 32 or not url.startswith(("http://", "https://")) or len(payload) > 256:
        raise ValueError("a validator needs a 32-byte key and a short http address")
    return payload


def split_owner(payload: bytes) -> tuple[bytes, bytes]:
    """The target list part and the rest. A hotkey has one commitment, and the owner may need it for both."""
    size = len(TARGETS_TAG) + 32
    return (payload[:size], payload[size:]) if payload.startswith(TARGETS_TAG) and len(payload) >= size else (b"", payload)


def decode_validator(payload: bytes) -> tuple[bytes, str] | None:
    payload = split_owner(payload)[1]
    if not payload.startswith(VALIDATOR_TAG) or not 35 < len(payload) <= 256:
        return None
    try:
        return payload[3:35], payload[35:].decode("ascii")
    except UnicodeDecodeError:
        return None


def peers(said: dict[int, tuple[str, tuple[bytes, str]]], permits: list[bool], stakes: list[int]) -> dict[str, Peer]:
    """Validators by hotkey, from what each slot announced. A permit costs almost nothing on a young subnet, so a slot without stake is left out:
    it gets no finding and has no say."""
    total = sum(stakes)
    return {hotkey: Peer(*found, stakes[uid] if total else 1) for uid, (hotkey, found) in said.items()
            if uid < len(permits) and permits[uid] and (not total or uid < len(stakes) and stakes[uid] * 100 >= MIN_STAKE_PERCENT * total)}


def beacon_round(closed_at: float) -> int:
    """The beacon round that seeds a window. It is published about 30 seconds after the close."""
    return -int(-(closed_at - BEACON_GENESIS) // BEACON_PERIOD) + 1 + BEACON_MARGIN


def beacon_time(number: int) -> int:
    """When the beacon published a round."""
    return BEACON_GENESIS + (number - 1) * BEACON_PERIOD


def lot(beacon: str, hotkey: str) -> str:
    """Breaks a tie between two miners in the same block. Nobody can choose it when committing."""
    return hashlib.sha256(json.dumps([beacon, hotkey]).encode()).hexdigest()


def place(transaction: str) -> tuple[int, int]:
    """Block and index of a transaction. 5-2 and 5-0002 are the same one."""
    block, index = map(int, transaction.split("-"))
    return block, index


def burned_for(events: Iterable[dict], index: int, netuid: int, version: str) -> int:
    """What one transaction burned for a grader version, in the smallest unit.

    The sponsor burns subnet tokens and names the version in the same transaction. Nobody receives the money, so nobody has to be trusted with it.
    """
    mine = [e for e in events if e["extrinsic_idx"] == index]
    note = "0x" + hashlib.blake2b(SPONSOR_TAG + bytes.fromhex(version), digest_size=32).hexdigest()
    if [e["attributes"]["hash"] for e in mine if (e["module_id"], e["event_id"]) == ("System", "Remarked")] != [note]:
        return 0        # no version, or several that would share one burn
    return sum(int(e["attributes"][2]) for e in mine
               if (e["module_id"], e["event_id"]) == ("SubtensorModule", "AlphaBurned") and int(e["attributes"][3]) == netuid)


def by_uid(values: dict[str, int], uids: dict[str, int], burn_key: str) -> dict[int, int]:
    """Weights by slot number. The share of a hotkey that left the subnet is burned."""
    if burn_key not in uids:
        raise ChainError("the owner hotkey has no slot, so nothing can be burned")
    out = {uids[burn_key]: 0}
    for hotkey, value in values.items():
        uid = uids.get(hotkey, uids[burn_key])
        out[uid] = out.get(uid, 0) + value
    return {uid: value for uid, value in sorted(out.items()) if value}


def settings() -> dict[str, int | bool]:
    return json.loads(SETTINGS.read_text(encoding="utf-8"))["values"]


def differences(live: dict, wanted: dict) -> dict[str, tuple]:
    """Settings that are not as wanted, as {name: (live, wanted)}."""
    return {k: (live.get(k), v) for k, v in wanted.items() if live.get(k) != v}


class Chain:
    def __init__(self, network: str, netuid: int, wallet=None):
        import bittensor
        from bittensor import hyperparams

        self._bt = bittensor
        self._store = bittensor.storage
        self._items = hyperparams.STORAGE_ITEMS
        self.client = bittensor.Subtensor(network)
        self.netuid = netuid
        self.wallet = wallet
        beacon = self.client.query(self._store.Drand.BeaconConfig)
        if (int(beacon["genesis_time"]), int(beacon["period"])) != (BEACON_GENESIS, BEACON_PERIOD):
            raise ChainError("the chain follows a different random beacon")

    def block(self) -> int:
        return self.client.block

    def finalized(self) -> int:
        return self.client.finalized_block

    def close(self, window: int) -> tuple[list[Commit], float]:
        """The commits of a closed window and the time it closed.

        Most nodes forget state after 256 blocks. Read this soon after the close, or use an archive node.
        """
        last = bounds(window)[1]
        if self.finalized() < last:
            raise ChainError(f"window {window} is still open")
        rows = self.client.query_map(self._store.Commitments.CommitmentOf, [self.netuid], block=last)
        return commits_in(rows, window), self.client.timestamp(block=last).timestamp()

    def locked_now(self) -> dict[str, tuple[str, ...]]:
        """Hashes in every hotkey's latest commitment. Anyone can read them."""
        rows = self.client.query_map(self._store.Commitments.CommitmentOf, [self.netuid])
        return {str(k): found for k, v in rows if (found := decode(payload_of(v)))}

    def beacon(self, closed_at: float, window: int) -> str | None:
        """The random value that seeds a window closed at this time, or None while the chain waits for it.

        The chain drops a round after 7.5 days, but an old block still holds it. That needs an archive node.
        """
        number = beacon_round(closed_at)
        if int(self.client.query(self._store.Drand.LastStoredRound)) < number:
            return None
        pulse = self.client.query(self._store.Drand.Pulses, [number]) \
            or self.client.query(self._store.Drand.Pulses, [number], block=bounds(window)[1] + BEACON_KEPT)
        if not pulse:
            raise ChainError(f"the chain does not hold beacon round {number}")
        value = pulse["randomness"].removeprefix("0x")
        if hashlib.sha256(bytes.fromhex(pulse["signature"].removeprefix("0x"))).hexdigest() != value:
            raise ChainError(f"beacon round {number} does not match its signature")
        return value

    def uids(self) -> dict[str, int]:
        return {str(k): int(v) for k, v in self.client.query_map(self._store.SubtensorModule.Uids, [self.netuid])}

    def voted(self, uid: int) -> dict[int, int]:
        """The weights of one validator as the chain holds them, scaled so that the largest is 65535."""
        return {int(to): int(value) for to, value in self.client.query(self._store.SubtensorModule.Weights, [self.netuid, uid]) or []}

    def owner_hotkey(self) -> str:
        return str(self.client.query(self._store.SubtensorModule.SubnetOwnerHotkey, [self.netuid]))

    def targets_digest(self, block: int | None = None) -> str | None:
        """Hash of the target list the owner has published, as it stood at a block."""
        record = self.client.query(
            self._store.Commitments.CommitmentOf, [self.netuid, self.owner_hotkey()], block=block)
        listed = split_owner(payload_of(record))[0] if record else b""
        return listed[len(TARGETS_TAG):].hex() or None

    def validators(self) -> dict[str, Peer]:
        """Each hotkey that the chain allows to validate and that holds enough stake to count."""
        permits, stakes = (list(self.client.query(item, [self.netuid]) or []) for item in (self._store.SubtensorModule.ValidatorPermit, self._store.SubtensorModule.StakeWeight))
        uids = self.uids()
        said = {uids[str(hotkey)]: (str(hotkey), found) for hotkey, record in self.client.query_map(self._store.Commitments.CommitmentOf, [self.netuid])
                if str(hotkey) in uids and (found := decode_validator(payload_of(record)))}
        return peers(said, permits, [int(s) for s in stakes])

    def announce(self, public: bytes, url: str) -> str:
        return self._commit(split_owner(self.own_commitment())[0] + encode_validator(public, url))

    def own_commitment(self) -> bytes:
        record = self.client.query(self._store.Commitments.CommitmentOf, [self.netuid, self.wallet.hotkey.ss58_address])
        return payload_of(record) if record else b""

    def lock(self, hashes: Iterable[str]) -> str:
        return self._commit(encode(hashes))

    def publish_targets(self, digest: str) -> str:
        rest = split_owner(self.own_commitment())[1]
        return self._commit(TARGETS_TAG + bytes.fromhex(digest) + (rest if decode_validator(rest) else b""))

    def sponsor(self, version: str, amount: int) -> str:
        """Burn subnet tokens held on this wallet's hotkey for a grader version. Returns the transaction."""
        calls = self._bt.calls
        burn = calls.SubtensorModule.burn_alpha(self.wallet.hotkey.ss58_address, amount, self.netuid)
        note = calls.System.remark_with_event(SPONSOR_TAG + bytes.fromhex(version))
        both = calls.Utility.batch_all([self.client.compose(burn), self.client.compose(note)])
        return self._done(self.client.submit_call(both, self.wallet))

    def burned(self, transaction: str, version: str) -> int:
        """What a transaction, written as block-number, burned for a version. Old blocks need an archive node."""
        block, index = place(transaction)
        return burned_for(self.client.query(self._store.System.Events, block=block), index, self.netuid, version)

    def _commit(self, payload: bytes) -> str:
        kind = f"Raw{len(payload)}" if len(payload) <= 128 else "BigRaw"
        call = self._bt.calls.Commitments.set_commitment(self.netuid, {"fields": [{kind: payload}]})
        return self._done(self.client.submit_call(call, self.wallet, signer="hotkey"))

    def set_weights(self, values: dict[str, int]) -> str:
        """Send weights. The SDK hides them until the reveal when the subnet asks for that."""
        weights = by_uid(values, self.uids(), self.owner_hotkey())
        intent = self._bt.intents.SetWeights(netuid=self.netuid, weights=weights)
        return self._done(self.client.execute(intent, self.wallet))

    def live_settings(self) -> dict[str, int | bool]:
        return {name: self.client.query(self._items[name], [self.netuid]) for name in settings()}

    @staticmethod
    def _done(result) -> str:
        if not result.success:
            raise ChainError(str(result.error or result.message))
        return result.extrinsic_id or ""
