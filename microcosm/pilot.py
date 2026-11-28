"""Pilot: time one national Microcosm run and check the marginal-gift mechanics.

Runs the certified bundle (policyengine 6.20.3: PolicyEngine US 2.2.2 on the
Microcosm release populace-us-2024-spm-20260915) for 2026:
  - baseline at observed giving,
  - the same with each tax unit head's cash gifts raised by $100, then by $1,000.
Reports run time, input dtype, and the weighted mean marginal saving per dollar
(federal, state, local) across tax units. Writes aggregates only.

Run: heavy_run.sh giving-pilot .venv-bundle/bin/python -I microcosm/pilot.py
"""
import gc
import json
import resource
import sys
import time

import policyengine as pe

YEAR = 2026
TAXES = ["income_tax", "state_income_tax", "local_income_tax"]


def new_sim():
    return pe.us.managed_microsimulation()


def taxes(sim):
    return {t: sim.calc(t, period=YEAR, map_to="tax_unit") for t in TAXES}


def mem(label):
    # macOS ru_maxrss is in bytes: the peak so far for this process.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**30
    print(f"[{time.strftime('%H:%M:%S')}] {label}: peak RSS {peak:.1f} GB", file=sys.stderr, flush=True)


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
base_gift = base.calc("charitable_cash_donations", period=YEAR, map_to="tax_unit")
cash_values, head_values = cash.values.copy(), head.values.copy()
out["runs"].append({"run": "baseline", "seconds": round(time.time() - t0, 1)})
mem("baseline done")
del base, cash, head
gc.collect()

for step in (100, 1000):
    t1 = time.time()
    s = new_sim()
    s.set_input("charitable_cash_donations", YEAR, cash_values + step * head_values)
    r = taxes(s)
    gift = s.calc("charitable_cash_donations", period=YEAR, map_to="tax_unit") - base_gift
    row = {"run": f"bump_{step}", "seconds": round(time.time() - t1, 1),
           "gift_change_weighted_mean": float(gift.mean()),
           "gift_change_min_max": [float(gift.values.min()), float(gift.values.max())]}
    for t in TAXES:
        saving = (b[t] - r[t]) / step  # MicroSeries keeps tax-unit weights
        row[f"{t}_mean_saving_per_dollar"] = round(float(saving.mean()), 4)
        row[f"{t}_share_units_saving"] = round(float((saving > 0.001).mean()), 4)
    out["runs"].append(row)
    mem(f"bump {step} done")
    del s, r
    gc.collect()

out["total_seconds"] = round(time.time() - t0, 1)
json.dump(out, sys.stdout, indent=1)
print()
