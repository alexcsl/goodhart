"""Run the acceptance test once: python scripts/check.py <target id> <template file> [beacon]"""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from goodhart import targets, verify
from goodhart.template import parse

start = time.monotonic()
receipt = verify.check(targets.load_all()[sys.argv[1]], parse(pathlib.Path(sys.argv[2]).read_bytes()),
                       "local", "local", sys.argv[3] if len(sys.argv) > 3 else "local")
print(json.dumps(json.loads(receipt.canonical()), indent=2))
print(f"{time.monotonic() - start:.1f} seconds", file=sys.stderr)
