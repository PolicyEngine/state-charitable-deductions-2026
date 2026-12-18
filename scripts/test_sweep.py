"""Check the 2026 household examples without loading the tax model."""

import csv
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import analyze


class HouseholdPrecision(unittest.TestCase):
    def test_sweep_preserves_fractional_cents(self):
        # The 2026 Alabama liabilities save $20.24 if rounded separately.
        keys = ["AL|std_single_75k|0", "AL|std_single_75k|1000"]
        model = Mock()
        simulation = model.Simulation.return_value
        simulation.populations = {"tax_unit": Mock(ids=keys)}
        taxes = [2964.625, 2944.375]
        simulation.calculate.return_value = taxes
        with patch.dict(sys.modules, {"policyengine_us": model, "policyengine_core.reforms": Mock()}):
            import sweep
            with patch.object(sweep, "build", return_value=({}, keys)):
                rows = sweep.run(2026, "baseline", "2.229.6")
        for column in ("state_income_tax", "income_tax", "local_income_tax"):
            self.assertEqual([row[column] for row in rows], taxes)

    def test_round_after_subtracting(self):
        version, tax, _ = analyze.load(ROOT / "results/sweep-2.229.6.csv")
        self.assertEqual(version, "2.229.6")
        with (ROOT / "results/states-2.229.6.csv").open() as stream:
            states = {row["state"]: row for row in csv.DictReader(stream)}
        for state, expected in (("AL", 20.25), ("MO", -1.55)):
            with self.subTest(state=state):
                saving = analyze.saving(tax, 2026, "baseline", state, "std_single_75k", 1000)
                self.assertEqual(round(saving, 2), expected)
                self.assertEqual(float(states[state]["save_2026_std_single_75k_1000"]), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
