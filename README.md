# State income tax treatment of charitable gifts, 2026

Reproducible analysis of how each state's income tax treats a charitable cash gift in 2026, after Public Law 119-21 changed three federal rules: the $1,000 ($2,000 joint) deduction for filers who don't itemize (26 U.S.C. 170(p)), the 0.5% floor for itemizers (170(b)(1)(I)), and the 2/37 limit on itemized deductions (26 U.S.C. 68). Work in progress, started November 27, 2026.

It has four parts:

1. **Law.** For each state and the District of Columbia: where its income tax starts (federal adjusted gross income, federal taxable income, or its own base), how and as of when it conforms to the Internal Revenue Code, whether it follows, decouples from, or replaces each of the three federal changes for 2026, and its own credits and deductions for gifts. Every statement cites a primary source (statute, session law, or the revenue department's forms and instructions), read between November 27 and November 28, 2026; sources added or read again on December 9, 22 and 23, 2026 are dated in `sources/sources.csv`.
2. **Households.** What PolicyEngine US computes for four hypothetical households in every state, beside the saving the law gives for the same gifts.
3. **Population.** The tax saving on charitable gifts across the whole Microcosm population of US tax units: by income and itemizing status, by provision, and with every household placed in each state in turn, so that states compare on policy alone.
4. **Two filers.** What the same $5,000 gift saves a homeowner who itemizes and a renter who doesn't, identical in every state, at earnings from $50,000 to $150,000 (`filers/`).

## How the law was read

AI research agents drafted each state's summary from primary sources. A second agent, which had not seen the first one's reasoning, checked each claim against those sources. Claims it refuted are corrected, and claims it could not confirm are marked as not confirmed. A tax professional has not reviewed the summaries.

## Layout

- `law/`: one page per state and DC, plus `no-wage-income-tax.md` for the nine states without a wage income tax. Each page covers the starting point, conformity, the three federal changes, itemized deductions and the state's own gift provisions, with open questions marked as not confirmed. The pages cover gifts a filer makes with their own cash or property, and they trace each gift's direct effect on state income tax. Unless a page says otherwise, they do not trace:
  - **Gifts sent straight from an IRA (26 U.S.C. 408(d)(8)).** An owner aged 70½ or older can keep these gifts out of federal adjusted gross income, up to $111,000 in 2026 (IRS Notice 2025-67). Section 408(d)(8) limits which accounts and charities qualify, and IRA contributions deducted since the owner reached 70½ reduce what can be excluded. A gift that earns a large state credit may not qualify. A qualifying gift can lower state tax when it replaces a withdrawal the state would have taxed.
  - **State credits set as a share of a federal credit that the filer's federal tax limits.** A gift that lowers federal tax can shrink both credits, which usually raises state tax. A page that names such a credit does not work out its amount.
  - **Other items that change because a gift makes a filer start itemizing.** One example is a state subtraction open only to filers who itemize on the federal return.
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

Run the sweep with a Python environment that has the policyengine-us version you want installed; every row records it. The versions here are 2.2.2 (the version in the certified policyengine 6.20.3 bundle), 2.49.2 (the version GiveCalc pinned until November 29, 2026), 2.154.1 (the latest release on November 26, 2026), 2.157.1 (the December 1, 2026 release), 2.171.3 (the December 6, 2026 release), 2.191.0 (the December 9, 2026 release) and 2.229.6 (the December 15, 2026 release). Of 430 comparable cases, the model's state income tax saving is within $1 of the law's in 381 at 2.2.2, 384 at 2.49.2, 397 at 2.154.1, 408 at 2.157.1, 414 at 2.171.3 and 426 at both 2.191.0 and 2.229.6. From 2.229.6 the sweep keeps each tax at full precision and rounds a saving to the cent only after subtracting, so eight 2.229.6 savings differ from 2.191.0's by one cent (Alabama's $75,000 single filer saves $20.25, where rounding each tax first gave $20.24), and no case moves across the $1 line. Their four misses are the $1 million filer in DC (2026), Nebraska (2026) and Virginia (both years). An unreleased build of main at commit 0b3df34a, from earlier on December 9, matched 424; it also missed the $1 million filer in New York in both years, which policyengine-us#12040 fixed before 2.191.0. From 2.171.3 to that build, ten cases moved within $1 and none moved out: the $1 million filer in Arizona, Delaware, Oklahoma and Wisconsin (2026) and Minnesota (both years), and the standard-deduction filers in Colorado (single and joint, 2026) and Wisconsin (joint, both years). The Wisconsin $1 million case takes its income tax figure from PolicyEngine US, so that match isn't fully independent. Cases that give two gifts in one law calculation appear as one row per gift, and the nine states with no wage income tax count as one case per household and gift, using the saving farthest from zero among them. Between 2.154.1 and 2.157.1, 11 cases moved within $1: eight in Massachusetts, Wisconsin and Arkansas, where 2.154.5 stopped applying the federal 0.5% floor, and three top-bracket cases in Kentucky, Mississippi and Oregon, where the model began applying the federal 2/37 limit. Between 2.157.1 and 2.171.3, six more cases moved within $1: the single and joint 2026 standard-deduction cases in Arizona, Idaho and Oregon, after PolicyEngine US added the 2026 non-itemizer rules for Idaho (#11703) and Oregon (#11313) and removed the 0.5% floor from Arizona's standard-deduction increase (#11307). None moved the other way. Wisconsin's law cases take the standard deduction from DOR's table, which s. 71.05(22) says determines it; through 2.171.3 the model computes it by formula, so for the $150,000 joint filer's $2,000 gift the law gives $51.35 (2025) and $6.65 (2026) and the model at 2.171.3 $48.88 and $4.17. The main build and 2.191.0 match the law in both years.

