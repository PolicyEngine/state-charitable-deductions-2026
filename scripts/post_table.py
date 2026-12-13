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


# Limits at high incomes that cut a state's figure well below its rate (law/ pages).
HIGH_INCOME = {"CO": "; capped at income of $300,000+", "ME": "; capped, phased out by income",
               "NY": "; half or a quarter above $1 million", "UT": "; phased out by income"}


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
    if l["starts_from"] == "No wage income tax":
        s = i = "Capital gains tax deduction"
    else:
        s, i = std(l["standard_filers"]), ITEM[l["itemizers"]]
        i += HIGH_INCOME.get(r["state"], "")
    print(f"| {r['name']} | {fmt(r['state_cents'])}¢ | {fmt(r['federal_state_cents'])}¢ | {s} | {i} |")


def group(codes, s, i):
    names = sorted(sub[c]["name"] for c in codes)
    fs = [float(sub[c]["federal_state_cents"]) for c in codes]
    label = ", ".join(names[:-1]) + " and " + names[-1]
    print(f"| {label} | 0¢ | {min(fs):.1f}¢ to {max(fs):.1f}¢ | {s} | {i} |")


group(none_tax, "No general deduction or credit", "No general deduction or credit")
group(none_wage, "No wage tax", "No wage tax")
