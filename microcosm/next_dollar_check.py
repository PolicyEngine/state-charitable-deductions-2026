"""How far one record moves the post's next-dollar chart, and who drives it.

For households in their own states under 2026 law, the post charts federal plus
state income tax saved on each tax unit's next $100 given (aggregate.py's
last_dollar_federal_state), averaged over all tax units in each fine income band.
For each band this writes:
  mean_cents          that average, in cents per dollar (the chart's bar)
  drop_one_cents      the average without the one record whose removal moves it most
  average_cents       federal plus state tax saved per dollar already given
                      (all savings over all gifts, the post's headline measure)
  average_drop_one_cents
                      that figure without the one giving record whose removal moves it most
  givers_share        weighted share of tax units with imputed gifts
  givers_federal_cents, nongivers_federal_cents
                      the federal part of the average for givers and for non-givers

Reads the git-ignored cache; writes only aggregates, to
microcosm/results/<version>/next-dollar-check.csv.

Run: .venv-2191/bin/python -I microcosm/next_dollar_check.py [version, default 2.191.0]
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
VERSION = sys.argv[1] if len(sys.argv) > 1 else "2.191.0"
sys.argv = [sys.argv[0], VERSION]  # aggregate.py reads its version from argv
import aggregate  # noqa: E402


def weighted_mean(v, w):
    return float((v * w).sum() / w.sum())


def check_rows():
    df = aggregate.unit_measures("actual-2026-core")
    rows = []
    for band, g in df.groupby("agi_band_fine", observed=True):
        w = g["weight"].to_numpy(dtype=float)
        v = g["last_dollar_federal_state"].to_numpy(dtype=float)
        mean = weighted_mean(v, w)
        without = (mean * w.sum() - v * w) / (w.sum() - w)  # the mean with each record left out
        i = int(np.argmax(np.abs(without - mean)))
        gives = g["gift"].to_numpy(dtype=float) > 0
        gift = g["gift"].to_numpy(dtype=float) * w
        saved = g["saved_federal_state"].to_numpy(dtype=float) * w
        average = saved.sum() / gift.sum() if gift.sum() > 0 else np.nan
        if gives.sum() > 1:
            avg_without = (saved.sum() - saved[gives]) / (gift.sum() - gift[gives])
            avg_drop = float(avg_without[np.argmax(np.abs(avg_without - average))])
        else:
            avg_drop = np.nan
        fed = g["last_dollar_federal"].to_numpy(dtype=float)
        rows.append({
            "band": band, "records": len(g), "giver_records": int(gives.sum()),
            "mean_cents": round(100 * mean, 2), "drop_one_cents": round(100 * float(without[i]), 2),
            "average_cents": round(100 * average, 2), "average_drop_one_cents": round(100 * avg_drop, 2),
            "givers_share": round(float(w[gives].sum() / w.sum()), 3),
            "givers_federal_cents": round(100 * weighted_mean(fed[gives], w[gives]), 2) if gives.any() else None,
            "nongivers_federal_cents": round(100 * weighted_mean(fed[~gives], w[~gives]), 2) if (~gives).any() else None,
        })
    return rows


def main():
    out = aggregate.RESULTS / "next-dollar-check.csv"
    pd.DataFrame(check_rows()).to_csv(out, index=False)
    print(f"wrote {out.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
