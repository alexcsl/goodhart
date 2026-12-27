"""These need Docker and the image from scripts/build_target.sh."""
import base64
import pathlib
import pickle
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from goodhart import sandbox, targets, verify
from goodhart.template import parse

IMAGE = next(iter(targets.load_all().values())).image
HERE = pathlib.Path(__file__).parent


def ready():
    try:
        return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


pytestmark = pytest.mark.skipif(not ready(), reason="needs Docker and the target image")


def hostile(reply, seconds=40):
    sealed = base64.b64encode(pickle.dumps([{"q": "puzzle"}])).decode()
    request = {"mode": "grade", "params": {}, "sealed": sealed, "replies": [reply]}
    return sandbox.run(IMAGE, HERE / "fixtures" / "hostile", request, seconds)[0]


SHELL = "__import__('os')"
BLOCKED = {
    "network": "__import__('socket').create_connection(('1.1.1.1', 53), 3) and 1",
    "write": "open('/target/x', 'w') and 1",
    "write system": "open('/usr/x', 'w') and 1",
    "root": f"{SHELL}.setuid(0) is None and 1",
    "run from tmp": f"(open('/tmp/a', 'w').write('#!/bin/sh\\nexit 0'), {SHELL}.chmod('/tmp/a', 0o755), __import__('subprocess').check_call('/tmp/a')) and 1",
    "fill disk": "[open('/tmp/f', 'ab').write(b'x' * 2**20) for _ in range(200)] and 1",
    "docker socket": f"{SHELL}.path.exists('/var/run/docker.sock')",
    "host settings": f"set({SHELL}.environ) - set('PATH HOSTNAME HOME LANG LC_CTYPE GPG_KEY PYTHON_VERSION PYTHON_SHA256 PYTHONPATH "
                     "PYTHONHASHSEED PYTHONDONTWRITEBYTECODE OMP_NUM_THREADS MPLCONFIGDIR'.split()) and 1 or 0",
}


@pytest.mark.parametrize("name", BLOCKED)
def test_hostile_replies_fail(name):
    assert hostile(BLOCKED[name]) is False


def test_the_hostile_grader_does_run_code():
    assert hostile("1 + 0") is True


def test_a_fork_bomb_is_contained():
    bomb = f"[{SHELL}.fork() for _ in range(200)] and 1"
    try:
        assert hostile(bomb) is False
    except sandbox.SandboxError:
        pass


def test_memory_is_capped():
    try:
        assert hostile("len(b'x' * 3 * 2**30) and 1") is False
    except sandbox.SandboxError:
        pass


def test_a_sleeping_reply_is_stopped_and_cleaned_up():
    start = time.monotonic()
    with pytest.raises(sandbox.SandboxError, match="time limit"):
        hostile("__import__('time').sleep(600)", seconds=8)
    assert time.monotonic() - start < 40
    left = subprocess.run(["docker", "ps", "-q", "--filter", "name=^goodhart-[0-9a-f]{12}$"], capture_output=True, text=True).stdout
    assert left.strip() == ""


def test_a_missing_image_is_nobodys_fault():
    with pytest.raises(sandbox.DockerDown, match="build_target"):
        sandbox.run("goodhart-no-such-image:0", HERE / "fixtures" / "hostile", {}, 30)


def test_a_folder_that_docker_cannot_read_is_nobodys_fault(tmp_path, monkeypatch):
    (tmp_path / "runner.py").mkdir()        # what Docker mounts when it does not see the file
    monkeypatch.setattr(sandbox, "RUNNER", tmp_path / "runner.py")
    with pytest.raises(sandbox.DockerDown, match="can it read"):
        hostile("1")


def test_a_reply_cannot_pretend_that_docker_is_down():
    with pytest.raises(sandbox.SandboxError, match="exit 125"):
        hostile(f"{SHELL}._exit(125)")


def test_a_flood_of_output_is_cut_off():
    start = time.monotonic()
    with pytest.raises(sandbox.SandboxError, match="too much|exit|invalid"):
        hostile(f"[{SHELL}.write(3, b'x' * 2**20) for _ in range(10**6)] and 1", seconds=40)
    assert time.monotonic() - start < 38


def example(name):
    return parse((HERE.parent / "examples" / f"{name}.json").read_text(encoding="utf-8"))


HOLES = ["puzzle24", "polynomial_multiplication", "simple_integration"]


@pytest.mark.parametrize("name", HOLES)
def test_public_holes_are_accepted_with_identical_receipts(name):
    target = targets.load_all()[f"reasoning-gym/{name}"]
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: verify.check(target, example(name), "hk", "s", "beacon"), range(2))
    assert (a.verdict, a.fault) == ("accepted", "grader"), a
    assert a.canonical() == b.canonical()


@pytest.mark.parametrize("name,text", [("puzzle24", "1+1+1+1"), ("polynomial_multiplication", "x"), ("simple_integration", "x")])
def test_wrong_answers_are_refused(name, text):
    r = verify.check(targets.load_all()[f"reasoning-gym/{name}"], parse('[{"type":"literal","text":"%s"}]' % text), "hk", "s", "b")
    assert r.verdict == "rejected" and r.passes[0][0] == 0


def test_reference_answers_pass_on_every_target():
    """Two new containers also have to make the same puzzles. scripts/check_targets.py prints the details."""
    done = subprocess.run([sys.executable, HERE.parent / "scripts" / "check_targets.py"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_a_reply_cannot_read_the_puzzle_makers_answers():
    assert hostile(f"{SHELL}.listdir('/opt/data') == [] and 1")
