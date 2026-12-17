"""Chart blocks and the state table data for the 2026 state charitable-deduction post.

Reads only the aggregate tables in microcosm/results/<version>/ (no record-level
data) and writes:
  results/post-charts/<name>.json    one policyengine.org ```chart spec per chart
  results/subsidy-by-state-2026.csv  the table behind the map (scripts/post_table.py reads it)

The giving subsidy is the income tax a tax unit saves on what it gives,
summed over all units and divided by all their gifts (aggregate.py's
average_<tax>): cents of tax saved per dollar given, at the gifts Microcosm
imputes. State figures place every US tax unit in each state in turn
(states-population-constant.csv), so states differ only by their rules.

The specs follow the website's chart blocks (policyengine-app-v2,
website/src/components/blog/BlogChart.tsx and BlogStateMap.tsx).

Run: .venv-2229/bin/python -I scripts/post_charts.py [version, default 2.229.6]
"""

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
VERSION = sys.argv[1] if len(sys.argv) > 1 else "2.229.6"
RES = ROOT / "microcosm" / "results" / VERSION
OUT = ROOT / "results" / "post-charts"
MIN_GIVER_RECORDS = 30  # income bands with fewer giving records are left off the charts
SOURCE = f"policyengine-us {VERSION} on Microcosm microdata"
CORE, PRIOR = "actual-2026-core", "actual-2025"

NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


# Washington has no income tax in 2026; it taxes capital gains under an excise tax (chapter 82.87
# RCW; law/no-wage-income-tax.md). policyengine-us counts that tax in Washington's state income tax
# and gives its charitable deduction for any gift, without the law's test that the charity be
# managed in Washington. We leave the tax out, so Washington's rules save no state income tax.
# Its other 2026 pieces don't move with gifts: the Working Families Tax Credit, and a tax on
# income that starts in 2028. In national.csv, Washington's residents save $0 of state income
# tax on their gifts, so the rule changes only Washington's row in states-population-constant.csv.
NOT_INCOME_TAX = {"WA"}
TAXES = ("federal", "state", "local", "state_local", "federal_state", "total")


def income_tax_only(s):
    """states-population-constant.csv with the state income tax of NOT_INCOME_TAX placements set to
    zero: state columns become 0, and federal_state and total take the federal values. Local
    income tax must be zero in those rows, so state_local becomes 0 too."""
    s = s.copy()
    rows = s.placed_in.isin(NOT_INCOME_TAX)
    cols = {tax: [c for c in s.columns if any(c in (f"{pre}_{tax}_{suf}", f"{pre}_{tax}")
                                              for pre in ("first_dollar", "last_dollar", "share", "saved",
                                                          "average")
                                              for suf in ("mean", "share_positive", "gift_weighted",
                                                          "unit_mean", "b"))]
            for tax in TAXES}
    assert {len(v) for v in cols.values()} == {9}, cols
    # (A band where nobody gives leaves some unit means empty in every state.)
    local = s.loc[rows, cols["local"]].fillna(0).abs().to_numpy()
    assert (local == 0).all(), "local income tax in a no-income-tax state"
    for tax in ("state", "state_local"):
        s.loc[rows, cols[tax]] = 0.0
    for tax in ("federal_state", "total"):
        for c in cols[tax]:
            s.loc[rows, c] = s.loc[rows, c.replace(f"_{tax}", "_federal", 1)]
    return s


def cents(x):
    return round(100 * float(x), 1) + 0.0  # + 0.0 turns -0.0 into 0.0


def precise(x):
    """Cents to three decimals, so stacked totals round once at display."""
    return round(100 * float(x), 3) + 0.0


def label(group):
    return "Below $0" if group == "under $0" else group


def bands(df, negative=False):
    """Income bands with enough giving records, lowest first; negative income only if asked."""
    keep = (df.table == "fine agi band") & (df.giver_records >= MIN_GIVER_RECORDS)
    if not negative:
        keep &= df.group != "under $0"
    return df[keep]


def state_table():
    s = income_tax_only(pd.read_csv(RES / "states-population-constant.csv"))
    a = s[s.table == "all"].set_index("placed_in")
    # Totals carry more digits than the rounded average_<tax> columns.
    state, federal = a.saved_state_b / a.gifts_b, a.saved_federal_b / a.gifts_b
    combined = state + federal
    return pd.DataFrame({
        "state": a.index,
        "name": [NAMES[c] for c in a.index],
        "state_cents": [cents(v) for v in state],
        "federal_cents": [cents(v) for v in federal],
        "federal_state_cents": [cents(v) for v in combined],
        "state_marginal_cents": [cents(v) for v in a.last_dollar_state_gift_weighted],
        "itemizes_share": a.itemizes_at_zero_share.round(3).values,
        "_order": list(zip(state, combined)),
    }).sort_values("_order", ascending=False).drop(columns="_order")


def state_map(t, national):
    return {
        "type": "stateMap",
        "title": "State income tax saved per $1 given to charity, 2026",
        "subtitle": "We apply each state's 2026 rules to every US tax unit",
        "stateKey": "state", "valueKey": "cents",
        "data": [{"state": r.state, "cents": r.state_cents} for r in t.itertuples()],
        "bins": [{"below": 0.05, "label": "0¢"}, {"below": 2, "label": "0.1¢ to 1.9¢"},
                 {"below": 3, "label": "2.0¢ to 2.9¢"}, {"below": 4, "label": "3.0¢ to 3.9¢"},
                 {"below": 5, "label": "4.0¢ to 4.9¢"}, {"label": "5.0¢ and up"}],
        "summary": {"label": "Donors in their own states", "value": national},
        "format": {"decimals": 1, "suffix": "¢"},
        "source": SOURCE,
    }


