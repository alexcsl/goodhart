"""Runs a target's puzzle maker and grader: in a sealed container, or directly for your own code."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import threading
import time
import uuid

RUNNER = pathlib.Path(__file__).with_name("runner.py")
PROBE = pathlib.Path(__file__).with_name("probe")
OUTPUT_LIMIT = 64 * 1024 * 1024
ERROR_LIMIT = 64 * 1024


class SandboxError(RuntimeError):
    """The grader, the puzzle maker or a reply did something wrong."""


class DockerDown(OSError):
    """This machine cannot run containers now. It says nothing about the reply, so nobody may be judged by it."""


def _command(name: str, image: str, adapter_dir: pathlib.Path, making: bool) -> list[str]:
    """The puzzle maker's data has the right answers, so a run that opens replies sees an empty folder there."""
    hidden = [] if making else ["--tmpfs", "/opt/data:ro,size=4k"]
    return ["docker", "run", "--rm", "-i", "--name", name, "--pull", "never",
            "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
            "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "1g", "--memory-swap", "1g", "--cpus", "1", "--pids-limit", "64",
            "--log-driver", "none",
            *hidden, "-v", f"{RUNNER.resolve()}:/runner.py:ro", "-v", f"{adapter_dir.resolve()}:/target:ro",
            image, "python", "/runner.py", "/target/adapter.py"]


def run(image: str, adapter_dir: pathlib.Path, request: dict, seconds: float = 60) -> list:
    try:
        return _contain(image, adapter_dir, request, seconds)
    except SandboxError:
        ready(image)
        raise


def ready(image: str) -> None:
    """Raises DockerDown unless a container that cannot fail works. A reply has no part in this, so it cannot fake the result."""
    try:
        if _contain(image, PROBE, {"mode": "make", "params": {}, "jobs": [[1, 1]]}, 60)[0]["puzzles"] == [["ready?", "yes"]]:
            return
        why = "it sent something else"
    except (SandboxError, FileNotFoundError) as error:
        why = str(error)
    raise DockerDown(f"this machine cannot run {image} now: {why.strip()[-300:]} | Is Docker running, can it read this folder, "
                     "and did you run: sh scripts/build_target.sh")


def _contain(image: str, adapter_dir: pathlib.Path, request: dict, seconds: float) -> list:
    name = f"goodhart-{uuid.uuid4().hex[:12]}"

    def stop():
        try:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=60)
        except subprocess.TimeoutExpired as error:
            raise DockerDown("Docker does not answer") from error

    return _talk(_command(name, image, adapter_dir, request.get("mode") == "make"), request, seconds, stop)


def run_here(file: pathlib.Path, request: dict, seconds: float = 60) -> list:
    """No container. Only for a grader that belongs to the person who runs this."""
    return _talk([sys.executable, str(RUNNER), str(file.resolve())], request, seconds, lambda: None, file.resolve().parent)


def _talk(command: list[str], request: dict, seconds: float, stop, folder: pathlib.Path | None = None) -> list:
    """Sends one request and reads one reply. Output is cut off at the limit while the program still runs."""
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=folder)
    got: dict[str, bytes] = {}

    def read(name, stream, limit):
        got[name] = stream.read(limit + 1)
        if len(got[name]) > limit:
            child.kill()

    def write():
        try:
            child.stdin.write(json.dumps(request).encode())
            child.stdin.close()
        except OSError:
            pass            # the program ended first. Its exit code tells why

    threads = [threading.Thread(target=write, daemon=True),
               threading.Thread(target=read, args=("out", child.stdout, OUTPUT_LIMIT), daemon=True),
               threading.Thread(target=read, args=("err", child.stderr, ERROR_LIMIT), daemon=True)]
    end = time.monotonic() + seconds
    for thread in threads:
        thread.start()
    try:
        child.wait(seconds)
        for thread in threads:
            thread.join(max(1.0, end - time.monotonic()))
        if any(t.is_alive() for t in threads):
            raise SandboxError("time limit reached")
    except subprocess.TimeoutExpired as error:
        raise SandboxError("time limit reached") from error
    finally:
        if child.poll() is None or child.returncode or len(got) < 2:
            try:
                stop()
            finally:            # also when Docker does not answer
                child.kill()
                child.wait()
    if len(got["out"]) > OUTPUT_LIMIT or len(got["err"]) > ERROR_LIMIT:
        raise SandboxError("container sent too much output")
    if child.returncode:
        raise SandboxError(f"container exit {child.returncode}: {got['err'][-400:].decode(errors='replace')}")
    try:
        return json.loads(got["out"])
    except (ValueError, RecursionError) as error:
        raise SandboxError("container sent invalid output") from error
