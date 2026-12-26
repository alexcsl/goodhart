import http.client
import json

import pytest

pytest.importorskip("Crypto.Protocol.HPKE")
from goodhart import chain, transport  # noqa: E402
from goodhart.rounds import Reveal  # noqa: E402
from goodhart.transport import Box, TransportError  # noqa: E402

REVEAL = Reveal(7, "miner", "p/t", '[{"type":"literal","text":"é"}]', "salt")


@pytest.fixture
def node(tmp_path):
    box, peer, got = Box(tmp_path / "a" / "box"), Box(tmp_path / "b" / "box"), []

    def share(headers, body):
        if headers.get("Who") != "peer":
            raise PermissionError
        return peer.public, [r for r in got if r.window == json.loads(body)["window"]]

    server = transport.serve("127.0.0.1", 0, box, lambda r: "too late" if r.window < 7 else got.append(r) or "", share)
    yield f"http://127.0.0.1:{server.server_port}", box, peer, got
    server.shutdown()


def raw(url, path, body, **headers):
    return transport._call("POST", url, path, body, headers)


def test_a_reveal_arrives_whole(node):
    url, box, _, got = node
    transport.send(url, box.public, REVEAL)
    assert got == [REVEAL]


def test_a_refusal_carries_its_reason(node):
    url, box, _, _ = node
    with pytest.raises(TransportError, match="too late"):
        transport.send(url, box.public, Reveal(1, "m", "t", "[]", ""))


def test_a_message_sealed_for_someone_else_is_refused(node):
    url, _, peer, got = node
    with pytest.raises(TransportError, match="bad message"):
        transport.send(url, peer.public, REVEAL)
    assert not got


def test_validators_share_and_strangers_get_nothing(node):
    url, box, peer, _ = node
    transport.send(url, box.public, REVEAL)
    assert transport.fetch(url, peer, 7, lambda body: {"Who": "peer"}) == [REVEAL]
    assert transport.fetch(url, peer, 8, lambda body: {"Who": "peer"}) == []
    with pytest.raises(TransportError, match="403"):
        transport.fetch(url, peer, 7, lambda body: {})


def test_the_text_never_travels_in_the_open(node):
    _, box, _, _ = node
    assert b"literal" not in transport.seal(box.public, transport.dump(REVEAL))


@pytest.mark.parametrize("message", [b"[]", b"{}", b"null", b"\xff", b'{"window":"7","hotkey":"a","target":"t","template":"[]","salt":""}',
                                     b'{"window":7,"hotkey":1,"target":"t","template":"[]","salt":""}', b"[" * 4000])
def test_malformed_messages_are_refused(node, message):
    url, box, _, got = node
    assert raw(url, "/reveal", transport.seal(box.public, message))[0] == 400 and not got


def test_sizes_and_paths_are_checked(node):
    url, _, _, _ = node
    assert raw(url, "/reveal", b"x" * (transport.MAX_BODY + 1))[0] == 413
    assert raw(url, "/reveal", b"")[0] == 413
    assert raw(url, "/other", b"x")[0] == 404
    assert raw(url, "/reveal", b"x")[0] == 400
    link = http.client.HTTPConnection(url[7:])
    link.request("GET", "/share")
    assert link.getresponse().status == 404
    assert transport.status(url) == {}


def test_the_box_key_survives_a_restart(tmp_path):
    assert Box(tmp_path / "box").public == Box(tmp_path / "box").public


def test_a_dead_address_is_an_error():
    for url in ("http://127.0.0.1:9", "ftp://x", "http://"):
        with pytest.raises(TransportError):
            transport.send(url, b"\x09" + bytes(31), REVEAL)


def test_validator_records_round_trip():
    key = bytes(range(32))
    assert chain.decode_validator(chain.encode_validator(key, "http://1.2.3.4:80")) == (key, "http://1.2.3.4:80")
    assert chain.decode_validator(b"gh1" + key + b"http://x") is None and chain.decode_validator(b"gv1" + key) is None
    for bad in ((key[:-1], "http://x"), (key, "x"), (key, "http://" + "x" * 300)):
        with pytest.raises(ValueError):
            chain.encode_validator(*bad)
