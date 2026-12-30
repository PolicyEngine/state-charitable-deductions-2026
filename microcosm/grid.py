"""Run one configuration of the Microcosm giving-subsidy grid.

Every run reads the same Microcosm file, the release
populace-us-2024-spm-20260915 (populace_us_2024.h5, sha256 6496cc43...),
and computes federal, state and local income tax for every tax unit under
the policyengine-us version installed in the interpreter that runs it:

  .venv-bundle/bin/python  policyengine 6.20.3, the certified bundle
                           (policyengine-us 2.2.2), through
                           pe.us.managed_microsimulation
  .venv/bin/python         policyengine-us 2.154.1, the release the law
                           audit compared, through policyengine_us's own
                           Microsimulation on the same file. policyengine-us
                           2.154.1 pins this file's hash as its own default
                           dataset; this script loads it by path and checks
                           the hash, so nothing is downloaded.

Results go to cache/<policyengine-us version>/<config>/<scenario>.pkl.gz
(git-ignored: record-level model output stays off the repository), so runs
under different versions never mix. aggregate.py turns them into the tables
the repository keeps. A scenario whose file exists is skipped, so a
configuration can be resumed.

Giving inputs, set explicitly in every run so all runs are treated alike:
  observed  each person's cash and non-cash gifts as the model carries them
            to the run's year
  zero      no gifts by anyone
  +bump     the tax unit's head (or, in a unit with no head, its first
            member) gives `BUMP` more dollars in cash
  share     no gifts except a cash gift by the head equal to SHARE of the
            tax unit's adjusted gross income (none when AGI is not positive).
            The gift is fixed from the households-in-their-own-states run of
            the same year, so every state placement prices the same gifts.

Configurations:
  actual-2026-core     households in their own states, 2026 law
  actual-2026-decomp   2026 law with each P.L. 119-21 charitable change undone
  actual-2025          households in their own states, 2025 law
  state-XX             every household placed in state XX (two-letter code),
                       county left blank so the model uses the state's first
                       county; 2026 law

The national configurations (actual-*) run each scenario in a process of its own, so
one scenario's memory is gone before the next starts: 20 scenarios in one process passed
heavy_run.sh's 24 GiB ceiling on 2026-12-15. State placements stay well under it and run
in one process.

Run: heavy_run.sh giving-<config> <python> -I microcosm/grid.py <config>
     grid.py <config> --next runs only the first unfinished scenario; run_grid.sh uses it for the
     national configurations, so each scenario takes its own heavy slot
     grid.py <config> <scenario> is the form a national configuration uses for each child
"""

import ctypes
import gc
import hashlib
import importlib.metadata as md
import json
import os
import re
import resource
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
from policyengine_core.reforms import Reform

try:  # the certified bundle, when this interpreter has it
    import policyengine as pe
except ImportError:
    pe = None

HERE = Path(__file__).resolve().parent
PE_US = md.version("policyengine-us")
CACHE = HERE / "cache" / PE_US
DATASET = (HERE.parent / "data/releases/microcosm-us-2024-national/"
           "populace-us-2024-spm-20260915/populace_us_2024.h5")
DATASET_SHA256 = "6496cc4393d4d3c6574f76eca231de5898c803b9067645591fd5c4d3e65aee84"
BUMP = 100.0
SHARE = 0.02


def disk_line(name, default):
    """A free-disk line in GB (1e9 bytes) from the environment, where a batch sets its own."""
    text = os.environ.get(name) or default
    if not re.fullmatch(r"\d+(\.\d+)?", text):
        raise SystemExit(f"{name} must be a plain number of GB, not {text!r}")
    return float(text)


START_AT_GB = disk_line("START_AT_GB", "64.5")  # needed to start a configuration
STOP_BELOW_GB = disk_line("STOP_BELOW_GB", "62.3")  # a running configuration stops below this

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
ITEM = "gov.irs.deductions.itemized"
REFORMS = {
    "no_170p": {f"{ITEM}.charity.non_itemizers_amount.{f}": {FOREVER: 0} for f in FILERS},
    "no_floor": {f"{ITEM}.charity.floor.applies": {FOREVER: False}},
    # The whole section 68 limit off from 2026, as in 2018-2025. Turning off only
    # limitation.obbb.applies would bring back the pre-2018 limit instead.
    "no_68": {f"{ITEM}.limitation.applies": {FOREVER: False}},
}
REFORMS["no_all"] = {**REFORMS["no_170p"], **REFORMS["no_floor"], **REFORMS["no_68"]}

