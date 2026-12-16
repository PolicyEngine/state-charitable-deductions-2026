"""Turn the grid's tax-unit results into the aggregate tables the repository keeps.

Taxes per tax unit: federal (income_tax), state (state_income_tax, after
refundable credits), local (local_income_tax_before_refundable_credits),
state_local (state + local), federal_state (federal + state, the pair the post
charts) and total (all three). In policyengine-us 2.2.2,
NYC and Maryland county tax sit inside state_income_tax, so for that version
only state_local and total mean the same thing as in 2.154.1.

Measures, per tax unit, for each tax:
  last_dollar   (tax at observed giving - tax with $100 more) / the unit's
                actual change in giving: the saving per extra dollar at what
                the unit already gives (depends on Microcosm's imputed giving)
  first_dollar  the same starting from zero giving by anyone in the unit: the
                saving per dollar on a first $100 (does not depend on imputed
                giving; a $100 gift is below the 0.5% floor for itemizers with
                AGI above $20,000)
  share         (tax at zero giving - tax with a gift of 2% of AGI) / that
                gift: the saving per dollar on a gift of 2% of income, over
                units with positive AGI (does not depend on imputed giving)
  average       (tax at zero giving - tax at observed giving) / observed giving:
                the share of what units give that taxes pay for, over units
                that give

last_dollar gift-weighted rates weight each tax unit by weight x what it gives,
so they answer "per extra dollar Americans give, how much tax falls?" at the
gifts Microcosm imputes. The post headlines average_state from the state
placements; the README explains why it prefers the average.

All statistics use tax-unit weights through microdf's MicroSeries. Rates
called "gift-weighted" divide total saving by total gifts. Counts of sample
records accompany every row.

Run: .venv/bin/python -I microcosm/aggregate.py [policyengine-us version, default 2.154.1]
Writes microcosm/results/<version>/*.csv. With --states-from <dir>, the state table comes from the
51 pairs of files state_run.py wrote there (one state per machine) instead of from the cache, and
states-provenance.csv records the machine and code behind each.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from microdf import MicroSeries

HERE = Path(__file__).resolve().parent
VERSION = sys.argv[1] if len(sys.argv) > 1 else "2.154.1"
CACHE = HERE / "cache" / VERSION
RESULTS = HERE / "results" / VERSION
COLS = {"federal": "income_tax", "state": "state_income_tax",
        "local": "local_income_tax_before_refundable_credits"}
TAXES = ["federal", "state", "local", "state_local", "federal_state", "total"]
AGI_BANDS = [-np.inf, 0, 25e3, 50e3, 75e3, 100e3, 200e3, 500e3, 1e6, np.inf]
AGI_LABELS = ["under $0", "$0-25k", "$25-50k", "$50-75k", "$75-100k", "$100-200k",
              "$200-500k", "$500k-1M", "$1M+"]
# Finer bands for the income charts: every row reports its sample and giver record counts.
FINE_BANDS = [-np.inf, 0, 10e3, 20e3, 30e3, 40e3, 50e3, 75e3, 100e3, 150e3, 200e3, 300e3, 500e3,
              1e6, 2e6, np.inf]
FINE_LABELS = ["under $0", "$0-10k", "$10-20k", "$20-30k", "$30-40k", "$40-50k", "$50-75k",
               "$75-100k", "$100-150k", "$150-200k", "$200-300k", "$300-500k", "$500k-1M",
               "$1-2M", "$2M+"]
BUMP = 100.0


def load(config, name):
    p = CACHE / config / f"{name}.pkl.gz"
    return pd.read_pickle(p, compression="gzip") if p.exists() else None


def taxes(df):
    """The six tax measures for one scenario, as float64 arrays."""
    out = {k: df[c].to_numpy(dtype=np.float64) for k, c in COLS.items()}
    out["state_local"] = out["state"] + out["local"]
    out["federal_state"] = out["federal"] + out["state"]
    out["total"] = out["federal"] + out["state_local"]
    return out


def same_units(a, b):
    assert (a["tax_unit_id"].to_numpy() == b["tax_unit_id"].to_numpy()).all(), "tax units out of order"
    assert np.allclose(a["weight"].to_numpy(), b["weight"].to_numpy()), "weights differ"


def unit_measures(config, suffix=""):
    """One row per tax unit with the base description and every measure available."""
    obs = load(config, f"observed{suffix}")
    if obs is None:
        return None
    df = obs.copy()
    if "adjusted_gross_income" not in df:
        # A state placement or a reform run keeps no federal AGI or filing status;
        # take them from the households-in-their-own-states run of 2026.
        own = load("actual-2026-core", "observed")
        same_units(own, df)
        for c in ["adjusted_gross_income", "filing_status"]:
            df[c] = own[c].values
        if "tax_unit_itemizes" not in df:
            df["tax_unit_itemizes"] = own["tax_unit_itemizes"].values
    df["gift"] = df["gift_cash"].astype(float) + df["gift_noncash"].astype(float)
    t_obs = taxes(obs)
    # grid.py names bump runs <base><suffix>_bump (zero_bump, zero_no_170p_bump).
    for tag, base_name in [("last_dollar", "observed"), ("first_dollar", "zero")]:
        b, r = load(config, f"{base_name}{suffix}"), load(config, f"{base_name}{suffix}_bump")
        if b is None or r is None:
            continue
        same_units(df, b)
        same_units(df, r)
        step = r["gift_cash"].to_numpy(dtype=float) - b["gift_cash"].to_numpy(dtype=float)
        assert np.all(np.abs(step - BUMP) < 0.05), "bump is not $100 in every unit"
        tb, tr = taxes(b), taxes(r)
        for k in TAXES:
            df[f"{tag}_{k}"] = (tb[k] - tr[k]) / step
    z = load(config, f"zero{suffix}")
    if z is not None:
        same_units(df, z)
        if "tax_unit_itemizes" in z:
            df["itemizes_at_zero"] = z["tax_unit_itemizes"].to_numpy().astype(bool)
        tz = taxes(z)
        for k in TAXES:
            df[f"saved_{k}"] = tz[k] - t_obs[k]
        s = load(config, f"zero_share{suffix}")
        if s is not None:
            same_units(df, s)
            ts = taxes(s)
            g = s["gift_cash"].to_numpy(dtype=float)
            df["share_gift"] = g
            for k in TAXES:
                df[f"share_saved_{k}"] = tz[k] - ts[k]
    df["agi_band"] = pd.cut(df["adjusted_gross_income"], AGI_BANDS, labels=AGI_LABELS, right=False)
    df["agi_band_fine"] = pd.cut(df["adjusted_gross_income"], FINE_BANDS, labels=FINE_LABELS, right=False)
    df["itemizes"] = np.where(df["tax_unit_itemizes"].astype(bool), "itemizes", "standard deduction")
    return df


def ms(values, weights):
    return MicroSeries(np.asarray(values, dtype=float), weights=np.asarray(weights, dtype=float))


def summarize(df, group_cols, label):
    rows = []
    groups = [("all", df)] if not group_cols else list(df.groupby(group_cols, observed=True))
    for key, g in groups:
        w = g["weight"].to_numpy(dtype=float)
        row = {"table": label, "group": key if isinstance(key, str) else " / ".join(map(str, np.atleast_1d(key))),
               "records": len(g), "tax_units_m": round(float(w.sum()) / 1e6, 6)}
        if "itemizes_at_zero" in g:
            # Share of tax units that itemize on the federal return when nobody gives.
            row["itemizes_at_zero_share"] = round(float(w[g["itemizes_at_zero"].to_numpy()].sum() / w.sum()), 6)
        # Rates, counts (millions) and totals (billions) keep six decimals so each chart
        # rounds once. At four decimals for rates and two for gift totals, 26 bars of the
        # post's charts showed 0.1 cents off and one showed $0.1 billion off.
        for tag in ["first_dollar", "last_dollar"]:
            for k in TAXES:
                c = f"{tag}_{k}"
                if c not in g:
                    continue
                s = ms(g[c].values, w)
                row[f"{c}_mean"] = round(float(s.mean()), 6)
                row[f"{c}_share_positive"] = round(float((s > 0.005).mean()), 4)
        if "share_gift" in g:
            gives = g["share_gift"].to_numpy(dtype=float) > 0
            gw = w[gives]
            gift_total = float(ms(g["share_gift"].values[gives], gw).sum())
            row["share_units_m"] = round(float(gw.sum()) / 1e6, 6)
            row["share_gifts_b"] = round(gift_total / 1e9, 6)
            for k in TAXES:
                saved = g[f"share_saved_{k}"].to_numpy(dtype=float)[gives]
                row[f"share_{k}_gift_weighted"] = round(float(ms(saved, gw).sum()) / max(gift_total, 1.0), 6)
                rate = saved / g["share_gift"].to_numpy(dtype=float)[gives]
                row[f"share_{k}_unit_mean"] = round(float(ms(rate, gw).mean()), 6)
        if "saved_total" in g:
            gives = g["gift"].to_numpy(dtype=float) > 0
            gift_total = float(ms(g["gift"].values, w).sum())
            row["givers_m"] = round(float(w[gives].sum()) / 1e6, 6)
            row["gifts_b"] = round(gift_total / 1e9, 6)
            for k in TAXES:
                saved = float(ms(g[f"saved_{k}"].values, w).sum())
                row[f"saved_{k}_b"] = round(saved / 1e9, 6)
                row[f"average_{k}"] = round(saved / max(gift_total, 1.0), 6)
            row["giver_records"] = int(gives.sum())
            if gives.any():
                gwt = w * g["gift"].to_numpy(dtype=float)  # each unit counts by what it gives
                for k in TAXES:
                    if f"last_dollar_{k}" in g:
                        row[f"last_dollar_{k}_gift_weighted"] = round(
                            float(ms(g[f"last_dollar_{k}"].values, gwt).mean()), 6)
        rows.append(row)
    return rows


def state_rows(config):
    """The state table's rows for one placement; empty when its scenarios are not all there."""
    if not (CACHE / config / "meta.json").exists():
        return []
    df = unit_measures(config)
    if df is None or "first_dollar_total" not in df:
        return []
    return [{"placed_in": config.split("-", 1)[1], **r}
            for cols, name in [([], "all"), (["itemizes"], "itemizer status"),
                               (["agi_band_fine"], "fine agi band")]
            for r in summarize(df, cols, name)]


