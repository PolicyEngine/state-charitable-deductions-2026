"""Verify the archived runner files and reproduce the five tables without touching the cache.

Run: python -I microcosm/verify_parts.py 2.229.6 microcosm/results/2.229.6/parts
The manifest and published tables always come from this checkout, never from the supplied folder.
"""

import argparse
import csv
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aggregate  # noqa: E402
import compare_parts  # noqa: E402
import grid  # noqa: E402
from grid_part import CORE, PARTS  # noqa: E402

ARCHIVE = [*PARTS, "alone-state-OR"]  # the isolation check contributes no rows to the tables
NEXT = "next-dollar-check.csv"
STATUS = ["itemizes", "standard deduction"]
MEASURES = [
    "table", "group", "records", "tax_units_m", "itemizes_at_zero_share",
    *(f"{step}_dollar_{tax}_{metric}" for step in ("first", "last")
      for tax in aggregate.TAXES for metric in ("mean", "share_positive")),
    "share_units_m", "share_gifts_b",
    *(f"share_{tax}_{metric}" for tax in aggregate.TAXES for metric in ("gift_weighted", "unit_mean")),
    "givers_m", "gifts_b",
    *(name for tax in aggregate.TAXES for name in (f"saved_{tax}_b", f"average_{tax}")),
    "giver_records",
    *(f"last_dollar_{tax}_gift_weighted" for tax in aggregate.TAXES),
]


def layout(part):
    """Expected identity columns and every group in each table, in publication order."""
    groups = {"all": ["all"]}
    if part in aggregate.NATIONAL:
        identity = {"config": part, "year": str(aggregate.NATIONAL[part])}
        groups["agi band"] = aggregate.AGI_LABELS
        groups["itemizer status"] = STATUS
        groups["filing status"] = sorted(grid.FILERS)
        groups["state (actual)"] = sorted(grid.STATE_FIPS)
        groups["itemizer status / agi band"] = [
            f"{status} / {band}" for status in STATUS for band in aggregate.AGI_LABELS
        ]
        groups["fine agi band"] = aggregate.FINE_LABELS
    elif part.startswith("decomp-"):
        identity = {"reform": part.removeprefix("decomp-")}
        groups["itemizer status (2026 law)"] = STATUS
        groups["agi band"] = aggregate.AGI_LABELS
    else:
        identity = {"placed_in": part.removeprefix("alone-").removeprefix("state-")}
        groups["itemizer status"] = STATUS
        groups["fine agi band"] = aggregate.FINE_LABELS
    return identity, [(table, group) for table, labels in groups.items() for group in labels]


def check_rows(path):
    identity, expected = layout(path.stem)
    with path.open(newline="") as f:
        rows = csv.DictReader(f, strict=True)
        if rows.fieldnames != [*identity, *MEASURES]:
            raise ValueError(f"{path.name}: wrong columns")
        keys = []
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f"{path.name}:{rows.line_num}: wrong number of columns")
            for key, value in identity.items():
                if row[key] != value:
                    raise ValueError(f"{path.name}:{rows.line_num}: expected {key}={value}")
            keys.append((row["table"], row["group"]))
        if keys != expected:
            raise ValueError(f"{path.name}: missing, repeated, unexpected or out-of-order groups")


def check_notes(version, notes):
    common = ("python", "policyengine-core", "numpy", "pandas", "bump", "share")
    shared = {}
    for part, note in notes.items():
        want = {"part": part, "policyengine-us": version, "dataset_sha256": grid.DATASET_SHA256}
        for key, value in want.items():
            if note.get(key) != value:
                raise ValueError(f"{part}: expected {key}={value}")
        for key in common:
            if key not in note or note[key] != notes[CORE][key]:
                raise ValueError(f"{part}: missing {key} or differs from {CORE}")
        for key, digest in note["sha256"].items():
            if key.startswith(("inputs-2026/", f"{CORE}/observed/")):
                if shared.setdefault(key, digest) != digest:
                    raise ValueError(f"{part}: different digest for {key}")


def check_next_dollar(path, reference):
    """Use compare_parts' limits in dollars per dollar. These diagnostics store rates in cents."""
    ref, run = (pd.read_csv(p) for p in (reference, path))
    keys = ["band", "records", "giver_records"]
    if not ref.columns.equals(run.columns) or not ref[keys].equals(run[keys]):
        raise ValueError(f"{NEXT}: columns, bands or counts differ from the Mac")
    for column in ref.columns.drop(keys):
        diff = (run[column] - ref[column]).abs()
        if column == "givers_share":
            metric = "itemizes_at_zero_share"  # share of tax units, in fractions
        else:
            diff = diff / 100
            metric = "average_federal_state" if column.startswith("average_") else "last_dollar_federal_state_mean"
        within = diff <= compare_parts.limit(metric, ref) + 1e-12
        if not within.all():
            raise ValueError(f"{NEXT}: {column} exceeds Mac limit in {list(ref.band[~within])}")


def check_manifest(path, folder, notes):
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f, strict=True))
    names = {row["file"] for row in rows}
    if len(names) != len(rows) or names != {p.name for p in folder.iterdir()}:
        raise ValueError(f"{path.name}: duplicate files or file list differs from archive")
    for row in rows:
        file = folder / row["file"]
        if hashlib.sha256(file.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"{file.name}: sha256 differs from {path.name}")
        source = CORE if file.name == NEXT else file.stem
        if not row["run"] or row["run"] != notes[source]["run"]:
            raise ValueError(f"{file.name}: run URL differs from {source}.json")


def reproduce(version, folder, results):
    tables, provenance = aggregate.collect(folder, PARTS, version, grid.DATASET_SHA256)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        for name, table in tables.items():
            table.to_csv(out / f"{name}.csv", index=False)
        provenance.to_csv(out / "provenance.csv", index=False)
        shutil.copyfile(folder / NEXT, out / NEXT)
        for name in ("national.csv", "decomposition-2026.csv", "states-population-constant.csv",
                     "provenance.csv", NEXT):
            if (out / name).read_bytes() != (results / name).read_bytes():
                raise ValueError(f"{name}: collected bytes differ from the published table")


def verify(version, folder):
    results = HERE / "results" / version
    expected = {f"{part}.{ext}" for part in ARCHIVE for ext in ("csv", "json")} | {NEXT}
    actual = {p.name for p in folder.iterdir()}
    if actual != expected:
        raise ValueError(f"missing or unexpected files: {sorted(actual ^ expected)}")
    notes = {}
    for part in ARCHIVE:
        check_rows(folder / f"{part}.csv")
        notes[part] = json.loads((folder / f"{part}.json").read_text())
    check_notes(version, notes)
    check_next_dollar(folder / NEXT, HERE / "runner-check" / version / "mac" / NEXT)
    check_manifest(results / "parts-sha256.csv", folder, notes)
    reproduce(version, folder, results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        verify(args.version, args.folder)
    except (AssertionError, KeyError, ValueError, OSError, csv.Error) as error:
        sys.exit(f"Verification failed: {error}")
    print(f"Verified {len(PARTS)} parts, Oregon isolation files and {NEXT} against the manifest.")
    print("Shared inputs, baseline, versions and scenario parameters agree. Next-dollar rows meet Mac limits.")
    print("Reproduced all five published tables byte for byte.")
