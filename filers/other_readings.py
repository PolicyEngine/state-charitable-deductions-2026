"""What each filer would save under other readings of states' 2026 rules, at $100,000 of earnings.

Works the savings out from the law (filers/law/), one row per reading. Writes
results/filers-other-readings-2026.md.

Run: python -I filers/other_readings.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "filers"), str(ROOT / "filers" / "law")]
from compare import calculators  # noqa: E402
from post import FEATURED, FILERS, GIFT, NAMES, cents, load  # noqa: E402

FLOOR = "Counts the whole gift, without the federal rule that leaves out gifts up to 0.5% of income"
FLOOR_IN = "Leaves out gifts up to 0.5% of income, as the federal rule does"
BOTH = "Lets the renter also take the federal deduction of up to $1,000"
CAP = "Counts at most $1,000 of the renter's gift"
# (state, arguments of the state's function in filers/law/, what the state does under this reading)
READINGS = [
    ("AR", {}, "Uses the 2026 tax table amounts published so far, not our estimate of the final ones"),
    ("DE", {"floor": False}, FLOOR.replace("the whole gift", "the renter's whole gift")),
    ("KS", {"floor": False}, FLOOR),
    ("KS", {"cap_170p": True}, CAP),
    ("KY", {"floor": False}, FLOOR),
    ("KY", {"nonitemizer_deduction": True}, BOTH),
    ("KY", {"floor": False, "nonitemizer_deduction": True}, "Both of the two readings above"),
    ("MA", {"floor": True}, FLOOR_IN),
    ("MS", {"floor": False}, FLOOR),
    ("NM", {"nonitemizer": True}, BOTH.replace("also take", "take")),
    ("OR", {"both": True}, BOTH),
    ("VT", {"floor": True}, FLOOR_IN.replace("gifts", "the homeowner's gifts")),
    ("VT", {"cap": True}, CAP),
]


def rows():
    """[(state, reading, {filer: (cents in the post, cents under the reading)})]"""
    law, saved = calculators(), load()

    def by_law(state, filer, **choice):
        return law[state](FEATURED, filer, 0, **choice) - law[state](FEATURED, filer, GIFT, **choice)

    out = []
    for state, choice, reading in READINGS:
        figures = {}
        for filer in FILERS:
            used, saving = saved[state, FEATURED, filer]["state"], by_law(state, filer, **choice)
            if state == "AR" and abs(saving - by_law(state, filer, indexed=True)) < 0.005:
                saving = used  # the law gives the same saving on both tables, so this reading changes nothing
            figures[filer] = cents(used), cents(saving)
        out.append((state, reading, figures))
    return out


def table():
    lines = [
        "# Other readings of states' 2026 rules",
        "",
        "Nine states have a rule or an amount for 2026 gifts that wasn't settled when we checked the states' guidance, on "
        "December 23, 2026. The post uses the reading we think each state's law best supports. This table gives the "
        "state income tax each filer would save per $1 given under the others. Both filers are single, earn $100,000 "
        "and give $5,000 in cash; at another gift size, the savings per $1 would differ. The pages in "
        "[`law/`](../law) give the sources and list other open points. `filers/other_readings.py` writes this file.",
        "",
        "| State | What the state does under the other reading | Homeowner: post | Homeowner: other | "
        "Renter: post | Renter: other |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for state, reading, figures in rows():
        shown = [f"{c:.1f}¢" for filer in FILERS for c in figures[filer]]
        lines.append(f"| [{NAMES[state]}](../law/{state}.md) | {reading} | " + " | ".join(shown) + " |")
    lines += [
        "",
        "Arkansas's homeowner saves $185 by law whichever amounts apply, so that row repeats the post's figure, which "
        "comes from the model ($182).",
        "",
        "Alabama isn't in the table. The state's form deducts the federal tax a filer owes for the year, and its rule "
        "chooses that method, so the post does too. The same rule also describes a deduction for federal tax paid "
        "during the year. If a filer could still use it, each of these two would save 4.5¢ per $1 for 2026, instead "
        "of 3.5¢ for the homeowner and 4.3¢ for the renter, and a later federal refund could count as Alabama income. "
        "See [Alabama's page](../law/AL.md).",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (ROOT / "results" / "filers-other-readings-2026.md").write_text(table())
