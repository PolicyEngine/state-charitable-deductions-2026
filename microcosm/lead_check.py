"""How firmly the top state leads the second on the post's headline measure.

Both states' rules apply to the same tax units, so the gap between them is one
sum over those units. This writes the gap, the smallest and largest it gets when
one giving record is left out, and how often the first state leads across 4,000
bootstrap resamples of the giving records. The resamples show sampling noise in
Microcosm's records, not error in the imputed gifts or the law. It also writes the
part of the gap that comes from units that take the federal standard deduction under
both states' rules, and from units that itemize on the federal return under both.

Reads the git-ignored cache for the two states (run_grid.sh); writes aggregates
to microcosm/results/<version>/lead-check.csv.

Run: python -I microcosm/lead_check.py <version>
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aggregate  # noqa: E402  (reads its version from argv)


def gap_rows(gift, first, second, resamples=4000, seed=0):
    """Gifts and each state's tax saved on them, per unit and already weighted."""
    gap = first - second
    total = 100 * gap.sum() / gift.sum()
    without = 100 * (gap.sum() - gap) / (gift.sum() - gift)
    rng = np.random.default_rng(seed)
    picks = (rng.integers(0, len(gift), len(gift)) for _ in range(resamples))
    draws = np.array([100 * gap[i].sum() / gift[i].sum() for i in picks])
    low, high = np.percentile(draws, [2.5, 97.5])
    return {"gap_cents": round(float(total), 3), "gap_drop_one_min": round(float(without.min()), 3),
            "gap_drop_one_max": round(float(without.max()), 3), "bootstrap_low": round(float(low), 3),
            "bootstrap_high": round(float(high), 3), "bootstrap_share_first_leads": round(float((draws > 0).mean()), 4)}


def main():
    s = pd.read_csv(aggregate.RESULTS / "states-population-constant.csv")
    ranked = s[s["table"] == "all"].sort_values("average_state", ascending=False)["placed_in"].tolist()
    one, two = (aggregate.unit_measures(f"state-{st}") for st in ranked[:2])
    assert (one["tax_unit_id"].to_numpy() == two["tax_unit_id"].to_numpy()).all()
    assert (one["gift"].to_numpy() == two["gift"].to_numpy()).all()
    gives = one["gift"].to_numpy(dtype=float) > 0
    w = one["weight"].to_numpy(dtype=float)[gives]
    cols = [w * d[c].to_numpy(dtype=float)[gives] for d, c in ((one, "gift"), (one, "saved_state"), (two, "saved_state"))]
    gift, first, second = cols
    itemize = [d["tax_unit_itemizes"].to_numpy(dtype=bool)[gives] for d in (one, two)]
    parts = {"gap_from_standard_both": ~itemize[0] & ~itemize[1], "gap_from_itemize_both": itemize[0] & itemize[1]}
    parts = {k: round(float(100 * (first - second)[m].sum() / gift.sum()), 3) for k, m in parts.items()}
    out = aggregate.RESULTS / "lead-check.csv"
    row = {"first": ranked[0], "second": ranked[1], "giver_records": int(gives.sum()), **gap_rows(*cols), **parts}
    pd.DataFrame([row]).to_csv(out, index=False)
    print(row)


if __name__ == "__main__":
    main()
