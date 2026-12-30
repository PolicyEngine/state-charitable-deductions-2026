"""Check the two filers' results against the law and against the filers' definition. No model runs.

Run: python -I filers/test_filers.py
"""

import csv
import inspect
import json
import re
import sys
import unittest
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "filers"), str(ROOT / "filers" / "law")]
import compare  # noqa: E402
import law_gulf  # noqa: E402
import law_midwest  # noqa: E402
import other_readings  # noqa: E402
import post  # noqa: E402
import run  # noqa: E402

# From $50,000 of wages, where the model and the law calculators differ by more than $1, the most they differ by,
# in dollars.
# In all of these but Arkansas, the state tax takes in federal tax or the deduction for state tax
# withheld, and the two sides estimate withholding differently: the model applies a withholding
# formula, and the calculators withhold the year's own tax. The gap shows only where a bracket or a
# cap falls between the two.
WITHHOLDING = {("AL", "homeowner"): 9, ("HI", "homeowner"): 6, ("HI", "renter"): 7, ("ND", "homeowner"): 16,
               ("OR", "homeowner"): 54}
# Below $50,000 the model also counts credits and limits for people with low incomes that the calculators leave out.
# They change how much of the gift's deduction turns into a saving. For each, the most the two sides' savings differ by, in dollars, and the wages where they do.
BELOW_50K = {
    # Credits for people with low incomes: Kentucky's family size credit, Massachusetts's no-tax status and limited
    # income credit, New York's household credit, New Mexico's low-income rebate and exemption, and Delaware's choice
    # between a refundable and a larger nonrefundable earned income credit.
    ("KY", "homeowner"): (62, 17_500, 20_000), ("KY", "renter"): (57, 7_500, 20_000),
    ("MA", "homeowner"): (127, 5_000, 10_000), ("MA", "renter"): (127, 5_000, 10_000),
    ("NY", "homeowner"): (41, 25_000, 27_500), ("NM", "homeowner"): (27, 25_000, 32_500),
    ("DE", "renter"): (52, 12_500, 12_500),
    # Nebraska caps a filer's tax at their federal tax, which the gift lowers.
    ("NE", "renter"): (45, 17_500, 17_500),
    # The federal deduction for state tax: the model deducts withholding by formula, or the state sales tax if that
    # is larger, and Colorado and Montana add income tax back to a federal taxable income that is already zero.
    ("AL", "homeowner"): (5, 27_500, 40_000), ("AZ", "homeowner"): (11, 25_000, 27_500),
    ("CO", "homeowner"): (23, 25_000, 27_500), ("GA", "homeowner"): (36, 30_000, 32_500),
    ("HI", "homeowner"): (26, 25_000, 47_500), ("IA", "homeowner"): (24, 25_000, 27_500),
    ("MT", "homeowner"): (26, 25_000, 27_500), ("OR", "homeowner"): (14, 30_000, 42_500),
    ("UT", "homeowner"): (52, 30_000, 32_500), ("ME", "homeowner"): (3, 30_000, 32_500),
    # Federal tax after the earned income credit in Alabama's deduction for federal tax.
    ("AL", "renter"): (6, 17_500, 17_500),
    # Idaho's zero bracket: the calculator uses the 2025 amount, and the model indexes it.
    ("ID", "homeowner"): (6, 30_000, 32_500),
}
# Arkansas indexes its tax table and standard deduction each year and hasn't published the 2026
# amounts. The model indexes them; the calculator uses the amounts in Act 1 of 2026 by default.
ARKANSAS = "AR"
# At these incomes the gift brings the filer's low-income credit into play. The calculator's
# estimate indexes the credit's income limits, and the model keeps them at the 2025 amounts.
# Each entry is the model's saving minus the calculator's, in dollars.
ARKANSAS_APART = {(50_000, "homeowner"): 25.0, (55_000, "homeowner"): -25.4,
                  (30_000, "renter"): 37.6, (32_500, "renter"): -42.0}

# Cents per $1 at $100,000 under each other reading: (state, switches, homeowner, renter), worked out by hand
# from the law pages. A 0.5% floor leaves out $500 of the $5,000.
OTHER_READINGS = [
    ("AR", (), 3.6, 7.1),
    ("DE", ("floor",), 5.9, 2.3),
    ("KS", ("floor",), 5.6, 1.6),
    ("KS", ("cap_170p",), 5.0, 0.0),
    ("KY", ("floor",), 3.5, 1.1),
    ("KY", ("nonitemizer_deduction",), 3.2, 1.5),
    ("KY", ("floor", "nonitemizer_deduction"), 3.5, 1.8),
    ("MA", ("floor",), 4.5, 4.5),
    ("MS", ("floor",), 4.0, 2.2),
    ("NM", ("nonitemizer",), 4.4, 1.0),
    ("OR", ("both",), 7.9, 4.5),
    ("VT", ("floor",), 4.5, 5.0),
    ("VT", ("cap",), 5.0, 1.0),
]


