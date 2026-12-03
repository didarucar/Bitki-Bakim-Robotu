"""Gün 2 testleri (broker gerekmez):  python -m unittest tests.test_day2 -v"""
import json
import os
import tempfile
import time
import unittest

from app import create_app
from bridge import MqttBridge
import db


class FakeBridge:
    """API testleri için sahte köprü: yayını kaydeder ya da bilerek başarısız olur."""
    def __init__(self, ok=True):
        self.ok, self.sent = ok, []

    def publish_command(self, cmd):
        if not self.ok:
            return False, "broker_unavailable"
        self.sent.append(cmd)
        return True, None

    def status(self):
        return {"state": "connected" if self.ok else "disconnected"}


class BridgeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dbp = os.path.join(self.tmp.name, "t.db")
        self.app = create_app({"DB_PATH": self.dbp, "IMAGE_DIR": os.path.join(self.tmp.name, "img"), "ENABLE_BRIDGE": False, "ENABLE_ANALYSIS": False, "REQUIRE_CONTROL_SESSION": False, "DEMO_MODE": False})
        self.b = MqttBridge(self.app.config)       # start() çağrılmaz: sadece handle_message test edilir

    def tearDown(self):
        db.DbWriter.close_all()
        self.tmp.cleanup()

    def q(self, sql, *a):
        c = db.connect(self.dbp)
        try:
            return c.execute(sql, a).fetchall()
        finally:
            c.close()

    def send(self, kind, obj):
        payload = obj if isinstance(obj, (bytes, str)) else json.dumps(obj)
        self.b.handle_message(f"iotprojem/robot01/{kind}", payload.encode() if isinstance(payload, str) else payload)


class TelemetryTests(BridgeBase):
    def test_valid_telemetry_saved(self):
        self.send("telemetry", {"boot_id": "b1", "seq": 1, "values": {
            "temperature_c": 24.5, "humidity_pct": 40, "soil_pct": 33.3, "light_pct": 50,
            "distance_mm": 310, "battery_v": 11.7}})
        r = self.q("SELECT * FROM telemetry")[0]
        self.assertEqual(r["temperature_c"], 24.5)
        self.assertEqual(self.q("SELECT status FROM devices")[0]["status"], "online")

    def test_sensor_error_is_null_not_zero(self):
        self.send("telemetry", {"boot_id": "b1", "seq": 1, "values": {
            "temperature_c": None, "soil_pct": "hata", "light_pct": True,
            "distance_mm": float("nan") if False else 300, "battery_v": 11.7},
            "valid": {"battery_v": False}})
        r = self.q("SELECT * FROM telemetry")[0]
        self.assertIsNone(r["temperature_c"])
        self.assertIsNone(r["soil_pct"])       # metin -> NULL
        self.assertIsNone(r["light_pct"])      # bool -> NULL
        self.assertIsNone(r["battery_v"])      # robot 'geçersiz' dedi -> NULL
        self.assertEqual(r["distance_mm"], 300)
        self.assertFalse(json.loads(r["valid_json"])["temperature_c"])

    def test_nan_becomes_null(self):
        self.b.handle_message("iotprojem/robot01/telemetry",
                              b'{"boot_id":"b","seq":2,"values":{"temperature_c":NaN,"battery_v":11.0}}')
        r = self.q("SELECT * FROM telemetry")[0]
        self.assertIsNone(r["temperature_c"])

    def test_duplicate_message_ignored(self):
        m = {"boot_id": "b1", "seq": 5, "values": {"temperature_c": 20}}
        self.send("telemetry", m)
        self.send("telemetry", m)              # QoS1 tekrarı
        self.assertEqual(len(self.q("SELECT * FROM telemetry")), 1)

    def test_garbage_does_not_crash(self):
        self.send("telemetry", "bu json değil")
        self.send("telemetry", b"\xff\xfe\xfa")
        self.send("telemetry", "[1,2,3]")
        self.b.handle_message("baska/konu/x", b"{}")
        self.assertEqual(len(self.q("SELECT * FROM telemetry")), 0)

    def test_robot_clock_fallback(self):
        self.send("telemetry", {"boot_id": "b", "seq": 1, "ts_utc": "saçma", "values": {"temperature_c": 1}})
        r = self.q("SELECT ts_utc, received_utc FROM telemetry")[0]
        self.assertEqual(r["ts_utc"], r["received_utc"])


