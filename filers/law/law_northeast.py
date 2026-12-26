"""2026 state income tax for a single filer aged 45 with only wages: NY, ME, VT, MA, DE. Law only.

Each function takes (wages, filer, gift) and returns dollars, unrounded. Sources read 2026-12-23.
None of the five deducts federal income tax, and each takes state income tax out of any itemized deduction,
so the state tax withheld never enters.
"""

from federal import FILERS, gift_above_floor, schedule


def printed(income, table):
    """Tax under a schedule the law prints as (over, dollars, rate on the excess), dollars rounded by the law."""
    low, base, rate = [row for row in table if income >= row[0]][-1]
    return base + rate * (income - low)


# New York. Tax Law 601(c)(1)(B)(vii), taxable years beginning in 2026; same table in the 2026 IT-2105-I.
NY_TABLE = [(0, 0, 0.039), (8_500, 332, 0.044), (11_700, 473, 0.0515), (13_900, 586, 0.054),
            (80_650, 4_191, 0.059), (215_400, 12_141, 0.0685)]


def NY(wages, filer, gift):
    """Every resident may itemize, whatever the federal choice (Tax Law 615(a)). All amounts are 2026."""
    # 2026 Form IT-196 lines 16a-19: gifts less 0.5% of federal AGI, also for a filer who took the federal standard
    # deduction (2026 IT-196 instructions, line 16a: figure it "as if you had" itemized). State income tax comes
    # out on line 41 (615(c)(1)). The old 3% overall limit starts at $349,750 (same instructions, line 40).
    interest, property_tax = FILERS[filer]
    itemized = interest + property_tax + gift_above_floor(wages, gift)
    # Tax Law 615(f)(1); 2026 IT-196 instructions, line 46, Worksheet 3: a cut of up to 25% as NY AGI goes from
    # $100,000 to $150,000.
    itemized *= 1 - 0.25 * min(1, max(0, wages - 100_000) / 50_000)
    # 2026 IT-201 instructions, line 34: $8,000 standard deduction, single; take the larger.
    taxable = max(0, wages - max(8_000, itemized))
    tax = printed(taxable, NY_TABLE)
    # Recapture of the lower brackets, Tax Law 601(d-5)(3), 2026: phases in as NY AGI goes from $107,650 to $157,650.
    # At taxable income over $80,650 the full amount is $567 (the form's worksheet 7 gets $567.35).
    if wages > 107_650:
        full = 567 if taxable > 80_650 else 0.059 * taxable - tax
        tax += full * min(1, (wages - 107_650) / 50_000)
    return tax  # the household credit ends at $28,000 of federal AGI (2026 IT-201 instructions, line 40)


# Maine Revenue Services, "2026 Individual Income Tax Rates" (revised May 20, 2026), single.
ME_TABLE = [(0, 0, 0.058), (27_400, 1_589, 0.0675), (64_850, 4_117, 0.0715)]


def ME(wages, filer, gift):
    """Only a federal itemizer may itemize (36 MRSA 5125(1)). All amounts are 2026."""
    deduction = 15_700  # standard deduction, single, 36 MRSA 5124-C(1-C); no add-on for gifts
    if filer == "homeowner":
        # 36 MRSA 5125(3): federal itemized deductions less state income tax. The gift is the federal amount, after
        # the 0.5% floor (Maine uses the Code as of December 31, 2025: 36 MRSA 111(1-A)).
        interest, property_tax = FILERS[filer]
        itemized = interest + property_tax + gift_above_floor(wages, gift)
        # Cap: 36 MRSA 5125(4), $37,100 for 2026 (MRS 2026 estimated tax phaseout worksheet). Not reached here.
        deduction = max(deduction, min(37_100, itemized))
    # 36 MRSA 5125(7) and 5124-C(2); start of $102,250 for 2026 from the same MRS worksheet: either deduction phases
    # out over the next $75,000 of Maine AGI.
    deduction *= 1 - min(1, max(0, wages - 102_250) / 75_000)
    # Personal exemption $5,300, MRS 2026 rates sheet. Its phase-out starts above $266,700 (36 MRSA 5126-A(2)).
    return printed(max(0, wages - deduction - 5_300), ME_TABLE)