def collect_states(folder, states, version, dataset_sha256):
    """One state table from state_run.py's files: every state there, all from the same code,
    packages, model version and Microcosm file, and every tax unit in each."""
    tables, notes = [], []
    for st in sorted(states):
        note = json.loads((folder / f"{st}.json").read_text())
        t = pd.read_csv(folder / f"{st}.csv")
        want = {"config": f"state-{st}", "policyengine-us": version, "dataset_sha256": dataset_sha256}
        wrong = {k: note.get(k) for k, v in want.items() if note.get(k) != v}
        assert not wrong, f"{st}: {wrong}"
        assert set(t.placed_in) == {st}, f"{st}.csv holds {sorted(set(t.placed_in))}"
        n = t[t.table == "all"].records
        assert len(n) == 1 and all(t[t.table == k].records.sum() == n.iloc[0]
                                   for k in ("itemizer status", "fine agi band")), f"{st}: tax units missing"
        tables.append(t)
        notes.append(note)
    for key in ("code", "python", "platform", "policyengine-core"):
        assert len({json.dumps(n[key], sort_keys=True) for n in notes}) == 1, f"states differ in {key}"
    assert len({len(t) for t in tables}) == 1, "states differ in their rows"
    assert len({t[t.table == "all"].records.iloc[0] for t in tables}) == 1, "states differ in their tax units"
    keep = ["state", "policyengine-us", "policyengine-core", "dataset_sha256", "python", "platform",
            "commit", "run", "finished", "peak_rss_gib"]
    return (pd.concat(tables, ignore_index=True),
            pd.DataFrame([{"state": n["config"].split("-", 1)[1], **n} for n in notes])[keep])


