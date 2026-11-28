"""Run one configuration of the Microcosm giving-subsidy grid.

Every run uses the certified bundle (policyengine 6.20.3: PolicyEngine US 2.2.2
on the Microcosm release populace-us-2024-spm-20260915). A run builds a fresh
simulation, sets the giving inputs (and, for a state configuration, the state),
and computes federal, state and local income tax for every tax unit.

Giving inputs, set explicitly in every run so all runs are treated alike:
  observed  each person's cash and non-cash gifts as the model carries them to
            the run's year
  zero      no gifts by anyone
  +bump     the tax unit's head (or, in a unit with no head, its first member)
            gives `bump` more dollars in cash

A configuration's scenarios run one after another in this process; each
simulation is freed before the next starts (one is about 12 GB). Tax-unit
results go to <cache>/<config>/<scenario>.pkl.gz (git-ignored: record-level
model output stays off the repository); aggregate.py turns them into the
tables the repository keeps. A scenario whose file exists is skipped, so a
configuration can be resumed.

Configurations:
  actual-2026-core     households in their own states, 2026 law
  actual-2026-decomp   2026 law with each P.L. 119-21 charitable change undone
  actual-2025          households in their own states, 2025 law
  state-XX             every household placed in state XX (two-letter code),
                       county left blank so the model uses the state's first
                       county; 2026 law

Run: heavy_run.sh giving-<config> .venv-bundle/bin/python -I microcosm/grid.py <config>
"""

import gc
import json
import os
import resource
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import policyengine as pe
from policyengine_core.reforms import Reform

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"
BUMP = 100.0
START_AT_GB = 72.0  # free disk (1e9 bytes) needed to start a configuration
STOP_BELOW_GB = 70.3  # free disk below which a running configuration stops

STATE_FIPS = {
    "AL": 1, "AK": 2, "AZ": 4, "AR": 5, "CA": 6, "CO": 8, "CT": 9, "DE": 10, "DC": 11,
    "FL": 12, "GA": 13, "HI": 15, "ID": 16, "IL": 17, "IN": 18, "IA": 19, "KS": 20,
    "KY": 21, "LA": 22, "ME": 23, "MD": 24, "MA": 25, "MI": 26, "MN": 27, "MS": 28,
    "MO": 29, "MT": 30, "NE": 31, "NV": 32, "NH": 33, "NJ": 34, "NM": 35, "NY": 36,
    "NC": 37, "ND": 38, "OH": 39, "OK": 40, "OR": 41, "PA": 42, "RI": 44, "SC": 45,
    "SD": 46, "TN": 47, "TX": 48, "UT": 49, "VT": 50, "VA": 51, "WA": 53, "WV": 54,
    "WI": 55, "WY": 56,
}

FOREVER = "2026-01-01.2100-12-31"
FILERS = ["JOINT", "SINGLE", "SEPARATE", "HEAD_OF_HOUSEHOLD", "SURVIVING_SPOUSE"]
REFORMS = {
    "no_170p": {f"gov.irs.deductions.itemized.charity.non_itemizers_amount.{f}": {FOREVER: 0}
                for f in FILERS},
    "no_floor": {"gov.irs.deductions.itemized.charity.floor.applies": {FOREVER: False}},
    "no_68": {"gov.irs.deductions.itemized.limitation.obbb.applies": {FOREVER: False}},
}
REFORMS["no_all"] = {**REFORMS["no_170p"], **REFORMS["no_floor"], **REFORMS["no_68"]}

TAXES = ["income_tax", "state_income_tax", "local_income_tax"]
DESCRIBE = [  # tax-unit variables saved from every unbumped run
    "adjusted_gross_income", "taxable_income", "tax_unit_itemizes", "filing_status",
    "charitable_deduction", "charitable_deduction_for_non_itemizers",
    "itemized_taxable_income_deductions", "salt_deduction", "tax_unit_state",
]
# A state placement changes no federal AGI or filing status, so a state configuration
# keeps only what the state can move.
DESCRIBE_STATE = ["tax_unit_itemizes", "charitable_deduction", "salt_deduction", "tax_unit_state"]


def scenarios(config):
    """(name, year, giving, bump, reform) for a configuration."""
    pair = lambda tag, year, giving, reform=None: [
        (f"{tag}", year, giving, 0.0, reform),
        (f"{tag}_bump", year, giving, BUMP, reform),
    ]
    if config == "actual-2026-core" or config.startswith("state-"):
        return pair("observed", 2026, "observed") + pair("zero", 2026, "zero")
    if config == "actual-2026-decomp":
        out = []
        for r in REFORMS:
            out += pair(f"observed_{r}", 2026, "observed", r)
        return out
    if config == "actual-2025":
        return pair("observed", 2025, "observed") + pair("zero", 2025, "zero")
    raise SystemExit(f"unknown configuration {config}")


def log(msg):
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**30
    print(f"[{time.strftime('%H:%M:%S')}] {msg} (peak RSS {peak:.1f} GB)", file=sys.stderr, flush=True)


def new_sim(reform=None):
    if reform is None:
        return pe.us.managed_microsimulation()
    return pe.us.managed_microsimulation(reform=Reform.from_dict(REFORMS[reform], country_id="us"))