class StatusEventAckTests(BridgeBase):
    def add_cmd(self, cid="c1", status="queued", expires_in=500):
        now = int(time.time() * 1000)
        c = db.connect(self.dbp)
        c.execute("""INSERT INTO commands(command_id,session_id,device_id,action,issued_at_ms,expires_at_ms,
                     status,created_utc,updated_utc) VALUES (?,?,?,?,?,?,?,?,?)""",
                  (cid, "s", "robot01", "stop", now, now + expires_in, status, db.utc_now_iso(), db.utc_now_iso()))
        c.commit(); c.close()

    def st(self, cid="c1"):
        return self.q("SELECT status, reason FROM commands WHERE command_id=?", cid)[0]

    def test_status_plain_and_json(self):
        self.send("status", "offline")
        self.assertEqual(self.q("SELECT status FROM devices")[0]["status"], "offline")
        self.send("status", {"state": "online"})
        self.assertEqual(self.q("SELECT status FROM devices")[0]["status"], "online")

    def test_event_dedup(self):
        e = {"event_id": "e1", "type": "water", "ml": 40}
        self.send("event", e); self.send("event", e)
        self.assertEqual(len(self.q("SELECT * FROM events")), 1)
        self.send("event", {"type": "fault"})      # event_id yok -> kayıt yok
        self.assertEqual(len(self.q("SELECT * FROM events")), 1)

    def test_ack_flow(self):
        self.add_cmd()
        self.send("ack", {"command_id": "c1", "status": "accepted"})
        self.assertEqual(self.st()["status"], "accepted")
        self.send("ack", {"command_id": "c1", "status": "completed"})
        self.assertEqual(self.st()["status"], "completed")

    def test_terminal_not_reopened(self):
        self.add_cmd()
        self.send("ack", {"command_id": "c1", "status": "rejected", "reason": "expired"})
        self.send("ack", {"command_id": "c1", "status": "accepted"})
        self.send("ack", {"command_id": "c1", "status": "completed"})
        s = self.st()
        self.assertEqual((s["status"], s["reason"]), ("rejected", "expired"))

    def test_unknown_and_bad_ack_ignored(self):
        self.send("ack", {"command_id": "yok", "status": "completed"})
        self.send("ack", {"command_id": "c1", "status": "ucuyor"})
        self.send("ack", {"status": "completed"})
        self.assertEqual(len(self.q("SELECT * FROM commands")), 0)

    def test_expire_due_and_late_ack(self):
        self.add_cmd(expires_in=-1000)
        self.b.expire_due()
        self.assertEqual(self.st()["status"], "expired")
        self.send("ack", {"command_id": "c1", "status": "accepted"})   # geç kalan ack
        self.assertEqual(self.st()["status"], "expired")

    def test_accepted_without_completion_fails(self):
        self.add_cmd(status="accepted", expires_in=-60000)
        self.b.expire_due()
        s = self.st()
        self.assertEqual((s["status"], s["reason"]), ("failed", "no_completion_ack"))

    def test_orphans_expired_on_restart(self):
        self.add_cmd("a", "queued", 10_000); self.add_cmd("b", "accepted", 10_000); self.add_cmd("c", "completed")
        self.b.expire_orphans()
        self.assertEqual([self.st(x)["status"] for x in "abc"], ["expired", "expired", "completed"])


class ApiBridgeTests(unittest.TestCase):
    def make(self, ok):
        self.tmp = tempfile.TemporaryDirectory()
        self.fb = FakeBridge(ok)
        app = create_app({"DB_PATH": os.path.join(self.tmp.name, "t.db"), "IMAGE_DIR": os.path.join(self.tmp.name, "img"), "ENABLE_BRIDGE": False, "ENABLE_ANALYSIS": False, "REQUIRE_CONTROL_SESSION": False,
                          "DEMO_MODE": False}, bridge=self.fb)
        return app.test_client()

    def tearDown(self):
        db.DbWriter.close_all()
        self.tmp.cleanup()

    def test_command_published(self):
        c = self.make(True)
        r = c.post("/api/commands", json={"action": "move", "direction": "left", "speed_pct": 20, "duration_ms": 300})
        self.assertEqual(r.status_code, 202)
        sent = self.fb.sent[0]
        self.assertEqual((sent["action"], sent["direction"], sent["speed_pct"]), ("move", "left", 20))
        self.assertEqual(sent["expires_at_ms"] - sent["issued_at_ms"], 500)

    def test_broker_down_returns_503_and_failed(self):
        c = self.make(False)
        r = c.post("/api/commands", json={"action": "stop"})
        self.assertEqual(r.status_code, 503)
        cid = r.get_json()["command_id"]
        g = c.get(f"/api/commands/{cid}").get_json()
        self.assertEqual((g["status"], g["reason"]), ("failed", "broker_unavailable"))

    def test_status_shows_broker_and_offline(self):
        c = self.make(True)
        j = c.get("/api/status").get_json()
        self.assertEqual(j["broker"]["state"], "connected")
        self.assertEqual(j["robot"]["state"], "unknown")


if __name__ == "__main__":
    unittest.main()
