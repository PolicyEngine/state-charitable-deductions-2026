"""2026 state income tax for the two filers in filers/run.py: Minnesota, Wisconsin, Iowa, Missouri, Kentucky.

Written from the law on 2026-12-23. Every amount is a published 2026 amount.
`federal.py` holds the federal amounts; both filers are single, 45, wages only, so state AGI = wages.
"""

from federal import FILERS, STANDARD, federal, gift_above_floor, itemized, schedule


def withheld(tax_given_withheld):
    """The state tax for the year without the gift, when that tax itself depends on the federal deduction
    for the state tax withheld: solve w = tax(w) by repetition (each round shrinks the error at least 20-fold)."""
    w = 0.0
    for _ in range(40):
        w = tax_given_withheld(w)
    return w


# Minnesota ---------------------------------------------------------------------------------------------
# Rates, single, 2026: Minn. Stat. 290.06 subd. 2c, indexed; DOR "Minnesota income tax rates and brackets"
# page and 2026 Form M1 instructions (posted December 2026), tax rate schedule for single filers.
MN_BRACKETS = [(0, 0.0535), (33_310, 0.068), (109_430, 0.0785), (203_150, 0.0985)]
MN_STANDARD = 15_300  # 2026 Schedule M1SA instructions, standard deduction table, single, no boxes checked


def MN(wages, filer, gift):
    interest, property_tax = FILERS[filer]
    # Gifts count only above 1% of AGI, for itemizers and non-itemizers: Minn. Stat. 290.0122 subd. 4
    # (Laws 2026 ch. 128 art. 1 s. 4); 2026 Schedule M1SA lines 18-20.
    counted = max(0.0, gift - 0.01 * wages)
    # Itemized deductions: property tax up to $10,000, no state income tax (290.0122 subd. 3; M1SA line 8).
    # The cut in deductions at high incomes starts at $244,400 (M1SA line 28), above these filers.
    itemize = interest + min(10_000, property_tax) + counted
    # Not itemizing for Minnesota: standard deduction plus half of the counted gift over $500
    # (290.0132 subd. 7; 2026 Schedule M1M, worksheet for line 13). The choice doesn't depend on the federal
    # return (290.0132 subd. 19).
    standard = MN_STANDARD + 0.5 * max(0.0, counted - 500)
    # Alternative minimum tax (290.091; 2026 Schedule M1MT: 6.75% over a $73,100 exemption that shrinks above
    # $112,500) stays below the regular tax: at $150,000 it is at most $5,824, against $8,000
    # or more, and at $200,000 at most $10,042, against $11,800 or more.
    return schedule(max(0.0, wages - max(itemize, standard)), MN_BRACKETS)


# Wisconsin ---------------------------------------------------------------------------------------------
# Rates, single, 2026: Wis. Stat. 71.06, indexed; DOR 2026 Form 1-ES instructions, tax rate schedule A.
WI_BRACKETS = [(0, 0.035), (15_110, 0.044), (51_950, 0.053), (332_720, 0.0765)]


def WI_standard(income, formula=False):
    """2026 standard deduction, single: $13,960 less 12% of income over $20,120 (2026 Form 1-ES instructions).
    Wis. Stat. 71.05(22)(dp)1. says the deduction "shall be determined" under DOR's table, which applies the
    formula at the middle of each $500 band of income and rounds to a dollar. The line below matches all
    rows of the 2026 Form 1 table (pp. 35-37), which gives $13,960 below $20,000 and $0 from $136,500."""
    if formula:
        return max(0.0, 13_960 - 0.12 * max(0.0, income - 20_120))
    middle = income // 500 * 500 + 250
    return 0 if income >= 136_500 else int(max(0.0, 13_960 - 0.12 * max(0.0, middle - 20_120)) + 0.5)


def WI(wages, filer, gift, formula=False):
    """formula=True uses the exact standard deduction formula in place of the statute's table. At the wages
    in run.py it moves the tax by at most $1.61 and the saving by at most $1.52. It can also change the
    homeowner's saving at low earnings."""
    interest, property_tax = FILERS[filer]
    standard = WI_standard(wages, formula)
    # Exemption $700 (Wis. Stat. 71.05(23); 2026 Form 1 line 10a).
    tax = schedule(max(0.0, wages - standard - 700), WI_BRACKETS)
    # Itemized deduction credit: 5% of mortgage interest and gifts above the state standard deduction, whether
    # or not the filer itemizes federally; property and income taxes don't count (Wis. Stat. 71.07(5); 2026
    # Form 1 Schedule 1). Gifts count from the first dollar, up to 50% of AGI, because the state uses the 2022
    # Code (71.01(6)(n); 2026 Schedule I instructions, Part II item 4). The old section 68 cut starts at
    # $340,600 (same, item 1).
    credit = 0.05 * max(0.0, interest + min(gift, 0.5 * wages) - standard)
    # School property tax credit: 12% of up to $2,500 of property tax on the home (Wis. Stat. 71.07(9); 2026 Form 1
    # line 17b), $300 for the homeowner. It can't be refunded, so at low earnings it leaves the gift less tax to
    # cut. Renters get one on rent, which run.py doesn't give these filers.
    school = 0.12 * min(2_500, property_tax)
    return max(0.0, tax - credit - school)


