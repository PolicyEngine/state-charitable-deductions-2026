"""Mutate copies of aggregate runner files. Run with python -I microcosm/test_verify_parts.py."""

import csv
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from verify_parts import verify  # noqa: E402

VERSION = "2.229.6"
PARTS = HERE / "results" / VERSION / "parts"
OLD = HERE / "results" / "2.191.0"


class VerifyParts(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.folder = shutil.copytree(PARTS, Path(tmp) / "parts")

    def reject(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            verify(VERSION, self.folder)

    def test_publication(self):
        verify(VERSION, self.folder)

    def test_stale_minnesota(self):
        with (OLD / "states-population-constant.csv").open() as source:
            rows = [line for line in source if line.startswith(("placed_in,", "MN,"))]
        self.assertEqual(len(rows), 19)
        (self.folder / "state-MN.csv").write_text("".join(rows))
        self.reject("state-MN.csv.*sha256")

    def test_stale_next_dollar(self):
        shutil.copyfile(OLD / "next-dollar-check.csv", self.folder / "next-dollar-check.csv")
        self.reject("next-dollar-check.csv.*average_drop_one_cents")

    def edit_rows(self, filename, change):
        path = self.folder / filename
        with path.open() as f:
            rows = list(csv.reader(f))
        change(rows)
        with path.open("w", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)

    def test_missing_state_actual(self):
        def drop_states(rows):
            rows[:] = [row for row in rows if row[2] != "state (actual)"]
            self.assertEqual(len(rows), 51)  # header and 50 other rows

        self.edit_rows("actual-2025.csv", drop_states)
        self.reject("actual-2025.csv.*groups")

    def test_duplicate_income_band(self):
        def duplicate(rows):
            rows[-1][3] = rows[-2][3]

        self.edit_rows("actual-2025.csv", duplicate)
        self.reject("actual-2025.csv.*groups")

    def test_wrong_year(self):
        def change_year(rows):
            rows[1][1] = "2026"

        self.edit_rows("actual-2025.csv", change_year)
        self.reject("actual-2025.csv.*year")

    def test_wrong_state_columns(self):
        self.edit_rows("state-MN.csv", lambda rows: rows[0].pop())
        self.reject("state-MN.csv.*columns")

    def test_missing_decomposition_group(self):
        self.edit_rows("decomp-no_68.csv", lambda rows: rows.pop())
        self.reject("decomp-no_68.csv.*groups")

    def test_shared_inputs_and_baseline(self):
        path = self.folder / "state-MN.json"
        for key in ("inputs-2026/cash", "actual-2026-core/observed/weight"):
            with self.subTest(key=key):
                note = json.loads((PARTS / path.name).read_text())
                note["sha256"][key] = "0" * 64
                path.write_text(json.dumps(note))
                self.reject(f"state-MN.*{key}")

    def test_versions_and_scenario_parameters(self):
        path = self.folder / "state-MN.json"
        for key, value in (("pandas", "other"), ("numpy", "other"), ("share", 0.03), ("bump", 50)):
            with self.subTest(key=key):
                note = json.loads((PARTS / path.name).read_text())
                note[key] = value
                path.write_text(json.dumps(note))
                self.reject(f"state-MN.*{key}")

    def test_extra_file(self):
        (self.folder / "unexpected.csv").touch()
        self.reject("unexpected.csv")

    def test_missing_file(self):
        (self.folder / "state-MN.json").unlink()
        self.reject("state-MN.json")


if __name__ == "__main__":
    unittest.main(verbosity=2)