# Tax-unit taxes saved from every run. state_income_tax is after refundable
# credits. local_income_tax_before_refundable_credits is the local total that
# household tax uses in 2.154.1 (NYC, Maryland counties, Indiana counties,
# Yonkers, Philadelphia and others); in 2.2.2 NYC and Maryland county tax sit
# inside state_income_tax instead, so only state + local compares across versions.
TAXES = ["income_tax", "state_income_tax", "local_income_tax_before_refundable_credits",
         "local_income_tax"]
DESCRIBE = [  # tax-unit variables saved from every unbumped run
    "adjusted_gross_income", "taxable_income", "tax_unit_itemizes", "filing_status",
    "charitable_deduction", "charitable_deduction_for_non_itemizers",
    "itemized_taxable_income_deductions", "salt_deduction", "tax_unit_state",
]
# A state placement changes no federal AGI or filing status, so a state
# configuration keeps only what the state can move.
DESCRIBE_STATE = ["tax_unit_itemizes", "charitable_deduction", "salt_deduction", "tax_unit_state"]


def scenarios(config):
    """(name, year, giving, bump, reform) for a configuration."""
    def pair(tag, year, giving, reform=None):
        return [(tag, year, giving, 0.0, reform), (f"{tag}_bump", year, giving, BUMP, reform)]

    def core(year, reform=None, suffix=""):
        return (pair(f"observed{suffix}", year, "observed", reform)
                + pair(f"zero{suffix}", year, "zero", reform)
                + [(f"zero_share{suffix}", year, "share", 0.0, reform)])

    if config == "actual-2026-core" or config.startswith("state-"):
        return core(2026)
    if config == "actual-2026-decomp":
        out = []
        for r in REFORMS:
            out += core(2026, r, f"_{r}")
        return out
    if config == "actual-2025":
        return core(2025)
    raise SystemExit(f"unknown configuration {config}")


def peak_footprint_gib():
    """This process's highest physical footprint so far, which counts compressed pages.

    heavy_run.sh's memory ceiling reads the footprint; under memory pressure resident size
    falls while the footprint doesn't. The value is ri_lifetime_max_phys_footprint from
    macOS's proc_pid_rusage (RUSAGE_INFO_V4: a 16-byte uuid, then 64-bit fields, of which
    it is the 29th). None where that call isn't available.
    """
    try:
        buf = (ctypes.c_uint64 * 64)()
        if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(os.getpid(), 4, ctypes.byref(buf)) != 0:
            return None
        return buf[2 + 28] / 2**30
    except (OSError, AttributeError):
        return None


def log(msg):
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**30
    fp = peak_footprint_gib()
    peak = f"peak RSS {rss:.1f} GiB" + ("" if fp is None else f", peak footprint {fp:.1f} GiB")
    print(f"[{time.strftime('%H:%M:%S')}] {msg} ({peak})", file=sys.stderr, flush=True)


