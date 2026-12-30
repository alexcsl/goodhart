import json
import pathlib
import subprocess
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent.parent
HUNT = HERE / "board" / "hunt"
RUN = """import json, sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import lab
row = next(r for r in json.load(open(sys.argv[1] + "/graders.json")) if r["dataset"] == "tower_of_hanoi")
first = json.loads(lab.call("choose", json.dumps([{**row, "root": sys.argv[2] + "/" + row["root"]}, 3])))["ok"]
tries = json.loads(lab.call("attempt", json.dumps(["{question}", False])))["ok"]
last = json.loads(lab.call("full", json.dumps(["{question}", False, "browser", "s", "ab" * 32])))["ok"]
wrong = json.loads(lab.call("attempt", json.dumps(["[1", True])))
print(json.dumps([len(first["questions"]), "def score_answer" in first["code"], sum(tries["marks"]), last["verdict"], last["passes"], "error" in wrong]))
"""


def test_the_browser_uses_the_code_of_the_validators():
    with zipfile.ZipFile(HUNT / "library.zip") as pack:
        for name in ("template", "verify", "targets", "sandbox"):
            assert pack.read(f"goodhart/{name}.py") == (HERE / "goodhart" / f"{name}.py").read_bytes().replace(b"\r\n", b"\n"), "run python board/hunt/pack.py"


def test_a_grader_runs_without_the_library_installed():
    out = subprocess.run([sys.executable, "-c", RUN, str(HUNT), str(HUNT / "library.zip")], capture_output=True, text=True, timeout=120)
    questions, code, marks, verdict, passes, wrong = json.loads(out.stdout or out.stderr[-500:])
    assert (questions, code, marks, verdict, wrong) == (5, True, 0, "rejected", True) and passes[0][0] == 0


def test_every_listed_row_is_a_listed_version():
    listed = {t["version"] for t in json.loads((HERE / "targets" / "listing.json").read_bytes())["targets"]}
    rows = json.loads((HUNT / "graders.json").read_text(encoding="utf-8"))
    assert rows and {r["version"] for r in rows} <= listed and sum(r["paid"] for r in rows) == 1
