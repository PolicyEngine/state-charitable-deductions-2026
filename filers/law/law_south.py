"""2026 state income tax for Virginia, Maryland, DC, Georgia and North Carolina, from the law.

Single filer aged 45, wages only, no dependents. The homeowner itemizes on the federal return and the renter
takes the federal standard deduction, with or without the gift. State tax only: no Maryland county tax.
itemized(..., 0) is federal itemized deductions without state income tax: interest, property tax and the
gift above 0.5% of wages (26 U.S.C. 170(b)(1)(I)).
"""
from federal import FILERS, itemized, schedule


def VA(wages, filer, gift):
    # Va. Code 58.1-322.03(1): federal itemizers must itemize, others take the standard deduction.
    # Itemized deductions are the federal ones less state income tax. Final 2026 Schedule A: report gifts at "the
    # limited amount as defined under federal law". Its cut for high incomes starts at $340,750.
    if filer == "homeowner":
        deduction = itemized(wages, filer, gift, 0)
    else:
        deduction = 8_750  # Va. Code 58.1-322.03(1)(b)(v), 2025 and 2026; 2026 Form 760 instructions, line 11
    exemption = 930  # Va. Code 58.1-322.03(2)(a); 2026 Form 760 instructions
    # Va. Code 58.1-320; 2026 Form 760 instructions, Tax Rate Schedule
    brackets = [(0, 0.02), (3_000, 0.03), (5_000, 0.05), (17_000, 0.0575)]
    return schedule(wages - deduction - exemption, brackets)


def MD(wages, filer, gift):
    # Md. Code, Tax-General (TG) 10-217(b)-(c): $3,350 plus inflation since 2024, rounded down to $50.
    # $3,400 for 2026: Comptroller, 2026 Employer Withholding Guide.
    deduction = 3_400
    # TG 10-218: only a federal itemizer may itemize, and may still choose the standard deduction (10-217(a)).
    # Federal itemized deductions "limited and reduced as required under the Internal Revenue Code", less
    # state income tax. The 7.5% cut starts at $200,000.
    if filer == "homeowner":
        deduction = max(deduction, itemized(wages, filer, gift, 0))
    # TG 10-211(b)-(c), not indexed; depends on federal adjusted gross income
    exemption = 3_200 if wages <= 100_000 else 1_600 if wages <= 125_000 else 800 if wages <= 150_000 else 0
    # TG 10-105(a)(1), as in force for 2026
    brackets = [(0, 0.02), (1_000, 0.03), (2_000, 0.04), (3_000, 0.0475), (100_000, 0.05), (125_000, 0.0525),
                (150_000, 0.055), (250_000, 0.0575), (500_000, 0.0625), (1_000_000, 0.065)]
    return schedule(wages - deduction - exemption, brackets)


def DC(wages, filer, gift):
    # D.C. Code 47-1803.04(b)-(d) (D.C. Law 26-189): the federal choice binds. Itemized deductions are allowed "to
    # the same extent" as federally, less income taxes. The 5% cut starts at $200,000.
    if filer == "homeowner":
        deduction = itemized(wages, filer, gift, 0)
    else:
        # D.C. Code 47-1801.04(3A); Office of Tax and Revenue notice of Oct. 1, 2026 gives $15,000 for 2026.
        # The gift adds nothing: 47-1803.02(a)(1B) adds back the federal deduction for non-itemizers.
        deduction = 15_000
    # D.C. Code 47-1806.03(a)(11), years after 2021. No personal exemption.
    brackets = [(0, 0.04), (10_000, 0.06), (40_000, 0.065), (60_000, 0.085), (250_000, 0.0925),
                (500_000, 0.0975), (1_000_000, 0.1075)]
    return schedule(wages - deduction, brackets)


def GA(wages, filer, gift, salt_cap=10_000):
    """salt_cap: Georgia's limit on state and local taxes in itemized deductions.

    $10,000 is the Department of Revenue's reading: the 2026 IT-511 (note at lines 12a-c) takes "state & local
    taxes" over "Georgia's limit of $10,000" out of the federal total. The words of O.C.G.A. 48-7-27(b)(3)
    (HB 1437, 2022, section 2-4) add back only income taxes imposed by a jurisdiction "except the State of
    Georgia" over $10,000, and HB 1199 (2026) doesn't exclude the higher federal limit. salt_cap=40_400 gives
    that reading. It lowers the tax (by $187 at $150,000) and never changes the saving.
    """
    rate = 0.0499  # O.C.G.A. 48-7-20(a.1), HB 463 (2026); 2026 IT-511, line 16
    if filer == "renter":
        # O.C.G.A. 48-7-27(a)(1)(B), HB 463; 2026 IT-511, line 11: a federal standard deduction means Georgia's. HB 1199
        # rejects the federal deduction for non-itemizers. No personal exemption for the filer.
        return rate * max(0.0, wages - 15_000)
    credit = 300  # eligible itemizer credit: O.C.G.A. 48-7-27.1 (SB 56, 2023); 2026 IT-511, line 19

    def owed(gift, withheld):
        # O.C.G.A. 48-7-27(a)(1)(A): the itemized deductions used in computing federal taxable income. 2026 IT-511,
        # line 12: a federal itemizer must itemize, and Georgia's own income tax stays in.
        over_cap = max(0.0, FILERS[filer][1] + withheld - salt_cap)
        return max(0.0, rate * (wages - itemized(wages, filer, gift, withheld) + over_cap) - credit)

    withheld = 0.0
    for _ in range(30):  # settles on withholding equal to the tax without the gift
        withheld = owed(0, withheld)
    return owed(gift, withheld)


def NC(wages, filer, gift):
    # G.S. 105-153.5(a): the larger of the standard deduction and North Carolina's own itemized list. A filer may
    # itemize here without itemizing federally.
    standard = 12_750  # G.S. 105-153.5(a)(1); not indexed
    # G.S. 105-153.5(a)(2)a: the gift allowed under section 170 of the Code as of July 5, 2025 (S.L. 2026-31),
    # so above the 0.5% floor. For the renter it could instead be $1,000 (section 170(p)); either is far below the
    # standard deduction. 105-153.5(a)(2)b: mortgage interest plus property tax, at most $20,000.
    own = min(20_000, itemized(wages, filer, 0, 0)) + itemized(wages, filer, gift, 0) - itemized(wages, filer, 0, 0)
    return 0.0399 * max(0.0, wages - max(standard, own))  # G.S. 105-153.7(a), S.L. 2026-41: 3.99% for 2026
