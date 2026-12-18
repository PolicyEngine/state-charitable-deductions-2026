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


def build(year, states=STATES, zero_only=False, or_prior=None):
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
    for state in states:
        for arch, (married, wages, mortgage, prop_tax, gifts) in ARCHETYPES.items():
            for gift in ([0] if zero_only else gifts):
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
                if or_prior is not None and state == "OR":
                    sit["tax_units"][k]["or_tax_before_credits_in_prior_year"] = {y: or_prior[arch]}
                sit["spm_units"][k] = {"members": list(members)}
                sit["households"][k] = {
                    "members": list(members),
                    "state_code": {y: state},
                }
                keys.append(k)
    return sit, keys


def oregon_prior(year):
    """Each Oregon household's no-gift Oregon tax before credits, under current law.

    Oregon's kicker credit is a share of the prior year's tax. When that input is
    missing, PolicyEngine US uses the current year's tax instead, so a gift would
    shrink its own kicker (policyengine-us#11660). Fixing the input at the
    no-gift amount in every run keeps the kicker out of the saving, as
    microcosm/grid.py does for the population. Returns None where the model has
    no such input (older versions), and those runs keep the model's default.
    """
    sit, keys = build(year, states=["OR"], zero_only=True)
    sim = Simulation(situation=sit)
    if "or_tax_before_credits_in_prior_year" not in sim.tax_benefit_system.variables:
        return None
    vals = sim.calculate("or_income_tax_before_credits", year)
    ids = list(sim.populations["tax_unit"].ids)
    by_key = dict(zip(ids, vals))
    return {k.split("|")[1]: float(by_key[k]) for k in keys}


def run(year, reform_name, version, or_prior=None):
    sit, keys = build(year, or_prior=or_prior)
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
                    # Keep the model value so that subtracting two liabilities
                    # cannot introduce a cent of rounding error.
                    var: (None if out[var][k] is None else float(out[var][k]))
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
    priors = {}
    for year, reform_name in plan:
        if year not in priors:
            priors[year] = oregon_prior(year)
            print(f"{version} {year} Oregon prior-year tax: {priors[year]}", file=sys.stderr, flush=True)
        print(f"{version} {year} {reform_name}", file=sys.stderr, flush=True)
        rows += run(year, reform_name, version, priors[year])
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {path}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
