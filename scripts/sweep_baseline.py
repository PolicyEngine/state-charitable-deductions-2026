"""Baseline-only household sweep: the households in sweep.py, 2025 and 2026,
baseline rows only (the rows law_vs_model.py reads). Use it for a build that
has no PyPI release; label the output by its commit.

Run: python -I scripts/sweep_baseline.py results/sweep-<label>.csv <label>
"""

import csv
import sys
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sweep  # noqa: E402

out, label = sys.argv[1], sys.argv[2]
# The label goes in every row's policyengine_us column; print the installed
# version so a log shows which build produced it.
print(f"{label}: policyengine-us {version('policyengine-us')} installed", file=sys.stderr, flush=True)
rows = []
for year in (2025, 2026):
    prior = sweep.oregon_prior(year)
    print(f"{label} {year} Oregon prior-year tax: {prior}", file=sys.stderr, flush=True)
    rows += sweep.run(year, "baseline", label, prior)
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(f"wrote {len(rows)} rows to {out}", file=sys.stderr)
