"""Synthetic check of aggregate.py: known flat rates must come back exactly.

Run: .venv/bin/python -I microcosm/test_aggregate.py "$PWD" (from the repository root).
"""
import shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd
repo = Path(sys.argv[1]); ver = "0.0.test"
root = repo / "microcosm/cache" / ver
shutil.rmtree(root, ignore_errors=True)
rng = np.random.default_rng(0); n = 400
ids = np.arange(n, dtype=np.int32); w = (rng.uniform(1, 3, n) * 1e4).astype(np.float32)
agi = rng.uniform(-5e3, 4e5, n); gift = np.where(rng.random(n) < .5, rng.uniform(0, 5e3, n), 0.0)
item = rng.random(n) < .3
# A different itemizer flag in the zero-giving scenario, so a mix-up between scenarios shows.
item0 = rng.random(n) < .15
FED, ST, LOC = 0.22, 0.05, 0.01   # flat saving rates for itemizers; non-itemizers save only state
def scen(cash, describe=True, state=None, itemizes=None):
    fed = 50_000 - FED * cash * item
    st = 5_000 - ST * cash
    loc = 1_000 - LOC * cash
    d = {"tax_unit_id": ids, "weight": w, "income_tax": fed.astype(np.float32), "state_income_tax": st.astype(np.float32),
         "local_income_tax_before_refundable_credits": loc.astype(np.float32), "local_income_tax": loc.astype(np.float32),
         "gift_cash": cash.astype(np.float32), "gift_noncash": np.zeros(n, np.float32)}
    if describe:
        d.update({"adjusted_gross_income": agi.astype(np.float32), "tax_unit_itemizes": item if itemizes is None else itemizes, "filing_status": pd.Categorical(["SINGLE"] * n),
                  "tax_unit_state": pd.Categorical([state or "CA"] * n)})
    return pd.DataFrame(d)
share = 0.02 * np.maximum(agi, 0)
# Scenario file names come from grid.scenarios, so a naming change there fails here.
sys.path.insert(0, str(repo / "microcosm"))
import grid
CASH = {"observed": gift, "zero": 0 * gift, "zero_share": share}
def write(config, describe_obs=True, state=None):
    d = root / config; d.mkdir(parents=True)
    for name, _year, giving, bump, reform in grid.scenarios(config):
        base = {"observed": "observed", "zero": "zero", "share": "zero_share"}[giving]
        desc = base != "zero_share" and bump == 0 and reform is None
        df = scen(CASH[base] + bump, desc and describe_obs, state, item0 if base == "zero" else None)
        if config.startswith("state-") and desc:
            df = df.drop(columns=["adjusted_gross_income", "filing_status"])
        df.to_pickle(d / f"{name}.pkl.gz", compression="gzip")
    (d / "meta.json").write_text("{}")
