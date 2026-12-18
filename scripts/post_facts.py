"""Collect every figure the post cites into one file, from one run's tables.

usage: python -I scripts/post_facts.py <policyengine-us version>

Reads microcosm/results/<version>/ (national, decomposition-2026,
states-population-constant, next-dollar-check, lead-check), results/sweep-<version>.csv
and results/states-<version>.csv (the household sweep), and
results/law-labels-2026.csv, and writes results/post-facts-<version>.json.
The post's builder reads only this file and the chart files, so a figure in
the text and the same figure in a chart or table come from one source.

Rates are cents per dollar given, kept unrounded; the builder rounds once when
it prints. Bands below MIN_GIVER_RECORDS giving records are left out, as in
the charts.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from post_charts import MIN_GIVER_RECORDS, NAMES, income_tax_only  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
VERSION = sys.argv[1] if len(sys.argv) > 1 else "2.229.6"
RES = ROOT / "microcosm" / "results" / VERSION
CENTS = 100
FINE = ["under $0", "$0-10k", "$10-20k", "$20-30k", "$30-40k", "$40-50k", "$50-75k", "$75-100k",
        "$100-150k", "$150-200k", "$200-300k", "$300-500k", "$500k-1M", "$1-2M", "$2M+"]
AGI = ["under $0", "$0-25k", "$25-50k", "$50-75k", "$75-100k", "$100-200k", "$200-500k", "$500k-1M", "$1M+"]
STATUS = ["itemizes", "standard deduction"]
REFORMS = ["no_170p", "no_68", "no_all", "no_floor"]


def check_diagnostics(lead, nd):
    if len(lead) != 1:
        raise ValueError(f"lead-check.csv must have exactly one row, found {len(lead)}")
    bands = pd.Index(nd["band"])
    missing = pd.Index(FINE).difference(bands).tolist()
    extra = bands.difference(FINE).tolist()
    repeated = bands[bands.duplicated()].unique().tolist()
    if missing or extra or repeated:
        raise ValueError(
            f"next-dollar-check.csv must have each of the {len(FINE)} bands once. "
            f"Missing {missing}, unexpected {extra}, repeated {repeated}"
        )


def check_sweep(sweep):
    if not sweep.policyengine_us.isin([VERSION]).all():
        raise ValueError(f"household sweep must contain only version {VERSION}")
    key = ["policyengine_us", "year", "reform", "state", "archetype", "gift"]
    duplicates = sweep.duplicated(key)
    if duplicates.any():
        example = sweep.loc[duplicates, key].iloc[0].to_dict()
        raise ValueError(f"household sweep has a duplicate key {example}")


def complete(n, d, s, law, hh):
    """Stop before writing if any table lacks a row the post reads, or holds one twice."""
    def groups(df, table, want, where):
        got = list(df[df.table == table].group)
        assert sorted(got) == sorted(want) and len(set(got)) == len(got), (where, table, got)

    for config in ("actual-2025", "actual-2026-core"):
        c = n[n.config == config]
        groups(c, "all", ["all"], config)
        groups(c, "fine agi band", FINE, config)
        groups(c, "agi band", AGI, config)
        groups(c, "itemizer status", STATUS, config)
        groups(c, "state (actual)", list(NAMES), config)
    assert sorted(d.reform.unique()) == REFORMS, sorted(d.reform.unique())
    for reform, g in d.groupby("reform"):
        groups(g, "all", ["all"], reform)
        groups(g, "agi band", AGI, reform)
        groups(g, "itemizer status (2026 law)", STATUS, reform)
    assert sorted(s.placed_in.unique()) == sorted(NAMES), sorted(set(NAMES) ^ set(s.placed_in))
    for st, g in s.groupby("placed_in"):
        groups(g, "all", ["all"], st)
        groups(g, "fine agi band", FINE, st)
        groups(g, "itemizer status", STATUS, st)
    for name, idx in (("law labels", law.index), ("household sweep", hh.index)):
        assert idx.is_unique and sorted(idx) == sorted(NAMES), (name, sorted(set(NAMES) ^ set(idx)))


def row(df, **eq):
    m = df
    for k, v in eq.items():
        m = m[m[k] == v]
    assert len(m) == 1, (eq, len(m))
    return m.iloc[0]


def summary(r):
    return {
        "records": int(r.records),
        "tax_units_m": r.tax_units_m,
        "givers_m": r.givers_m,
        "givers_share": r.givers_m / r.tax_units_m,
        "gifts_b": r.gifts_b,
        "saved_federal_b": r.saved_federal_b,
        "saved_state_b": r.saved_state_b,
        "federal_cents": CENTS * r.average_federal,
        "state_cents": CENTS * r.average_state,
        "federal_state_cents": CENTS * r.average_federal_state,
        "next_dollar_federal_state_cents": CENTS * r.last_dollar_federal_state_mean,
        "next_dollar_federal_cents": CENTS * r.last_dollar_federal_mean,
        "next_dollar_state_cents": CENTS * r.last_dollar_state_mean,
        "next_dollar_federal_share_positive": r.last_dollar_federal_share_positive,
        "itemizes_at_zero_share": r.itemizes_at_zero_share,
    }


def bands(n, config):
    b = n[(n.config == config) & (n.table == "fine agi band")]
    out = []
    total = n[(n.config == config) & (n.table == "all")].iloc[0].gifts_b
    for _, r in b.iterrows():
        out.append({
            "band": r.group,
            "shown": bool(r.giver_records >= MIN_GIVER_RECORDS),
            "giver_records": int(r.giver_records),
            "gift_share": r.gifts_b / total,
            **summary(r),
        })
    return out


def main():
    n = pd.read_csv(RES / "national.csv")
    d = pd.read_csv(RES / "decomposition-2026.csv")
    s = income_tax_only(pd.read_csv(RES / "states-population-constant.csv"))
    lead = pd.read_csv(RES / "lead-check.csv")
    nd = pd.read_csv(RES / "next-dollar-check.csv")
    # The labels use the word "None"; only an empty cell is missing.
    law = pd.read_csv(ROOT / "results" / "law-labels-2026.csv", keep_default_na=False,
                      na_values=[""]).set_index("state")
    hh = pd.read_csv(ROOT / "results" / f"states-{VERSION}.csv").set_index("state")
    sweep = pd.read_csv(ROOT / "results" / f"sweep-{VERSION}.csv")

    check_diagnostics(lead, nd)
    check_sweep(sweep)
    complete(n, d, s, law, hh)
    facts = {"version": VERSION, "min_giver_records": MIN_GIVER_RECORDS}
    for year, config in (("2025", "actual-2025"), ("2026", "actual-2026-core")):
        facts[f"national_{year}"] = summary(row(n, config=config, table="all"))
        facts[f"bands_{year}"] = bands(n, config)
        facts[f"itemizers_{year}"] = {
            r.group: {"units_share": r.tax_units_m / facts[f"national_{year}"]["tax_units_m"],
                      "gift_share": r.gifts_b / facts[f"national_{year}"]["gifts_b"], **summary(r)}
            for _, r in n[(n.config == config) & (n.table == "itemizer status")].iterrows()}

    # 2026 law with one federal change undone at a time (no_all undoes all three).
    facts["decomposition_2026"] = {}
    for reform in sorted(d.reform.unique()):
        dr = d[d.reform == reform]
        facts["decomposition_2026"][reform] = {
            "all": summary(row(dr, table="all")),
            "agi_band": {r.group: summary(r) for _, r in dr[dr.table == "agi band"].iterrows()},
            "itemizer_status": {r.group: summary(r) for _, r in dr[dr.table == "itemizer status (2026 law)"].iterrows()},
        }
    core = n[(n.config == "actual-2026-core") & (n.table == "agi band")]
    facts["agi_band_2026"] = {r.group: summary(r) for _, r in core.iterrows()}

    # Every tax unit placed in each state in turn: states differ only by their rules.
    states = {}
    for st, g in s.groupby("placed_in"):
        a = row(g, table="all")
        fine = g[g.table == "fine agi band"]
        states[st] = {
            **summary(a),
            "itemizer_status": {r.group: summary(r) for _, r in g[g.table == "itemizer status"].iterrows()},
            "law": {k: (None if pd.isna(v) else v) for k, v in law.loc[st].items()},
            "bands": {r.group: {"shown": bool(r.giver_records >= MIN_GIVER_RECORDS),
                                "state_cents": CENTS * r.average_state,
                                "federal_state_cents": CENTS * r.average_federal_state}
                      for _, r in fine.iterrows()},
            "itemizer_status": {r.group: summary(r) for _, r in g[g.table == "itemizer status"].iterrows()},
        }
    facts["states"] = states
    facts["lead_check"] = lead.iloc[0].to_dict()
    facts["next_dollar_check"] = nd.to_dict(orient="records")

    # Household example: single filer, $75,000 of wages, standard deduction, $1,000 gift.
    def fed_save(year, arch, gift):
        b = sweep[(sweep.year == int(year)) & (sweep.reform == "baseline") & (sweep.archetype == arch)]
        # Federal income tax differs by state (state taxes enter it), but the gift saves the same
        # federal tax in every state; check that, then report it.
        t = b.pivot(index="state", columns="gift", values="income_tax")
        if set(t.index) != set(NAMES) or t.reindex(columns=[0, gift]).isna().any().any():
            raise ValueError(f"household sweep lacks income tax for {year} {arch} at gifts 0 and {gift}")
        saved = t[0] - t[gift]
        if not saved.max() - saved.min() < 0.005:
            raise ValueError(f"household sweep has conflicting federal savings for {year} {arch}")
        return float(saved.iloc[0])
    facts["household_75k"] = {
        "federal_save_2025": fed_save(2025, "std_single_75k", 1000),
        "federal_save_2026": fed_save(2026, "std_single_75k", 1000),
        "state_save": {st: {"2025": hh.loc[st, "save_2025_std_single_75k_1000"],
                            "2026": hh.loc[st, "save_2026_std_single_75k_1000"],
                            "state_tax_no_gift_2026": hh.loc[st, "state_tax_2026_std_single_75k_no_gift"]}
                       for st in hh.index},
    }

    out = ROOT / "results" / f"post-facts-{VERSION}.json"
    out.write_text(json.dumps(facts, indent=1, sort_keys=True, default=float, allow_nan=False) + "\n")
    print(f"wrote {out.relative_to(ROOT)}: {len(states)} states, "
          f"{sum(b['shown'] for b in facts['bands_2026'])} shown bands")


if __name__ == "__main__":
    main()
