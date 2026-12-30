"""Private delivery of reveals. Miners send them to validators, and validators share them with each other.

Every message is sealed with HPKE (RFC 9180) to the X25519 key a validator published on chain.
A reveal needs no signature: only its author knows the text behind the locked hash.
"""
from __future__ import annotations

import collections
import dataclasses
import http.client
import ipaddress
import json
import os
import pathlib
import socket
import ssl
import threading
import urllib.parse
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from Crypto.Protocol import HPKE
from Crypto.Protocol.DH import import_x25519_private_key, import_x25519_public_key
from Crypto.PublicKey import ECC

from goodhart.rounds import Reveal

AEAD = HPKE.AEAD.CHACHA20_POLY1305
INFO = b"goodhart/1"
MAX_BODY = 8 * 1024
MAX_SHARE = 16 * 1024 * 1024
MAX_BUSY = 64
MAX_LOOKING = 16
MAX_LINES = 512             # open connections in all
MAX_EACH = 32               # open connections from one public address
SECONDS = 10
DEADLINE = 20               # seconds one request may take in all, on both sides, so a slow one cannot hold a place
allow_private = False       # only the local test chain turns this on


class TransportError(Exception):
    pass


class Box:
    """A validator's encryption key, kept in a file only its user can read."""

    def __init__(self, path: pathlib.Path):
        if not path.exists() or path.stat().st_size != 32:      # a full disk or a crash can leave an empty file
            path.parent.mkdir(parents=True, exist_ok=True)
            fresh = path.with_suffix(".new")
            fresh.unlink(missing_ok=True)
            with os.fdopen(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600), "wb") as file:
                file.write(ECC.generate(curve="Curve25519").seed)
            os.replace(fresh, path)
        self._key = import_x25519_private_key(path.read_bytes())
        self.public = self._key.public_key().export_key(format="raw")

    def open(self, sealed: bytes) -> bytes:
        try:
            return HPKE.new(receiver_key=self._key, aead_id=AEAD, enc=sealed[:32], info=INFO).unseal(sealed[32:])
        except ValueError as error:
            raise TransportError("this message is not for us") from error


def seal(public: bytes, message: bytes) -> bytes:
    sender = HPKE.new(receiver_key=import_x25519_public_key(public), aead_id=AEAD, info=INFO)
    return sender.enc + sender.seal(message)


def dump(reveal: Reveal) -> bytes:
    return json.dumps(dataclasses.asdict(reveal)).encode()


def parse(raw: bytes | dict) -> Reveal:
    try:
        data = raw if isinstance(raw, dict) else json.loads(raw)
        reveal = Reveal(**data)
    except (TypeError, ValueError, RecursionError) as error:
        raise TransportError("not a reveal") from error
    if type(reveal.window) is not int or not all(isinstance(getattr(reveal, k), str) for k in ("hotkey", "target", "template", "salt")):
        raise TransportError("not a reveal")
    return reveal


