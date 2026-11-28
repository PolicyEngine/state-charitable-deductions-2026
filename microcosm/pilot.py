"""Pilot: time one national Microcosm run and check the marginal-gift mechanics.

Runs the certified bundle (policyengine 6.20.3: PolicyEngine US 2.2.2 on the
Microcosm release populace-us-2024-spm-20260915) for 2026:
  - baseline at observed giving,
  - the same with each tax unit head's cash gifts raised by $100, then by $1,000.
Reports run time, input dtype, and the weighted mean marginal saving per dollar
(federal, state, local) across tax units. Writes aggregates only.

Run: heavy_run.sh giving-pilot .venv-bundle/bin/python -I microcosm/pilot.py
"""
import json
import sys
import time

import policyengine as pe

YEAR = 2026
TAXES = ["income_tax", "state_income_tax", "local_income_tax"]


def new_sim():
    return pe.us.managed_microsimulation()


def taxes(sim):
    return {t: sim.calc(t, period=YEAR, map_to="tax_unit") for t in TAXES}


out = {"bundle": None, "runs": []}
t0 = time.time()
base = new_sim()
out["bundle"] = str(getattr(base, "policyengine_bundle", ""))[:400]
head = base.calc("is_tax_unit_head", period=YEAR)
cash = base.calc("charitable_cash_donations", period=YEAR)
out["cash_dtype"] = str(cash.values.dtype)
out["head_dtype"] = str(head.values.dtype)
# One head per tax unit: check the count of heads against tax units.
n_heads = int(head.values.sum())
n_tu = len(base.calc("tax_unit_id", period=YEAR))
out["heads_vs_tax_units"] = [n_heads, n_tu]
b = taxes(base)
out["runs"].append({"run": "baseline", "seconds": round(time.time() - t0, 1)})

for step in (100, 1000):
    t1 = time.time()
    s = new_sim()
    s.set_input("charitable_cash_donations", YEAR, cash.values + step * head.values)
    r = taxes(s)
    gift = s.calc("charitable_cash_donations", period=YEAR, map_to="tax_unit") - base.calc(
        "charitable_cash_donations", period=YEAR, map_to="tax_unit")
    row = {"run": f"bump_{step}", "seconds": round(time.time() - t1, 1),
           "gift_change_weighted_mean": float(gift.mean()),
           "gift_change_min_max": [float(gift.values.min()), float(gift.values.max())]}
    for t in TAXES:
        saving = (b[t] - r[t]) / step  # MicroSeries keeps tax-unit weights
        row[f"{t}_mean_saving_per_dollar"] = round(float(saving.mean()), 4)
        row[f"{t}_share_units_saving"] = round(float((saving > 0.001).mean()), 4)
    out["runs"].append(row)
    del s

out["total_seconds"] = round(time.time() - t0, 1)
json.dump(out, sys.stdout, indent=1)
print()
