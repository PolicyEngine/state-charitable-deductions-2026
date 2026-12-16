"""Check the rules that decide whether another machine's parts of the grid count, and the collector
that joins them, by changing one thing at a time in the Mac's reference files.

Run: .venv-2229/bin/python -I microcosm/test_parts.py "$PWD"   (aggregate tables only; no cache)
"""
import contextlib, io, json, shutil, sys, tempfile
from pathlib import Path
import pandas as pd
repo = Path(sys.argv[1]); sys.argv = sys.argv[:1]
sys.path.insert(0, str(repo / "microcosm"))
import aggregate, compare_parts as cmp, grid, grid_part
REF = repo / "microcosm/runner-check/2.229.6/mac"
PARTS = [p for p in grid_part.PARTS if (REF / f"{p}.csv").exists()]
CORE = grid_part.CORE
SHA = json.loads((REF / "state-AZ.json").read_text())["dataset_sha256"]
results = {}

def run(change):
    """compare_parts.main on a copy of the reference with one change made to it."""
    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / "run"; shutil.copytree(REF, d); change(d)
        with contextlib.redirect_stdout(io.StringIO()):
            return cmp.main(REF, d)

def edit(col, how, table="all", group="all", part="state-AZ"):
    def change(d):
        f = d / f"{part}.csv"; t = pd.read_csv(f)
        i = t.index[(t.table == table) & (t.group == group)]; assert len(i) == 1
        t[col] = t[col].astype(float) if t[col].dtype.kind in "if" else t[col]
        t.loc[i, col] = how(t.loc[i[0], col]); t.to_csv(f, index=False)
    return change

def note(key, value, part="state-AZ"):
    def change(d):
        f = d / f"{part}.json"; n = json.loads(f.read_text()); n[key] = value; f.write_text(json.dumps(n))
    return change

def drop_row(d):
    f = d / "state-AZ.csv"; pd.read_csv(f).iloc[:-1].to_csv(f, index=False)

def collect(change, parts=PARTS, version="2.229.6", sha=SHA):
    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / "run"; shutil.copytree(REF, d); change(d)
        try:
            return aggregate.collect(d, parts, version, sha)
        except (AssertionError, FileNotFoundError):
            return None

az = pd.read_csv(REF / "state-AZ.csv"); a = az[az.table == "all"].iloc[0]
core = pd.read_csv(REF / f"{CORE}.csv"); c = core[core.table == "all"].iloc[0]
def band(g): return az[(az.table == "fine agi band") & (az.group == g)].iloc[0]
same = lambda d: None
def alone(d, **change):
    """Add an alone-state-OR part to a run, its hashes changed as asked."""
    n = json.loads((d / "state-OR.json").read_text()); n["sha256"].update(change)
    (d / "alone-state-OR.json").write_text(json.dumps(n))
def found(col, value, table="all", group="all", ref=None):
    """problems() for one cell set to a value."""
    ref = az if ref is None else ref; t = ref.copy(); t.loc[(t.table == table) & (t.group == group), col] = value
    return cmp.problems(ref, t)
# The state savings that put the displayed cents just past the nearest rounding edge and no further.
here = a.saved_state_b / a.gifts_b
edge = min([(round(1000 * here) + s) / 1000 for s in (-0.5, 0.5)], key=lambda e: abs(e - here))
past = (edge + (1e-7 if edge > here else -1e-7)) * a.gifts_b
short = (edge - (1e-7 if edge > here else -1e-7)) * a.gifts_b
shown = lambda out: [p for p in out if p.startswith("displayed state:")]
results.update({
    "six parts in the reference": PARTS == [CORE, "state-AK", "state-AZ", "state-HI", "state-ID", "state-OR"],
    "the parts cover the grid's 54 configurations once": (lambda own: len(own) == len(set(own)) and set(own) == {
        (k, s[0]) for k in ["actual-2026-core", "actual-2025", "actual-2026-decomp", *(f"state-{x}" for x in grid.STATE_FIPS)]
        for s in grid.scenarios(k)})([s for p in grid_part.PARTS for s in grid_part.scenarios(p)
                                      if p == CORE or s != (CORE, "observed")]),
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
    "a national figure that rounds differently is a displayed difference": any(p.startswith("displayed next dollar, all:") for p in
        found("last_dollar_federal_state_mean", c.last_dollar_federal_state_mean + 0.001, ref=core)),
    "national gifts $0.1 billion apart are a displayed difference": any(p.startswith("displayed gifts, $100-150k:") for p in
        found("gifts_b", core[(core.table == "fine agi band") & (core.group == "$100-150k")].gifts_b.iloc[0] + 0.1,
              "fine agi band", "$100-150k", ref=core)),
    "a national average off by 0.02 cents fails": run(edit("average_total", lambda v: v + 0.0002, part=CORE)) == 1,
    "a blank where the reference has a number fails": run(edit("average_total", lambda v: None)) == 1,
    "a missing row fails": run(drop_row) == 1,
    "a missing state fails": run(lambda d: (d / "state-OR.csv").unlink()) == 1,
    "a scenario alone with the same values passes": run(alone) == 0,
    "a scenario alone with one other column fails": run(lambda d: alone(d, **{"state-OR/zero/income_tax": "0" * 64})) == 1,
    "a scenario alone with no shared run to match fails": run(lambda d: (alone(d), (d / "state-OR.json").unlink())) == 1,
    "a part alone runs the same scenarios": grid_part.scenarios("alone-state-OR") == grid_part.scenarios("state-OR"),
    "another model version fails": run(note("policyengine-us", "2.230.0")) == 1,
    "another Microcosm file fails": run(note("dataset_sha256", "0" * 64)) == 1,
    "collect joins the parts in order": (lambda r: r is not None and list(r[1].part) == PARTS
        and list(dict.fromkeys(r[0]["states-population-constant"].placed_in)) == [p[6:] for p in PARTS if p != CORE]
        and len(r[0]["states-population-constant"]) == 18 * 5 and len(r[0]["national"]) == len(core))(collect(same)),
    "collect needs every part": collect(same, PARTS + ["state-WY"]) is None,
    "collect needs every row": collect(drop_row) is None,
    "collect refuses another version": collect(same, version="2.230.0") is None,
    "collect refuses another Microcosm file": collect(note("dataset_sha256", "0" * 64)) is None,
    "collect refuses mixed code": collect(note("code", {"microcosm/grid.py": "other"})) is None,
    "collect refuses mixed machines": collect(note("platform", "Linux aarch64")) is None,
    "collect refuses a state's file under another's name": collect(
        lambda d: shutil.copy(d / "state-OR.csv", d / "state-AZ.csv")) is None,
    "collect refuses a part's provenance under another's name": collect(
        lambda d: shutil.copy(d / "state-OR.json", d / "state-AZ.json")) is None,
})
for k, v in results.items(): print("PASS" if v else "FAIL", k)
sys.exit(0 if all(results.values()) else 1)
