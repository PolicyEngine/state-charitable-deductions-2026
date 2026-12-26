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
    ("VT", {"floor": True}, FLOOR_IN),
    ("VT", {"cap": True}, CAP),
]


def rows():
    """[(state, reading, {filer: (cents in the post, cents under the reading)})]"""
    law, saved = calculators(), load()
    out = []
    for state, choice, reading in READINGS:
        figures = {}
        for filer in FILERS:
            saving = law[state](FEATURED, filer, 0, **choice) - law[state](FEATURED, filer, GIFT, **choice)
            if (state, filer) == ("AR", "homeowner"):
                saving = saved[state, FEATURED, filer]["state"]  # $185 by law on both tables; the model rounds
            figures[filer] = cents(saved[state, FEATURED, filer]["state"]), cents(saving)
        out.append((state, reading, figures))
    return out


def table():
    lines = [
        "# Other readings of states' 2026 rules",
        "",
        "Nine states have a rule or an amount for 2026 gifts that wasn't settled when we ran the post's figures, on "
        "December 23, 2026. The post uses the reading we think each state's law best supports. This table gives the "
        "state income tax each filer would save per $1 given under the others, at $100,000 of earnings. The pages in "
        "[`law/`](../law) give the sources and list other open points. `filers/other_readings.py` writes this file.",
        "",
        "| State | What the state does under the other reading | Homeowner: post | Homeowner: other | "
        "Renter: post | Renter: other |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for state, reading, figures in rows():
        shown = [f"{c:.1f}¢" for filer in FILERS for c in figures[filer]]
        lines.append(f"| [{NAMES[state]}](../law/{state}.md) | {reading} | " + " | ".join(shown) + " |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (ROOT / "results" / "filers-other-readings-2026.md").write_text(table())