def giving_inputs(year):
    """Observed gifts for the year and the one-member-per-tax-unit bump flag."""
    sim = new_sim()
    cash = np.asarray(sim.calc("charitable_cash_donations", period=year).values, dtype=np.float64)
    noncash = np.asarray(sim.calc("charitable_non_cash_donations", period=year).values, dtype=np.float64)
    head = np.asarray(sim.calc("is_tax_unit_head", period=year).values, dtype=bool)
    tuid = np.asarray(sim.calc("person_tax_unit_id", period=year).values)
    del sim
    gc.collect()
    people = pd.DataFrame({"tuid": tuid, "head": head})
    has_head = people.groupby("tuid")["head"].transform("any").to_numpy()
    candidate = head | ~has_head
    rank = people.assign(c=candidate).groupby("tuid")["c"].cumsum().to_numpy()
    flag = candidate & (rank == 1)
    counts = pd.Series(flag).groupby(tuid).sum()
    assert (counts == 1).all(), f"bump flag not one per tax unit: {counts.value_counts().to_dict()}"
    return cash, noncash, flag


def run_one(config, name, year, giving, bump, reform, inputs):
    cash, noncash, flag = inputs
    sim = new_sim(reform)
    if config.startswith("state-"):
        st = config.split("-", 1)[1]
        n_hh = len(sim.calc("household_id", period=year))
        sim.set_input("state_fips", year, np.full(n_hh, STATE_FIPS[st], dtype=np.int64))
        sim.set_input("county_fips", year, np.array([""] * n_hh, dtype=object))
    if giving == "zero":
        c, nc = np.zeros_like(cash), np.zeros_like(noncash)
    else:
        c, nc = cash.copy(), noncash.copy()
    c = c + bump * flag
    sim.set_input("charitable_cash_donations", year, c.astype(np.float32))
    sim.set_input("charitable_non_cash_donations", year, nc.astype(np.float32))

    first = sim.calc("income_tax", period=year)
    cols = {"tax_unit_id": sim.calc("tax_unit_id", period=year).values,
            "weight": first.weights.values}
    cols["income_tax"] = first.values
    for t in TAXES[1:]:
        cols[t] = sim.calc(t, period=year).values
    cols["gift_cash"] = sim.calc("charitable_cash_donations", period=year, map_to="tax_unit").values
    cols["gift_noncash"] = sim.calc("charitable_non_cash_donations", period=year, map_to="tax_unit").values
    if bump == 0:
        for v in (DESCRIBE_STATE if config.startswith("state-") else DESCRIBE):
            vals = sim.calc(v, period=year).values
            cols[v] = vals.decode_to_str() if hasattr(vals, "decode_to_str") else vals
    if config.startswith("state-") and bump == 0:
        states = pd.Series(np.asarray(cols["tax_unit_state"]).astype(str)).value_counts().to_dict()
        counties = pd.Series(np.asarray(sim.calc("county_str", period=year).values).astype(str)).value_counts().head(3).to_dict()
        log(f"{config}/{name}: tax_unit_state {states}; top counties {counties}")
        st = config.split("-", 1)[1]
        assert set(states) == {st}, f"placement failed: tax units in {sorted(states)} for {config}"
    del sim
    gc.collect()
    return compact(pd.DataFrame(cols))


def compact(df):
    """float32 values, int32 ids and categorical strings keep the cache small."""
    for c in df.columns:
        if df[c].dtype.kind == "f":
            df[c] = df[c].astype(np.float32)
        elif df[c].dtype.kind in "iu":
            df[c] = df[c].astype(np.int32)
        elif df[c].dtype.kind in "Ob":
            if df[c].dtype.kind == "O":
                df[c] = df[c].astype(str).astype("category")
    return df


def free_gb():
    st = os.statvfs(str(Path.home()))
    return st.f_bavail * st.f_frsize / 1e9


def disk_guard():
    """Fleet ops' disk lines (2026-11-28): start only at >= 72 GB free; stop below 70.3."""
    while True:
        if free_gb() < STOP_BELOW_GB:
            log(f"free disk {free_gb():.2f} GB < {STOP_BELOW_GB}: stopping (finished scenarios are kept)")
            os._exit(3)
        time.sleep(30)


def main(config):
    if free_gb() < START_AT_GB:
        log(f"{config}: free disk {free_gb():.2f} GB < {START_AT_GB}; not starting")
        sys.exit(2)
    threading.Thread(target=disk_guard, daemon=True).start()
    out_dir = CACHE / config
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [s for s in scenarios(config) if not (out_dir / f"{s[0]}.pkl.gz").exists()]
    if not todo:
        log(f"{config}: all scenarios already done")
        return
    inputs = {}
    for name, year, giving, bump, reform in todo:
        if year not in inputs:
            inputs[year] = giving_inputs(year)
        t = time.time()
        df = run_one(config, name, year, giving, bump, reform, inputs[year])
        tmp = out_dir / f"{name}.pkl.gz.tmp"
        df.to_pickle(tmp, compression="gzip")
        tmp.rename(out_dir / f"{name}.pkl.gz")
        size = (out_dir / f"{name}.pkl.gz").stat().st_size / 1e6
        log(f"{config}/{name}: {len(df)} tax units in {time.time() - t:.0f}s, {size:.1f} MB")
    meta = {"config": config, "bundle": "policyengine 6.20.3 / policyengine-us 2.2.2 / populace-us-2024-spm-20260915",
            "bump": BUMP, "finished": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
