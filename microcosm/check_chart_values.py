"""Check that each bar of the post's national charts shows its unrounded value, rounded once.

Recomputes every bar of subsidy-by-income, federal-2025-2026, next-dollar-by-income and
gifts-by-income from the git-ignored cache, plus the stacked totals the site labels on
subsidy-by-income (the sum of a row's components). It formats both the chart's value and
the unrounded value the way the website does (blogChartUtils.ts: JavaScript toFixed on the
absolute value, rounding the exact binary value half up, with no sign on a rounded zero),
and fails on any difference. It also fails unless each chart lists exactly the income
bands the charts keep (MIN_GIVER_RECORDS in scripts/post_charts.py), once each, lowest
first. That covers the two boundaries that once rounded twice: the next-dollar bar for
$30-40k (7.95 cents) and the gifts bar for $500k-1M ($73.45 billion). The state charts
need all 51 placements, so this check leaves them out.

Run: .venv-2191/bin/python -I microcosm/check_chart_values.py [version, default 2.191.0]
With --parts-from <dir>, the unrounded values come from grid_part.py's files instead of the cache.
"""

import argparse
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_ap = argparse.ArgumentParser()
_ap.add_argument("version", nargs="?", default="2.191.0")
_ap.add_argument("--parts-from", type=Path)
ARGS = _ap.parse_args()
VERSION = ARGS.version
sys.argv = [sys.argv[0], VERSION]  # aggregate.py and post_charts.py read their version from argv
sys.path.insert(0, str(HERE.parent / "scripts"))
import aggregate  # noqa: E402
from post_charts import MIN_GIVER_RECORDS  # noqa: E402

CHARTS = HERE.parent / "results" / "post-charts"


def shown(x, decimals):
    """What the site displays: toFixed on the absolute value (the exact binary value rounded
    half up), with a minus sign only when the rounded value isn't zero."""
    fixed = Decimal(abs(float(x))).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    return ("-" if float(x) < 0 and fixed != 0 else "") + str(fixed)


def bands(config):
    """Each income band's unrounded chart values."""
    if ARGS.parts_from is not None:
        return json.loads((ARGS.parts_from / f"{config}.json").read_text())["bands"]
    df = aggregate.unit_measures(config)
    out = {}
    for band, g in df.groupby("agi_band_fine", observed=True):
        w = g["weight"].to_numpy(dtype=float)
        gifts = float((w * g["gift"].to_numpy(dtype=float)).sum())
        row = {k: float((w * g[f"saved_{k}"].to_numpy(dtype=float)).sum()) / max(gifts, 1.0)
               for k in ("federal", "state")}
        row["next"] = float((w * g["last_dollar_federal_state"].to_numpy(dtype=float)).sum() / w.sum())
        row["gifts_b"] = gifts / 1e9
        row["giver_records"] = int((g["gift"].to_numpy(dtype=float) > 0).sum())
        out["Below $0" if band == "under $0" else band] = row
    return out


def main():
    now, before = bands("actual-2026-core"), bands("actual-2025")
    kept = [b for b, r in now.items() if r["giver_records"] >= MIN_GIVER_RECORDS]
    expected = {
        "subsidy-by-income": lambda b: {"federal": 100 * now[b]["federal"], "state": 100 * now[b]["state"],
                                        "total": 100 * (now[b]["federal"] + now[b]["state"])},
        "federal-2025-2026": lambda b: {"y2025": 100 * before[b]["federal"], "y2026": 100 * now[b]["federal"]},
        "next-dollar-by-income": lambda b: {"saved": 100 * now[b]["next"]},
        "gifts-by-income": lambda b: {"gifts": now[b]["gifts_b"]},
    }
    wrong, checked = [], 0
    for name, want in expected.items():
        spec = json.loads((CHARTS / f"{name}.json").read_text())
        decimals = spec["format"]["decimals"]
        listed = [row["income"] for row in spec["data"]]
        if listed != kept:
            wrong.append(f"{name}: lists bands {listed}, should list {kept}")
        for row in spec["data"]:
            for key, value in want(row["income"]).items():
                checked += 1
                if key == "total":  # the site labels a stack with the sum of its components
                    row = {**row, "total": sum(row[s["key"]] for s in spec["series"])}
                if shown(row[key], decimals) != shown(value, decimals):
                    wrong.append(f"{name} {row['income']} {key}: shows {shown(row[key], decimals)}, "
                                 f"should show {shown(value, decimals)} ({value:.6f})")
    print(f"checked {checked} displayed values; {len(wrong)} wrong")
    for line in wrong:
        print("  " + line)
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