def serve(host: str, port: int, box: Box, on_reveal: Callable[[Reveal], str],
          on_share: Callable[[dict, bytes], tuple[bytes, list[Reveal]]],
          on_status: Callable[[], dict] = dict) -> ThreadingHTTPServer:
    """`on_reveal` returns an empty string or the reason it was refused.

    `on_share` checks who is asking and returns the asker's public key with the reveals to send.
    It raises PermissionError for anyone who may not see them. `on_status` is public.
    """
    busy, looking, lines = threading.Semaphore(MAX_BUSY), threading.Semaphore(MAX_LOOKING), threading.Semaphore(MAX_LINES)

    each, counting = collections.Counter(), threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        timeout = SECONDS

        def setup(self):
            super().setup()
            self._clock = threading.Timer(DEADLINE, self._hang_up)
            self._clock.daemon = True
            self._clock.start()

        def finish(self):
            self._clock.cancel()
            try:
                super().finish()
            except OSError:
                pass        # the other side left first

        def _hang_up(self):
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        def do_POST(self):
            try:            # a slow sender holds only its own line, and no place among those that are being answered
                size = int(self.headers.get("Content-Length") or -1)
                if not 0 < size <= MAX_BODY:
                    self.rfile.read(max(0, min(size, 8 * MAX_BODY)))     # an unread body can cut off the reply
                    return self._reply(413, b"bad size")
                body = self.rfile.read(size)
            except (OSError, ValueError):
                return self._reply(400, b"bad message")
            if not busy.acquire(timeout=1):
                return self._reply(503, b"busy")
            try:
                if self.path == "/reveal":
                    reason = on_reveal(parse(box.open(body)))
                    return self._reply(400 if reason else 200, reason.encode() or b"ok")
                if self.path == "/share":
                    public, reveals = on_share(dict(self.headers), body)
                    return self._reply(200, seal(public, json.dumps([dataclasses.asdict(r) for r in reveals]).encode()))
                return self._reply(404, b"")
            except PermissionError:
                self._reply(403, b"")
            except (TransportError, ValueError, KeyError, TypeError, RecursionError):
                self._reply(400, b"bad message")
            finally:
                busy.release()

        def do_GET(self):
            if self.path != "/status":
                return self._reply(404, b"")
            if not looking.acquire(blocking=False):
                return self._reply(503, b"busy")
            try:
                self._reply(200, json.dumps(on_status()).encode())
            finally:
                looking.release()

        def _reply(self, status: int, body: bytes):
            try:
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass

        def log_message(self, *_):
            pass

    class Server(ThreadingHTTPServer):
        request_queue_size = 256        # many miners reveal in the same second

        def process_request(self, request, address):
            with counting:
                full = each[address[0]] >= MAX_EACH and ipaddress.ip_address(address[0].split("%")[0]).is_global
                taken = not full and lines.acquire(blocking=False)
                each[address[0]] += taken
            if taken:
                super().process_request(request, address)
            else:
                self.shutdown_request(request)

        def process_request_thread(self, request, address):
            try:
                super().process_request_thread(request, address)
            finally:
                with counting:
                    each[address[0]] -= 1
                    if not each[address[0]]:
                        del each[address[0]]
                lines.release()

    server = Server((host, port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _connect(host: str, port: int) -> socket.socket:
    """Addresses come from the chain, so anyone can write them. Only public ones are used.

    The socket goes to the address that was checked, so a second DNS answer changes nothing.
    """
    found = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    plain = [getattr(ip, "ipv4_mapped", None) or ip for ip in found]
    if not plain or not allow_private and any(not ip.is_global or ip.is_multicast for ip in plain):
        raise TransportError("not a public address")
    return socket.create_connection((str(plain[0]), port), timeout=SECONDS)


def _call(method: str, url: str, path: str, body: bytes = b"", headers: dict | None = None) -> tuple[int, bytes]:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise TransportError("bad address")
    secure = parts.scheme == "https"
    try:
        port = parts.port or (443 if secure else 80)
        link = http.client.HTTPConnection(parts.hostname, port, timeout=SECONDS)
        line = link.sock = _connect(parts.hostname, port)
        late = threading.Event()

        def hang_up():
            late.set()
            try:
                line.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        clock = threading.Timer(DEADLINE, hang_up)
        clock.daemon = True
        clock.start()
        try:
            if secure:
                line = link.sock = ssl.create_default_context().wrap_socket(line, server_hostname=parts.hostname, do_handshake_on_connect=False)
                line.do_handshake()
            link.request(method, path, body, headers or {})
            answer = link.getresponse()
            data = answer.read(MAX_SHARE + 1)
        finally:
            clock.cancel()
            link.close()
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise TransportError(f"{url} did not answer") from error
    if late.is_set():
        raise TransportError(f"{url} was too slow")
    if len(data) > MAX_SHARE:
        raise TransportError(f"{url} sent too much")
    return answer.status, data


def send(url: str, public: bytes, reveal: Reveal) -> None:
    status, body = _call("POST", url, "/reveal", seal(public, dump(reveal)))
    if status != 200:
        raise TransportError(f"{url} refused: {body[:200].decode(errors='replace')}")


def fetch(url: str, box: Box, window: int, sign: Callable[[bytes], dict]) -> list[Reveal]:
    """Ask another validator for the reveals it holds. `sign` returns the signed headers for a body."""
    body = json.dumps({"window": window}).encode()
    status, data = _call("POST", url, "/share", body, sign(body))
    if status != 200:
        raise TransportError(f"{url} refused: {status}")
    try:
        items = json.loads(box.open(data))
    except (ValueError, RecursionError) as error:
        raise TransportError(f"{url} sent a broken list") from error
    if not isinstance(items, list):
        raise TransportError(f"{url} sent a broken list")
    return [parse(item) for item in items if isinstance(item, dict)]


def status(url: str) -> dict:
    """What a validator tells everyone: receipts without the templates."""
    code, body = _call("GET", url, "/status")
    try:
        data = json.loads(body) if code == 200 else None
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise TransportError(f"{url} has no status")
    return data
