"""Run one state placement on a machine of its own and keep only its totals.

.github/workflows/state-placements.yml runs this once per state on GitHub's runners. It computes
  actual-2026-core/observed  households in their own states, for AGI, filing status and the giving
                             inputs every placement uses
  state-XX                   the five scenarios with every household placed in the state
in microcosm/cache/ (git-ignored), then writes two files to the output folder:
  XX.csv   the state's rows of states-population-constant.csv, from aggregate.py
  XX.json  the versions, commit, machine, peak memory, and a sha256 of every column computed, so two
           machines can be compared without moving any tax unit's values between them
No record-level output leaves the cache.

Run: python -I microcosm/state_run.py XX <output folder>
     python -I microcosm/state_run.py XX <output folder> --from-cache
The second form computes nothing: it writes the same two files from a cache that is already complete.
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

# What turns the Microcosm file into a state's rows.
CODE = ["microcosm/grid.py", "microcosm/aggregate.py", "microcosm/state_run.py"]


def timed(*args):
    """Run a script in a process of its own; its seconds and the peak memory of it and its children."""
    t = time.time()
    p = subprocess.Popen([sys.executable, "-I", *map(str, args)], cwd=ROOT)
    _, status, usage = os.wait4(p.pid, 0)
    p.returncode = os.waitstatus_to_exitcode(status)
    if p.returncode != 0:
        raise SystemExit(f"{' '.join(map(str, args))} exited {p.returncode}")
    per_gib = 2**30 if sys.platform == "darwin" else 2**20  # macOS counts bytes, Linux KiB
    return {"seconds": round(time.time() - t), "peak_rss_gib": round(usage.ru_maxrss / per_gib, 2)}


def digest(values):
    a = np.asarray(values)
    raw = a.tobytes() if a.dtype.kind in "biuf" else "\n".join(a.astype(str)).encode()
    return hashlib.sha256(raw).hexdigest()


def digests(config):
    """{file/column: sha256} for a state's scenarios and the national scenario and inputs behind them."""
    out = {f"inputs-2026/{k}": digest(v) for k, v in np.load(grid.CACHE / "inputs-2026.npz").items()}
    files = [("actual-2026-core", "observed")] + [(config, s[0]) for s in grid.scenarios(config)]
    for folder, name in files:
        df = pd.read_pickle(grid.CACHE / folder / f"{name}.pkl.gz", compression="gzip")
        out.update({f"{folder}/{name}/{c}": digest(df[c]) for c in df.columns})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("state", choices=sorted(grid.STATE_FIPS))
    ap.add_argument("out", type=Path)
    ap.add_argument("--from-cache", action="store_true")
    a = ap.parse_args()
    config = f"state-{a.state}"
    steps = {}
    if not a.from_cache:
        if not (grid.CACHE / "actual-2026-core" / "observed.pkl.gz").exists():
            steps["actual-2026-core/observed"] = timed(HERE / "grid.py", "actual-2026-core", "--next")
        steps[config] = timed(HERE / "grid.py", config)

    sys.argv = [sys.argv[0], grid.PE_US]  # aggregate.py reads its version from argv
    import aggregate
    rows = aggregate.state_rows(config)
    assert rows, f"no complete cache for {config}"
    a.out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(a.out / f"{a.state}.csv", index=False)
    note = json.loads((grid.CACHE / config / "meta.json").read_text())
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    note.update({
        "commit": commit, "run": os.environ.get("RUN_URL", ""),
        "code": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in CODE},
        "python": platform.python_version(), "platform": f"{platform.system()} {platform.machine()}",
        "numpy": np.__version__, "pandas": pd.__version__, "steps": steps,
        "peak_rss_gib": max([s["peak_rss_gib"] for s in steps.values()], default=None),
        "sha256": digests(config),
    })
    (a.out / f"{a.state}.json").write_text(json.dumps(note, indent=1) + "\n")
    print(f"{config}: {len(rows)} rows; peak memory {note['peak_rss_gib']} GiB")


if __name__ == "__main__":
    main()