def by_income(n):
    d = bands(n[n.config == CORE], negative=True)
    return {
        "type": "bar", "orientation": "horizontal", "stacked": True,
        "title": "Income tax saved per $1 given to charity, by income, 2026",
        "subtitle": "Cents per $1 given, for all US tax units in their own states, by adjusted gross income",
        "xKey": "income",
        "series": [{"key": "federal", "name": "Federal income tax", "color": "primary"},
                   {"key": "state", "name": "State income tax", "color": "tertiary"}],
        "data": [{"income": label(r.group), "federal": precise(r.average_federal),
                  "state": precise(r.average_state)} for r in d.itertuples()],
                "format": {"decimals": 1, "suffix": "¢"},
        "source": SOURCE,
    }


def federal_change(n):
    now = bands(n[n.config == CORE], negative=True).set_index("group")
    before = n[(n.config == PRIOR) & (n.table == "fine agi band")].set_index("group")
    return {
        "type": "bar", "orientation": "horizontal", "valueLabels": False,
        "title": "Federal income tax saved per $1 given to charity, 2025 and 2026",
        "subtitle": "Cents per $1 given, for all US tax units, by adjusted gross income",
        "xKey": "income",
        "series": [{"key": "y2025", "name": "2025", "color": "quinary"},
                   {"key": "y2026", "name": "2026", "color": "primary"}],
        "data": [{"income": label(g), "y2025": cents(before.loc[g, "average_federal"]),
                  "y2026": cents(now.loc[g, "average_federal"])} for g in now.index],
                "format": {"decimals": 1, "suffix": "¢"},
        "source": SOURCE,
    }


def next_dollar_by_income(n):
    """Federal and state income tax saved on each tax unit's next $100 given (aggregate.py's
    last_dollar), averaged over all tax units at each income, givers or not. Unlike GiveCalc's
    household rate, it counts only federal and state income tax, on a fixed $100 step. Federal and state go together: a few records' state tax jumps by
    far more than $100 on the $100 step, which moves a band's average by up to 1.2 cents, swamping
    a state part of 0 to 2.1 cents but not a combined figure of 0 to 30.7 cents (see the README)."""
    d = bands(n[n.config == CORE], negative=True)
    return {
        "type": "bar", "orientation": "horizontal", "legend": False,
        "title": "Income tax saved per $1 on another $100 given to charity, by income, 2026",
        "subtitle": "Federal and state income tax on another $100 given in cash, averaged over all US tax units "
                    "in their own states, by adjusted gross income",
        "xKey": "income",
        "series": [{"key": "saved", "name": "Federal and state income tax", "color": "primary"}],
        "data": [{"income": label(r.group),
                  "saved": cents(r.last_dollar_federal_state_mean)}
                 for r in d.itertuples()],
        "yLabel": "Cents saved per $1 of the next $100",
        "format": {"decimals": 1, "suffix": "¢"},
        "source": SOURCE,
    }


def state_by_income(default="OR"):
    s = income_tax_only(pd.read_csv(RES / "states-population-constant.csv"))
    f = bands(s, negative=True)
    order = sorted(NAMES, key=lambda c: NAMES[c])
    groups = list(dict.fromkeys(f[f.placed_in == default].group))
    rows = []
    for g in groups:
        row = {"income": label(g)}
        for st in order:
            row[st] = cents(f[(f.placed_in == st) & (f.group == g)].average_state.iloc[0])
        rows.append(row)
    return {
        "type": "bar", "orientation": "horizontal", "legend": False,
        "title": "State income tax saved per $1 given to charity, by income, 2026",
        "subtitle": "US tax units under the selected state's 2026 rules, by adjusted gross income",
        "xKey": "income",
        "series": [{"key": st, "name": NAMES[st], "color": "tertiary"} for st in order],
        "select": {"label": "State", "default": default, "sharedAxis": True},
        "data": rows,
        "yLabel": "Cents saved per $1 given",
        "format": {"decimals": 1, "suffix": "¢"},
        "source": SOURCE,
    }


def gifts_by_income(n):
    d = bands(n[n.config == CORE], negative=True)
    return {
        "type": "bar", "orientation": "horizontal", "legend": False,
        "title": "Gifts to charity by income, 2026",
        "subtitle": "All US tax units, by adjusted gross income",
        "xKey": "income",
        "series": [{"key": "gifts", "name": "Gifts", "color": "primary"}],
        "data": [{"income": label(r.group), "gifts": round(float(r.gifts_b), 1)} for r in d.itertuples()],
        "yLabel": "Gifts ($ billions)",
        "format": {"decimals": 1, "prefix": "$", "suffix": "B"},
        "source": SOURCE,
    }


def main():
    t = state_table()
    t.to_csv(ROOT / "results" / "subsidy-by-state-2026.csv", index=False)
    n = pd.read_csv(RES / "national.csv")
    national = cents(n[(n.config == CORE) & (n.table == "all")].average_state.iloc[0])
    OUT.mkdir(parents=True, exist_ok=True)
    charts = {"state-subsidy-map": state_map(t, national), "subsidy-by-income": by_income(n),
              "federal-2025-2026": federal_change(n), "next-dollar-by-income": next_dollar_by_income(n),
              "state-subsidy-by-income": state_by_income(),
              "gifts-by-income": gifts_by_income(n)}
    for name, spec in charts.items():
        (OUT / f"{name}.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {len(charts)} chart specs to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