def shown(dollars):
    """The cents per $1 a chart should show: the saving to the cent, over $5,000, rounded half up."""
    return (Decimal(f"{dollars:.2f}") / 50).quantize(Decimal("0.1"), ROUND_HALF_UP)


def rows(name):
    with (ROOT / "results" / name).open() as f:
        return list(csv.DictReader(f))


class Filers(unittest.TestCase):
    def test_only_the_state_differs(self):
        sit = run.situation(["CA", "TX"], [0, run.GIFT])
        for key, person in sit["people"].items():
            if key.startswith("CA|"):
                self.assertEqual(person, sit["people"][key.replace("CA|", "TX|")])
        self.assertEqual(len(sit["people"]), 2 * len(run.WAGES) * 2 * 2)

    def test_every_case_is_there_once(self):
        cases = [(r["state"], int(r["wages"]), r["filer"]) for r in rows(f"filers-{post.VERSION}.csv")]
        self.assertEqual(len(cases), len(set(cases)))
        self.assertEqual(set(cases), {(s, w, f) for s in run.STATES for w in run.WAGES for f in run.FILERS})
        self.assertEqual({r["policyengine_us"] for r in rows(f"filers-{post.VERSION}.csv")}, {post.VERSION})

    def test_the_homeowner_itemizes_federally_and_the_renter_does_not(self):
        for r in rows(f"filers-{post.VERSION}.csv"):
            expected = "1" if r["filer"] == "homeowner" else "0"
            self.assertEqual((r["itemizes_without_gift"], r["itemizes_with_gift"]), (expected, expected), r)

    def test_federal_saving_at_100k(self):
        # 22% of $1,000 for the renter, and of $4,500 (the gift above 0.5% of income) for the homeowner.
        for (state, wages, filer), saved in post.load().items():
            if wages == post.FEATURED:
                expected = 220 if filer == "renter" else 990
                self.assertAlmostEqual(saved["federal"], expected, delta=0.01, msg=state)


