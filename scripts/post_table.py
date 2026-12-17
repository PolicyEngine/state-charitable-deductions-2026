"""Print the post's state table: each state's giving subsidy beside its rules.

Joins results/subsidy-by-state-2026.csv (scripts/post_charts.py) with
results/law-labels-2026.csv (short labels from the law/ pages). States that
give nothing for an ordinary cash gift share a row.

Run: python3 scripts/post_table.py
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sub = {r["state"]: r for r in csv.DictReader(open(ROOT / "results/subsidy-by-state-2026.csv"))}
law = {r["state"]: r for r in csv.DictReader(open(ROOT / "results/law-labels-2026.csv"))}
STD = {"Federal $1,000/$2,000 deduction": "Federal deduction", "Own deduction": "State deduction",
       "Own credit": "State credit", "Can itemize on state return": "Can itemize for state",
       "Nothing": "None"}
ITEM = {"Deduction, 0.5% floor": "Deduction, 0.5% floor", "Deduction, 0.5% floor (likely)": "Deduction, 0.5% floor",
        "Deduction, no floor": "Deduction, no floor", "Deduction, own floor": "Deduction, 1% floor",
        "Credit": "Credit", "Credit, 0.5% floor": "Credit, 0.5% floor", "No deduction": "None"}


# A state's own limits on gifts at high incomes, on top of the federal 2/37 limit that most states
# take with federal itemized deductions (law/ pages; "own limit" in law-labels-2026.csv).
LIMITED = "; limited at high incomes"
HIGH_INCOME = {"CA": LIMITED, "DC": LIMITED, "HI": LIMITED, "MD": LIMITED, "MN": LIMITED,
               "VA": LIMITED, "WI": LIMITED,
               "CO": "; itemized deductions capped at $1,000 ($2,000 joint) at AGI of $300,000+",
               "ME": "; capped, phased out by income",
               "NY": "; 50% above $1 million of AGI, 25% above $10 million",
               "UT": "; phased out by income"}
# Filers who itemize federally may take the state's standard deduction and its deduction for
# gifts instead: Minnesota's and Arizona's own (law/MN.md, law/AZ.md), Hawaii's and Idaho's from
# the federal $1,000/$2,000 deduction (law/HI.md; law/ID.md, not confirmed for 2026).
ALSO = {"MN": "; or state deduction", "AZ": "; or state deduction",
        "HI": "; or federal deduction", "ID": "; or federal deduction"}
for st, l in law.items():
    own = "own limit" in l["top_income_limit"].lower() or "Add-back" in l["top_income_limit"]
    assert own <= (st in HIGH_INCOME), f"{st}'s own high-income limit needs a label"


def std(s):
    parts = [STD[p] for p in s.split(" + ")]
    return "; ".join(parts[:1] + [x[0].lower() + x[1:] for x in parts[1:]])


def fmt(x):
    return f"{float(x):.1f}"


rows, none_wage, none_tax = [], [], []
for st, r in sub.items():
    l = law[st]
    if l["starts_from"] == "No wage income tax" and float(r["state_cents"]) < 0.05:
        none_wage.append(st)
    elif l["itemizers"] == "No deduction" and l["standard_filers"] == "Nothing":
        none_tax.append(st)
    else:
        rows.append(r)
print("| State | State tax saved per $1 given | Federal and state tax saved | Federal standard-deduction filers | Federal itemizers |")
print("| --- | --- | --- | --- | --- |")
for r in rows:  # already ranked
    l = law[r["state"]]
    assert l["starts_from"] != "No wage income tax", r["state"]
    s, i = std(l["standard_filers"]), ITEM[l["itemizers"]]
    i += HIGH_INCOME.get(r["state"], "") + ALSO.get(r["state"], "")
    print(f"| {r['name']} | {fmt(r['state_cents'])}¢ | {fmt(r['federal_state_cents'])}¢ | {s} | {i} |")


def group(codes, s, i):
    names = sorted(sub[c]["name"] for c in codes)
    fs = [float(sub[c]["federal_state_cents"]) for c in codes]
    label = ", ".join(names[:-1]) + " and " + names[-1]
    print(f"| {label} | 0¢ | {min(fs):.1f}¢ to {max(fs):.1f}¢ | {s} | {i} |")


group(none_tax, "No general deduction or credit", "No general deduction or credit")
group(none_wage, "No wage tax", "No wage tax")