write("actual-2026-core"); write("state-TX", state="TX"); write("actual-2026-decomp")
# An observed-only configuration: with no zero-giving runs, the itemizer share must stay blank.
write("actual-2025")
for f in (root / "actual-2025").glob("zero*.pkl.gz"): f.unlink()
r = subprocess.run([sys.executable, "-I", str(repo / "microcosm/aggregate.py"), ver], capture_output=True, text=True)
print(r.stdout, r.stderr[-2000:])
out = repo / "microcosm/results" / ver
nat = pd.read_csv(out / "national.csv"); st = pd.read_csv(out / "states-population-constant.csv")
dec = pd.read_csv(out / "decomposition-2026.csv")
d170 = dec[(dec.reform == "no_170p") & (dec.table == "all")]
a = nat[(nat.table == "all") & (nat.config == "actual-2026-core")].iloc[0]
obs_only = nat[(nat.table == "all") & (nat.config == "actual-2025")]
wi = (w * item).sum() / w.sum(); wi0 = (w * item0).sum() / w.sum()
checks = {
  "first_dollar_state_mean == 0.05": abs(a.first_dollar_state_mean - ST) < 1e-3,
  "first_dollar_federal_mean == 0.22 x itemizer share": abs(a.first_dollar_federal_mean - FED * wi) < 2e-3,
  "share_state_gift_weighted == 0.05": abs(a.share_state_gift_weighted - ST) < 1e-3,
  "share_local_gift_weighted == 0.01": abs(a.share_local_gift_weighted - LOC) < 1e-3,
  "share_state_local == 0.06": abs(a.share_state_local_gift_weighted - (ST + LOC)) < 1e-3,
  "average_state == 0.05": abs(a.average_state - ST) < 1e-3,
  "last_dollar_total_mean": abs(a.last_dollar_total_mean - (ST + LOC + FED * wi)) < 2e-3,
  "last_dollar_federal_state_mean == federal + state": abs(a.last_dollar_federal_state_mean - (ST + FED * wi)) < 2e-3
      and abs(a.last_dollar_federal_state_mean - a.last_dollar_federal_mean - a.last_dollar_state_mean) < 2e-4,
  "itemizer row federal first dollar == 0.22": abs(nat[(nat.table == "itemizer status") & (nat.group == "itemizes")].first_dollar_federal_mean.iloc[0] - FED) < 1e-3,
  "share units exclude AGI<=0": a.share_units_m == round(float(w[agi > 0].sum()) / 1e6, 6) and a.share_units_m < round(float(w.sum()) / 1e6, 6),
  "state table present": len(st[st.table.isin(["all", "itemizer status"])]) == 3 and st.placed_in.iloc[0] == "TX",
  "last_dollar_state_gift_weighted == 0.05": abs(a.last_dollar_state_gift_weighted - ST) < 1e-3,
  "last_dollar_local_gift_weighted == 0.01": abs(a.last_dollar_local_gift_weighted - LOC) < 1e-3,
  "last_dollar_federal_gift_weighted == 0.22 x itemizers' gift share": abs(
      a.last_dollar_federal_gift_weighted - FED * (w * gift * item).sum() / (w * gift).sum()) < 1e-3,
  "last_dollar_total_gift_weighted sums its parts": abs(
      a.last_dollar_total_gift_weighted - a.last_dollar_federal_gift_weighted - a.last_dollar_state_local_gift_weighted) < 2e-4,
  "giver records count givers": a.giver_records == int((gift > 0).sum()),
  "gift totals keep six decimals": abs(a.gifts_b - float((w.astype(float) * gift.astype(np.float32).astype(float)).sum()) / 1e9) < 1e-6,
  "fine agi bands cover every unit": (
      nat[(nat.config == "actual-2026-core") & (nat.table == "fine agi band")].records.sum() == n
      and st[st.table == "fine agi band"].records.sum() == n),
  "state fine-band state rate == 0.05 where units give": (
      (st[(st.table == "fine agi band") & (st.giver_records > 0)].last_dollar_state_gift_weighted - ST).abs().max() < 1e-3),
  "state itemizer share at zero giving": abs(st[st.table == "all"].itemizes_at_zero_share.iloc[0] - wi0) < 2e-6 and abs(wi0 - wi) > 0.05,
  "national itemizer share at zero giving": abs(a.itemizes_at_zero_share - wi0) < 2e-6,
  "itemizer share blank without zero-giving runs": len(obs_only) == 1 and pd.isna(obs_only.itemizes_at_zero_share.iloc[0]),
  "itemizer share blank without a described zero scenario": len(d170) == 1 and ("itemizes_at_zero_share" not in dec or pd.isna(d170.itemizes_at_zero_share.iloc[0])),
  "decomposition has first-dollar measures": len(d170) == 1 and "first_dollar_state_mean" in dec and abs(d170.first_dollar_state_mean.iloc[0] - ST) < 1e-3,
  "decomposition has last-dollar measures": len(d170) == 1 and "last_dollar_total_mean" in dec and abs(d170.last_dollar_total_mean.iloc[0] - (ST + LOC + FED * wi)) < 2e-3,
}
for k, v in checks.items(): print("PASS" if v else "FAIL", k)
shutil.rmtree(root); shutil.rmtree(out)
sys.exit(0 if all(checks.values()) else 1)