class Law(unittest.TestCase):
    def test_model_matches_the_law(self):
        worst = defaultdict(float)
        for r in compare.compare():
            if r["wages"] >= 50_000 and r["state"] != ARKANSAS and abs(r["model_minus_law"]) > 1:
                key = r["state"], r["filer"]
                worst[key] = max(worst[key], abs(r["model_minus_law"]))
        self.assertEqual(set(worst), set(WITHHOLDING))
        for key, gap in worst.items():
            self.assertLessEqual(gap, WITHHOLDING[key], key)

    def test_low_earnings_differ_from_the_law_only_where_explained(self):
        apart = defaultdict(list)
        for r in compare.compare():
            if r["wages"] < 50_000 and r["state"] != ARKANSAS and abs(r["model_minus_law"]) > 1:
                apart[r["state"], r["filer"]].append((r["wages"], abs(r["model_minus_law"])))
        self.assertEqual(set(apart), set(BELOW_50K))
        for key, gaps in apart.items():
            most, first, last = BELOW_50K[key]
            self.assertEqual((gaps[0][0], gaps[-1][0]), (first, last), key)
            self.assertLessEqual(max(gap for _, gap in gaps), most, key)

    def test_model_matches_the_law_at_100k(self):
        for r in compare.compare():
            if r["wages"] == post.FEATURED and r["state"] != ARKANSAS:
                self.assertLessEqual(abs(r["model_minus_law"]), 1, r)

    def test_arkansas_indexed(self):
        # With the calculator's own estimate of the indexed amounts, the two sides agree within $5,
        # spikes included, except where the low-income credit applies.
        law, saved = compare.calculators()[ARKANSAS], post.load()
        apart = {}
        for wages in run.WAGES:
            for filer in run.FILERS:
                by_law = law(wages, filer, 0, indexed=True) - law(wages, filer, run.GIFT, indexed=True)
                gap = saved[ARKANSAS, wages, filer]["state"] - by_law
                if abs(gap) > 5:
                    apart[wages, filer] = gap
        self.assertEqual(set(apart), set(ARKANSAS_APART))
        for case, gap in apart.items():
            self.assertAlmostEqual(gap, ARKANSAS_APART[case], delta=1, msg=case)

    def test_arkansas_low_income_table(self):
        # 2025 AR1000F instructions p. 24, single. The renter's table tax, before the $29 and $60 credits.
        table = law_gulf._ar_low_income_table
        for income, tax in ((14_643, 0), (14_644, 29), (14_700, 29), (14_701, 33), (14_800, 33), (14_801, 40),
                            (15_000, 47), (16_550, 159), (17_401, 222), (17_500, 222), (17_501, float("inf"))):
            self.assertEqual(table(income, 14_643, 17_500), tax, income)

    def test_wisconsin_standard_deduction_and_school_credit(self):
        # 2026 Form 1 table pp. 35-37, single: the most is $13,960, and it starts to fall at $20,000.
        for income, deduction in ((0, 13_960), (17_500, 13_960), (19_999, 13_960), (20_000, 13_944), (20_500, 13_884),
                                  (136_499, 24), (136_500, 0)):
            self.assertEqual(law_midwest.WI_standard(income), deduction, income)
        # The homeowner's $300 credit leaves no tax for the gift to cut at $22,500, and $0.66 at $25,000.
        for wages, saving in ((22_500, 0), (25_000, 0.66)):
            by_law = law_midwest.WI(wages, "homeowner", 0) - law_midwest.WI(wages, "homeowner", run.GIFT)
            self.assertAlmostEqual(by_law, saving, delta=0.005)

    def test_homeowner_saves_nothing_at_low_earnings_in_25_states(self):
        # By the model and by the law, of the 30 states where the homeowner saves at $100,000.
        for side in ("model_saving", "law_saving"):
            saving = {(r["state"], r["wages"]): r[side] for r in compare.compare() if r["filer"] == "homeowner"}
            saves = {s for s in run.STATES if s != "DC" and saving[s, post.FEATURED] > 0}
            self.assertEqual(len(saves), 30)
            low = [w for w in run.WAGES if w <= 22_500]
            self.assertEqual(sum(all(saving[s, w] == 0 for w in low) for s in saves), 25, side)

    def test_arkansas_label_and_note_give_the_other_figure(self):
        """The map's label and the chart's note give the renter's savings under the amounts printed so far."""
        (figures,) = [f for state, _, f in other_readings.rows() if state == "AR"]
        post_figure, other = (f"{x:.1f}" for x in figures["renter"])
        self.assertIn(f"({other}¢ with", post.rules()["AR"]["renter"])
        self.assertIn(f"would save {other} cents instead of {post_figure}", post.earnings_notes()["AR"])

    def test_missouri_renter_owes_more(self):
        # The gift lowers the renter's federal tax, and Missouri deducts part of federal tax.
        self.assertAlmostEqual(post.load()["MO", post.FEATURED, "renter"]["state"], -1.55, delta=0.005)
        self.assertIn("owes $1.55 more", post.rules()["MO"]["renter"])
        most = min(s["state"] for (state, _, f), s in post.load().items() if (state, f) == ("MO", "renter"))
        self.assertAlmostEqual(most, -1.58, delta=0.005)
        self.assertIn("up to $1.58 more", post.earnings_notes()["MO"])

    def test_calculators_cover_every_state_that_gives_something(self):
        group = {s: r["group"] for s, r in post.rules().items()}
        self.assertEqual(set(compare.calculators()), {s for s, g in group.items() if g == "saves"})
        for (state, _, _), saved in post.load().items():
            if group[state] != "saves":
                self.assertEqual(round(saved["state"], 2), 0, state)


