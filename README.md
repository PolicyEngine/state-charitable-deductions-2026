# State income tax treatment of charitable gifts, 2026

Reproducible analysis of how each state's income tax treats a charitable cash gift in 2026, after Public Law 119-21 changed three federal rules: the $1,000 ($2,000 joint) deduction for filers who don't itemize (26 U.S.C. 170(p)), the 0.5% floor for itemizers (170(b)(1)(I)), and the 2/37 limit on itemized deductions (26 U.S.C. 68). Work in progress, started November 27, 2026.

It has two parts:

1. **Law.** For each state and the District of Columbia: where its income tax starts (federal adjusted gross income, federal taxable income, or its own base), how and as of when it conforms to the Internal Revenue Code, and whether it follows, decouples from, or replaces each of the three federal changes for 2026. Every cell cites a primary source fetched for this analysis, with the date read, or says "not verified".
2. **Model.** What PolicyEngine US computes for the same households in each state, at the version GiveCalc runs (policyengine-us 2.49.2) and at the latest release, and where the model and the law differ.

All households are hypothetical. No microdata is used.

## Layout

- `scripts/`: the household sweep and the code audit.
- `results/`: outputs, one file per run.
- `sources/`: a list of the primary sources read, with URLs and dates. Third-party documents are linked, not copied.

## Running the model sweep

`scripts/sweep.py` builds four hypothetical households in every state and DC (a single filer earning $75,000 who takes the standard deduction; a married couple earning $150,000 who take it; a single filer earning $200,000 with $20,000 of mortgage interest and $8,000 of property tax, who itemizes; and a single filer earning $1 million), with and without a gift, for 2025 and 2026. For 2026 it reruns each case with one federal change switched off at a time. `scripts/analyze.py` turns a sweep into one row per state.

```
python -I scripts/sweep.py results/sweep-<version>.csv
python -I scripts/analyze.py results/sweep-<version>.csv results/states-<version>.csv
```

Run each with a Python environment that has the policyengine-us version you want installed; every row records it. The results here use 2.49.2 (the version GiveCalc pins) and 2.154.1 (the latest release on November 26, 2026).
