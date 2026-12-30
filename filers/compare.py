"""Compare each saving the model gives (results/filers-<version>.csv) with the saving worked out from
the state's law (filers/law/). Writes results/filers-law-vs-model.csv.

Run: python -I filers/compare.py
"""

import csv
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "filers"), str(ROOT / "filers" / "law")]
from post import GIFT, NAMES, load  # noqa: E402

GROUPS = ("west", "plains", "midwest", "northeast", "south", "gulf")


def calculators():
    """{state: function(wages, filer, gift)} for the states whose tax a gift can change."""
    out = {}
    for group in GROUPS:
        module = importlib.import_module(f"law_{group}")
        out.update({s: getattr(module, s) for s in NAMES if hasattr(module, s)})
    return out


def compare():
    law = calculators()
    rows = []
    for (state, wages, filer), saved in load().items():
        by_law = law[state](wages, filer, 0) - law[state](wages, filer, GIFT) if state in law else 0.0
        rows.append({"state": state, "wages": wages, "filer": filer, "law_saving": round(by_law, 2) + 0.0,
                     "model_saving": round(saved["state"], 2) + 0.0,
                     "model_minus_law": round(saved["state"] - by_law, 2) + 0.0})
    return rows


def main():
    rows = compare()
    with (ROOT / "results" / "filers-law-vs-model.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for tolerance in (1, 2.5, 5):
        print(f"within ${tolerance}: {sum(abs(r['model_minus_law']) <= tolerance for r in rows)} of {len(rows)}")
    print(f"states worked out from the law: {len(calculators())}")


if __name__ == "__main__":
    main()
