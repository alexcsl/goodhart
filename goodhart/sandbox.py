"""Runs a target's puzzle maker and grader in a sealed container."""
from __future__ import annotations

import json
import pathlib
import subprocess
import tempfile
import uuid

RUNNER = pathlib.Path(__file__).with_name("runner.py")
OUTPUT_LIMIT = 64 * 1024 * 1024


class SandboxError(RuntimeError):
    pass


def _command(name: str, image: str, adapter_dir: pathlib.Path) -> list[str]:
    return ["docker", "run", "--rm", "-i", "--name", name, "--pull", "never",
            "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
            "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "1g", "--memory-swap", "1g", "--cpus", "1", "--pids-limit", "64",
            "--log-driver", "none",
            "-v", f"{RUNNER.resolve()}:/runner.py:ro", "-v", f"{adapter_dir.resolve()}:/target:ro",
            image, "python", "/runner.py"]


def run(image: str, adapter_dir: pathlib.Path, request: dict, seconds: float = 60) -> list:
    name = f"goodhart-{uuid.uuid4().hex[:12]}"
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        child = subprocess.Popen(_command(name, image, adapter_dir), stdin=subprocess.PIPE, stdout=out, stderr=err)
        try:
            child.communicate(json.dumps(request).encode(), timeout=seconds)
        except subprocess.TimeoutExpired as error:
            raise SandboxError("time limit reached") from error
        finally:
            if child.poll() is None:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=60)
                child.kill()
                child.wait()
        if child.returncode:
            err.seek(0)
            raise SandboxError(f"container exit {child.returncode}: {err.read(4000).decode(errors='replace')[-400:]}")
        out.seek(0)
        raw = out.read(OUTPUT_LIMIT + 1)
    if len(raw) > OUTPUT_LIMIT:
        raise SandboxError("container sent too much output")
    try:
        return json.loads(raw)
    except (ValueError, RecursionError) as error:
        raise SandboxError("container sent invalid output") from error
