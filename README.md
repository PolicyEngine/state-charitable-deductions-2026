# State income tax treatment of charitable gifts, 2026

Reproducible analysis of how each state's income tax treats a charitable cash gift in 2026, after Public Law 119-21 changed three federal rules: the $1,000 ($2,000 joint) deduction for filers who don't itemize (26 U.S.C. 170(p)), the 0.5% floor for itemizers (170(b)(1)(I)), and the 2/37 limit on itemized deductions (26 U.S.C. 68). Work in progress, started November 27, 2026.

It has three parts:

1. **Law.** For each state and the District of Columbia: where its income tax starts (federal adjusted gross income, federal taxable income, or its own base), how and as of when it conforms to the Internal Revenue Code, whether it follows, decouples from, or replaces each of the three federal changes for 2026, and its own credits and deductions for gifts. Every statement cites a primary source (statute, session law, or the revenue department's forms and instructions), read between November 27 and November 28, 2026.
2. **Households.** What PolicyEngine US computes for four hypothetical households in every state, beside the saving the law gives for the same gifts.
3. **Population.** The tax saving on charitable gifts across the whole Microcosm population of US tax units: by income and itemizing status, by provision, and with every household placed in each state in turn, so that states compare on policy alone.

## How the law was read

AI research agents drafted each state's summary from primary sources. A second agent, which had not seen the first one's reasoning, checked each claim against those sources. Claims it refuted are corrected, and claims it could not confirm are marked as not confirmed. A tax professional has not reviewed the summaries.

## Layout

- `law/`: one page per state and DC, plus `no-wage-income-tax.md` for the nine states without a wage income tax. Each page covers the starting point, conformity, the three federal changes, itemized deductions and the state's own gift provisions, with open questions marked as not confirmed.
- `results/law-2026.csv`: one row per page, summarizing the same points.
- `scripts/`: the household sweep (`sweep.py`, `analyze.py`) and the comparison with the law (`law_vs_model.py`).
- `results/`: outputs, one file per run.
  - `sweep-<version>.csv`, `states-<version>.csv`: the household sweep at policyengine-us 2.2.2, 2.49.2, 2.154.1 and 2.157.1 (the last two rerun on December 2, 2026 with Oregon's prior-year tax fixed).
  - `law-cases.csv`: 416 household cases from the law audit, each with the saving the law gives and its arithmetic.
  - `law-vs-model.csv`: each case beside the model's saving at each version.
- `microcosm/`: the population grid (below).
- `sources/`: a list of the primary sources read, with URLs and dates. Third-party documents are linked, not copied.

## Households

`scripts/sweep.py` builds four hypothetical households in every state and DC: a single filer earning $75,000 who takes the standard deduction; a married couple earning $150,000 who take it; a single filer earning $200,000 with $20,000 of mortgage interest and $8,000 of property tax, who itemizes; and a single filer earning $1 million. It runs each with and without a gift, for 2025 and 2026. For 2026 it reruns each case with one federal change switched off at a time. Switching off section 68 turns off the whole limit, as in 2018-2025. `scripts/analyze.py` turns a sweep into one row per state.

```
python -I scripts/sweep.py results/sweep-<version>.csv
python -I scripts/analyze.py results/sweep-<version>.csv results/states-<version>.csv
python -I scripts/law_vs_model.py
```

Run the sweep with a Python environment that has the policyengine-us version you want installed; every row records it. The versions here are 2.2.2 (the version in the certified policyengine 6.20.3 bundle), 2.49.2 (the version GiveCalc pinned until November 29, 2026), 2.154.1 (the latest release on November 26, 2026) and 2.157.1 (the release the grid reruns at from December 1, 2026). Of 383 comparable cases, the model's state income tax saving is within $1 of the law's in 341 at 2.2.2, 342 at 2.49.2, 355 at 2.154.1 and 366 at 2.157.1. Of the 11 cases that moved within $1 between 2.154.1 and 2.157.1, eight are in Massachusetts, Wisconsin and Arkansas, where 2.154.5 stopped applying the federal 0.5% floor, and three are top-bracket cases in Kentucky, Mississippi and Oregon, where the model began applying the federal 2/37 limit. None moved the other way. Wisconsin's law cases take the standard deduction from DOR's table, which s. 71.05(22) says determines it; the model computes it by formula, so for the $150,000 joint filer's $2,000 gift the law gives $51.35 (2025) and $6.65 (2026) and the model $48.88 and $4.17.

Oregon sets its kicker credit as a share of the prior year's tax. When that input is missing, the model uses the current year's tax instead, so a gift would shrink its own kicker ([policyengine-us#11660](https://github.com/PolicyEngine/policyengine-us/issues/11660)). From December 2, 2026 the sweep fixes each Oregon household's prior-year tax at its no-gift amount in every run, and the 2.154.1 and 2.157.1 runs use it. The population grid also holds it fixed, at each tax unit's amount with its observed giving. The 2.49.2 run predates it, so its three 2025 Oregon itemizer cases read about 10% low (it would match the law in 345 cases with them); the 2.2.2 run already matched the law there.

The households live in a state with no county or city set, so the sweep has no local income tax (Maryland's county taxes, New York City's and others). In 2.2.2, New York City and Maryland county income tax count as state income tax, so its New York and Maryland rows compare a different quantity.

The agents who worked out the law's saving for each case saw the model's figure (`law-cases.csv` keeps it in its `audit_model_*` columns), so agreement checks both sides and doesn't validate the model independently.

## Population (Microcosm)

`microcosm/grid.py` computes federal, state and local income tax for each of the 79,729 tax units in the Microcosm release `populace-us-2024-spm-20260915` under a set of giving scenarios: what each unit gives as the data carry it forward, nothing, $100 more, and a gift of 2% of adjusted gross income. From these, `microcosm/aggregate.py` computes the saving per dollar on a unit's next gift, on a first $100, and on a gift of 2% of income, and the share of all gifts that taxes pay for. Configurations cover 2025 and 2026 law, 2026 law with each federal change undone, and every household placed in each state in turn.

Runs are kept per policyengine-us version, in `microcosm/results/<version>/`. The full grid ran at 2.154.1 and again at 2.157.1 (finished December 2, 2026), on the Microcosm file whose hash policyengine-us pins as its default dataset; one configuration repeats under the certified bundle (2.2.2) as a cross-check. At 2.157.1, a first $100 gift saves more than 50 cents in state income tax for 7.6% of tax units in 2026, up from 5.3% at 2.154.1, and the federal figures don't change.

```
microcosm/run_grid.sh [--py=<python>] <configuration>...
.venv-2157/bin/python -I microcosm/aggregate.py 2.157.1
.venv/bin/python -I microcosm/test_aggregate.py "$PWD"
```

Record-level model output stays out of the repository (`microcosm/cache/` is git-ignored); only aggregate tables are committed. Charitable giving in Microcosm is imputed, so measures that depend on what a unit already gives (the saving on its next gift, and the share of gifts taxes pay for) carry that imputation. The first-$100 and 2%-of-income measures do not.
