"""Gün 4 testleri (küçük eklemeler):  python -m unittest tests.test_day4 -v"""
import os
import tempfile
import time
import unittest

from app import create_app
import db
from bridge import MqttBridge


class Day4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = {"DB_PATH": os.path.join(self.tmp.name, "t.db"), "IMAGE_DIR": os.path.join(self.tmp.name, "img"),
                    "ENABLE_BRIDGE": False, "ENABLE_ANALYSIS": False, "REQUIRE_CONTROL_SESSION": False,
                    "DEMO_MODE": False, "API_TOKEN": "", "BRIDGE_LOCK_PORT": 47290}
        self.app = create_app(self.cfg)
        self.c = self.app.test_client()

    def tearDown(self):
        db.DbWriter.close_all()
        self.tmp.cleanup()

    def test_time_endpoint(self):
        j = self.c.get("/api/time").get_json()
        self.assertLess(abs(j["epoch_ms"] - time.time() * 1000), 2000)
        self.assertTrue(j["utc"].endswith("Z"))

    def test_command_list_newest_first_and_limit(self):
        for i in range(3):
            self.c.post("/api/commands", json={"action": "stop", "command_id": f"c{i}"})
            time.sleep(0.002)
        j = self.c.get("/api/commands?limit=2").get_json()["commands"]
        self.assertEqual([x["command_id"] for x in j], ["c2", "c1"])
        self.assertEqual(self.c.get("/api/commands?limit=abc").status_code, 400)

    def test_history_has_all_sections_and_plant_filter(self):
        h = self.c.get("/api/history?plant_id=plant01").get_json()
        self.assertEqual(set(h), {"demo", "telemetry", "images", "events", "commands"})

    def test_bridge_without_paho_reports_error_not_crash(self):
        b = MqttBridge(self.app.config)

        def broken():
            raise ImportError("No module named 'paho'")
        self.assertFalse(b.start(client_factory=broken))
        st = b.status()
        self.assertEqual(st["state"], "error")
        self.assertIn("ImportError", st["error"])
        self.assertEqual(b.publish_command({"command_id": "x"}), (False, "broker_unavailable"))
        b.stop()


if __name__ == "__main__":
    unittest.main()
