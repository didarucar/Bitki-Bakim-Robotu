"""Gün 1 testleri:  python -m unittest tests.test_day1 -v"""
import os
import sqlite3
import tempfile
import unittest

from app import create_app
import db


class Day1Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({"DB_PATH": os.path.join(self.tmp.name, "t.db"), "IMAGE_DIR": os.path.join(self.tmp.name, "img"), "DEMO_MODE": True, "ENABLE_BRIDGE": False, "ENABLE_ANALYSIS": False, "REQUIRE_CONTROL_SESSION": False})
        self.c = self.app.test_client()

    def tearDown(self):
        db.DbWriter.close_all()
        self.tmp.cleanup()

    def test_status_demo(self):
        j = self.c.get("/api/status").get_json()
        self.assertEqual(j["server"]["state"], "ok")
        self.assertEqual(j["robot"]["state"], "demo")

    def test_telemetry_demo_flag(self):
        j = self.c.get("/api/telemetry").get_json()
        self.assertTrue(j["demo"])
        self.assertIn("temperature_c", j["values"])

    def test_real_telemetry_null_stays_null(self):
        conn = db.connect(self.app.config["DB_PATH"])
        now = db.utc_now_iso()
        conn.execute("INSERT INTO telemetry(device_id,boot_id,seq,ts_utc,received_utc,temperature_c,soil_pct)"
                     " VALUES ('robot01','b1',1,?,?,24.0,NULL)", (now, now))
        conn.commit(); conn.close()
        j = self.c.get("/api/telemetry").get_json()
        self.assertFalse(j["demo"])
        self.assertIsNone(j["values"]["soil_pct"])      # 0 DEĞİL null
        self.assertEqual(self.c.get("/api/status").get_json()["robot"]["state"], "online")

    def test_duplicate_telemetry_rejected_by_db(self):
        conn = db.connect(self.app.config["DB_PATH"])
        now = db.utc_now_iso()
        sql = "INSERT INTO telemetry(device_id,boot_id,seq,ts_utc,received_utc) VALUES ('robot01','b1',7,?,?)"
        conn.execute(sql, (now, now))
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute(sql, (now, now))
        conn.close()

    def test_command_valid_and_202(self):
        r = self.c.post("/api/commands", json={"action": "move", "direction": "forward",
                                               "speed_pct": 25, "duration_ms": 300})
        self.assertEqual(r.status_code, 202)
        cid = r.get_json()["command_id"]
        g = self.c.get(f"/api/commands/{cid}").get_json()
        self.assertIn(g["status"], ("queued", "expired"))   # ack yok -> asla 'completed' değil
        self.assertNotEqual(g["status"], "completed")

    def test_command_limits(self):
        bad = [{"action": "move", "direction": "up", "speed_pct": 10, "duration_ms": 300},
               {"action": "move", "direction": "left", "speed_pct": 99, "duration_ms": 300},
               {"action": "move", "direction": "left", "speed_pct": 10, "duration_ms": 5000},
               {"action": "fly"}, {"action": "water", "duration_ms": 999999}]
        for b in bad:
            self.assertEqual(self.c.post("/api/commands", json=b).status_code, 400, b)

    def test_duplicate_command_id(self):
        body = {"command_id": "c-x", "action": "stop"}
        self.assertEqual(self.c.post("/api/commands", json=body).status_code, 202)
        self.assertEqual(self.c.post("/api/commands", json=body).status_code, 409)

    def test_history_demo_and_image_demo(self):
        self.assertTrue(self.c.get("/api/history").get_json()["demo"])
        self.assertTrue(self.c.get("/api/images/latest").get_json()["demo"])
        self.assertEqual(self.c.post("/api/images").status_code, 415)   # Gün 3: artık gerçek; gövde yoksa 415


if __name__ == "__main__":
    unittest.main()
