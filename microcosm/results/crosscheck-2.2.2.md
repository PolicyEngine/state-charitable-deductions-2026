# Cross-check: actual-2026-core at policyengine-us 2.154.1 and 2.2.2

Both runs use the same Microcosm file (sha256 6496cc43…aee84) and the same 79,729 tax units in the same order with the same weights. The 2.2.2 run goes through the certified bundle (policyengine 6.20.3, `managed_microsimulation`); the 2.154.1 run uses policyengine-us's own `Microsimulation` on the file.

Weighted totals, 2026 law, giving as the data carry it forward:

| | 2.154.1 | 2.2.2 |
|---|---:|---:|
| Adjusted gross income | $18,987bn | $19,159bn |
| Cash gifts | $311.2bn | $316.3bn |
| Non-cash gifts | $94.4bn | $96.0bn |
| Itemizing tax units | 17.70m | 17.86m |
| Federal income tax | $2,595bn | $2,611bn |
| State and local income tax | $606.3bn | $612.2bn |

Every gift that differs is 1.65% higher at 2.2.2, the same ratio for cash and non-cash gifts, so the two versions uprate the 2024 file to 2026 with different growth factors. Income differs by about 0.9% in total for the same reason. The federal and state tax differences (0.6% and 1.0%) are about the size the income difference would give, but these runs do not separate the uprating from changes in the tax formulas between the versions. Only state plus local tax compares across the versions, because 2.2.2 counts New York City and Maryland county tax as state tax.
