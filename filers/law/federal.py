"""Federal amounts for a single filer aged 45 with only wages and no dependents, tax year 2026.

Rev. Proc. 2025-32 (brackets, standard deduction); 26 U.S.C. 170(p) (deduction for filers who don't
itemize), 170(b)(1)(I) (0.5% floor), 164(b)(6)-(7) (limit on state and local taxes, $40,400 for 2026).
The filers sit below the income where 26 U.S.C. 68 limits itemized deductions. The homeowner itemizes and the
renter takes the standard deduction at every income, as in filers/run.py.
"""

STANDARD = 16_100
FILERS = {"renter": (0, 0), "homeowner": (15_000, 8_000)}  # mortgage interest, property tax
BRACKETS = [(0, 0.10), (12_400, 0.12), (50_400, 0.22), (105_700, 0.24), (201_775, 0.32), (256_225, 0.35),
            (640_600, 0.37)]


def schedule(income, brackets):
    """Tax on `income` under [(lower bound, rate), ...]."""
    tax = 0.0
    for i, (low, rate) in enumerate(brackets):
        high = brackets[i + 1][0] if i + 1 < len(brackets) else float("inf")
        tax += max(0.0, min(income, high) - low) * rate
    return tax


def gift_above_floor(wages, gift):
    """The gift an itemizer deducts: up to 60% of adjusted gross income (170(b)(1)(G)), less 0.5% of it."""
    return max(0.0, min(gift, 0.6 * wages) - 0.005 * wages)


def itemized(wages, filer, gift, state_tax):
    """Federal itemized deductions; `state_tax` is the state income tax withheld during the year."""
    interest, property_tax = FILERS[filer]
    return interest + min(40_400, property_tax + state_tax) + gift_above_floor(wages, gift)


def federal(wages, filer, gift, state_tax=0.0):
    """(itemizes, deductions, taxable income, tax)."""
    standard = STANDARD + min(gift, 1_000)
    own = itemized(wages, filer, gift, state_tax)
    itemizes = filer == "homeowner"
    deductions = own if itemizes else standard
    taxable = max(0.0, wages - deductions)
    return itemizes, deductions, taxable, schedule(taxable, BRACKETS)
