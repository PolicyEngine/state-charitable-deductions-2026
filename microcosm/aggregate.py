"""Turn the grid's tax-unit results into the aggregate tables the repository keeps.

Measures, per tax unit, for each tax (federal income tax, state income tax,
local income tax, and their sum):
  last_dollar   (tax at observed giving - tax with $100 more) / the unit's actual
                change in giving: the saving per extra dollar at what the unit
                already gives (depends on Microcosm's imputed giving)
  first_dollar  the same starting from zero giving by anyone in the unit: the
                saving per dollar on a first gift (does not depend on imputed
                giving)
  average       (tax at zero giving - tax at observed giving) / observed giving:
                the share of what the unit gives that taxes pay for, over units
                that give

All statistics use tax-unit weights through microdf's MicroSeries. "Units" are
tax units. Counts of sample records accompany every row.

Run: .venv-bundle/bin/python -I microcosm/aggregate.py
Writes microcosm/results/*.csv.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from microdf import MicroSeries

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"
RESULTS = HERE / "results"
TAXES = {"federal": "income_tax", "state": "state_income_tax", "local": "local_income_tax"}
AGI_BANDS = [-np.inf, 0, 25e3, 50e3, 75e3, 100e3, 200e3, 500e3, 1e6, np.inf]
AGI_LABELS = ["under $0", "$0-25k", "$25-50k", "$50-75k", "$75-100k", "$100-200k",
              "$200-500k", "$500k-1M", "$1M+"]


def load(config, name):
    p = CACHE / config / f"{name}.pkl.gz"
    return pd.read_pickle(p, compression="gzip") if p.exists() else None


def unit_measures(config, prefix=""):
    """One row per tax unit with the base description and every measure available."""
    obs = load(config, f"{prefix}observed")
    if obs is None:
        return None
    df = obs.copy()
    if "adjusted_gross_income" not in df and config.startswith("state-"):
        # A state placement keeps no federal AGI or filing status (they do not move with
        # the state); take them from the households-in-their-own-states run.
        own = load("actual-2026-core", "observed")
        assert (own["tax_unit_id"].values == df["tax_unit_id"].values).all()
        for c in ["adjusted_gross_income", "filing_status"]:
            df[c] = own[c].values
    df["gift"] = df["gift_cash"] + df["gift_noncash"]
    for tag, base_name, bump_name in [("last_dollar", "observed", "observed_bump"),
                                      ("first_dollar", "zero", "zero_bump")]:
        b, r = load(config, f"{prefix}{base_name}"), load(config, f"{prefix}{bump_name}")
        if b is None or r is None:
            continue
        assert (b["tax_unit_id"].values == df["tax_unit_id"].values).all()
        assert (r["tax_unit_id"].values == df["tax_unit_id"].values).all()
        step = r["gift_cash"].values - b["gift_cash"].values
        assert np.all(np.abs(step - 100) < 0.05), "bump is not $100 in every unit"
        total = 0
        for k, col in TAXES.items():
            m = (b[col].values - r[col].values) / step
            df[f"{tag}_{k}"] = m
            total = total + m
        df[f"{tag}_total"] = total
    z = load(config, f"{prefix}zero")
    if z is not None:
        for k, col in TAXES.items():
            df[f"saved_{k}"] = z[col].values - obs[col].values
        df["saved_total"] = sum(df[f"saved_{k}"] for k in TAXES)
    df["agi_band"] = pd.cut(df["adjusted_gross_income"], AGI_BANDS, labels=AGI_LABELS, right=False)
    df["itemizes"] = np.where(df["tax_unit_itemizes"].astype(bool), "itemizes", "standard deduction")
    return df


def ms(values, weights):
    return MicroSeries(np.asarray(values, dtype=float), weights=np.asarray(weights, dtype=float))


def summarize(df, group_cols, label):
    rows = []
    groups = [("all", df)] if not group_cols else list(df.groupby(group_cols, observed=True))
    for key, g in groups:
        w = g["weight"].values
        row = {"table": label, "group": key if isinstance(key, str) else " / ".join(map(str, key)),
               "records": len(g), "tax_units_m": round(float(w.sum()) / 1e6, 3)}
        for tag in ["first_dollar", "last_dollar"]:
            for k in list(TAXES) + ["total"]:
                c = f"{tag}_{k}"
                if c not in g:
                    continue
                s = ms(g[c].values, w)
                row[f"{c}_mean"] = round(float(s.mean()), 4)
                row[f"{c}_share_positive"] = round(float((s > 0.005).mean()), 4)
        if "saved_total" in g:
            gives = g["gift"].values > 0
            row["givers_m"] = round(float(w[gives].sum()) / 1e6, 3)
            row["gifts_b"] = round(float(ms(g["gift"].values, w).sum()) / 1e9, 2)
            for k in list(TAXES) + ["total"]:
                saved = float(ms(g[f"saved_{k}"].values, w).sum())
                row[f"saved_{k}_b"] = round(saved / 1e9, 3)
                row[f"average_{k}"] = round(saved / max(float(ms(g["gift"].values, w).sum()), 1.0), 4)
            if "last_dollar_total" in g and gives.any():
                gw = w * g["gift"].values  # gift-weighted: each unit counts by what it gives
                row["last_dollar_total_gift_weighted"] = round(float(ms(g["last_dollar_total"].values, gw).mean()), 4)
        rows.append(row)
    return rows


def main():
    RESULTS.mkdir(exist_ok=True)
    out = []
    for config, year in [("actual-2026-core", 2026), ("actual-2025", 2025)]:
        df = unit_measures(config)
        if df is None:
            continue
        for cols, name in [([], "all"), (["agi_band"], "agi band"), (["itemizes"], "itemizer status"),
                           (["filing_status"], "filing status"), (["tax_unit_state"], "state (actual)")]:
            for r in summarize(df, cols, name):
                out.append({"config": config, "year": year, **r})
    if out:
        pd.DataFrame(out).to_csv(RESULTS / "national.csv", index=False)

    decomp = []
    base = unit_measures("actual-2026-core")
    for reform in ["no_170p", "no_floor", "no_68", "no_all"]:
        d = load("actual-2026-decomp", f"observed_{reform}")
        db = load("actual-2026-decomp", f"observed_{reform}_bump")
        if base is None or d is None or db is None:
            continue
        step = db["gift_cash"].values - d["gift_cash"].values
        w = base["weight"].values
        for k, col in TAXES.items():
            m = (d[col].values - db[col].values) / step
            decomp.append({"reform": reform, "tax": k,
                           "last_dollar_mean_2026": round(float(ms(base[f"last_dollar_{k}"].values, w).mean()), 4),
                           "last_dollar_mean_without_change": round(float(ms(m, w).mean()), 4)})
    if decomp:
        pd.DataFrame(decomp).to_csv(RESULTS / "decomposition-2026.csv", index=False)

    states = []
    for p in sorted(CACHE.glob("state-*")):
        df = unit_measures(p.name)
        if df is None or "first_dollar_total" not in df:
            continue
        for r in summarize(df, [], "all"):
            states.append({"placed_in": p.name.split("-", 1)[1], **r})
    if states:
        pd.DataFrame(states).to_csv(RESULTS / "states-population-constant.csv", index=False)
    print(f"wrote {len(out)} national rows, {len(decomp)} decomposition rows, {len(states)} state rows")


if __name__ == "__main__":
    main()
