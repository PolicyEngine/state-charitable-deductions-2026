# State income tax treatment of charitable gifts, 2026

Reproducible analysis of how each state's income tax treats a charitable cash gift in 2026, after Public Law 119-21 changed three federal rules: the $1,000 ($2,000 joint) deduction for filers who don't itemize (26 U.S.C. 170(p)), the 0.5% floor for itemizers (170(b)(1)(I)), and the 2/37 limit on itemized deductions (26 U.S.C. 68). Work in progress, started November 27, 2026.

It has three parts:

1. **Law.** For each state and the District of Columbia: where its income tax starts (federal adjusted gross income, federal taxable income, or its own base), how and as of when it conforms to the Internal Revenue Code, whether it follows, decouples from, or replaces each of the three federal changes for 2026, and its own credits and deductions for gifts. Every statement cites a primary source (statute, session law, or the revenue department's forms and instructions), read between November 27 and November 28, 2026; six sources added on December 9, 2026 are dated in `sources/sources.csv`.
2. **Households.** What PolicyEngine US computes for four hypothetical households in every state, beside the saving the law gives for the same gifts.
3. **Population.** The tax saving on charitable gifts across the whole Microcosm population of US tax units: by income and itemizing status, by provision, and with every household placed in each state in turn, so that states compare on policy alone.

## How the law was read

AI research agents drafted each state's summary from primary sources. A second agent, which had not seen the first one's reasoning, checked each claim against those sources. Claims it refuted are corrected, and claims it could not confirm are marked as not confirmed. A tax professional has not reviewed the summaries.

## Layout

- `law/`: one page per state and DC, plus `no-wage-income-tax.md` for the nine states without a wage income tax. Each page covers the starting point, conformity, the three federal changes, itemized deductions and the state's own gift provisions, with open questions marked as not confirmed.
- `results/law-2026.csv`: one row per page, summarizing the same points.
- `scripts/`: the household sweep (`sweep.py`, `analyze.py`, and `sweep_baseline.py` for unreleased builds) and the comparison with the law (`law_vs_model.py`).
- `results/`: outputs, one file per run.
  - `sweep-<version>.csv`, `states-<version>.csv`: the household sweep at policyengine-us 2.2.2, 2.49.2, 2.154.1, 2.157.1, 2.171.3, 2.191.0 and 2.229.6 (the last five with Oregon's prior-year tax fixed).
  - `sweep-main-0b3df34a.csv`: the 2025 and 2026 baseline rows only, from policyengine-us main at commit 0b3df34a (version 2.187.4, not on PyPI as of December 9, 2026), with Oregon's prior-year tax fixed, from `scripts/sweep_baseline.py` after `pip install git+https://github.com/PolicyEngine/policyengine-us@0b3df34a3b38a5e44e7ce548b41b2089f61e12f1`. It has no `states-` file.
  - `law-cases.csv`: 430 household cases from the law audit, each with the saving the law gives and its arithmetic.
  - `law-vs-model.csv`: each case beside the model's saving at each version.
- `microcosm/`: the population grid (below).
- `sources/`: a list of the primary sources read, with URLs and dates. Third-party documents are linked, not copied.

## Households

`scripts/sweep.py` builds four hypothetical households in every state and DC: a single filer earning $75,000 who takes the standard deduction; a married couple earning $150,000 who take it; a single filer earning $200,000 with $20,000 of mortgage interest and $8,000 of property tax, who itemizes; and a single filer earning $1 million. It runs each with and without a gift, for 2025 and 2026. For 2026 it reruns each case with one federal change switched off at a time. Switching off section 68 turns off the whole limit, as in 2018-2025. `scripts/analyze.py` turns a sweep into one row per state.

```
python -I scripts/sweep.py results/sweep-<version>.csv
python -I scripts/analyze.py results/sweep-<version>.csv results/states-<version>.csv
python -I scripts/sweep_baseline.py results/sweep-main-0b3df34a.csv main-0b3df34a
python -I scripts/law_vs_model.py
```

Run the sweep with a Python environment that has the policyengine-us version you want installed; every row records it. The versions here are 2.2.2 (the version in the certified policyengine 6.20.3 bundle), 2.49.2 (the version GiveCalc pinned until November 29, 2026), 2.154.1 (the latest release on November 26, 2026), 2.157.1 (the December 1, 2026 release), 2.171.3 (the December 6, 2026 release), 2.191.0 (the December 9, 2026 release) and 2.229.6 (the December 15, 2026 release). Of 430 comparable cases, the model's state income tax saving is within $1 of the law's in 381 at 2.2.2, 384 at 2.49.2, 397 at 2.154.1, 408 at 2.157.1, 414 at 2.171.3 and 426 at both 2.191.0 and 2.229.6, which give the same saving in every case. Their four misses are the $1 million filer in DC (2026), Nebraska (2026) and Virginia (both years). An unreleased build of main at commit 0b3df34a, from earlier on December 9, matched 424; it also missed the $1 million filer in New York in both years, which policyengine-us#12040 fixed before 2.191.0. From 2.171.3 to that build, ten cases moved within $1 and none moved out: the $1 million filer in Arizona, Delaware, Oklahoma and Wisconsin (2026) and Minnesota (both years), and the standard-deduction filers in Colorado (single and joint, 2026) and Wisconsin (joint, both years). The Wisconsin $1 million case is unsettled and takes its threshold and tax figure from PolicyEngine US, so that match doesn't confirm it independently. Cases that give two gifts in one law calculation appear as one row per gift, and the nine states with no wage income tax count as one case per household and gift, using the saving farthest from zero among them. Between 2.154.1 and 2.157.1, 11 cases moved within $1: eight in Massachusetts, Wisconsin and Arkansas, where 2.154.5 stopped applying the federal 0.5% floor, and three top-bracket cases in Kentucky, Mississippi and Oregon, where the model began applying the federal 2/37 limit. Between 2.157.1 and 2.171.3, six more cases moved within $1: the single and joint 2026 standard-deduction cases in Arizona, Idaho and Oregon, after PolicyEngine US added the 2026 non-itemizer rules for Idaho (#11703) and Oregon (#11313) and removed the 0.5% floor from Arizona's standard-deduction increase (#11307). None moved the other way. Wisconsin's law cases take the standard deduction from DOR's table, which s. 71.05(22) says determines it; through 2.171.3 the model computes it by formula, so for the $150,000 joint filer's $2,000 gift the law gives $51.35 (2025) and $6.65 (2026) and the model at 2.171.3 $48.88 and $4.17. The main build and 2.191.0 match the law in both years.

On December 9, 2026, five law cases for the $1 million single filer were corrected, lowering the counts at 2.2.2 through 2.171.3 by five each; the counts above use the corrected cases. Two independent checks confirmed the Minnesota and New York corrections; for Wisconsin, both found $477.55 the best-supported reading but couldn't confirm it, so that case is marked unsettled.
- **Minnesota, 2025 and 2026: $492.50, not $985.** The filer does better with the standard deduction plus the subtraction for gifts (Minn. Stat. 290.0132, subd. 7) than with itemized deductions after the high-income limitation, and Minnesota lets a federal itemizer make that choice. The old cases compared only itemizing with the standard deduction.
- **Wisconsin, 2026: $477.55, not $500.** DOR's last published worksheet for the pre-2018 section 68 limit spreads the reduction over the filer's state income tax as well as the gifts, so the gifts bear only part of it. DOR hasn't published the 2026 method; see `law/WI.md`.
- **New York, 2025 and 2026: $327.23 and $326.39, not $342.50.** Form IT-196's Worksheet 2 and 20 NYCRR 115.2(b)(2) spread the pre-2018 overall limit over state income tax as well as the gifts. Through 2.171.3 and in the main build at 0b3df34a, the model, like the old cases, took the whole cut off the gifts ([policyengine-us#12036](https://github.com/PolicyEngine/policyengine-us/issues/12036)); [policyengine-us#12040](https://github.com/PolicyEngine/policyengine-us/pull/12040) fixed that before 2.191.0, which matches both corrected cases.

Oregon sets its kicker credit as a share of the prior year's tax. When that input is missing, the model uses the current year's tax instead, so a gift would shrink its own kicker ([policyengine-us#11660](https://github.com/PolicyEngine/policyengine-us/issues/11660)). From December 2, 2026 the sweep fixes each Oregon household's prior-year tax at its no-gift amount in every run, and the 2.154.1, 2.157.1, 2.171.3, 2.191.0 and 2.229.6 runs use it. The population grid also holds it fixed, at each tax unit's amount with its observed giving. The 2.49.2 run predates it, so its three 2025 Oregon itemizer cases read about 10% low (it would match the law in 387 cases with them); the 2.2.2 run already matched the law there.

The households live in a state with no county or city set, so the sweep has no local income tax (Maryland's county taxes, New York City's and others). In 2.2.2, New York City and Maryland county income tax count as state income tax, so its New York and Maryland rows compare a different quantity.

The agents who worked out the law's saving for each case saw the model's figure (`law-cases.csv` keeps it in its `audit_model_*` columns), so agreement checks both sides and doesn't validate the model independently.

## Population (Microcosm)

`microcosm/grid.py` computes federal, state and local income tax for each of the 79,729 tax units in the Microcosm release `populace-us-2024-spm-20260915` under a set of giving scenarios: what each unit gives as the data carry it forward, nothing, $100 more, and a gift of 2% of adjusted gross income. From these, `microcosm/aggregate.py` computes the saving per dollar on a unit's next gift, on a first $100, and on a gift of 2% of income, and the share of all gifts that taxes pay for. It also reports the share of tax units that itemize on their federal return when nobody gives (`itemizes_at_zero_share`, added December 9, 2026; the 2.171.3 tables were regenerated with it and are otherwise unchanged). Configurations cover 2025 and 2026 law, 2026 law with each federal change undone, and every household placed in each state in turn.

We keep runs per policyengine-us version, in `microcosm/results/<version>/`. The full 54-configuration grid ran at 2.154.1, 2.157.1 (December 2, 2026), 2.171.3 (December 6, 2026) and 2.191.0 (December 9, 2026), on the Microcosm file whose hash policyengine-us pins as its default dataset; one configuration repeats under the certified bundle (2.2.2) as a cross-check. At 2.191.0, under baseline 2026 law, a first $100 gift saves more than 50 cents in state income tax for 9.9% of tax units (as at 2.171.3, up from 7.6% at 2.157.1 and 5.3% at 2.154.1), and 64.74% save more than 50 cents in federal income tax; on gifts of 2% of positive AGI, federal savings total 12.74% of dollars donated and state savings total 1.31% (12.75% and 1.32% at 2.171.3). Without the 0.5% floor, the first-$100 shares rise to 13.8% (state) and 72.31% (federal), and 2%-of-AGI savings rise to 1.46% (state) and 15.50% (federal).

```
PY=.venv-2191/bin/python microcosm/run_grid.sh <configuration>...
.venv-2191/bin/python -I microcosm/aggregate.py 2.191.0
.venv-2191/bin/python -I microcosm/test_aggregate.py "$PWD"
```

The grid also runs on GitHub's runners, in 57 parts that cover the 54 configurations (`microcosm/grid_part.py`; 2026 law with federal changes undone takes four). `.github/workflows/grid.yml` runs each part listed in `microcosm/runner-parts.txt` on a runner of its own, which downloads the public Microcosm release, checks its hash, installs `microcosm/requirements-2.229.6.txt` and keeps only the part's totals and provenance. We put the Mac's totals for six parts in `microcosm/runner-check/2.229.6/mac/` and fixed the limits in `microcosm/compare_parts.py` before those parts first ran there; if any misses them, no runner's part enters the tables. `aggregate.py --parts-from` then joins all 57.

```
python -I microcosm/compare_parts.py microcosm/runner-check/2.229.6/mac <folder of parts>
python -I microcosm/aggregate.py 2.229.6 --parts-from <folder of parts>
python -I microcosm/test_parts.py "$PWD"
```

Record-level model output stays out of the repository (`microcosm/cache/` is git-ignored); only aggregate tables are committed. Charitable giving in Microcosm is imputed, so measures that depend on what a unit already gives (the saving on its next gift, and the share of gifts taxes pay for) carry that imputation. The first-$100 and 2%-of-income measures do not.

## Giving subsidy by state (post figures)

The post's headline measure is the income tax a tax unit saves on what it gives, summed over all tax units and divided by all their gifts: cents of tax saved per dollar given, at the gifts Microcosm imputes (`average_<tax>` in the aggregate tables). For the map and state table, every tax unit sits in each state in turn (`states-population-constant.csv`), so states differ only by their rules. At policyengine-us 2.191.0, under 2026 law, state income tax falls by 7.3 cents per dollar given under Oregon's rules, 7.0 under California's and 5.6 under Hawaii's; across households in their own states, state income tax falls by 2.66 cents and federal income tax by 17.57 cents per dollar given (2.83 and 18.73 in 2025). Microcosm's tax units give $405.6 billion in 2026.

`aggregate.py` also reports the gift-weighted saving on a unit's next $100 (`last_dollar_<tax>_gift_weighted`). It ranks states almost the same way (Spearman 0.96), but a $100 step that tips a unit into or out of itemizing moves its federal and state taxes in opposite directions by far more than $100, so a handful of records swing the state-only figure: under Colorado's rules, 24 of 16,669 giving records move it from 1.6 cents to -0.4 cents, while their federal and state saving together stays positive. The post uses the average measure, which spreads such a step over the whole gift.

The post's next-dollar chart asks GiveCalc's question of the whole population: how much income tax a tax unit saves on the next dollar it gives. For each tax unit, `aggregate.py` divides the fall in federal plus state income tax from $100 more in cash gifts by $100 (`last_dollar_federal_state`). The chart averages that over all tax units in each income band, givers or not (`last_dollar_federal_state_mean`); weighting by current gifts instead would answer a different question and leave out the tax units that give nothing. It shows federal and state together. A few records' state income tax jumps by far more than $100 when they give $100 more, and such a jump moves a band's average by up to 1.2 cents: enough to swamp a state part of 0 to 2.1 cents, but not a combined figure of 0 to 30.7 cents. Combining the two does not cancel these jumps; six of the seven still move federal plus state tax by more than $100: in policyengine-us 2.191.0, state income tax rises by $427 to $899 for two Maryland records and one each in Nebraska and DC, falls by $231 and $263 for two Virginia records, and rises by $222 for one Colorado record whose federal income tax falls by $253 on the same step (PolicyEngine/policyengine-us#12506 for Maryland, #10654 for Nebraska, #11292 for DC and #11146 for Virginia). Without one of the Maryland records, the state part for $150,000 to $200,000 moves from 0.2 to 1.4 cents.

`microcosm/next_dollar_check.py` drops, in each band, the record that moves each measure most (`next-dollar-check.csv`). For the next-dollar chart, that moves the bar by 0.1 cents or less in 11 of the 15 bands, by 0.25 and 0.36 cents for $500,000 to $1 million and $1 million to $2 million, from 18.0 to 19.2 cents for $150,000 to $200,000, and from 30.7 to 32.2 cents for $2 million or more (203 records). The headline measure moves more, because a few large givers hold much of each band's gifts: one giving record holds 27% of the gifts at $2 million or more and 14% in each of the two bands from $300,000 to $1 million. Dropping it moves the headline figure from 35.0 to 32.5 cents at $2 million or more, from 18.5 to 20.5 cents at $300,000 to $500,000, and from 23.7 to 26.2 cents at $500,000 to $1 million. The post compares the two measures only at $50,000 to $75,000, where the next dollar saves 11.8 cents against 4.5 cents per dollar given now (4.1 cents without the most influential giving record). In Microcosm, 88% of tax units at that income give nothing; their next dollar would save them 11.9 cents of federal income tax under the 2026 deduction for filers who don't itemize, and givers at that income would save 7.3 cents. Without that deduction, the band's federal saving on the next dollar falls from 11.3 to 0.1 cents (`decomposition-2026.csv`, `no_170p`).

The aggregate tables keep rates, counts in millions and totals in billions to six decimals, so each chart rounds once. `microcosm/check_chart_values.py` recomputes every bar and stacked total of the four national charts from the cache (105 displayed values), checks that the site displays each one rounded once from its unrounded value, and checks that each chart lists every income band it should.

Income bands with fewer than 30 giving records stay off the charts (`MIN_GIVER_RECORDS`); every row of the tables reports its sample and giving record counts. `results/law-labels-2026.csv` compresses each `law/` page into the short labels the post's table uses.

```
.venv-2191/bin/python -I microcosm/aggregate.py 2.191.0
.venv-2191/bin/python -I microcosm/next_dollar_check.py 2.191.0
.venv-2191/bin/python -I scripts/post_charts.py 2.191.0
.venv-2191/bin/python -I microcosm/check_chart_values.py 2.191.0
python3 scripts/post_table.py
```
