"""Run one part of the grid on a machine of its own and keep only its totals.

.github/workflows/grid.yml runs this on GitHub's runners, one runner to a part. The parts cover all
54 configurations of grid.py:
  actual-2026-core, actual-2025   households in their own states under each year's law
  decomp-no_170p, decomp-no_floor, decomp-no_68, decomp-no_all
                                  actual-2026-decomp, one change undone to a part
  state-XX                        every household placed in the state
  alone-state-XX                  state-XX again, each scenario in a process of its own. compare_parts.py
                                  checks that sharing a process changes no value; no table uses it
Each computes its scenarios in microcosm/cache/ (git-ignored), along with the 2026 national scenario
it takes AGI, filing status and the giving inputs from, then writes to the output folder:
  <part>.csv   the part's rows of national.csv, decomposition-2026.csv or states-population-constant.csv
  <part>.json  the versions, commit, machine, peak memory, and a sha256 of every column computed, so
               two machines can be compared without moving any tax unit's values between them; for the
               national parts, the unrounded chart values by income band
  next-dollar-check.csv, from actual-2026-core
No record-level output leaves the cache. aggregate.py --parts-from joins the parts.

Run: python -I microcosm/grid_part.py <part> <output folder>
     python -I microcosm/grid_part.py <part> <output folder> --from-cache
The second form computes nothing: it writes the same files from a cache that is already complete.
"""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import grid  # noqa: E402

CORE = "actual-2026-core"
PARTS = [CORE, "actual-2025", *(f"decomp-{r}" for r in grid.REFORMS), *(f"state-{s}" for s in sorted(grid.STATE_FIPS))]
# What turns the Microcosm file into a part's rows.
CODE = [f"microcosm/{name}.py" for name in ("grid", "aggregate", "grid_part", "next_dollar_check", "check_chart_values")]


def scenarios(part):
    """[(configuration, scenario)] for a part, after the national scenario it leans on, if any."""
    part = part.removeprefix("alone-")
    if part.startswith("decomp-"):
        config, reform = "actual-2026-decomp", part.removeprefix("decomp-")
        own = [(config, name) for name, _, _, _, r in grid.scenarios(config) if r == reform]
    else:
        own = [(part, s[0]) for s in grid.scenarios(part)]
    return own if part.startswith("actual-") else [(CORE, "observed"), *own]


def file_of(config, name):
    return grid.CACHE / config / f"{name}.pkl.gz"


def timed(*args):
    """Run grid.py in a process of its own; its seconds and the peak memory of it and its children."""
    t = time.time()
    p = subprocess.Popen([sys.executable, "-I", str(HERE / "grid.py"), *args], cwd=ROOT)
    _, status, usage = os.wait4(p.pid, 0)
    p.returncode = os.waitstatus_to_exitcode(status)
    if p.returncode != 0:
        raise SystemExit(f"grid.py {' '.join(args)} exited {p.returncode}")
    per_gib = 2**30 if sys.platform == "darwin" else 2**20  # macOS counts bytes, Linux KiB
    return {"seconds": round(time.time() - t), "peak_rss_gib": round(usage.ru_maxrss / per_gib, 2)}


def compute(part):
    """Run what the part needs and the cache lacks. States share one process; national scenarios don't."""
    grid.check_dataset()
    steps = {}
    for config, name in scenarios(part):
        if file_of(config, name).exists():
            continue
        file_of(config, name).parent.mkdir(parents=True, exist_ok=True)
        if part.startswith("state-") and config == part:
            steps[config] = timed(config)
        else:
            steps[f"{config}/{name}"] = timed(config, name)
    return steps


def digest(values):
    a = np.asarray(values)
    raw = a.tobytes() if a.dtype.kind in "biuf" else "\n".join(a.astype(str)).encode()
    return hashlib.sha256(raw).hexdigest()


def digests(part):
    """{configuration/scenario/column: sha256} for every column behind a part, its giving inputs first."""
    year = 2025 if part == "actual-2025" else 2026
    out = {f"inputs-{year}/{k}": digest(v) for k, v in np.load(grid.CACHE / f"inputs-{year}.npz").items()}
    for config, name in scenarios(part):
        df = pd.read_pickle(file_of(config, name), compression="gzip")
        out.update({f"{config}/{name}/{c}": digest(df[c]) for c in df.columns})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=[*PARTS, *(f"alone-{p}" for p in PARTS if p.startswith("state-"))])
    ap.add_argument("out", type=Path)
    ap.add_argument("--from-cache", action="store_true")
    a = ap.parse_args()
    steps = {} if a.from_cache else compute(a.part)
    missing = [f"{c}/{n}" for c, n in scenarios(a.part) if not file_of(c, n).exists()]
    assert not missing, f"{a.part}: no file for {missing}"

    sys.argv = [sys.argv[0], grid.PE_US]  # the three modules below read their version from argv
    import aggregate
    import check_chart_values
    import next_dollar_check
    rows = aggregate.part_rows(a.part.removeprefix("alone-"))
    assert rows, f"no rows for {a.part}"
    a.out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(a.out / f"{a.part}.csv", index=False)
    if a.part == CORE:
        pd.DataFrame(next_dollar_check.check_rows()).to_csv(a.out / "next-dollar-check.csv", index=False)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    note = {
        "part": a.part, **grid.provenance(), "bump": grid.BUMP, "share": grid.SHARE,
        "finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": commit, "run": os.environ.get("RUN_URL", ""),
        "code": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in CODE},
        "python": platform.python_version(), "platform": f"{platform.system()} {platform.machine()}",
        "numpy": np.__version__, "pandas": pd.__version__, "steps": steps,
        "peak_rss_gib": max([s["peak_rss_gib"] for s in steps.values()], default=None),
        "sha256": digests(a.part),
    }
    if a.part.startswith("actual-"):
        note["bands"] = check_chart_values.bands(a.part)
    (a.out / f"{a.part}.json").write_text(json.dumps(note, indent=1) + "\n")
    print(f"{a.part}: {len(rows)} rows; peak memory {note['peak_rss_gib']} GiB")


if __name__ == "__main__":
    main()
