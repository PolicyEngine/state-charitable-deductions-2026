"""Household sweep: state income tax on hypothetical households, with and
without a charitable cash gift, in every state and DC, for 2025 and 2026.

For 2026 it also reruns each case with one federal change switched off, to
show which federal changes reach each state's income tax in PolicyEngine US:

- no_170p:  the $1,000 ($2,000 joint) deduction for non-itemizers, 26 U.S.C. 170(p)
- no_floor: the 0.5% floor for itemizers, 26 U.S.C. 170(b)(1)(I)
- no_68:    the 2/37 limit on itemized deductions, 26 U.S.C. 68. It turns the
            whole limit off from 2026 (limitation.applies), as in 2018-2025.
            Turning off only limitation.obbb.applies would bring back the
            pre-2018 limit instead.

Switching a federal parameter off changes federal tax too; this script
records state, federal and local income tax separately, and the analysis
reads the state column.

Run: python -I scripts/sweep.py OUT.csv   (any Python with policyengine-us
installed; the version is written into every row).
"""

import csv
import importlib.metadata as md
import sys

from policyengine_core.reforms import Reform
from policyengine_us import Simulation

STATES = (
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN "
    "MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA "
    "WV WI WY"
).split()

# archetype: (married, wages, mortgage interest, real estate taxes, gifts)
ARCHETYPES = {
    "std_single_75k": (False, 75_000, 0, 0, [0, 1_000]),
    "std_joint_150k": (True, 150_000, 0, 0, [0, 2_000]),
    "item_single_200k": (False, 200_000, 20_000, 8_000, [0, 1_000, 10_000]),
    "top_single_1m": (False, 1_000_000, 0, 0, [0, 100_000, 110_000]),
}

FILING_STATUSES = [
    "SINGLE",
    "JOINT",
    "SEPARATE",
    "HEAD_OF_HOUSEHOLD",
    "SURVIVING_SPOUSE",
]
P = "gov.irs.deductions.itemized"
FROM_2026 = "2026-01-01.2100-12-31"


def reform_dict(name):
    if name == "baseline":
        return None
    if name == "no_170p":
        return {
            f"{P}.charity.non_itemizers_amount.{fs}": {FROM_2026: 0}
            for fs in FILING_STATUSES
        }
    if name == "no_floor":
        return {f"{P}.charity.floor.applies": {FROM_2026: False}}
    if name == "no_68":
        return {f"{P}.limitation.applies": {FROM_2026: False}}
    raise ValueError(name)


def build(year):
    y = str(year)
    sit = {
        "people": {},
        "families": {},
        "marital_units": {},
        "tax_units": {},
        "spm_units": {},
        "households": {},
    }
    keys = []
    for state in STATES:
        for arch, (married, wages, mortgage, prop_tax, gifts) in ARCHETYPES.items():
            for gift in gifts:
                k = f"{state}|{arch}|{gift}"
                head = {
                    "age": {y: 40},
                    "employment_income": {y: wages},
                    "charitable_cash_donations": {y: gift},
                }
                if mortgage:
                    head["home_mortgage_interest"] = {y: mortgage}
                if prop_tax:
                    head["real_estate_taxes"] = {y: prop_tax}
                members = [f"{k}|head"]
                sit["people"][f"{k}|head"] = head
                if married:
                    sit["people"][f"{k}|spouse"] = {"age": {y: 40}}
                    members.append(f"{k}|spouse")
                    sit["marital_units"][k] = {"members": list(members)}
                sit["families"][k] = {"members": list(members)}
                sit["tax_units"][k] = {"members": list(members)}
                sit["spm_units"][k] = {"members": list(members)}
                sit["households"][k] = {
                    "members": list(members),
                    "state_code": {y: state},
                }
                keys.append(k)
    return sit, keys


def run(year, reform_name, version):
    sit, keys = build(year)
    rd = reform_dict(reform_name)
    kwargs = {"situation": sit}
    if rd is not None:
        kwargs["reform"] = Reform.from_dict(rd, country_id="us")
    sim = Simulation(**kwargs)
    ids = list(sim.populations["tax_unit"].ids)
    out = {}
    for var in ["state_income_tax", "income_tax", "local_income_tax"]:
        try:
            vals = sim.calculate(var, year)
        except Exception as e:  # variable may not exist in older versions
            print(f"skip {var}: {e!r}", file=sys.stderr)
            vals = [None] * len(ids)
        out[var] = dict(zip(ids, vals))
    rows = []
    for k in keys:
        state, arch, gift = k.split("|")
        rows.append(
            {
                "policyengine_us": version,
                "year": year,
                "reform": reform_name,
                "state": state,
                "archetype": arch,
                "gift": int(gift),
                **{
                    var: (None if out[var][k] is None else round(float(out[var][k]), 2))
                    for var in out
                },
            }
        )
    return rows


def main(path):
    version = md.version("policyengine-us")
    plan = [(2025, "baseline")] + [
        (2026, r) for r in ["baseline", "no_170p", "no_floor", "no_68"]
    ]
    rows = []
    for year, reform_name in plan:
        print(f"{version} {year} {reform_name}", file=sys.stderr, flush=True)
        rows += run(year, reform_name, version)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {path}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
