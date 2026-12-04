"""Checks the risk calculator against the expected results in docs/scenarios.md.

Run:  python -m unittest sandbox/risk_calculation/test_risk.py -v
Builds a fresh test database in a temp folder, so data/coldchain.db is untouched.
"""

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "data" / "generators"))

import generate  # noqa: E402
import risk  # noqa: E402


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = str(Path(cls.tmp.name) / "test.db")
        generate.write(Path(cls.db))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_for(self, shipment_id):
        return risk.assess(risk.load_from_db(shipment_id, self.db))

    def test_A_DAI_042_high_now_critical_if_continues(self):
        r = self.run_for("DAI-042")
        self.assertFalse(r["sensor_conflict"])
        self.assertEqual(r["risk_level"], "HIGH")
        self.assertAlmostEqual(r["degree_minutes"], 229.5, delta=1)
        self.assertEqual(r["peak_c"], 9.5)
        self.assertEqual(r["minutes_above"], 80)
        self.assertEqual(r["projection"]["minutes_remaining"], 77)
        self.assertEqual(r["projection"]["projected_risk_level"], "CRITICAL")
        self.assertEqual(r["recommendation"], "move_to_cold_storage_now")

    def test_B_DAI_017_low_continue(self):
        r = self.run_for("DAI-017")
        self.assertEqual(r["risk_level"], "LOW")
        self.assertEqual(r["degree_minutes"], 7.0)
        self.assertEqual(r["projection"]["projected_risk_level"], "LOW")
        self.assertEqual(r["recommendation"], "continue")

    def test_C_DAI_058_sensor_conflict_hold(self):
        r = self.run_for("DAI-058")
        self.assertTrue(r["sensor_conflict"])
        self.assertEqual(r["sensor_disagreement_minutes"], 55)
        self.assertEqual(r["risk_level"], "UNKNOWN")
        self.assertEqual(r["recommendation"], "hold_and_inspect")

    def test_D_DAI_031_policy_missing_escalate(self):
        r = self.run_for("DAI-031")
        self.assertEqual(r["risk_level"], "UNKNOWN")
        self.assertEqual(r["recommendation"], "escalate_decision_pending")
        self.assertIn("POLICY_MISSING", r["reason"])

    def test_same_input_same_output(self):
        data = risk.load_from_db("DAI-042", self.db)
        self.assertEqual(risk.assess(data), risk.assess(data))


if __name__ == "__main__":
    unittest.main()
