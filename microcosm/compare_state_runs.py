"""Decide whether another machine's state placements may replace the reference machine's.

Both folders hold state_run.py's XX.csv and XX.json. We fixed these limits before the first run on
GitHub's runners (2026-12-16). A state passes when
  - every value the post or its charts display is the same after rounding: the state, federal and
    combined cents per dollar given, the share that itemizes, and the state cents in each income band
    the charts keep;
  - the rows, record counts and giving-record counts are the same;
  - tax units agree within 2 units, and billions within 0.01% of the row's gifts;
  - rates on all of what a unit gives, and on a gift of 2% of income, agree within 0.01 cents per
    dollar, and the share that itemizes within 0.01 points;
  - rates on a $100 step (first_dollar, last_dollar) agree within 0.1 cents per dollar, and the share
    of units a step saves anything within 0.1 points. Taxes are stored as 32-bit floats: next to a
    tax of $5 million the nearest storable values are $0.50 apart, half a cent per dollar of a $100
    step, so these rates carry rounding noise the others don't. The post displays none of them by state.
Every state in the reference folder must pass. If any fails, no state from the other machine goes in
the tables. Columns whose sha256 match hold identical values for every tax unit; the count is printed
first, and a mismatch there alone fails nothing.

Run: python -I microcosm/compare_state_runs.py <reference folder> <run folder>
"""

import json
import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
_argv, sys.argv = sys.argv, sys.argv[:1]  # post_charts.py reads a version from argv
from post_charts import bands, cents  # noqa: E402

sys.argv = _argv

KEYS = ["placed_in", "table", "group", "records"]
LIMITS = [  # (column pattern, limit); the first match applies
    (r"giver_records", 0.0),
    (r".*_m", 0.000002),
    (r"(first|last)_dollar_.*", 0.001),
    (r"itemizes_at_zero_share|average_.*|share_.*_(gift_weighted|unit_mean)", 0.0001),
]


def limit(column, ref):
    """The largest allowed difference in a column, one value per row."""
    if re.fullmatch(r"(saved_.*|gifts|share_gifts)_b", column):
        return 0.0001 * ref.gifts_b + 0.000002
    for pattern, most in LIMITS:
        if re.fullmatch(pattern, column):
            return pd.Series(most, index=ref.index)
    raise SystemExit(f"no limit set for column {column}")


def displayed(d):
    a = d[d.table == "all"].iloc[0]
    state, federal = a.saved_state_b / a.gifts_b, a.saved_federal_b / a.gifts_b
    out = {"state": cents(state), "federal": cents(federal), "federal and state": cents(state + federal),
           "share that itemizes": round(float(a.itemizes_at_zero_share), 3)}
    out.update({f"state, {r.group}": cents(r.average_state) for r in bands(d, negative=True).itertuples()})
    return out


def problems(ref, run):
    """What stops a run's rows from standing in for the reference's; empty when nothing does."""
    if list(ref.columns) != list(run.columns) or not ref[KEYS].equals(run[KEYS]):
        return ["the rows, columns or record counts differ"]
    out = []
    a, b = displayed(ref), displayed(run)
    out += [f"displayed {k}: {a[k]} against {b.get(k)}" for k in a if a[k] != b.get(k)]
    out += [f"displayed {k}: only in the run" for k in b if k not in a]
    for c in [c for c in ref.columns if c not in KEYS]:
        x, y = ref[c].astype(float), run[c].astype(float)
        both_blank = x.isna() & y.isna()
        bad = ~(((x - y).abs() <= limit(c, ref) + 1e-12) | both_blank)  # a blank on one side fails
        out += [f"{c}, {ref.table[i]} {ref.group[i]}: {x[i]} against {y[i]}" for i in ref.index[bad]]
    return out


def main(reference, run):
    failed = 0
    states = sorted(p.stem for p in reference.glob("??.csv"))
    if not states:
        raise SystemExit(f"no states in {reference}")
    for st in states:
        if not (run / f"{st}.csv").exists():
            print(f"{st}: FAIL, no run")
            failed += 1
            continue
        a, b = (json.loads((d / f"{st}.json").read_text()) for d in (reference, run))
        same_setup = all(a[k] == b[k] for k in ("policyengine-us", "policyengine-core", "dataset_sha256"))
        ha, hb = a["sha256"], b["sha256"]
        differ = sorted(k for k in ha.keys() | hb.keys() if ha.get(k) != hb.get(k))
        ref, got = (pd.read_csv(d / f"{st}.csv") for d in (reference, run))
        found = problems(ref, got) + ([] if same_setup else ["the model versions or Microcosm file differ"])
        num = [c for c in ref.columns if c not in KEYS and c in got]
        off = (ref[num].astype(float) - got[num].astype(float)).abs().max().max() if len(ref) == len(got) else None
        print(f"{st}: {'FAIL' if found else 'pass'}; {len(ha) - len(differ)} of {len(ha)} columns identical "
              f"for every tax unit; largest difference in any total or rate {off}")
        for k in differ[:40]:
            print(f"    not identical: {k}")
        for f in found[:40]:
            print(f"    {f}")
        failed += bool(found)
    print(f"{len(states) - failed} of {len(states)} states pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
