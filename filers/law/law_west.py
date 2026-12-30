"""2026 state income tax for CA, OR, HI, AZ, UT and ID, from the law. See filers/run.py for the filers.

Each function returns the state income tax in dollars, unrounded, from exact brackets.
Official pages read on 2026-12-23.
"""

from federal import FILERS, STANDARD, federal, gift_above_floor, schedule


def settle(tax_given_withheld):
    """The year's tax without the gift, when that same tax (as withheld) is deducted in computing it."""
    tax = 0.0
    for _ in range(100):
        tax = tax_given_withheld(tax)
    return tax


# ---------------------------------------------------------------- California (all amounts 2026)
# FTB 2026 California Tax Rate Schedules, Schedule X (single)
CA_BRACKETS = [(0, 0.01), (11_456, 0.02), (27_157, 0.04), (42_861, 0.06), (59_498, 0.08), (75_197, 0.093),
               (384_109, 0.103), (460_927, 0.113), (768_213, 0.123)]
CA_STANDARD = 5_900  # FTB Tax News, October 2026, 2026 indexing
CA_EXEMPTION_CREDIT = 158  # same; its phase-out starts above $252,203 (2025), out of range


def CA(wages, filer, gift):
    # The Code as of 1/1/2025 (RTC 17024.5(a)(1)(Q)): no 0.5% floor and no 170(p) deduction (also RTC 17250.2).
    # State income tax isn't deductible. The filer may itemize for CA whatever the federal choice (RTC 17073.5).
    # The cut in itemized deductions (RTC 17077) starts above $252,203 (2025), out of range.
    itemized = sum(FILERS[filer]) + min(gift, 0.5 * wages)  # 50% limit, RTC 17250.1(b)
    taxable = max(0, wages - max(CA_STANDARD, itemized))
    return max(0, schedule(taxable, CA_BRACKETS) - CA_EXEMPTION_CREDIT)


# ---------------------------------------------------------------- Oregon (all amounts 2026)
# Rates: ORS 316.037. 2026 brackets: DOR Publication OR-ESTIMATE 2026, chart S; same in the 2026 withholding formulas
OR_BRACKETS = [(0, 0.0475), (4_550, 0.0675), (11_400, 0.0875), (125_000, 0.099)]
# DOR Oregon Withholding Tax Formulas, effective 1/1/2026 (rev. 12-31-25). OR-ESTIMATE (rev. 10-07-25) had
# estimated $2,900 and $260; the 2026 Form OR-40 instructions aren't posted.
OR_STANDARD = 2_910
OR_EXEMPTION_CREDIT = 263  # none if federal AGI exceeds $100,000 (ORS 316.085(5)); at exactly $100,000 it stays
# Most federal tax that can be subtracted, by federal AGI: ORS 316.695(3)(b)-(c), 2026 amounts from the same formulas
OR_FEDERAL_TAX_CAP = [(145_000, 0), (140_000, 1_750), (135_000, 3_500), (130_000, 5_250), (125_000, 7_000), (0, 8_750)]


def OR(wages, filer, gift, both=False, fixed_federal_tax=False):
    # Starts from federal taxable income (ORS 316.048), swaps the federal standard or itemized deductions for the
    # larger Oregon one (ORS 316.695(1)), and subtracts federal tax up to the cap. Oregon itemized deductions are the
    # federal ones, with the 0.5% floor, less Oregon income tax (ORS 316.695(1)(d)); federal itemizing isn't needed.
    #
    # both: does a renter who itemizes only for Oregon also keep the federal 170(p) deduction of up to $1,000?
    #   False: no, one or the other. DOR's rule for the like deduction in 2021 (Publication OR-17 2021, code 363).
    #   True: yes. ORS 316.695(1) adds back only 63(c) and 63(d) deductions, and 170(p) is neither.
    #   DOR hasn't published a 2026 rule.
    # fixed_federal_tax: which federal tax is subtracted?
    #   False: this year's, so the gift lowers it (ORS 316.685(1)(a), accrual method; Publication OR-17 2025,
    #     "current year's federal income tax liability"). Extra tax paid this year for a prior year also counts;
    #     these filers have none, with or without the gift.
    #   True: the same federal tax with and without the gift.
    cap = next(amount for agi, amount in OR_FEDERAL_TAX_CAP if wages >= agi)
    credit = OR_EXEMPTION_CREDIT if wages <= 100_000 else 0

    def tax(gift, withheld):
        itemizes, _, _, federal_tax = federal(wages, filer, 0 if fixed_federal_tax else gift, withheld)
        nonitemizer = 0 if itemizes else min(gift, 1_000)
        itemized = sum(FILERS[filer]) + gift_above_floor(wages, gift) + (nonitemizer if both else 0)
        deduction = max(OR_STANDARD + nonitemizer, itemized)
        taxable = max(0, wages - deduction - min(cap, federal_tax))
        return max(0, schedule(taxable, OR_BRACKETS) - credit)

    withheld = settle(lambda t: tax(0, t))
    return tax(gift, withheld)


