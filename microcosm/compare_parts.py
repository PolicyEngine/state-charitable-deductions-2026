"""Decide whether another machine's parts of the grid may replace the reference machine's.

Both folders hold grid_part.py's <part>.csv and <part>.json. We fixed the limits for the states before
the first run on GitHub's runners (2026-12-16) and those for actual-2026-core before its first run
there. A part passes when
  - every value the post or its charts display is the same after rounding. For a state: the state,
    federal and combined cents per dollar given, the share that itemizes, and the state cents in each
    income band the charts keep. For the nation: the same cents, the next-dollar cents, the share that
    itemizes and the gifts, for everyone, for itemizers and others, and for each kept band;
  - the rows, record counts and giving-record counts are the same;
  - tax units agree within 2 units, and billions within 0.01% of the row's gifts;
  - rates on all of what a unit gives, and on a gift of 2% of income, agree within 0.01 cents per
    dollar, and the share that itemizes within 0.01 points;
  - rates on a $100 step (first_dollar, last_dollar) agree within 0.1 cents per dollar, and the share
    of units a step saves anything within 0.1 points. Taxes are stored as 32-bit floats: next to a
    tax of $5 million the nearest storable values are $0.50 apart, half a cent per dollar of a $100
    step, so these rates carry rounding noise the others don't.
Every part in the reference folder must pass. If any fails, no part from the other machine goes in
the tables. Columns whose sha256 match hold identical values for every tax unit; the count is printed
first, and a mismatch there alone fails nothing.

A run folder may also hold alone-state-XX, the same state with each scenario in a process of its own.
Both parts must record the corresponding execution steps, and every sha256 must match.

Run: python -I microcosm/compare_parts.py <reference folder> <run folder>
"""

import json
import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))
_argv, sys.argv = sys.argv, sys.argv[:1]  # Both chart modules read their arguments on import.
from check_chart_values import shown as chart_label  # noqa: E402
from post_charts import CORE, MIN_GIVER_RECORDS, bands, by_income, cents  # noqa: E402

sys.argv = _argv
from grid_part import PARTS, scenarios  # noqa: E402

KEYS = ["config", "year", "reform", "placed_in", "table", "group", "records"]  # those a table has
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
    """{what it is: the value as the post shows it} for a part's rows."""
    if "placed_in" not in d:
        out = {}
        kept = d[(d.table == "itemizer status") | ((d.table == "fine agi band") & (d.giver_records >= MIN_GIVER_RECORDS))]
        for r in pd.concat([d[d.table == "all"], kept]).itertuples():
            state, federal = r.saved_state_b / r.gifts_b, r.saved_federal_b / r.gifts_b
            shown = {"state": cents(state), "federal": cents(federal), "federal and state": cents(state + federal),
                     "next dollar": cents(r.last_dollar_federal_state_mean), "gifts": round(float(r.gifts_b), 1),
                     "share that itemizes": round(float(r.itemizes_at_zero_share), 3)}
            if r.table == "fine agi band":
                shown["federal by year"] = cents(r.average_federal)
            if r.table == "all" and r.config == CORE:
                shown["map summary"] = cents(r.average_state)
            out.update({f"{k}, {r.group}": v for k, v in shown.items()})
        # Apply the site's rounding to the actual chart fields. It adds the stack
        # before formatting its components, which can differ from saved / gifts.
        chart = by_income(d)
        for row in chart["data"]:
            values = {s["key"]: row[s["key"]] for s in chart["series"]}
            values["total"] = sum(values.values())
            for key, value in values.items():
                out[f"stack {key}, {row['income']}"] = chart_label(value, chart["format"]["decimals"])
        return out
    a = d[d.table == "all"].iloc[0]
    state, federal = a.saved_state_b / a.gifts_b, a.saved_federal_b / a.gifts_b
    out = {"state": cents(state), "federal": cents(federal), "federal and state": cents(state + federal),
           "share that itemizes": round(float(a.itemizes_at_zero_share), 3)}
    out.update({f"state, {r.group}": cents(r.average_state) for r in bands(d, negative=True).itertuples()})
    return out


