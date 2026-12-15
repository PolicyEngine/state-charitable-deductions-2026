"""Compare the law's saving on each audited household gift with the model's.

Inputs:
  results/law-cases.csv    the audit's household cases: the saving the law gives
                           (with its arithmetic) for a gift moving from
                           `gift_from` to `gift_to`
  results/sweep-<v>.csv    the household sweep at each policyengine-us version
                           (main-0b3df34a: an unreleased build, baseline rows only)
Output:
  results/law-vs-model.csv one row per case with the model's state income tax
                           saving at each version and whether it is within $1
                           of the law

The model's saving is state income tax at `gift_from` minus state income tax at
`gift_to`, from the sweep's baseline rows. For the nine states with no wage
income tax (unit NOTAX), it is the saving farthest from zero among them. Cases the sweep does not cover (a
household or gift the sweep has no row for) keep the law side only.

policyengine-us 2.2.2 counts New York City and Maryland county tax inside
state income tax, and later versions do not, so 2.2.2 rows for New York and
Maryland compare a different quantity; the output flags them.

Run: python -I scripts/law_vs_model.py
"""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSIONS = ["2.2.2", "2.49.2", "2.154.1", "2.157.1", "2.171.3", "main-0b3df34a", "2.191.0", "2.229.6"]
TOLERANCE = 1.0
NO_TAX = ["AK", "FL", "NV", "NH", "SD", "TN", "TX", "WA", "WY"]


def fmt(x):
    return "" if x is None else f"{x:.2f}"


def main():
    sweeps = {}
    for v in VERSIONS:
        p = ROOT / f"results/sweep-{v}.csv"
        if not p.exists():
            continue
        t = {}
        for r in csv.DictReader(open(p)):
            if r["reform"] == "baseline":
                t[(int(r["year"]), r["state"], r["archetype"], float(r["gift"]))] = float(r["state_income_tax"])
        sweeps[v] = t
    out = []
    for c in csv.DictReader(open(ROOT / "results/law-cases.csv")):
        row = {k: c[k] for k in ["unit", "state", "household", "year", "gift_from", "gift_to", "law_saving"]}
        law = float(c["law_saving"]) if c["law_saving"] else None
        for v, t in sweeps.items():
            model = None
            states = NO_TAX if c["unit"] == "NOTAX" else [c["state"]] if c["state"] else []
            if c["gift_to"] and c["archetype"] and states:
                savings = []
                for st in states:
                    k0 = (int(c["year"]), st, c["archetype"], float(c["gift_from"]))
                    k1 = (int(c["year"]), st, c["archetype"], float(c["gift_to"]))
                    if k0 in t and k1 in t:
                        savings.append(t[k0] - t[k1])
                if len(savings) == len(states):
                    # For the no-tax group, report the saving farthest from zero.
                    model = max(savings, key=abs)
            row[f"model_{v}"] = fmt(model)
            row[f"match_{v}"] = "" if model is None or law is None else str(abs(model - law) <= TOLERANCE).lower()
        notes = []
        if c["state"] in ("NY", "MD"):
            notes.append("2.2.2 counts NYC or Maryland county tax as state tax")
        if "Unsettled" in c["law_saving_text"]:
            notes.append("law value is the primary reading; the law is unsettled (law_saving_text)")
        if c["unit"] == "NOTAX":
            notes.append("model value is the saving farthest from zero across the nine states")
        row["note"] = "; ".join(notes)
        out.append(row)
    with open(ROOT / "results/law-vs-model.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(out[0]))
        w.writeheader()
        w.writerows(out)
    for v in sweeps:
        m = [r[f"match_{v}"] for r in out if r[f"match_{v}"]]
        print(f"{v}: {m.count('true')} of {len(m)} comparable cases within ${TOLERANCE:.0f} of the law")


if __name__ == "__main__":
    main()
