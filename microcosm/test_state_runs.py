"""Check the rules that decide whether another machine's state rows count, and the collector that
joins them, by changing one thing at a time in the Mac's reference files.

Run: .venv-2229/bin/python -I microcosm/test_state_runs.py "$PWD"   (aggregate tables only; no cache)
"""
import contextlib, io, json, shutil, sys, tempfile
from pathlib import Path
import pandas as pd
repo = Path(sys.argv[1]); sys.argv = sys.argv[:1]
sys.path.insert(0, str(repo / "microcosm"))
import aggregate, compare_state_runs as cmp
REF = repo / "microcosm/runner-check/2.229.6/mac"
STATES = sorted(p.stem for p in REF.glob("??.csv"))
SHA = json.loads((REF / "AZ.json").read_text())["dataset_sha256"]
results = {}

def run(change):
    """compare_state_runs.main on a copy of the reference with one change made to it."""
    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / "run"; shutil.copytree(REF, d); change(d)
        with contextlib.redirect_stdout(io.StringIO()):
            return cmp.main(REF, d)

def edit(col, how, table="all", group="all", st="AZ"):
    def change(d):
        f = d / f"{st}.csv"; t = pd.read_csv(f)
        i = t.index[(t.table == table) & (t.group == group)]; assert len(i) == 1
        t[col] = t[col].astype(float) if t[col].dtype.kind in "if" else t[col]
        t.loc[i, col] = how(t.loc[i[0], col]); t.to_csv(f, index=False)
    return change

def note(key, value, st="AZ"):
    def change(d):
        f = d / f"{st}.json"; n = json.loads(f.read_text()); n[key] = value; f.write_text(json.dumps(n))
    return change

def drop_row(d):
    f = d / "AZ.csv"; pd.read_csv(f).iloc[:-1].to_csv(f, index=False)

def collect(change, states=STATES, version="2.229.6", sha=SHA):
    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / "run"; shutil.copytree(REF, d); change(d)
        try:
            table, notes = aggregate.collect_states(d, states, version, sha)
        except (AssertionError, FileNotFoundError):
            return None
        return table, notes

az = pd.read_csv(REF / "AZ.csv"); a = az[az.table == "all"].iloc[0]
def band(g): return az[(az.table == "fine agi band") & (az.group == g)].iloc[0]
same = lambda d: None
def found(col, value, table="all", group="all"):
    """problems() for one cell set to a value."""
    t = az.copy(); t.loc[(t.table == table) & (t.group == group), col] = value
    return cmp.problems(az, t)
# The state savings that put the displayed cents just past the nearest rounding edge and no further.
here = a.saved_state_b / a.gifts_b
edge = min([(round(1000 * here) + s) / 1000 for s in (-0.5, 0.5)], key=lambda e: abs(e - here))
past = (edge + (1e-7 if edge > here else -1e-7)) * a.gifts_b
short = (edge - (1e-7 if edge > here else -1e-7)) * a.gifts_b
shown = lambda out: [p for p in out if p.startswith("displayed state:")]
results.update({
    "five states in the reference": STATES == ["AK", "AZ", "HI", "ID", "OR"],
    "an exact copy passes": run(same) == 0,
    "columns with other hashes alone pass": run(note("sha256", {})) == 0,
    "an average off by 0.005 cents passes": run(edit("average_total", lambda v: v + 0.00005)) == 0,
    "an average off by 0.02 cents fails": run(edit("average_total", lambda v: v + 0.0002)) == 1,
    "a $100-step rate off by 0.05 cents passes": run(edit("last_dollar_total_mean", lambda v: v + 0.0005)) == 0,
    "a $100-step rate off by 0.2 cents fails": run(edit("last_dollar_total_mean", lambda v: v - 0.002)) == 1,
    "a state figure just past a rounding edge is a displayed difference": len(shown(found("saved_state_b", past))) == 1,
    "a state figure just short of the edge is not": shown(found("saved_state_b", short)) == [],
    "a band that rounds differently is a displayed difference": any(p.startswith("displayed state, $100-150k:") for p in
        found("average_state", band("$100-150k").average_state + 0.001, "fine agi band", "$100-150k")),
    "savings off by 0.1% of gifts fail": run(edit("saved_local_b", lambda v: v + 0.001 * a.gifts_b)) == 1,
    "gifts off by 0.1% fail": run(edit("gifts_b", lambda v: v * 1.001)) == 1,
    "100 more tax units fail": run(edit("tax_units_m", lambda v: v + 0.0001)) == 1,
    "one more giving record fails": run(edit("giver_records", lambda v: v + 1)) == 1,
    "a blank where the reference has a number fails": run(edit("average_total", lambda v: None)) == 1,
    "a missing row fails": run(drop_row) == 1,
    "a missing state fails": run(lambda d: (d / "OR.csv").unlink()) == 1,
    "another model version fails": run(note("policyengine-us", "2.230.0")) == 1,
    "another Microcosm file fails": run(note("dataset_sha256", "0" * 64)) == 1,
    "collect joins the states in order": (lambda r: r is not None and list(dict.fromkeys(r[0].placed_in)) == STATES
        and len(r[0]) == 18 * len(STATES) and list(r[1].state) == STATES)(collect(same)),
    "collect needs every state": collect(same, STATES + ["AL"]) is None,
    "collect needs every row": collect(drop_row) is None,
    "collect refuses another version": collect(same, version="2.230.0") is None,
    "collect refuses another Microcosm file": collect(note("dataset_sha256", "0" * 64)) is None,
    "collect refuses mixed code": collect(note("code", {"microcosm/grid.py": "other"})) is None,
    "collect refuses mixed machines": collect(note("platform", "Linux aarch64")) is None,
    "collect refuses a state's file under another's name": collect(
        lambda d: shutil.copy(d / "OR.csv", d / "AZ.csv")) is None,
})
for k, v in results.items(): print("PASS" if v else "FAIL", k)
sys.exit(0 if all(results.values()) else 1)