def problems(ref, run):
    """What stops a run's rows from standing in for the reference's; empty when nothing does."""
    keys = [k for k in KEYS if k in ref]
    if list(ref.columns) != list(run.columns) or not ref[keys].equals(run[keys]):
        return ["the rows, columns or record counts differ"]
    out = []
    a, b = displayed(ref), displayed(run)
    out += [f"displayed {k}: {a[k]} against {b.get(k)}" for k in a if a[k] != b.get(k)]
    out += [f"displayed {k}: only in the run" for k in b if k not in a]
    for c in [c for c in ref.columns if c not in keys]:
        x, y = ref[c].astype(float), run[c].astype(float)
        both_blank = x.isna() & y.isna()
        bad = ~(((x - y).abs() <= limit(c, ref) + 1e-12) | both_blank)  # a blank on one side fails
        out += [f"{c}, {ref.table[i]} {ref.group[i]}: {x[i]} against {y[i]}" for i in ref.index[bad]]
    return out


def isolation_problems(part, shared, alone):
    """Check that one run shared a process and the other timed each state scenario."""
    if part not in PARTS or not part.startswith("state-"):
        return [f"unknown state part {part}"]
    found = []
    separate = [f"{c}/{name}" for c, name in scenarios(part) if c == part]
    for label, note, expected in ((part, shared, [part]), (f"alone-{part}", alone, separate)):
        if note.get("part") != label:
            found.append(f"expected {label}, got {note.get('part')}")
        steps = note.get("steps")
        for key in expected:
            step = steps.get(key) if isinstance(steps, dict) else None
            if not isinstance(step, dict) or not all(
                type(step.get(k)) in (int, float) and step[k] > 0 for k in ("seconds", "peak_rss_gib")
            ):
                found.append(f"{label} has no execution record for {key}")
    return found


def main(reference, run):
    failed = 0
    parts = sorted(p.stem for p in reference.glob("*.json"))
    if not parts:
        raise SystemExit(f"no parts in {reference}")
    for part in parts:
        if not all((run / f"{part}.{x}").exists() for x in ("csv", "json")):
            print(f"{part}: FAIL, no run")
            failed += 1
            continue
        a, b = (json.loads((d / f"{part}.json").read_text()) for d in (reference, run))
        same_setup = all(a[k] == b[k] for k in ("policyengine-us", "policyengine-core", "dataset_sha256"))
        ha, hb = a["sha256"], b["sha256"]
        differ = sorted(k for k in ha.keys() | hb.keys() if ha.get(k) != hb.get(k))
        ref, got = (pd.read_csv(d / f"{part}.csv") for d in (reference, run))
        found = problems(ref, got) + ([] if same_setup else ["the model versions or Microcosm file differ"])
        num = [c for c in ref.columns if c not in KEYS and c in got]
        off = (ref[num].astype(float) - got[num].astype(float)).abs().max().max() if len(ref) == len(got) else None
        print(f"{part}: {'FAIL' if found else 'pass'}; {len(ha) - len(differ)} of {len(ha)} columns identical "
              f"for every tax unit; largest difference in any total or rate {off}")
        for k in differ[:40]:
            print(f"    not identical: {k}")
        for f in found[:40]:
            print(f"    {f}")
        failed += bool(found)
    print(f"{len(parts) - failed} of {len(parts)} parts pass")
    for p in sorted(run.glob("alone-*.json")):
        shared = run / p.name.removeprefix("alone-")
        first, second = (json.loads(f.read_text()) if f.exists() else {} for f in (shared, p))
        found = isolation_problems(shared.stem, first, second)
        a, b = first.get("sha256", {}), second.get("sha256", {})
        differ = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
        print(f"{p.stem}: {'FAIL' if found or differ else 'pass'}; {len(b) - len(differ)} of {len(b)} columns identical "
              f"to {shared.stem}'s, whose scenarios share a process")
        for f in found:
            print(f"    {f}")
        for k in differ[:40]:
            print(f"    not identical: {k}")
        failed += bool(found or differ)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
