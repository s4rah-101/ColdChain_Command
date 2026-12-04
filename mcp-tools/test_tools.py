"""Checks every coldchain-tools tool against docs/scenarios.md.

Run:  .venv\\Scripts\\python.exe -m unittest mcp-tools/test_tools.py -v
Uses a fresh temporary database; data/coldchain.db is not touched.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "data" / "generators"))

TMP = tempfile.TemporaryDirectory()
os.environ["DATABASE_PATH"] = str(Path(TMP.name) / "test.db")
os.environ["MCP_TOOLS_TOKEN"] = ""

import generate  # noqa: E402

sys.path.insert(0, str(HERE))
import server as t  # noqa: E402


def setUpModule():
    generate.write(Path(os.environ["DATABASE_PATH"]))


def tearDownModule():
    TMP.cleanup()


class ReadTools(unittest.TestCase):
    def test_shipment(self):
        s = t.get_shipment("DAI-042")
        self.assertEqual(s["vehicle_id"], "TRK-17")
        self.assertEqual(s["skus"], ["MILK-TONED-500", "CURD-400"])
        self.assertEqual(t.get_shipment("NOPE")["error"], "SHIPMENT_NOT_FOUND")

    def test_readings_summary_is_compact(self):
        r = t.get_temperature_readings("DAI-042")
        p = r["sensors"]["primary"]
        self.assertEqual(p["raw_count"], 52)
        self.assertEqual(p["max_c"], 9.5)
        self.assertEqual(p["minutes_above_6"], 80)
        self.assertLessEqual(len(p["timeline_15min"]), 20)
        raw = t.get_temperature_readings("DAI-042", summary=False)["sensors"]
        self.assertEqual(len(raw["primary"]), 52)

    def test_gps_down_for_dai_042(self):
        g = t.get_gps_location("DAI-042")
        self.assertEqual(g["error"], "SERVICE_UNAVAILABLE")
        self.assertEqual(g["last_fix"]["km_done"], 104.0)

    def test_gps_ok_for_dai_017(self):
        g = t.get_gps_location("DAI-017")
        self.assertEqual(g["km_remaining"], 18.0)
        self.assertEqual(g["route_confidence"], "HIGH")

    def test_driver_fallback(self):
        d = t.get_driver_status("DAI-042")
        self.assertEqual(d["km_marker"], 112.0)
        self.assertEqual(d["km_remaining_est"], 58.0)
        self.assertEqual(d["route_confidence_if_used_for_location"], "LOW")
        self.assertIn("E4", d["reefer_status"])

    def test_hubs_only_hub_b_suitable(self):
        h = t.find_storage_hubs("DAI-042")
        self.assertEqual(h["position"]["source"], "driver_report")
        by_id = {x["hub_id"]: x for x in h["hubs"]}
        self.assertTrue(by_id["HUB-B"]["suitable"])
        self.assertEqual(by_id["HUB-B"]["distance_km"], 18.0)
        self.assertEqual(by_id["HUB-B"]["eta_min"], 24)
        self.assertFalse(by_id["HUB-C"]["suitable"])
        self.assertEqual(by_id["HUB-C"]["direction"], "behind")
        self.assertFalse(by_id["HUB-A"]["suitable"])
        self.assertEqual([x["hub_id"] for x in h["hubs"] if x["suitable"]], ["HUB-B"])

    def test_policy_found_and_missing(self):
        p = t.get_policy(category="chilled_dairy")
        self.assertEqual(p["policy_id"], "POL-DAIRY-01")
        self.assertTrue(p["synthetic"])
        self.assertEqual(t.get_policy(sku="CURD-400")["policy_id"], "POL-DAIRY-01")
        self.assertEqual(t.get_policy(category="dairy_beverage", sku="YOG-DRINK-200")["error"], "NOT_FOUND")

    def test_carrier_history(self):
        h = t.get_carrier_history("CAR-FL", vehicle_id="TRK-17")
        self.assertEqual(h["reefer_faults_60d"], 3)
        self.assertEqual(h["avg_delay_min"], 35)
        c = t.get_carrier_history("CAR-CW", sensor_id="SEN-P-058")
        self.assertEqual(c["sensor_faults_on_record"], 2)


class SandboxRun(unittest.TestCase):
    """Do what the agent does: write script + input to a folder and run the command."""

    def run_sandbox(self, shipment_id):
        prep = t.prepare_risk_calculation(shipment_id)
        with tempfile.TemporaryDirectory() as box:
            Path(box, prep["script_filename"]).write_text(prep["script"], encoding="utf-8")
            Path(box, prep["input_filename"]).write_text(json.dumps(prep["input"]), encoding="utf-8")
            out = subprocess.run([sys.executable, prep["script_filename"], prep["input_filename"]],
                                 cwd=box, capture_output=True, text=True, check=True,
                                 env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return json.loads(out.stdout)

    def test_all_scenarios(self):
        self.assertEqual(self.run_sandbox("DAI-042")["recommendation"], "move_to_cold_storage_now")
        self.assertEqual(self.run_sandbox("DAI-017")["recommendation"], "continue")
        self.assertEqual(self.run_sandbox("DAI-058")["recommendation"], "hold_and_inspect")
        self.assertEqual(self.run_sandbox("DAI-031")["recommendation"], "escalate_decision_pending")


class ActionTools(unittest.TestCase):
    def test_reroute_changes_status_and_audits(self):
        r = t.create_reroute_order("DAI-042", "HUB-B", "HIGH now, CRITICAL if continued")
        self.assertEqual(r["status"], "executed")
        self.assertTrue(r["mock"])
        self.assertEqual(t.get_shipment("DAI-042")["status"], "rerouted")
        with t.connect() as con:
            row = con.execute("SELECT * FROM audit_log WHERE tool='create_reroute_order'").fetchone()
        self.assertEqual(row["approved_by"], "quality_manager")
        self.assertEqual(t.create_reroute_order("DAI-042", "HUB-X", "x")["error"], "HUB_NOT_FOUND")

    def test_notify_and_report(self):
        n = t.notify_stakeholders("DAI-058", ["QA team, Puri DC"], "Hold and probe-inspect on arrival.")
        self.assertEqual(n["status"], "executed")
        rep = t.save_incident_report("DAI-031", "# Report", "UNKNOWN", "decision_pending")
        self.assertTrue(rep["saved"])
        self.assertEqual(t.get_shipment("DAI-031")["status"], "decision_pending")
        again = t.save_incident_report("DAI-031", "# Report v2", "UNKNOWN", "decision_pending", "resolved")
        self.assertEqual(again["incident_id"], rep["incident_id"])


class ServerRegistration(unittest.TestCase):
    def test_all_tools_registered_with_annotations(self):
        import asyncio
        tools = {x.name: x for x in asyncio.run(t.mcp.list_tools())}
        manifest = json.loads((ROOT / "agent/manifests/coldchain-command.json").read_text(encoding="utf-8"))
        gated = manifest["manifest"]["mcp_servers"][0]["require_approval_for_tools"]
        for name in gated:
            self.assertIn(name, tools, f"approval-gated tool {name} missing from server")
            self.assertTrue(tools[name].annotations.destructiveHint)
        self.assertTrue(tools["get_shipment"].annotations.readOnlyHint)
        self.assertEqual(len(tools), 15)


if __name__ == "__main__":
    unittest.main()