# ---------------------------------------------------------------- Hawaii (all amounts 2026)
# HRS 235-51(c), taxable years beginning after 12/31/2024: (over, tax on that amount as printed, rate above it)
HI_TABLE = [(0, 0, 0.014), (9_600, 134, 0.032), (14_400, 288, 0.055), (19_200, 552, 0.064), (24_000, 859, 0.068),
            (36_000, 1_675, 0.072), (48_000, 2_539, 0.076), (125_000, 8_391, 0.079), (175_000, 12_341, 0.0825)]
HI_STANDARD = 8_000  # 2026 Form N-11 instructions, line 23
HI_EXEMPTION = 1_144  # 2026 Form N-11 instructions, line 25


def HI(wages, filer, gift):
    # The filer may itemize for HI whatever the federal choice. The 0.5% floor applies to itemized gifts (2026 N-11
    # instructions, Worksheet A-4), and the standard deduction grows by gifts up to $1,000 (line 23 worksheet).
    # State income tax is deductible only if federal AGI is under $100,000 (Worksheet A-2, line 5).
    # Itemized deductions shrink by 3% of federal AGI above $166,800.
    def tax(gift, withheld):
        itemized = sum(FILERS[filer]) + gift_above_floor(wages, gift) + (withheld if wages < 100_000 else 0)
        itemized -= 0.03 * max(0, wages - 166_800)
        taxable = max(0, wages - HI_EXEMPTION - max(HI_STANDARD + min(gift, 1_000), itemized))
        over, base, rate = [row for row in HI_TABLE if row[0] <= taxable][-1]
        return base + rate * (taxable - over)

    withheld = settle(lambda t: tax(0, t))
    return tax(gift, withheld)


# ---------------------------------------------------------------- Arizona (all amounts 2026)
AZ_RATE = 0.025  # ARS 43-1011; 2026 Form 140 instructions, line 46
AZ_STANDARD = 16_100  # 2026 Form 140 instructions, line 43


def AZ(wages, filer, gift):
    # The filer may itemize for AZ whatever the federal choice (2026 Form 140 instructions, line 43). Itemized
    # deductions are the federal ones, with the 0.5% floor (ARS 43-1042(A)), and state and local taxes, Arizona's included, up
    # to $10,000 (ARS 43-1042(D); 2026 Schedule A, lines 1-3). The standard deduction grows by gifts up to $1,000
    # (ARS 43-1041(I)(2); 2026 Form 140, line 44).
    interest, property_tax = FILERS[filer]

    def tax(gift, withheld):
        itemized = interest + min(10_000, property_tax + withheld) + gift_above_floor(wages, gift)
        return AZ_RATE * max(0, wages - max(AZ_STANDARD + min(gift, 1_000), itemized))

    withheld = settle(lambda t: tax(0, t))
    return tax(gift, withheld)


# ---------------------------------------------------------------- Utah (all amounts 2026)
UT_RATE = 0.0445  # Utah Code 59-10-104 (SB 60 of 2026); 2026 Form TC-40, line 8
UT_CREDIT_RATE = 0.06  # Utah Code 59-10-1018; 2026 TC-40, line 14
UT_PHASEOUT_START, UT_PHASEOUT_RATE = 18_696, 0.013  # 2026 TC-40, lines 15 and 17


def UT(wages, filer, gift):
    # Tax on AGI less a credit: 6% of the federal deduction claimed (2026 TC-40, line 10), without state income tax
    # (line 12), less 1.3% of income over $18,696. The federal choice binds. The 170(p) deduction isn't on the
    # federal line that Utah uses (Form 1040, line 12e), so it doesn't count.
    withheld = UT(wages, filer, 0) if gift else UT_RATE * wages  # any positive amount gives the same federal choice
    if federal(wages, filer, gift, withheld)[0]:
        deduction = sum(FILERS[filer]) + gift_above_floor(wages, gift)
    else:
        deduction = STANDARD
    credit = max(0, UT_CREDIT_RATE * deduction - UT_PHASEOUT_RATE * max(0, wages - UT_PHASEOUT_START))
    return max(0, UT_RATE * wages - credit)


# ---------------------------------------------------------------- Idaho
ID_RATE = 0.053  # Idaho Code 63-3024, in force for 2026
ID_ZERO_BAND = 4_811  # 2025 amount (Tax Commission rate schedule); the indexed 2026 amount isn't published


def ID(wages, filer, gift):
    # The federal standard deduction ($16,100 for 2026) or federal itemized deductions, with the 0.5% floor, less
    # state income tax (Idaho Code 63-3022(j)). The Code as of 1/1/2026 (63-3004). A renter's 170(p) deduction comes
    # through federal taxable income (63-3011B) with no add-back; the 2026 Form 40 isn't posted.
    # Left out, the same with and without the gift: the $10 building fund tax and the refundable grocery credit.
    itemized = sum(FILERS[filer]) + gift_above_floor(wages, gift)
    deduction = max(STANDARD + min(gift, 1_000), itemized)
    return ID_RATE * max(0, wages - deduction - ID_ZERO_BAND)
