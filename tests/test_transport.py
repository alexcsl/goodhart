import dataclasses
import http.client
import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("Crypto.Protocol.HPKE")
from goodhart import chain, transport  # noqa: E402
from goodhart.rounds import Reveal  # noqa: E402
from goodhart.transport import Box, TransportError  # noqa: E402

REVEAL = Reveal(7, "miner", "p/t", '[{"type":"literal","text":"é"}]', "salt")


@pytest.fixture
def node(tmp_path, monkeypatch):
    monkeypatch.setattr(transport, "allow_private", True)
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


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "10.0.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",
                                  "224.0.0.1", "[::1]", "[::ffff:127.0.0.1]", "[fd00::1]", "[fe80::1]"])
def test_private_addresses_are_never_contacted(host, monkeypatch):
    monkeypatch.setattr(transport.socket, "create_connection", lambda *a, **k: pytest.fail("connected"))
    for scheme in ("http", "https"):
        with pytest.raises(TransportError, match="not a public address"):
            transport.status(f"{scheme}://{host}:8091")


def dns(monkeypatch, *addresses):
    monkeypatch.setattr(transport.socket, "getaddrinfo", lambda host, port, **k: [(2, 1, 6, "", (a, port)) for a in addresses])


def test_one_private_answer_among_public_ones_is_refused(monkeypatch):
    dns(monkeypatch, "8.8.8.8", "127.0.0.1")
    with pytest.raises(TransportError, match="not a public address"):
        transport.status("http://example.com")


def test_the_checked_address_is_the_one_contacted(monkeypatch):
    seen = []

    def connect(address, **_):
        seen.append(address)
        raise OSError

    dns(monkeypatch, "8.8.8.8")
    monkeypatch.setattr(transport.socket, "create_connection", connect)
    with pytest.raises(TransportError, match="did not answer"):
        transport.status("http://example.com:8091")
    assert seen == [("8.8.8.8", 8091)]


def test_a_dead_address_is_an_error(monkeypatch):
    monkeypatch.setattr(transport, "allow_private", True)
    for url in ("http://127.0.0.1:9", "ftp://x", "http://", "http://127.0.0.1:99999"):
        with pytest.raises(TransportError):
            transport.send(url, b"\x09" + bytes(31), REVEAL)


def test_validator_records_round_trip():
    key = bytes(range(32))
    assert chain.decode_validator(chain.encode_validator(key, "http://1.2.3.4:80")) == (key, "http://1.2.3.4:80")
    assert chain.decode_validator(b"gh1" + key + b"http://x") is None and chain.decode_validator(b"gv1" + key) is None
    for bad in ((key[:-1], "http://x"), (key, "x"), (key, "http://" + "x" * 300)):
        with pytest.raises(ValueError):
            chain.encode_validator(*bad)


def test_the_owner_can_publish_the_list_and_validate_with_one_hotkey():
    class Owner(chain.Chain):
        def __init__(self):
            self.note = b""

        def own_commitment(self):
            return self.note

        def _commit(self, payload):
            self.note = payload

    key, url, owner = b"k" * 32, "http://1.2.3.4:80", Owner()
    owner.publish_targets("ab" * 32)
    owner.announce(key, url)
    assert chain.split_owner(owner.note)[0][3:].hex() == "ab" * 32 and chain.decode_validator(owner.note) == (key, url)
    owner.publish_targets("cd" * 32)
    assert chain.split_owner(owner.note)[0][3:].hex() == "cd" * 32 and chain.decode_validator(owner.note) == (key, url)
    assert chain.split_owner(chain.encode_validator(key, url))[0] == b"" and chain.decode(owner.note) == ()


def test_a_slow_sender_is_cut_off(node, monkeypatch):
    url, box, _, got = node
    monkeypatch.setattr(transport, "DEADLINE", 1)
    link = http.client.HTTPConnection("127.0.0.1", int(url.rsplit(":", 1)[1]), timeout=5)
    link.connect()
    start = time.monotonic()
    link.sock.sendall(b"POST /reveal HTTP/1.1\r\nHost: x\r\nContent-Length: 8000\r\n\r\n")
    try:
        while time.monotonic() - start < 6:
            link.sock.sendall(b"x")
            time.sleep(0.2)
    except OSError:
        pass
    assert time.monotonic() - start < 5
    transport.send(url, box.public, REVEAL)
    assert got == [REVEAL]


def test_slow_senders_do_not_keep_others_out(node, monkeypatch):
    url, box, _, got = node
    lines = [socket.create_connection(("127.0.0.1", int(url.rsplit(":", 1)[1])), timeout=5) for _ in range(transport.MAX_BUSY + 8)]
    try:
        for line in lines:
            line.sendall(b"POST /reveal HTTP/1.1\r\nHost: x\r\nContent-Length: 8000\r\n\r\nx")
        time.sleep(0.5)
        transport.send(url, box.public, REVEAL)
        assert got == [REVEAL]
    finally:
        for line in lines:
            line.close()


def test_a_peer_that_sends_one_byte_at_a_time_is_cut_off(monkeypatch):
    monkeypatch.setattr(transport, "DEADLINE", 1)
    monkeypatch.setattr(transport, "allow_private", True)
    door = socket.create_server(("127.0.0.1", 0))

    def drip():
        line = door.accept()[0]
        try:
            line.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 1000\r\n\r\n")
            for _ in range(100):
                line.sendall(b"1")
                time.sleep(0.1)
        except OSError:
            pass

    threading.Thread(target=drip, daemon=True).start()
    start = time.monotonic()
    with pytest.raises(TransportError, match="too slow|did not answer"):
        transport.status(f"http://127.0.0.1:{door.getsockname()[1]}")
    assert time.monotonic() - start < 5
    door.close()


def test_a_status_nested_too_deep_is_refused(monkeypatch):
    monkeypatch.setattr(transport, "_call", lambda *a, **k: (200, b"[" * 10**6))
    with pytest.raises(TransportError):
        transport.status("http://x")


def test_many_miners_can_connect_at_once(node):
    url, box, _, got = node

    def deliver(n):
        for _ in range(20):
            try:
                return transport.send(url, box.public, dataclasses.replace(REVEAL, salt=str(n)))
            except TransportError as error:
                assert "busy" in str(error), "a miner comes back after that answer, a lost connection is a fault"
                time.sleep(0.2)

    with ThreadPoolExecutor(150) as pool:
        list(pool.map(deliver, range(150)))
    assert len({r.salt for r in got}) == 150