# Vermont. Rates: 32 V.S.A. 5822(a)(3). The 2026 rate schedule couldn't be read (tax.vermont.gov refuses requests).
# Dollar amounts come from the department's 2026 withholding tables, GB-1210 (annual, single): $5,400 an allowance;
# brackets start at $3,925, $54,675, $126,775 and $260,225. The first is half the standard deduction and the others
# sit that much above the income tax brackets. For 2025 the same steps give exactly the published amounts ($7,650;
# $49,400 and $119,700; $5,300).
VT_BRACKETS = [(0, 0.0335), (54_675 - 3_925, 0.066), (126_775 - 3_925, 0.076), (260_225 - 3_925, 0.0875)]


def VT(wages, filer, gift, floor=False, cap=False):
    """No itemized deductions; a credit of 5% of the first $20,000 of gifts, itemizer or not (32 V.S.A. 5822(d)(3)).

    Unsettled. The credit counts contributions "allowable under 26 U.S.C. 170", and Vermont uses the Code as of
    December 31, 2025 (32 V.S.A. 5824), which has the 0.5% floor in 170(b)(1)(I) and the $1,000 limit for
    non-itemizers in 170(p). Default: the whole gift counts. The department's 2025 IN-111 instructions, line 11, ask
    for "the amount contributed to qualified charities", and the statute gives the credit whether or not the filer
    itemizes. No 2026 instructions or guidance found.
    floor=True: only gifts above 0.5% of federal AGI count for the homeowner. The floor doesn't reach the renter: the
    federal deduction for non-itemizers is figured without it (P.L. 119-21, section 70425(a)(3)).
    cap=True: the renter, who takes the federal standard deduction, counts at most $1,000, with no floor (170(p)).
    """
    taxable = max(0, wages - 5_400 - 2 * 3_925)  # exemption and standard deduction, 32 V.S.A. 5811(21)(C)
    tax = schedule(taxable, VT_BRACKETS)
    if wages > 150_000:  # 32 V.S.A. 5822(a)(6): at least 3% of federal AGI
        tax = max(tax, 0.03 * wages)
    counted = gift_above_floor(wages, gift) if floor and filer == "homeowner" else gift
    if cap and filer == "renter":
        counted = min(gift, 1_000)
    return max(0, tax - 0.05 * min(20_000, counted))


def MA(wages, filer, gift, floor=False):
    """A flat 5% and a deduction for gifts, itemizer or not. Amounts are from the draft 2026 Form 1.

    Default, no floor: G.L. c. 62, s. 3(B)(a)(13) and s. 1(c) use section 170 as of January 1, 2024, and TIR 26-4
    (June 23, 2026) says Massachusetts doesn't conform to the 0.5% floor or the non-itemizer deduction.
    floor=True: the draft 2026 Form 1 instructions (Schedule Y, line 9c) say to enter federal Schedule A, line 15,
    which on the IRS's draft 2026 Schedule A is the gift after the 0.5% floor.
    """
    fica = min(2_000, 0.0765 * wages)  # line 11a: Social Security and Medicare tax, not more than $2,000
    deduction = gift_above_floor(wages, gift) if floor else gift
    return 0.05 * max(0, wages - fica - deduction - 4_400)  # line 2a: exemption, single; line 22: 5%


# Delaware. 30 Del. C. 1102(a)(14), in force for 2026; same table in the 2026 PIT-EST instructions.
DE_BRACKETS = [(0, 0), (2_000, 0.022), (5_000, 0.039), (10_000, 0.048), (20_000, 0.052), (25_000, 0.0555),
               (60_000, 0.066)]


def DE(wages, filer, gift, floor=True):
    """Every resident may itemize, whatever the federal choice (30 Del. C. 1109(a)). Amounts are fixed in statute.

    Section 1109(a) takes federal itemized deductions under current federal law, less Delaware income tax. A renter
    uses what "the person would have been entitled [to] had the person itemized", which includes the 0.5% floor.
    floor=False: no floor for the renter, if the division doesn't apply it to federal non-itemizers (2026 Form
    PIT-RSA isn't posted). The homeowner always has the floor.
    """
    interest, property_tax = FILERS[filer]
    counted = gift_above_floor(wages, gift) if floor or filer == "homeowner" else gift
    # Standard deduction $3,250, 30 Del. C. 1108(a)(3).
    taxable = max(0, wages - max(3_250, interest + property_tax + counted))
    return max(0, schedule(taxable, DE_BRACKETS) - 110)  # personal credit, 30 Del. C. 1110(b)(1)