On December 9, 2026, five law cases for the $1 million single filer were corrected, lowering the counts at 2.2.2 through 2.171.3 by five each; the counts above use the corrected cases. Two independent checks confirmed the Minnesota and New York corrections. The Wisconsin case, first corrected to $477.55, stayed unsettled until DOR published its 2026 Schedule I instructions; on December 23 it became $477.10, which changes none of the counts.
- **Minnesota, 2025 and 2026: $492.50, not $985.** The filer does better with the standard deduction plus the subtraction for gifts (Minn. Stat. 290.0132, subd. 7) than with itemized deductions after the high-income limitation, and Minnesota lets a federal itemizer make that choice. The old cases compared only itemizing with the standard deduction.
- **Wisconsin, 2026: $477.10, not $500.** DOR's 2026 Schedule I instructions set the threshold for the pre-2018 section 68 limit at $340,600 and spread the reduction over the filer's state income tax as well as the gifts, so the gifts bear only part of it. The figure rounds the worksheet's four-place share; dropping the later digits instead gives $477.60. See `law/WI.md`.
- **New York, 2025 and 2026: $327.23 and $326.39, not $342.50.** Form IT-196's Worksheet 2 and 20 NYCRR 115.2(b)(2) spread the pre-2018 overall limit over state income tax as well as the gifts. Through 2.171.3 and in the main build at 0b3df34a, the model, like the old cases, took the whole cut off the gifts ([policyengine-us#12036](https://github.com/PolicyEngine/policyengine-us/issues/12036)); [policyengine-us#12040](https://github.com/PolicyEngine/policyengine-us/pull/12040) fixed that before 2.191.0, which matches both corrected cases.