def main(states_from=None):
    RESULTS.mkdir(parents=True, exist_ok=True)
    written = {}
    out = []
    for config, year in [("actual-2026-core", 2026), ("actual-2025", 2025)]:
        df = unit_measures(config)
        if df is None:
            continue
        for cols, name in [([], "all"), (["agi_band"], "agi band"), (["itemizes"], "itemizer status"),
                           (["filing_status"], "filing status"), (["tax_unit_state"], "state (actual)"),
                           (["itemizes", "agi_band"], "itemizer status / agi band"),
                           (["agi_band_fine"], "fine agi band")]:
            for r in summarize(df, cols, name):
                out.append({"config": config, "year": year, **r})
    if out:
        pd.DataFrame(out).to_csv(RESULTS / "national.csv", index=False)
        written["national"] = len(out)

    decomp = []
    for reform in ["no_170p", "no_floor", "no_68", "no_all"]:
        df = unit_measures("actual-2026-decomp", f"_{reform}")
        if df is None:
            continue
        for cols, name in [([], "all"), (["itemizes"], "itemizer status (2026 law)"),
                           (["agi_band"], "agi band")]:
            if cols == ["itemizes"]:
                base = load("actual-2026-core", "observed")
                df["itemizes"] = np.where(base["tax_unit_itemizes"].astype(bool), "itemizes", "standard deduction")
            for r in summarize(df, cols, name):
                decomp.append({"reform": reform, **r})
    if decomp:
        pd.DataFrame(decomp).to_csv(RESULTS / "decomposition-2026.csv", index=False)
        written["decomposition"] = len(decomp)

    if states_from is not None:
        sys.path.insert(0, str(HERE))
        from grid import DATASET_SHA256, STATE_FIPS
        states, notes = collect_states(states_from, STATE_FIPS, VERSION, DATASET_SHA256)
        notes.to_csv(RESULTS / "states-provenance.csv", index=False)
    else:
        states = pd.DataFrame([r for p in sorted(CACHE.glob("state-*")) for r in state_rows(p.name)])
    if len(states):
        states.to_csv(RESULTS / "states-population-constant.csv", index=False)
        written["states"] = len(states)
    print(f"policyengine-us {VERSION}: wrote {written}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("version", nargs="?")
    ap.add_argument("--states-from", type=Path)
    main(ap.parse_args().states_from)
