"""State income tax of two single filers in every state, with and without a $5,000 gift, 2026.

The filers are the same in every state: single, 45, no dependents, insurance through a job, and all
income from wages. They differ in one thing. The homeowner pays $15,000 of mortgage interest and
$8,000 of property tax, and itemizes on the federal return. The renter pays neither, and takes the
federal standard deduction. Those choices hold at every income, though above $150,000 a renter with the
gift could pay less by itemizing in California, Hawaii, Maryland and Oregon, where state income tax alone
nearly fills the standard deduction. Wages run from $0 to $200,000 in steps of $2,500. Neither takes
Alaska's Permanent Fund dividend, which the model otherwise adds to an Alaska resident's income.

Writes results/filers-<policyengine-us version>.csv: one row per state, wage and filer, with each
tax in dollars without and with the gift.

Run: python -I filers/run.py [output folder, default results/]
"""

import csv
import importlib.metadata
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YEAR = 2026
GIFT = 5_000
WAGES = range(0, 200_001, 2_500)
FILERS = {"homeowner": (15_000, 8_000), "renter": (0, 0)}  # mortgage interest, property tax
STATES = """AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY
NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY""".split()
TAXES = ("state_income_tax", "income_tax", "local_income_tax")


def situation(states, gifts, oregon_prior=None):
    """One household per state, wage, filer and gift, named state|wages|filer|gift."""
    groups = ("families", "marital_units", "tax_units", "spm_units", "households")
    out = {"people": {}, **{g: {} for g in groups}}
    for state in states:
        for wages in WAGES:
            for filer, (interest, property_tax) in FILERS.items():
                for gift in gifts:
                    key = f"{state}|{wages}|{filer}|{gift}"
                    out["people"][key] = {
                        "age": {YEAR: 45},
                        "employment_income": {YEAR: wages},
                        "has_esi": {YEAR: True},
                        "takes_up_ak_permanent_fund_dividend_if_eligible": {YEAR: False},
                        "charitable_cash_donations": {YEAR: gift},
                        "home_mortgage_interest": {YEAR: interest},
                        "real_estate_taxes": {YEAR: property_tax},
                    }
                    for g in groups:
                        out[g][key] = {"members": [key]}
                    # Left to itself, the model picks what lowers federal tax alone, which above $150,000 would
                    # have the renter itemize in some places, and in DC pay more in total. And where both choices give
                    # the same federal tax, the gift could switch the homeowner to the standard deduction, which
                    # moves Colorado's tax by a dollar or two.
                    out["tax_units"][key]["tax_unit_itemizes"] = {YEAR: filer == "homeowner"}
                    out["households"][key]["state_code"] = {YEAR: state}
                    if state == "OR" and oregon_prior:
                        prior = oregon_prior[(wages, filer)]
                        out["tax_units"][key]["or_tax_before_credits_in_prior_year"] = {YEAR: prior}
    return out


def calculate(sit, variables):
    from policyengine_us import Simulation

    sim = Simulation(situation=sit)
    keys = list(sim.populations["tax_unit"].ids)
    return {v: dict(zip(keys, map(float, sim.calculate(v, YEAR)))) for v in variables}


def main(folder):
    version = importlib.metadata.version("policyengine-us")
    # Oregon counts the state income tax paid for the prior year when it works out some deductions.
    # Hold it at the tax without a gift, so that this year's gift can't change last year's tax.
    before = calculate(situation(["OR"], [0]), ["or_income_tax_before_credits"])["or_income_tax_before_credits"]
    prior = {(int(k.split("|")[1]), k.split("|")[2]): v for k, v in before.items()}
    out = calculate(situation(STATES, [0, GIFT], prior), [*TAXES, "tax_unit_itemizes"])
    rows = []
    for state in STATES:
        for wages in WAGES:
            for filer in FILERS:
                key = f"{state}|{wages}|{filer}|"
                row = {"policyengine_us": version, "year": YEAR, "state": state, "wages": wages, "filer": filer,
                       "gift": GIFT}
                for tax in TAXES:
                    row[f"{tax}_without_gift"] = round(out[tax][key + "0"], 2) + 0.0
                    row[f"{tax}_with_gift"] = round(out[tax][key + str(GIFT)], 2) + 0.0
                for name, gift in (("without", 0), ("with", GIFT)):
                    row[f"itemizes_{name}_gift"] = int(out["tax_unit_itemizes"][key + str(gift)])
                rows.append(row)
    path = Path(folder) / f"filers-{version}.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "results")