class Figures(unittest.TestCase):
    def test_charts_match_the_results(self):
        savings = post.load()
        chart = json.loads((ROOT / "results/post-charts/filers-map.json").read_text())
        self.assertEqual(len(chart["data"]), 51)
        for r in chart["data"]:
            for f in post.FILERS:
                saved = savings[r["state"], post.FEATURED, f]
                self.assertEqual(Decimal(str(r[f])), shown(saved["state"]), r)
                self.assertEqual(Decimal(str(r[f"{f}Total"])), shown(saved["state"] + saved["federal"]), r)
        lines = json.loads((ROOT / "results/post-charts/filers-by-income.json").read_text())
        listed = {v["key"] for v in lines["views"]}
        self.assertEqual(listed, set(compare.calculators()))
        self.assertIn(f"the {len(set(post.NAMES) - listed)} states not listed", lines["subtitle"])
        for v in lines["views"]:
            self.assertEqual([r["wages"] for r in v["data"]], list(run.WAGES))
            for r in v["data"]:
                for f in post.FILERS:
                    saved = savings[v["key"], r["wages"], f]
                    self.assertEqual(Decimal(str(r[f"{f}_state"])), shown(saved["state"]), (v["key"], r))
                    self.assertEqual(Decimal(str(r[f"{f}_total"])), shown(saved["state"] + saved["federal"]), (v["key"], r))

    def test_map_and_cover_set_apart_the_states_that_do_not_tax_wages(self):
        # The nine states law/no-wage-income-tax.md covers.
        nine = {"AK", "FL", "NV", "NH", "SD", "TN", "TX", "WA", "WY"}
        chart = json.loads((ROOT / "results/post-charts/filers-map.json").read_text())
        self.assertEqual(set(chart["setApart"]["states"]), nine)
        self.assertEqual({r[f] for r in chart["data"] if r["state"] in nine for f in post.FILERS}, {0})
        cover = (ROOT / "results/post-charts/filers-cover.svg").read_text()
        tile = r'<rect [^>]*fill="([^"]+)"/>\n<text [^>]*>([A-Z]{2})\*?</text>'
        fills = {state: fill for fill, state in re.findall(tile, cover)}
        self.assertEqual(set(fills), set(post.NAMES))
        self.assertEqual({s for s, f in fills.items() if f == post.GRAY}, nine)
        # The other 11 states where the homeowner saves nothing keep the palest green.
        palest = post.shade(0, len(chart["bins"]))[0]
        zero = {r["state"] for r in chart["data"] if r["homeowner"] == 0}
        self.assertEqual(len(zero), 20)
        self.assertEqual({s for s, f in fills.items() if f == palest}, zero - nine)
        # The cover's key: a gray square, then the map's label for these states over two lines.
        key = re.search(r'<rect [^>]*width="17"[^>]*fill="([^"]+)"/>\n<text [^>]*>([^<]+)</text>\n<text [^>]*>([^<]+)<', cover)
        self.assertEqual((key[1], f"{key[2]} {key[3]}"), (post.GRAY, chart["setApart"]["label"]))

    def test_cover_marks_states_where_another_reading_moves_the_homeowner(self):
        # Each calculator's switch for whether the state applies the federal 0.5% floor to gifts.
        moved = {}
        for state, law in compare.calculators().items():
            switch = inspect.signature(law).parameters.get("floor")
            if switch:
                other = {"floor": not switch.default}
                saved = [law(post.FEATURED, "homeowner", 0, **k) - law(post.FEATURED, "homeowner", run.GIFT, **k)
                         for k in ({}, other)]
                if shown(saved[0]) != shown(saved[1]):
                    moved[state] = abs(shown(saved[1]) - shown(saved[0]))
        self.assertEqual(set(moved), post.OPEN_HOMEOWNER)
        cover = (ROOT / "results/post-charts/filers-cover.svg").read_text()
        words = " ".join(re.findall(r">([^<>]+)</text>", cover))
        self.assertIn(f"would move by up to {max(moved.values())} cents.", words)
        self.assertEqual({s for s in post.NAMES if f">{s}*<" in cover}, set(moved))

    def test_renter_labels_agree_with_the_savings(self):
        savings = post.load()
        for s, r in post.rules().items():
            if r["group"] == "saves":
                saves = savings[s, post.FEATURED, "renter"]["state"] > 1
                self.assertEqual(saves, not r["renter"].startswith("None"), s)

    def test_other_readings_match_the_note(self):
        """The post's note: about 1 cent or less, except the renter's in Oregon, Vermont and Arkansas."""
        published = (ROOT / "results" / "filers-other-readings-2026.md").read_text()
        self.assertEqual(published, other_readings.table())
        listed = [(s, tuple(k)) for s, k, _ in other_readings.READINGS]
        got = [(*key, f["homeowner"][1], f["renter"][1]) for key, (_, _, f) in zip(listed, other_readings.rows())]
        self.assertEqual(got, OTHER_READINGS)
        far = {}
        for state, _, figures in other_readings.rows():
            for filer, (used, other) in figures.items():
                if round(abs(other - used), 1) > 1:
                    far[state, filer] = other
        self.assertEqual(far, {("AR", "renter"): 7.1, ("OR", "renter"): 4.5, ("VT", "renter"): 1.0})
        moved = {s for s, _, f in other_readings.rows() if f["homeowner"][0] != f["homeowner"][1]}
        self.assertEqual(moved, post.OPEN_HOMEOWNER)

    def test_every_reading_that_moves_a_saving_is_listed(self):
        """Flip each switch in the law calculators. Any that moves a filer's cents must be in the table."""
        listed = {(s, tuple(k)) for s, k, _ in other_readings.READINGS}
        # Arkansas's row uses the calculator's default, and the post the indexed amounts. Wisconsin's switch works
        # out the same deduction by formula instead of by table. Alabama's is in a note under the table, tested below.
        not_readings = {(ARKANSAS, "indexed"), ("WI", "formula"), ("AL", "federal_paid")}
        for state, law in compare.calculators().items():
            for name, switch in inspect.signature(law).parameters.items():
                if not isinstance(switch.default, bool) or (state, name) in not_readings:
                    continue
                for filer in post.FILERS:
                    usual, other = [law(post.FEATURED, filer, 0, **k) - law(post.FEATURED, filer, run.GIFT, **k)
                                    for k in ({}, {name: not switch.default})]
                    if shown(usual) != shown(other):
                        self.assertIn((state, (name,)), listed, filer)

    def test_notes_under_the_other_readings(self):
        """The Arkansas and Alabama figures in the notes, from the law and from the post's own results."""
        def saving(state, filer, **choice):
            law = compare.calculators()[state]
            return law(post.FEATURED, filer, 0, **choice) - law(post.FEATURED, filer, run.GIFT, **choice)

        saved = post.load()
        for indexed in (False, True):
            self.assertAlmostEqual(saving(ARKANSAS, "homeowner", indexed=indexed), 185, delta=0.005)
        self.assertAlmostEqual(saved[ARKANSAS, post.FEATURED, "homeowner"]["state"], 182, delta=0.5)
        for filer, owed in (("homeowner", "3.5"), ("renter", "4.3")):
            self.assertEqual(shown(saving("AL", filer)), Decimal(owed))
            self.assertEqual(shown(saved["AL", post.FEATURED, filer]["state"]), Decimal(owed))
            self.assertEqual(shown(saving("AL", filer, federal_paid=True)), Decimal("4.5"))
        note = (ROOT / "results" / "filers-other-readings-2026.md").read_text()
        for words in ("saves $185 by law", "from the model ($182)", "save 4.5¢ per $1 for 2026",
                      "3.5¢ for the homeowner and 4.3¢ for the renter"):
            self.assertIn(words, note)

    def test_earnings_notes_match_the_chart(self):
        """Every saving that a state's note gives at some earnings is on that state's lines."""
        savings = post.load()
        notes = post.earnings_notes()
        self.assertEqual(set(notes), set(post.saves_somewhere(savings)))

        def shown(state, wages):
            return {f: post.cents(savings[state, wages, f]["state"]) for f in post.FILERS}

        number = lambda text: int(text.replace(",", ""))
        for state, note in notes.items():
            with self.subTest(state=state):
                for saved, wages in re.findall(r"([\d.]+) cents at \$([\d,]+)", note):
                    self.assertIn(float(saved), shown(state, number(wages)).values())
                for wages in re.findall(r"nothing (?:at|from) \$([\d,]+)", note):
                    self.assertIn(0, shown(state, number(wages)).values())
                for saved, wages in re.findall(r"([\d.]+) cents (?:at any earnings )?from \$([\d,]+)", note):
                    start = number(wages)
                    flat = [f for f in post.FILERS if all(shown(state, w)[f] == float(saved) for w in run.WAGES if w >= start)]
                    self.assertTrue(flat)

    def test_homeowner_rules_give_the_table_savings(self):
        """The amount and rate printed for the homeowner multiply to the saving printed beside them."""
        rules, renter = post.homeowner_rules(), post.rules()
        self.assertEqual(set(rules), {s for s, r in renter.items() if r["group"] == "saves"})
        savings = post.load()
        for state, rule in rules.items():
            saved = savings[state, post.FEATURED, "homeowner"]
            amount, rates = float(rule["amount"]), [float(r) / 100 for r in rule["rate"].removeprefix("about ").split(" and ")]
            with self.subTest(state=state):
                if len(rates) == 2:  # California: the gift reaches across two brackets
                    self.assertTrue(amount * rates[0] < saved["state"] < amount * rates[1])
                    continue
                if rule["also_deducts"]:  # the gift's federal saving shrinks the deduction for federal tax
                    share = {"AL": 1, "MO": law_midwest.MO_federal_share(post.FEATURED)}[state]
                    amount -= share * saved["federal"]
                # Arkansas: the model reads tax from rows $100 wide, taxed at the row's midpoint in whole dollars,
                # so its tax for this filer moves $3 less than the rate gives.
                self.assertAlmostEqual(amount * rates[0], saved["state"], delta=3.01 if state == ARKANSAS else 0.06)


if __name__ == "__main__":
    unittest.main(verbosity=2)