Oregon sets its kicker credit as a share of the prior year's tax. When that input is missing, the model uses the current year's tax instead, so a gift would shrink its own kicker ([policyengine-us#11660](https://github.com/PolicyEngine/policyengine-us/issues/11660)). From December 2, 2026 the sweep fixes each Oregon household's prior-year tax at its no-gift amount in every run, and the 2.154.1, 2.157.1, 2.171.3, 2.191.0 and 2.229.6 runs use it. The population grid also holds it fixed, at each tax unit's amount with its observed giving. The 2.49.2 run predates it, so its three 2025 Oregon itemizer cases read about 10% low (it would match the law in 387 cases with them); the 2.2.2 run already matched the law there.

The households live in a state with no county or city set, so the sweep has no local income tax (Maryland's county taxes, New York City's and others). In 2.2.2, New York City and Maryland county income tax count as state income tax, so its New York and Maryland rows compare a different quantity.

The agents who worked out the law's saving for each case saw the model's figure (`law-cases.csv` keeps it in its `audit_model_*` columns), so agreement checks both sides and doesn't validate the model independently.

## Two filers

`filers/run.py` puts two single filers in every state and DC. Both are 45, have no dependents and insurance through a job, and earn only wages, from $50,000 to $150,000 in steps of $2,500. The homeowner pays $15,000 of mortgage interest and $8,000 of property tax and itemizes on the federal return; the renter pays neither and takes the federal standard deduction. Each runs with no gift and with a $5,000 cash gift. The saving is the state income tax without the gift minus the tax with it.

`filers/law/` works out the same taxes from each state's law. AI research agents wrote these functions from statutes, forms and agency notices, with the source beside each amount, before seeing any model result for these filers. They cover the 31 places where a gift can change the tax; in the other 20 states the law gives an ordinary gift nothing, so the comparison takes the saving as zero, and the model agrees. `filers/compare.py` sets the savings side by side in `results/filers-law-vs-model.csv`: in the 31 places, 2,468 of 2,542 agree within $1. It compares savings, not tax: the functions leave out credits that the gift doesn't change, such as Wisconsin's school property tax credit, and they use exact rate schedules, where the tax tables some states print for returns round by a few dollars. The larger differences in savings have two causes, which `filers/test_filers.py` lists. Where a state's tax takes in federal tax or the deduction for state tax withheld, the model and the functions estimate withholding differently. And Arkansas hasn't published its 2026 tax table and standard deduction: the model indexes them, and the function uses the latest published amounts unless told otherwise. With its own estimate of the indexed amounts, the function agrees with the model within $5 at all but two points: the homeowner earning $50,000 saves $170 rather than the model's $195, and at $55,000 $244 rather than $219, because the function also indexes Arkansas's low-income credit and the model doesn't.

Several functions take a second reading of an unsettled rule as an argument (`floor`, `cap_170p`, `both` and so on); the comments beside them say what is open. `results/filers-other-readings-2026.md` gives both filers' savings under each at $100,000 of earnings.

```
python -I filers/run.py       # results/filers-2.239.23.csv; needs filers/requirements-2.239.23.txt
python -I filers/compare.py   # results/filers-law-vs-model.csv
python -I filers/post.py      # the table, map, line chart and cover
python -I filers/other_readings.py  # results/filers-other-readings-2026.md
python -I filers/test_filers.py
```

GitHub reruns the model and checks that the published results reproduce (`.github/workflows/filers.yml`).

## Population (Microcosm)

`microcosm/grid.py` computes federal, state and local income tax for each of the 79,729 tax units in the Microcosm release `populace-us-2024-spm-20260915`. It runs five giving scenarios: what each unit gives, as the data carry it forward; nothing; $100 more than each of those; and a gift of 2% of adjusted gross income. The 54 configurations cover 2025 and 2026 law, 2026 law with each federal change undone, and every household placed in each state in turn.

`microcosm/aggregate.py` turns them into the tables in `microcosm/results/<version>/`: the saving per dollar on all a unit gives, on its next $100, on a first $100, and on a gift of 2% of income, by income, itemizing status and state. `itemizes_at_zero_share` is the share of tax units that would itemize on their federal return if nobody gave. The folder keeps every version the grid has run at; the post uses 2.229.6.

Charitable giving in Microcosm is imputed, so measures that depend on what a unit already gives (the saving on all its gifts and on its next $100) carry that imputation. The first-$100 and 2%-of-income measures do not. At 2.229.6, under 2026 law, a first $100 gift saves more than 50 cents in state income tax for 9.9% of tax units and in federal income tax for 64.7%. On gifts of 2% of income, federal savings total 12.7% of the dollars given and state savings 1.3%. Without the 0.5% floor, the first-$100 shares rise to 13.8% (state) and 72.3% (federal), and the 2%-of-income savings to 1.5% and 15.5%.

### Running the grid

The 2.229.6 tables come from GitHub's hosted runners, in 57 parts that cover the 54 configurations (`microcosm/grid_part.py`; 2026 law with federal changes undone takes four). `.github/workflows/grid.yml` runs each part listed in `microcosm/runner-parts.txt` on a runner of its own. The runner downloads the public Microcosm release, checks its hash, installs `microcosm/requirements-2.229.6.txt` and sends back only the part's totals and provenance, which `provenance.csv` records. Record-level model output stays off the repository and out of the artifacts.

We had run six parts on a Mac first. Before those parts ran on the runners, we put the Mac's totals in `microcosm/runner-check/2.229.6/mac/` and fixed the limits in `microcosm/compare_parts.py`; had any part missed them, none of the runners' parts would have entered the tables. All six matched in every total and rate. Every column matched for every tax unit too, except Hawaii's state income tax. A seventh run, of Oregon with each scenario in a process of its own, matched the one whose scenarios share a process. `compare_parts.py` checks the values the post's stacked chart displays, after adding the stack, and requires the separate Oregon run to record a timed step for each of its five scenarios and the shared run one for its single process, so a copied note can't pass as a separate run.

The runners' parts sit in `microcosm/results/2.229.6/parts/`, with each file's SHA-256 and workflow run in `microcosm/results/2.229.6/parts-sha256.csv`. `microcosm/verify_parts.py` checks every file against that manifest; checks each part's columns, groups, version, dataset and shared inputs; checks the next-dollar table against the Mac's limits; and rebuilds the five published tables byte for byte in a temporary folder. The commands below rebuild the tables, charts and facts from those parts. `.github/workflows/test.yml` runs them and the tests on every pull request, on macOS, and fails if any committed file changes.

```
parts=microcosm/results/2.229.6/parts
python -I microcosm/verify_parts.py 2.229.6 "$parts"
python -I microcosm/compare_parts.py microcosm/runner-check/2.229.6/mac "$parts"
python -I microcosm/aggregate.py 2.229.6 --parts-from "$parts"
python -I scripts/post_charts.py 2.229.6
python -I microcosm/check_chart_values.py 2.229.6 --parts-from "$parts"
python -I scripts/post_facts.py 2.229.6
python -I scripts/post_table.py
python -I microcosm/test_parts.py "$PWD"
python -I microcosm/test_verify_parts.py
python -I microcosm/test_aggregate.py "$PWD"
python -I microcosm/test_grid.py
python -I scripts/test_sweep.py
zsh -f microcosm/test_gate.zsh
zsh -f microcosm/test_run_grid.zsh
zsh -f microcosm/test_launch_grid.zsh
```

`microcosm/run_grid.sh` runs configurations on one machine instead, into the git-ignored `microcosm/cache/`. Without `--parts-from`, `aggregate.py` and `check_chart_values.py` read that cache, and `microcosm/next_dollar_check.py <version>` writes the table the runners send with the 2026 national part. `microcosm/lead_check.py` always reads the cache, for the two top states, so the archived parts can't rebuild `lead-check.csv`. The runner's start gate (`gate.zsh`, `gate_then.zsh`, `cutoff.zsh`) holds a start when it can't read the clock, free disk, free memory, the load or the load schedule. When a slot comes free, it reads disk, memory and load first, then reads the clock once and checks the load schedule, the no-start windows, the batch cutoff and any deadline against that reading. At or after the batch cutoff, it refuses the start and tries to create `STOP` even if `gate.zsh` fails to load or exits early, and it reports any failure to write it. `WAIT_UNTIL` bounds the waiting: once it passes, a configuration that has to wait, or whose slot comes back refused, ends the batch, while one whose gate is clear still starts. A clock that can't be read ends the batch. A configuration counts as done only when its `meta.json` and every scenario file that `grid.scenarios()` names for it exist.

## Giving subsidy by state (post figures)

The post's headline measure is the income tax a tax unit saves on what it gives, summed over all tax units and divided by all their gifts: cents of tax saved per dollar given, at the gifts Microcosm imputes (`average_<tax>` in the tables). For the map and state table, every tax unit sits in each state in turn (`states-population-constant.csv`), so states differ only by their rules. Under 2026 law, state income tax falls by 7.3 cents per dollar given under Oregon's rules, 7.0 under California's and 5.6 under Hawaii's. Across households in their own states, state income tax falls by 2.66 cents and federal income tax by 17.57 cents per dollar given (2.83 and 18.72 in 2025). Microcosm's tax units give $405.6 billion in 2026.

Washington has no income tax in 2026, though it taxes capital gains under an excise tax (`law/no-wage-income-tax.md`). policyengine-us counts that tax in Washington's state income tax and lets any gift reduce it, without the law's test that the charity be managed in Washington. `scripts/post_charts.py` and `scripts/post_facts.py` leave it out (`NOT_INCOME_TAX`), so Washington's rules save no state income tax; with it, they would save 0.1 cents per dollar given. In the national tables, Washington's residents save no state income tax on their gifts, so only Washington's own row changes.

Oregon leads California by 0.33 cents. Leaving out any one giving record keeps the lead between 0.29 and 0.39 cents, and Oregon leads in 99.7% of 4,000 bootstrap resamples of the giving records, which show sampling noise and not error in the imputed gifts (`microcosm/lead_check.py`, `lead-check.csv`). Among tax units that itemize on their federal return, California's rules save 7.7 cents and Oregon's 7.6; among the rest, Oregon's save 5.2 and California's 3.5. Tax units that take the federal standard deduction under both states' rules account for 0.32 of the 0.33 cents.

We counted the records named in this and the next two paragraphs in record-level output, which we keep off the repository. `aggregate.py` also reports the gift-weighted saving on a unit's next $100 (`last_dollar_<tax>_gift_weighted`). It ranks states almost the same way (Spearman 0.96), but a $100 step that tips a unit into or out of itemizing moves its federal and state taxes in opposite directions by far more than $100, so a handful of records swing the state-only figure. Under Colorado's rules, 20 of 16,669 giving records move it from 1.6 cents to -0.4 cents, while federal and state saving together stays at 20.4 cents. The post uses the average measure, which spreads such a step over the whole gift.

The post's next-dollar chart asks how much federal and state income tax each tax unit would save on its next $100 given. GiveCalc asks a similar question of one household, but it also counts local taxes and benefits, and it can take a larger step. For each tax unit, `aggregate.py` divides the fall in federal plus state income tax from $100 more in cash gifts by $100. The chart averages that over all tax units in each income band, givers or not (`last_dollar_federal_state_mean`); weighting by current gifts would leave out the tax units that give nothing. It shows federal and state together because, for seven of the 79,729 records, $100 more in gifts moves state income tax by more than $100. Those jumps move a band's average by up to 1.2 cents: enough to swamp a state part of 0 to 2.1 cents, but not a combined figure of 0 to 30.7 cents. Combining the two doesn't cancel them, since six of the seven still move federal plus state tax by more than $100. Open policyengine-us issues cover the records in Maryland (#12506), Nebraska (#10654), DC (#11292) and Virginia (#11146).

`next-dollar-check.csv` drops, in each band, the record that moves each measure most. For the next-dollar chart, that moves the bar by 0.1 cents or less in 11 of the 15 bands, by 0.25 and 0.36 cents for $500,000 to $1 million and $1 million to $2 million, from 18.0 to 19.2 cents for $150,000 to $200,000, and from 30.7 to 32.2 cents for $2 million or more (203 records). The headline measure moves more, because a few large givers hold much of each band's gifts: one giving record holds 27% of the gifts at $2 million or more and 14% in each of the two bands from $300,000 to $1 million. Dropping it moves the headline figure from 35.0 to 32.5 cents at $2 million or more, from 18.5 to 20.5 cents at $300,000 to $500,000, and from 23.7 to 26.2 cents at $500,000 to $1 million.

The post compares the two measures only at $50,000 to $75,000, where the next dollar saves 11.8 cents against 4.5 cents per dollar given now (4.1 cents without the most influential giving record). In Microcosm, 88% of tax units at that income give nothing. Their next dollar would save them 11.9 cents of federal income tax under the 2026 deduction for filers who don't itemize, and givers at that income would save 7.3 cents. Without that deduction, the band's federal saving on the next dollar falls from 11.3 to 0.1 cents (`decomposition-2026.csv`, `no_170p`).

The tables keep rates, counts in millions and totals in billions to six decimals, so each chart rounds once. `microcosm/check_chart_values.py` recomputes every bar and stacked total of the four national charts from unrounded values (105 displayed values), checks that the site displays each one rounded once, and checks that each chart lists every income band it should.

Income bands with fewer than 30 giving records stay off the charts (`MIN_GIVER_RECORDS`); every row of the tables reports its sample and giving record counts. `results/law-labels-2026.csv` compresses each `law/` page into the short labels the post's table uses.
