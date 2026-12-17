"""Check the facts builder on temporary copies of the published tables."""

from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import post_facts  # noqa: E402

VERSION = "2.229.6"


class PostFacts(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        res = root / "microcosm" / "results" / VERSION
        res.mkdir(parents=True)
        for source in (ROOT / "microcosm" / "results" / VERSION).glob("*.csv"):
            shutil.copyfile(source, res / source.name)
        results = root / "results"
        results.mkdir()
        for name in ("law-labels-2026.csv", f"states-{VERSION}.csv", f"sweep-{VERSION}.csv"):
            shutil.copyfile(ROOT / "results" / name, results / name)
        self.enterContext(patch.multiple(post_facts, ROOT=root, RES=res, VERSION=VERSION))
        self.lead = res / "lead-check.csv"
        self.next_dollar = res / "next-dollar-check.csv"
        self.sweep = results / f"sweep-{VERSION}.csv"
        self.output = results / f"post-facts-{VERSION}.json"

    def reject(self, path, rows, reason):
        rows.to_csv(path, index=False)
        with self.assertRaisesRegex(ValueError, reason):
            post_facts.main()
        self.assertFalse(self.output.exists())

    def test_committed_inputs(self):
        post_facts.main()
        self.assertEqual(self.output.read_bytes(), (ROOT / "results" / self.output.name).read_bytes())

    def test_missing_lead(self):
        self.reject(self.lead, pd.read_csv(self.lead).iloc[:0], "lead-check.*exactly one")

    def test_conflicting_leads(self):
        lead = pd.read_csv(self.lead)
        self.reject(self.lead, pd.concat([lead, lead.assign(gap_cents=42)]), "lead-check.*exactly one")

    def test_missing_band(self):
        rows = pd.read_csv(self.next_dollar)
        self.reject(self.next_dollar, rows[rows.band != "$75-100k"], "next-dollar-check.*75-100k")

    def test_repeated_band(self):
        rows = pd.read_csv(self.next_dollar)
        self.reject(self.next_dollar, pd.concat([rows, rows.head(1)]), "next-dollar-check.*under")

    def test_repeated_band_masks_missing_band(self):
        rows = pd.read_csv(self.next_dollar)
        rows.loc[rows.band == "$75-100k", "band"] = "under $0"
        self.reject(self.next_dollar, rows, "next-dollar-check.*75-100k.*under")

    def test_extra_band(self):
        rows = pd.read_csv(self.next_dollar)
        extra = rows.head(1).assign(band="extra")
        self.reject(self.next_dollar, pd.concat([rows, extra]), "next-dollar-check.*extra")

    def test_duplicate_sweep_key_outside_example(self):
        rows = pd.read_csv(self.sweep)
        other = rows[rows.archetype == "std_joint_150k"].head(1)
        self.reject(self.sweep, pd.concat([rows, other]), "sweep.*duplicate.*std_joint_150k")

    def test_conflicting_sweep_key(self):
        rows = pd.read_csv(self.sweep)
        conflict = rows.head(1).assign(income_tax=42)
        self.reject(self.sweep, pd.concat([rows, conflict]), "sweep.*duplicate.*std_single_75k")

    def test_conflicting_sweep_versions(self):
        rows = pd.read_csv(self.sweep)
        rows.loc[0, "policyengine_us"] = "2.191.0"
        self.reject(self.sweep, rows, "sweep.*version")

    def test_conflicting_federal_savings(self):
        rows = pd.read_csv(self.sweep)
        rows.loc[0, "income_tax"] += 10
        self.reject(self.sweep, rows, "sweep.*federal savings")


if __name__ == "__main__":
    unittest.main(verbosity=2)
