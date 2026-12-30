"""Check how grid.py splits work between processes, without running the tax model.

A copy of grid.py runs in a temporary folder with run_one, giving_inputs and the
dataset check replaced, so children start and write files as in a real run.

Run: .venv-2229/bin/python -I microcosm/test_grid.py
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUB = '''
class ScenarioRows(list):
    """Just the operations run_scenario needs from its synthetic result."""
    def to_pickle(self, path, compression):
        import gzip, pickle
        assert compression == "gzip"
        with gzip.open(path, "wb") as f:
            pickle.dump(list(self), f)

def check_dataset(): pass
def free_gb(): return float(os.environ.get("T_FREE", "70"))
START_AT_GB, STOP_BELOW_GB = 64.5, 62.3
def giving_inputs(year): return {"year": year}
def run_one(config, name, year, giving, bump, reform, inputs):
    with open(os.environ["T_LOG"], "a") as f: print(config, name, os.getpid(), file=f)
    if name == os.environ.get("T_FAIL"): raise RuntimeError("stub failure")
    if name == os.environ.get("T_KILL"): os.kill(os.getpid(), 9)
    if name == os.environ.get("T_HOG"):
        import numpy as np
        np.ones(int(1.5 * 2**27)).sum()
    if name == os.environ.get("T_SLOW"): time.sleep(5)
    return ScenarioRows([{"x": 1.0}])
'''
fails = 0


def check(label, ok, detail=""):
    global fails
    fails += not ok
    print("PASS" if ok else "FAIL", label, "" if ok else detail)


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    (d / "microcosm").mkdir()
    g = d / "microcosm/scenario_fixture.py"
    src = (HERE / "grid.py").read_text()
    # The fixture exercises child dispatch, file publication and resource checks.
    # Avoid loading the tax and analysis libraries in every synthetic child.
    for line in ("import numpy as np", "import pandas as pd", "from policyengine_core.reforms import Reform"):
        src = src.replace(line + "\n", "")
    mark = 'if __name__ == "__main__":'
    assert src.count(mark) == 1
    g.write_text(src.replace(mark, STUB + mark))
    n = 0

    def run(*args, **env):
        global n
        n += 1
        log = d / f"log{n}"
        log.touch()
        r = subprocess.run([sys.executable, "-I", str(g), *args], capture_output=True, text=True,
                           env={**os.environ, "HOME": str(d), "T_LOG": str(log), **env})
        return r, [l.split() for l in log.read_text().splitlines()]

    def cfg(c):
        return next(iter((d / "microcosm/cache").glob(f"*/{c}")))

    r, rows = run("actual-2026-decomp", T_FAIL="zero_no_floor")
    check("a failing child stops the configuration", r.returncode == 1 and len(rows) == 8, (r.returncode, len(rows)))
    check("a failed configuration writes no meta.json", not (cfg("actual-2026-decomp") / "meta.json").exists())
    r, rows = run("actual-2026-decomp")
    check("a rerun resumes at the failed scenario", r.returncode == 0 and len(rows) == 13 and rows[0][1] == "zero_no_floor",
          (r.returncode, len(rows), r.stderr[-400:]))
    check("each national scenario has its own process", len({x[2] for x in rows}) == len(rows))
    check("all 20 files and meta.json are there", len(list(cfg("actual-2026-decomp").glob("*.pkl.gz"))) == 20
          and json.loads((cfg("actual-2026-decomp") / "meta.json").read_text())["config"] == "actual-2026-decomp")
    r, rows = run("state-OR")
    check("a state placement runs in one process", r.returncode == 0 and len(rows) == 5 and len({x[2] for x in rows}) == 1,
          (r.returncode, rows))
    r, rows = run("actual-2025", T_KILL="observed_bump")
    check("a killed child fails the configuration", r.returncode == 1 and len(rows) == 2
          and not (cfg("actual-2025") / "meta.json").exists(), (r.returncode, rows))
    r, rows = run("actual-2025", "zero", T_FREE="63")
    check("a child runs between the two disk lines", r.returncode == 0 and len(rows) == 1, (r.returncode, r.stderr[-300:]))
    r, rows = run("actual-2025", "zero_bump", T_FREE="62", T_SLOW="zero_bump")
    check("a child stops below the lower disk line with exit 3", r.returncode == 3
          and not (cfg("actual-2025") / "zero_bump.pkl.gz").exists(), (r.returncode, r.stderr[-300:]))
    r, rows = run("actual-2025", T_FREE="64")
    check("a configuration doesn't start below the upper line", r.returncode == 2 and not rows, (r.returncode, rows))
    left = len(list(cfg("actual-2025").glob("*.pkl.gz")))
    steps = []
    while not (cfg("actual-2025") / "meta.json").exists() and len(steps) < 6:
        r, rows = run("actual-2025", "--next")
        steps.append((r.returncode, len(rows), len(list(cfg("actual-2025").glob("*.pkl.gz")))))
    check("--next runs one scenario a call and writes meta.json after the last",
          left == 2 and steps == [(0, 1, 3), (0, 1, 4), (0, 1, 5)], (left, steps))
    (cfg("actual-2025") / "meta.json").unlink()
    (cfg("actual-2025") / "zero_share.pkl.gz").unlink()
    r, rows = run("actual-2025", "--next", T_FAIL="zero_share")
    check("--next fails when its scenario fails", r.returncode == 1 and len(rows) == 1
          and not (cfg("actual-2025") / "meta.json").exists(), (r.returncode, rows))
    r, rows = run("actual-2025", "no_such")
    check("an unknown scenario is refused", r.returncode == 1 and not rows, (r.returncode, rows))
    r, rows = run("actual-2025", "zero_share", T_HOG="zero_share")
    m = re.search(r"peak footprint ([\d.]+) GiB", r.stderr)
    check("the log's footprint counts 1.5 GiB of memory used", bool(m) and 1.5 <= float(m[1]) < 2.2, r.stderr[-300:])
    r, rows = run("actual-2025", "zero_share")
    m = re.search(r"peak footprint ([\d.]+) GiB", r.stderr)
    check("and stays small without it", bool(m) and float(m[1]) < 0.8, r.stderr[-300:])
    marker = d / "refused"
    r, rows = run("state-CA", T_FREE="60", GATE_REFUSED_FILE=str(marker))
    check("a pre-start disk refusal marks the slot for retry",
          r.returncode == 2 and not rows and marker.is_file(), (r.returncode, rows))
sys.exit(1 if fails else 0)
