"""2026 state income tax for the two filers in filers/run.py: Montana, North Dakota, Nebraska, Kansas, Colorado.

XX(wages, filer, gift) returns the state income tax in dollars, unrounded, from exact brackets.
Every amount is a published 2026 amount.
"""

from federal import FILERS, federal, gift_above_floor, schedule


def MT(wages, filer, gift):
    # Rates: HB 337 (2025) section 1, MCA 15-30-2103 for 2026; Montana Publication 1 (2026), 2026 tax tables.
    brackets = [(0, 0.047), (47_500, 0.0565)]
    # Montana taxable income is federal taxable income (MCA 15-30-2101(22)), so the federal choice to itemize, the
    # 0.5% floor and the $1,000 deduction for filers who don't itemize all carry over.
    # State income tax deducted federally is added back, but not below the federal standard deduction
    # (MCA 15-30-2120(2)(j); 2025 Form 2 instructions, Worksheet B, the latest published). The homeowner's other
    # deductions ($23,000) already exceed $16,100, so all of it comes back: leave it out from the start.
    return schedule(federal(wages, filer, gift)[2], brackets)


def ND(wages, filer, gift):
    # Rates: 2026 Form ND-1ES, page 2, single; N.D.C.C. 57-38-30.3(1).
    brackets = [(0, 0.0), (49_575, 0.0195), (250_400, 0.025)]
    # North Dakota taxable income is federal taxable income, and nothing adds back state income tax
    # (N.D.C.C. 57-38-30.3(2)). So the homeowner's North Dakota tax lowers its own base. Withholding is the tax
    # for the year without the gift: solve for the amount that equals the tax it produces.
    withheld = 0.0
    for _ in range(50):
        withheld = schedule(federal(wages, filer, 0, withheld)[2], brackets)
    return schedule(federal(wages, filer, gift, withheld)[2], brackets)


def NE(wages, filer, gift):
    # Rates: 2026 Nebraska Tax Calculation Schedule, single; Neb. Rev. Stat. 77-2715.03.
    brackets = [(0, 0.0246), (4_130, 0.0351), (24_760, 0.0455)]
    deduction = 8_850  # standard deduction, single: 2026 Form 1040N, line 6
    # Only a federal itemizer may itemize: federal itemized deductions less state income tax, if more than the
    # standard deduction (77-2716.01(3)-(4); 2026 Form 1040N, lines 7-10). Nebraska starts from federal adjusted
    # gross income, so the federal $1,000 deduction for filers who don't itemize doesn't reach it.
    itemizes, federal_deductions, _, _ = federal(wages, filer, gift)  # state income tax already left out
    if itemizes:
        deduction = max(deduction, federal_deductions)
    # Personal exemption credit, $176: 2026 Form 1040N, line 18.
    return max(0.0, schedule(max(0.0, wages - deduction), brackets) - 176)


def KS(wages, filer, gift, floor=True, cap_170p=False):
    """Kansas allows gifts "allowable as deductions in section 170" and follows the federal code as amended
    (K.S.A. 79-32,120(a)(5)(A), 79-32,109(a)(1)). The new 0.5% floor is inside section 170, so it applies here.
    The 2026 Schedule A and booklet don't mention it: floor=False leaves it out.
    cap_170p=True is the reading that section 170 allows a filer who takes the federal standard deduction only the
    $1,000 in 170(p). It is the weaker one: Kansas lets a filer itemize whatever the federal return does
    (79-32,120(a)(1)(B)), and Schedule A sets no such cap.
    """
    # Rates: 2026 Kansas booklet (IP26), Tax Computation Worksheet, single; K.S.A. 79-32,110.
    brackets = [(0, 0.052), (23_000, 0.0558)]
    standard = 3_605  # single: 2026 booklet, line 4; K.S.A. 79-32,119
    exemption = 9_160  # single: 2026 booklet, exemption allowance
    # 2026 Schedule A: mortgage interest, property tax without the federal cap, gifts; no state income tax.
    if cap_170p and not federal(wages, filer, gift)[0]:
        allowed_gift = min(gift, 1_000)
    else:
        allowed_gift = gift_above_floor(wages, gift) if floor else gift
    deduction = max(standard, sum(FILERS[filer]) + allowed_gift)
    return schedule(max(0.0, wages - exemption - deduction), brackets)


def CO(wages, filer, gift):
    # Rate: C.R.S. 39-22-104(1.7)(c). No temporary cut for 2026: the state owes no refunds for tax year 2026
    # (Legislative Council Staff forecast, December 2026). The graduated rates in Amendment 87 start in 2027.
    rate = 0.044
    # Starts from federal taxable income. State income tax deducted federally is added back, but not below the
    # federal standard deduction (39-22-104(3)(d)); the homeowner's other deductions exceed that, so leave it out.
    itemizes, _, taxable, _ = federal(wages, filer, gift)
    if not itemizes:
        # Subtract the gift the filer could have deducted by itemizing, above $500 (39-22-104(4)(m)). The 0.5%
        # floor comes first, and the federal $1,000 deduction stacks (Department of Revenue, Income Tax Topics:
        # Charitable Contributions, November 2026, as quoted in law/CO.md; not opened here).
        taxable -= max(0.0, gift_above_floor(wages, gift) - 500)
    # The addback of deductions above $1,000 starts at $300,000 of income (39-22-104(3)(p.7)).
    return rate * max(0.0, taxable)