def check_dataset():
    """The file this run reads must be the Microcosm release named above."""
    h = hashlib.sha256()
    with open(DATASET, "rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            h.update(block)
    assert h.hexdigest() == DATASET_SHA256, f"{DATASET} has sha256 {h.hexdigest()}"


def new_sim(reform=None):
    kwargs = {} if reform is None else {"reform": Reform.from_dict(REFORMS[reform], country_id="us")}
    if pe is not None:
        sim = pe.us.managed_microsimulation(**kwargs)
        bundle = sim.policyengine_bundle
        assert bundle["model_package"] == "policyengine-us", bundle["model_package"]
        assert bundle["model_version"] == PE_US, (bundle["model_version"], PE_US)
        return sim
    from policyengine_us import Microsimulation
    return Microsimulation(dataset=str(DATASET), **kwargs)


def provenance():
    out = {"policyengine-us": PE_US, "policyengine-core": md.version("policyengine-core"),
           "dataset_file": "populace-us-2024-spm-20260915/populace_us_2024.h5",
           "dataset_sha256": DATASET_SHA256}
    if pe is not None:
        out["policyengine"] = md.version("policyengine")
        out["route"] = "policyengine.us.managed_microsimulation (certified bundle)"
    else:
        out["route"] = "policyengine_us.Microsimulation(dataset=<file>), hash checked"
    return out


def giving_inputs(year):
    """Observed gifts, the bump flag, the share gift and fixed inputs for a year.

    Computed once per version and year from the households-in-their-own-states
    run and kept in the cache, so every configuration uses the same arrays.
    """
    path = CACHE / f"inputs-{year}.npz"
    if path.exists():
        z = np.load(path)
        return {k: z[k] for k in z.files}
    sim = new_sim()
    cash = np.asarray(sim.calc("charitable_cash_donations", period=year).values, dtype=np.float64)
    noncash = np.asarray(sim.calc("charitable_non_cash_donations", period=year).values, dtype=np.float64)
    head = np.asarray(sim.calc("is_tax_unit_head", period=year).values, dtype=bool)
    tuid = np.asarray(sim.calc("person_tax_unit_id", period=year).values)
    agi_person = np.asarray(sim.calc("adjusted_gross_income", period=year, map_to="person").values,
                            dtype=np.float64)
    # Oregon's kicker credit is a share of the prior year's tax. The model uses
    # this year's tax as a stand-in when the input is missing, so a gift would
    # cut its own year's kicker; fix it at the observed-giving value.
    or_prior = np.asarray(sim.calc("or_income_tax_before_credits", period=year).values, dtype=np.float64)
    agi_unit = np.asarray(sim.calc("adjusted_gross_income", period=year).values, dtype=np.float64)
    del sim
    gc.collect()
    people = pd.DataFrame({"tuid": tuid, "head": head})
    has_head = people.groupby("tuid")["head"].transform("any").to_numpy()
    candidate = head | ~has_head
    rank = people.assign(c=candidate).groupby("tuid")["c"].cumsum().to_numpy()
    flag = candidate & (rank == 1)
    counts = pd.Series(flag).groupby(tuid).sum()
    assert (counts == 1).all(), f"bump flag not one per tax unit: {counts.value_counts().to_dict()}"
    share_gift = np.where(flag, SHARE * np.maximum(agi_person, 0.0), 0.0)
    # One gift per tax unit, of SHARE of that unit's positive AGI.
    assert np.isclose(share_gift.sum(), SHARE * np.maximum(agi_unit, 0.0).sum(), rtol=1e-9), \
        "share gift does not match SHARE x tax-unit AGI"
    out = {"cash": cash, "noncash": noncash, "flag": flag, "share_gift": share_gift, "or_prior": or_prior}
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CACHE / f"inputs-{year}.tmp.npz"
    np.savez_compressed(tmp, **out)
    tmp.rename(path)
    return out


def run_one(config, name, year, giving, bump, reform, inputs):
    sim = new_sim(reform)
    if config.startswith("state-"):
        st = config.split("-", 1)[1]
        n_hh = len(sim.calc("household_id", period=year))
        sim.set_input("state_fips", year, np.full(n_hh, STATE_FIPS[st], dtype=np.int64))
        sim.set_input("county_fips", year, np.array([""] * n_hh, dtype=object))
    if giving == "zero":
        c, nc = np.zeros_like(inputs["cash"]), np.zeros_like(inputs["noncash"])
    elif giving == "share":
        c, nc = inputs["share_gift"].copy(), np.zeros_like(inputs["noncash"])
    else:
        c, nc = inputs["cash"].copy(), inputs["noncash"].copy()
    c = c + bump * inputs["flag"]
    sim.set_input("charitable_cash_donations", year, c.astype(np.float32))
    sim.set_input("charitable_non_cash_donations", year, nc.astype(np.float32))
    sim.set_input("or_tax_before_credits_in_prior_year", year, inputs["or_prior"].astype(np.float32))

    first = sim.calc("income_tax", period=year)
    cols = {"tax_unit_id": sim.calc("tax_unit_id", period=year).values,
            "weight": first.weights.values}
    cols["income_tax"] = first.values
    for t in TAXES[1:]:
        cols[t] = sim.calc(t, period=year).values
    cols["gift_cash"] = sim.calc("charitable_cash_donations", period=year, map_to="tax_unit").values
    cols["gift_noncash"] = sim.calc("charitable_non_cash_donations", period=year, map_to="tax_unit").values
    if bump == 0 and giving != "share":
        for v in (DESCRIBE_STATE if config.startswith("state-") else DESCRIBE):
            vals = sim.calc(v, period=year).values
            cols[v] = vals.decode_to_str() if hasattr(vals, "decode_to_str") else vals
    if config.startswith("state-") and "tax_unit_state" in cols:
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
        elif df[c].dtype.kind == "O":
            df[c] = df[c].astype(str).astype("category")
    return df


def free_gb():
    st = os.statvfs(str(Path.home()))
    return st.f_bavail * st.f_frsize / 1e9


def disk_guard():
    """Stop the run when free disk falls below STOP_BELOW_GB."""
    while True:
        if free_gb() < STOP_BELOW_GB:
            log(f"free disk {free_gb():.2f} GB < {STOP_BELOW_GB}: stopping (finished scenarios are kept)")
            os._exit(3)
        time.sleep(30)


def run_scenario(config, scenario, inputs):
    """Compute one scenario and write its file."""
    name, year, giving, bump, reform = scenario
    out_dir = CACHE / config
    if year not in inputs:
        inputs[year] = giving_inputs(year)
    t = time.time()
    df = run_one(config, name, year, giving, bump, reform, inputs[year])
    tmp = out_dir / f"{name}.pkl.gz.tmp"
    df.to_pickle(tmp, compression="gzip")
    tmp.rename(out_dir / f"{name}.pkl.gz")
    size = (out_dir / f"{name}.pkl.gz").stat().st_size / 1e6
    log(f"{config}/{name}: {len(df)} tax units in {time.time() - t:.0f}s, {size:.1f} MB")


def start_disk_guard():
    threading.Thread(target=disk_guard, daemon=True).start()


def child(config, name):
    """Run one scenario of a configuration its parent has already cleared to start."""
    matches = [s for s in scenarios(config) if s[0] == name]
    if len(matches) != 1:
        raise SystemExit(f"{config} has no scenario {name}")
    start_disk_guard()
    run_scenario(config, matches[0], {})


def main(config, only_next=False):
    if free_gb() < START_AT_GB:
        log(f"{config}: free disk {free_gb():.2f} GB < {START_AT_GB}; not starting")
        # Signal the runner just as gate_then.zsh does. Exit 2 alone isn't retryable.
        if marker := os.environ.get("GATE_REFUSED_FILE"):
            Path(marker).touch()
        sys.exit(2)
    if os.path.exists(os.path.expanduser("~/reviews/fleet-ops/WRITE_STOP")):
        log(f"{config}: Fleet ops' WRITE_STOP is up; not starting")
        sys.exit(2)
    check_dataset()
    out_dir = CACHE / config
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [s for s in scenarios(config) if not (out_dir / f"{s[0]}.pkl.gz").exists()]
    log(f"{config}: policyengine-us {PE_US}, {len(todo)} scenarios to run")
    if only_next:
        todo = todo[:1]
    if config.startswith("actual-"):
        # The child holds the disk guard, so a stop for disk ends the process doing the work.
        for s in todo:
            rc = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), config, s[0]]).returncode
            if rc != 0:
                log(f"{config}/{s[0]}: its process exited {rc}; stopping (finished scenarios are kept)")
                sys.exit(rc if rc > 0 else 1)
    else:
        start_disk_guard()
        inputs = {}
        for s in todo:
            run_scenario(config, s, inputs)
    missing = [s[0] for s in scenarios(config) if not (out_dir / f"{s[0]}.pkl.gz").exists()]
    if only_next and missing:
        log(f"{config}: {len(missing)} scenarios left")
        return
    assert not missing, f"{config}: no file for {missing}"
    meta = {"config": config, **provenance(), "bump": BUMP, "share": SHARE,
            "finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    if sys.argv[2:] == ["--next"]:
        main(sys.argv[1], only_next=True)
    elif len(sys.argv) == 3:
        child(sys.argv[1], sys.argv[2])
    else:
        main(sys.argv[1])