# Iowa --------------------------------------------------------------------------------------------------
def IA(wages, filer, gift):
    def tax(state_tax, gift):
        # 3.8% of federal taxable income (Iowa Code 422.5(1)(a), 422.7; 2026 IA 1040 instructions, lines 2 and 5),
        # so the federal standard or itemized deduction, the 0.5% floor and the $1,000 deduction for
        # non-itemizers all count. Nothing adds back the state income tax deducted federally (422.7 lists none).
        _, _, taxable, _ = federal(wages, filer, gift, state_tax)
        # $40 personal exemption credit (Iowa Code 422.12(2)(a)(1); 2026 IA 1040 instructions, exemption credits).
        return max(0.0, 0.038 * taxable - 40)

    # School district and county surtaxes are local taxes, left out.
    return tax(withheld(lambda w: tax(w, 0)), gift)


# Missouri ----------------------------------------------------------------------------------------------
# Rates, 2026: RSMo 143.011, indexed; 2026 Form MO-1040 instructions, tax chart. The chart rounds the tax at
# $9,436 to $263; the brackets give $262.86.
MO_BRACKETS = [(0, 0.0), (1_348, 0.02), (2_696, 0.025), (4_044, 0.03), (5_392, 0.035), (6_740, 0.04),
               (8_088, 0.045), (9_436, 0.047)]


def MO_federal_share(income):
    """Share of federal income tax that is deductible: RSMo 143.171.2; 2026 MO-1040 line 12."""
    for top, share in [(25_000, 0.35), (50_000, 0.25), (100_000, 0.15), (125_000, 0.05)]:
        if income <= top:
            return share
    return 0.0


def MO(wages, filer, gift):
    def tax(state_tax, gift):
        itemizes, _, _, federal_tax = federal(wages, filer, gift, state_tax)
        deduction = STANDARD  # the federal standard deduction, without the gift add-on: RSMo 143.131.2, line 14
        if itemizes:
            # Only federal itemizers may itemize: federal total (after the 0.5% floor), less state income tax,
            # plus Social Security (6.2% up to $184,500, SSA 2026 wage base) and Medicare tax (1.45%).
            # RSMo 143.141; 2026 Form MO-A, Part 2. They may take the standard deduction if it's larger.
            payroll = 0.062 * min(wages, 184_500) + 0.0145 * wages
            deduction = max(deduction, itemized(wages, filer, gift, state_tax) - state_tax + payroll)
        # Part of the federal tax for the same year, up to $5,000: RSMo 143.171.2; 2026 MO-1040 lines 11-13.
        federal_deduction = min(5_000, MO_federal_share(wages) * federal_tax)
        return schedule(max(0.0, wages - deduction - federal_deduction), MO_BRACKETS)

    return tax(withheld(lambda w: tax(w, 0)), gift)


# Kentucky ----------------------------------------------------------------------------------------------
def KY(wages, filer, gift, floor=True, nonitemizer_deduction=False):
    """Two points are open. No 2026 Schedule A was posted by 2026-12-23.

    floor: KRS 141.010(21) adopts the Code as of December 31, 2025, for 2026, and KRS 141.019(2) allows its
    deductions with listed exceptions that leave out section 170. So the 0.5% floor applies (default).
    DOR's 2026 e-file handbook (Publication 1345 v1.0, p. 6) still says recent federal changes "do not apply to
    Kentucky returns"; floor=False counts the gift in full, as the 2025 instructions did.

    nonitemizer_deduction: a renter takes the federal standard deduction but itemizes for Kentucky, and KRS
    141.019(2) doesn't name section 170(p). True adds that $1,000 to the renter's Kentucky deductions. The
    default leaves it out: KRS 141.017(2) bars deducting the same gift twice."""
    interest, _ = FILERS[filer]
    # Itemized: mortgage interest on the main home and gifts, no taxes (KRS 141.019(2)(a) and (j)). A filer may
    # itemize for Kentucky only (2025 Form 740 instructions, Schedule A).
    itemize = interest + (gift_above_floor(wages, gift) if floor else gift)
    if nonitemizer_deduction and not federal(wages, filer, gift)[0]:
        itemize += min(gift, 1_000)
    # Standard deduction $3,360 (KRS 141.081; DOR announcement, September 4, 2025); 3.5% (KRS 141.020(2)(f)).
    return 0.035 * max(0.0, wages - max(3_360, itemize))
