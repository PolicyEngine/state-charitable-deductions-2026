"""2026 state income tax for the two filers in filers/run.py: Alabama, Arkansas, Mississippi, Oklahoma, New Mexico."""

from federal import FILERS, STANDARD, federal, gift_above_floor, schedule


def fica(wages):
    """26 U.S.C. 3101: 6.2% up to the 2026 Social Security wage base of $184,500, and 1.45%."""
    return 0.062 * min(wages, 184_500) + 0.0145 * wages


# ---------------------------------------------------------------- Alabama
AL_BRACKETS = [(0, 0.02), (500, 0.04), (3_000, 0.05)]  # Ala. Code 40-18-5, single; not indexed
AL_EXEMPTION = 1_500  # Ala. Code 40-18-19(a)(8), as reprinted in 2026 HB341 enrolled


def al_standard(wages):
    """2025 Form 40 booklet p. 9 (no 2026 booklet yet), single: $3,000, less $25 for each $500 of Alabama AGI
    above $25,500, down to $2,500 from $35,500."""
    return 2_500 + 25 * min(20, max(0, -(-(35_500 - wages) // 500)))


def _al(wages, filer, gift, federal_tax):
    interest, property_tax = FILERS[filer]
    # 40-18-15(a): interest, real estate tax, FICA withheld (2025 booklet, Schedule A line 6), and gifts as
    # allowed under 26 U.S.C. 170, so above the 0.5% floor, taken on Alabama AGI (= wages here).
    own = interest + property_tax + fica(wages) + gift_above_floor(wages, gift)
    # The federal tax deduction (Form 40 line 12) comes on top of either choice.
    return schedule(max(0.0, wages - max(own, al_standard(wages)) - federal_tax - AL_EXEMPTION), AL_BRACKETS)


def AL(wages, filer, gift, federal_paid=False):
    """Alabama deducts federal income tax (40-18-15(c)), and federal itemizers deduct Alabama tax, so the tax
    without the gift is solved by repetition.

    federal_paid=False: deduct the federal tax owed for 2026, as the Form 40 worksheet does (2025 booklet p. 31),
    so the gift's federal saving shrinks the deduction. federal_paid=True: Rule 810-3-15-.20(2)(a) lets a cash-basis
    filer deduct the federal tax paid during the year; withholding doesn't change with the gift.
    """
    withheld = 0.0
    for _ in range(100):  # converges fast: each round shrinks the gap by a factor of about 0.01
        withheld = _al(wages, filer, 0, federal(wages, filer, 0, withheld)[3])
    return _al(wages, filer, gift, federal(wages, filer, 0 if federal_paid else gift, withheld)[3])


# ---------------------------------------------------------------- Arkansas
# Act 1 of the 2026 First Extraordinary Session, 26-51-201(a)(4), for tax years from January 1, 2026; the same
# table is in DFA's 2026 AR1000ES (revised 5/6/2026) and its 2026 withholding formula.
AR_RATES = (0.0, 0.02, 0.03, 0.034, 0.037)
AR_TOPS = (5_599, 11_199, 15_999, 26_399)  # the last dollar taxed at each rate; DFA's 2026 constants use these
AR_HIGH = 94_700  # above this, 2% on the first $4,700 and 3.7% on the rest, less the bracket adjustment
AR_LOW_BAND = 4_700
AR_ADJUSTMENT = 290  # for the first $100 step above AR_HIGH; $10 less each step, and 0 above $97,600
AR_STANDARD = 2_470  # 2026 AR1000ES worksheet line 2; also the 2025 return's amount
AR_PERSONAL_CREDIT = 29  # 2026 AR1000ES
# Low-income tax table for single filers with total income up to $17,500 who take no itemized deductions (26-51-301;
# 2025 AR1000F instructions p. 24, latest): $0 up to $14,643, $29 up to $14,700, then $33 for the first $100 step
# and $7 more for each one after it.
AR_TABLE_ZERO, AR_TABLE_TOP = 14_643, 17_500
AR_LOW_CREDIT_TOP = 26_500  # 26-51-501(a)(6), 2025 AR1000F instructions p. 21 (latest): $60, less $5 per $100 above


def _ar_low_income_table(income, zero, top):
    """Tax from the low-income table; none applies above `top`."""
    if income > top:
        return float("inf")
    if income <= zero:
        return 0
    step = -(-(income - -(-zero // 100) * 100) // 100)  # 0 for the short first row, then 1, 2, ...
    return 29 if step <= 0 else 26 + 7 * step


def AR(wages, filer, gift, indexed=False):
    """indexed=False: the 2026 amounts published so far.

    indexed=True: my estimate of the final 2026 return. 26-51-201(d), 26-51-430(c) and 26-51-501(a)(6)(C) raise the
    amounts each year by inflation to August, at most 3%, and Act 1 puts the new table under that rule. DFA indexed
    the 2024 table within its first year (Act 1 of the 2024 2nd Extraordinary Session: $89,600; 2024 return:
    $92,300). BLS CPI-U rose about 3.1% to 3.3% (no October 2025 figure), so the 3% limit applies. DFA had posted no
    indexed 2026 amounts by December 23, 2026. For the low-income table this raises the income limits and keeps the
    2025 tax amounts.
    """
    up = (lambda x, unit=100: int(x * 1.03 / unit + 0.5) * unit) if indexed else (lambda x, unit=100: x)
    interest, property_tax = FILERS[filer]
    # Form AR3: real estate tax, mortgage interest, and the whole gift. 26-51-419 takes 26 U.S.C. 170 as of
    # January 1, 2019, so no 0.5% floor. No deduction for state or federal income tax.
    net = wages - max(interest + property_tax + gift, up(AR_STANDARD, 10))
    if net <= up(AR_HIGH):
        tops = [0] + [up(top + 1) - 1 for top in AR_TOPS]
        tax = schedule(net, list(zip(tops, AR_RATES)))
    else:
        steps_passed = sum(net > up(AR_HIGH + 100 * i) for i in range(1, AR_ADJUSTMENT // 10 + 1))
        tax = schedule(net, [(0, 0.02), (up(AR_LOW_BAND), 0.037)]) - (AR_ADJUSTMENT - 10 * steps_passed)
    # The filer may use the low-income table in place of the regular one, and then can't itemize.
    tax = min(tax, _ar_low_income_table(wages, up(AR_TABLE_ZERO, 1), up(AR_TABLE_TOP)))
    # Low-income credit: whole $5 steps, one for each $100 or part of it above the limit.
    over = max(0.0, net - up(AR_LOW_CREDIT_TOP))
    low_credit = max(0, 60 - 5 * -(-over // 100))
    return max(0.0, tax - AR_PERSONAL_CREDIT - low_credit)


# ---------------------------------------------------------------- Mississippi
MS_BRACKETS = [(0, 0.0), (10_000, 0.04)]  # Miss. Code 27-7-5, 2025 HB 1 (ch. 435): 4% for calendar year 2026
MS_EXEMPTION = 6_000  # 2025 Form 80-100 instructions, single (latest; set in statute, not indexed)
MS_STANDARD = 2_300  # Miss. Code 27-7-17(3)(b); 2025 Form 80-100 instructions, single


def MS(wages, filer, gift, floor=True):
    """Itemizing is open to all, whatever the federal choice (35 Miss. Admin. Code Pt. III 2.11.103).

    floor=True: 27-7-17(3)(a) allows the amount "allowable" federally, and Form 80-108 line 5 takes gifts from
    federal Schedule A, so the 0.5% floor applies. floor=False: no floor; the state hasn't confirmed it for 2026.
    """
    interest, property_tax = FILERS[filer]  # state income tax isn't deductible, 27-7-17(3)(a)(i)
    own = interest + property_tax + (gift_above_floor(wages, gift) if floor else gift)
    return schedule(max(0.0, wages - MS_EXEMPTION - max(own, MS_STANDARD)), MS_BRACKETS)


# ---------------------------------------------------------------- Oklahoma
OK_BRACKETS = [(0, 0.0), (3_750, 0.025), (4_900, 0.035), (7_200, 0.045)]  # 68 O.S. 2355(D); 2026 Form 511 packet
OK_EXEMPTION = 1_000  # 2026 Form 511 packet, line 11
OK_STANDARD = 6_350  # 2026 Form 511 packet, line 10
OK_CAP = 17_000  # 68 O.S. 2358(E)(3)(b); 2026 Schedule 511-D: itemized deductions other than gifts and medical


def OK(wages, filer, gift):
    """Follows the federal choice between itemizing and the standard deduction (2026 Form 511 packet, line 10)."""
    interest, property_tax = FILERS[filer]
    # The state income tax withheld counts toward the federal choice and is then added back (Schedule 511-D line 2).
    # A homeowner itemizes federally on $23,000 alone. A renter would need over $12,000 of state tax and doesn't.
    if federal(wages, filer, gift, 0)[0]:
        deduction = min(OK_CAP, interest + property_tax) + gift_above_floor(wages, gift)
    else:
        deduction = OK_STANDARD
    return schedule(max(0.0, wages - OK_EXEMPTION - deduction), OK_BRACKETS)


# ---------------------------------------------------------------- New Mexico
# NMSA 7-2-7(B), 2024 HB 252 section 5: single, tax years from January 1, 2025; not indexed.
NM_BRACKETS = [(0, 0.015), (5_500, 0.032), (16_500, 0.043), (33_500, 0.047), (66_500, 0.049), (210_000, 0.059)]


def NM(wages, filer, gift, nonitemizer=False):
    """Federal AGI less the federal standard or itemized deduction (NMSA 7-2-2(N)), following the federal choice.

    The low- and middle-income exemption ends at $36,667 for a single filer (2025 PIT-1 instructions, line 14).
    nonitemizer=False: 7-2-2(N) names only the standard and itemized deductions, so the federal deduction of up to
    $1,000 for non-itemizers (section 170(p)) stays out. nonitemizer=True: it comes in, if the unpublished 2026 PIT-1
    takes the federal deduction total.
    """
    interest, property_tax = FILERS[filer]
    if federal(wages, filer, gift, 0)[0]:
        # State income tax is added back, but only down to the federal standard deduction (2025 PIT-1, line 10
        # worksheet). These itemized deductions exceed $16,100 without it, so all of it comes out.
        deduction = max(STANDARD, interest + property_tax + gift_above_floor(wages, gift))
    else:
        deduction = STANDARD + (min(gift, 1_000) if nonitemizer else 0)
    return schedule(max(0.0, wages - deduction), NM_BRACKETS)
