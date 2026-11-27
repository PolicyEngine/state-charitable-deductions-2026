"""Read a sweep CSV and write, per state, what a gift saves in state income
tax and which federal 2026 changes reach that saving in PolicyEngine US.

"Saves" = state income tax without the gift minus state income tax with it
(positive = the gift lowers state tax), rounded to the dollar.

A federal change "reaches" a state's tax when switching it off for 2026
changes the state saving by more than $1 for the archetype it applies to:
- 170(p): std_single_75k, $1,000 gift, and std_joint_150k, $2,000 gift
- floor:  item_single_200k, $1,000 and $10,000 gifts
- 68:     top_single_1m, the step from a $100,000 to a $110,000 gift

Run: python -I scripts/analyze.py results/sweep-<version>.csv results/states-<version>.csv
"""

import csv
import sys
from collections import defaultdict


def load(path):
    tax = defaultdict(dict)  # (year, reform, state, archetype) -> {gift: state tax}
    fed = defaultdict(dict)
    version = None
    with open(path) as f:
        for r in csv.DictReader(f):
            version = r["policyengine_us"]
            key = (int(r["year"]), r["reform"], r["state"], r["archetype"])
            tax[key][int(r["gift"])] = float(r["state_income_tax"])
            fed[key][int(r["gift"])] = float(r["income_tax"])
    return version, tax, fed


def saving(tax, year, reform, state, arch, gift, base_gift=0):
    t = tax[(year, reform, state, arch)]
    return round(t[base_gift] - t[gift], 2)


CHECKS = {
    "170p": [("std_single_75k", 1_000, 0), ("std_joint_150k", 2_000, 0)],
    "floor": [("item_single_200k", 1_000, 0), ("item_single_200k", 10_000, 0)],
    "68": [("top_single_1m", 110_000, 100_000)],
}
SWITCH = {"170p": "no_170p", "floor": "no_floor", "68": "no_68"}


def main(src, dst):
    version, tax, fed = load(src)
    states = sorted({k[2] for k in tax})
    rows = []
    for st in states:
        row = {"state": st, "policyengine_us": version}
        for arch, gift, base in [
            ("std_single_75k", 1_000, 0),
            ("std_joint_150k", 2_000, 0),
            ("item_single_200k", 1_000, 0),
            ("item_single_200k", 10_000, 0),
            ("top_single_1m", 110_000, 100_000),
        ]:
            label = f"{arch}_{gift}" + (f"_over_{base}" if base else "")
            row[f"save_2025_{label}"] = saving(tax, 2025, "baseline", st, arch, gift, base)
            row[f"save_2026_{label}"] = saving(tax, 2026, "baseline", st, arch, gift, base)
        for change, cases in CHECKS.items():
            deltas = []
            for arch, gift, base in cases:
                b = saving(tax, 2026, "baseline", st, arch, gift, base)
                s = saving(tax, 2026, SWITCH[change], st, arch, gift, base)
                deltas.append(round(b - s, 2))
            row[f"reaches_{change}"] = any(abs(d) > 1 for d in deltas)
            row[f"effect_{change}"] = ";".join(f"{d:.2f}" for d in deltas)
        row["state_tax_2026_std_single_75k_no_gift"] = tax[(2026, "baseline", st, "std_single_75k")][0]
        rows.append(row)
    with open(dst, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    has_tax = [r for r in rows if r["state_tax_2026_std_single_75k_no_gift"] > 0]
    print(f"{version}: {len(rows)} jurisdictions, {len(has_tax)} with wage income tax at $75,000")
    for change in CHECKS:
        hit = [r["state"] for r in rows if r[f"reaches_{change}"]]
        print(f"  {change} reaches {len(hit)}: {' '.join(hit)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
