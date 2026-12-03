
"""UÇTAN UCA ENTEGRASYON TESTLERİ (broker/ESP32 gerekmez).
Plan 11 "Ortak son test" maddelerinin sunucu tarafını bellekte sınar:
  eski/tekrar komut, süresi geçmiş komut, broker kopması, sunucu yeniden başlatma, 20 kare görüntü zinciri,
  panel kapalıyken arşiv, model hatası, çift kayıt yok, bayat veri/offline, tek köprü.
Çalıştır:  python -m unittest tests.integration.test_integration -v"""
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

from app import create_app
from bridge import MqttBridge
import db
from images import LABELS
from tests.integration.loopback import FakeBroker, FakeClient, FakeRobot, RC

KEY = {"X-API-Key": "anahtar"}
_port = [47300]


def next_port():
    _port[0] += 1
    return _port[0]


def jpeg(i):
    return b"\xff\xd8\xff" + f"frame-{i:02d}".encode().ljust(300, b"x") + b"\xff\xd9"


class Base(unittest.TestCase):
    cfg = {}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.broker = FakeBroker()
        self.port = next_port()
        self.bridges = []
        self.app, self.bridge = self.build()
        self.c = self.app.test_client()

    def tearDown(self):
        for b in self.bridges:
            b.stop()
        db.DbWriter.close_all()
        self.tmp.cleanup()

    def build(self, analyzer=None, **extra):
        """Aynı veritabanı/klasörlerle yeni bir 'sunucu süreci' kurar (yeniden başlatma testleri bunu iki kez çağırır)."""
        cfg = {"DB_PATH": os.path.join(self.tmp.name, "t.db"), "IMAGE_DIR": os.path.join(self.tmp.name, "img"),
               "ENABLE_BRIDGE": False, "ENABLE_ANALYSIS": False, "DEMO_MODE": False, "API_TOKEN": "anahtar",
               "BRIDGE_LOCK_PORT": self.port}
        cfg.update(self.cfg); cfg.update(extra)
        app = create_app(cfg, analyzer=analyzer)
        bridge = MqttBridge(app.config)
        self.assertTrue(bridge.start(client_factory=lambda: FakeClient(self.broker)))
        app.extensions["bridge"] = bridge
        self.bridges.append(bridge)
        return app, bridge

    # ---- kısa yardımcılar
    def session(self, client=None):
        r = (client or self.c).post("/api/session", json={"owner": "test"}, headers=KEY)
        return r.get_json()["session_id"]

    def move(self, sid, **kw):
        body = {"session_id": sid, "action": "move", "direction": "forward", "speed_pct": 25, "duration_ms": 300}
        body.update(kw)
        return self.c.post("/api/commands", json=body, headers=KEY)

    def command(self, cid, client=None):
        return (client or self.c).get(f"/api/commands/{cid}").get_json()

    def rows(self, sql, *a):
        conn = db.connect(self.app.config["DB_PATH"])
        try:
            return conn.execute(sql, a).fetchall()
        finally:
            conn.close()


class CommandLifecycleTests(Base):
    def test_move_lifecycle_and_telemetry(self):
        robot = FakeRobot(self.broker)
        robot.telemetry(1)
        sid = self.session()
        r = self.move(sid)
        self.assertEqual(r.status_code, 202)
        cid = r.get_json()["command_id"]
        self.assertEqual(self.command(cid)["status"], "completed")          # ack zinciri: accepted -> completed
        self.assertEqual(len(robot.executed), 1)
        sent = robot.executed[0]
        self.assertEqual((sent["action"], sent["direction"], sent["speed_pct"]), ("move", "forward", 25))
        self.assertEqual(sent["expires_at_ms"] - sent["issued_at_ms"], 500)
        st = self.c.get("/api/status").get_json()
        self.assertEqual((st["broker"]["state"], st["robot"]["state"]), ("connected", "online"))
        tel = self.c.get("/api/telemetry").get_json()
        self.assertFalse(tel["demo"])
        self.assertEqual(tel["values"]["temperature_c"], 24.0)

    def test_qos1_redelivery_does_not_rerun(self):
        robot = FakeRobot(self.broker)
        cid = self.move(self.session()).get_json()["command_id"]
        self.assertTrue(self.broker.redeliver_last("cmd"))                  # aynı komut ikinci kez teslim edildi
        self.assertEqual(len(robot.executed), 1)                            # hareket yeniden başlamadı
        self.assertEqual(self.command(cid)["status"], "completed")          # tamamlanmış komut geri açılmadı

    def test_expired_command_never_executed(self):
        robot = FakeRobot(self.broker, auto=False)
        cid = self.move(self.session()).get_json()["command_id"]
        time.sleep(0.7)                                                     # TTL (500 ms) doldu
        robot.process_pending()                                             # robot komutu geç aldı
        self.assertEqual(robot.executed, [])
        self.assertIn(self.command(cid)["status"], ("expired", "rejected"))

    def test_duplicate_command_id_on_api(self):
        FakeRobot(self.broker)
        sid = self.session()
        self.assertEqual(self.move(sid, command_id="c-fix").status_code, 202)
        self.assertEqual(self.move(sid, command_id="c-fix").status_code, 409)
        self.assertEqual(len(self.broker.log and [m for m in self.broker.log if m[0].endswith("/cmd")]), 1)

    def test_single_session_blocks_second_driver(self):
        FakeRobot(self.broker)
        sid = self.session()
        self.assertEqual(self.c.post("/api/session", json={"owner": "baska"}, headers=KEY).status_code, 409)
        self.assertEqual(self.move("s-baska").status_code, 409)
        self.assertEqual(self.move(sid).status_code, 202)


class ConnectionLossTests(Base):
    def test_broker_drop_then_resubscribe(self):
        robot = FakeRobot(self.broker)
        robot.telemetry(1)
        sid = self.session()
        self.broker.drop()
        self.assertEqual(self.c.get("/api/status").get_json()["broker"]["state"], "disconnected")
        r = self.c.post("/api/commands", json={"action": "stop"}, headers=KEY)
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.get_json()["error"]["code"], "broker_unavailable")
        self.assertEqual(self.command(r.get_json()["command_id"])["status"], "failed")   # bekletilmedi
        self.assertEqual(self.move(sid).status_code, 503)

        self.broker.restore()
        self.assertEqual(self.c.get("/api/status").get_json()["broker"]["state"], "connected")
        self.assertEqual(self.bridge.client.subscribe_calls, 8)             # 4 ilk bağlanış + 4 yeniden abonelik
        self.assertEqual(len(self.bridge.client.subs), 4)
        robot.telemetry(2)                                                  # yeniden abonelik çalıştı mı?
        self.assertEqual(len(self.rows("SELECT * FROM telemetry")), 2)
        cid = self.move(sid).get_json()["command_id"]                       # komut yolu da geri geldi
        self.assertEqual(self.command(cid)["status"], "completed")
        self.assertEqual(len(robot.executed), 1)                            # kopukken yollanan komutlar çalışmadı

    def test_connection_refused_keeps_disconnected(self):
        self.bridge.connected = False
        self.bridge._on_connect(self.bridge.client, None, None, RC(True), None)
        self.assertFalse(self.bridge.connected)

    def test_stale_then_offline(self):
        self.app.config["STALE_TELEMETRY_S"] = 0.2
        robot = FakeRobot(self.broker)
        robot.telemetry(1)
        self.assertEqual(self.c.get("/api/status").get_json()["robot"]["state"], "online")
        time.sleep(0.3)
        st = self.c.get("/api/status").get_json()["robot"]
        self.assertEqual((st["state"], st["stale"]), ("stale", True))      # retained 'online' tek başına güvenilmez
        robot.status("offline")                                             # LWT
        self.assertEqual(self.c.get("/api/status").get_json()["robot"]["state"], "offline")

    def test_second_bridge_is_not_owner(self):
        second = MqttBridge(self.app.config)
        self.assertFalse(second.start(client_factory=lambda: FakeClient(self.broker)))
        self.assertEqual(second.status()["state"], "not_owner")
        self.assertEqual(second.publish_command({"command_id": "x", "action": "stop"}), (False, "broker_unavailable"))
        self.assertEqual(self.bridge.status()["state"], "connected")        # asıl köprü etkilenmedi

    def test_event_dedup_over_mqtt(self):
        robot = FakeRobot(self.broker)
        robot.event("e-1", ml=40)
        self.broker.redeliver_last("event")
        self.assertEqual(len(self.rows("SELECT * FROM events")), 1)
        self.assertEqual(self.c.get("/api/history").get_json()["events"][0]["payload"]["ml"], 40)


class ServerRestartTests(Base):
    def test_restart_expires_old_commands_and_keeps_history(self):
        robot = FakeRobot(self.broker, auto=False)                          # robot cevap vermiyor: komut 'queued' kalır
        robot.telemetry(1)
        robot.event("e-1")
        sid = self.session()
        cid = self.move(sid).get_json()["command_id"]
        self.assertEqual(self.command(cid)["status"], "queued")
        cmd_publishes = len([m for m in self.broker.log if m[0].endswith("/cmd")])

        self.bridge.stop()                                                  # sunucu kapandı...
        app2, bridge2 = self.build()                                        # ...yeniden açıldı (aynı veritabanı)
        c2 = app2.test_client()

        self.assertEqual(self.command(cid, c2)["status"], "expired")        # eski komut yürütülmez
        self.assertEqual(self.command(cid, c2)["reason"], "server_restart")
        h = c2.get("/api/history").get_json()                               # geçmiş okunuyor
        self.assertEqual((len(h["telemetry"]), len(h["events"]), len(h["commands"])), (1, 1, 1))
        self.assertEqual(h["commands"][0]["status"], "expired")
        self.assertEqual(len([m for m in self.broker.log if m[0].endswith("/cmd")]), cmd_publishes)   # yeniden yayınlanmadı

        time.sleep(0.6)
        robot.process_pending()                                             # robot eski komutu çok geç alsa bile
        self.assertEqual(robot.executed, [])                                # hareket etmez
        self.assertEqual(self.command(cid, c2)["status"], "expired")        # geç ack durumu değiştirmez

    def test_session_and_plants_survive_restart(self):
        self.c.put("/api/plants/plant01", json={"name": "Fesleğen", "water_ms": 1500}, headers=KEY)
        sid = self.session()
        self.bridge.stop()
        app2, _ = self.build()
        c2 = app2.test_client()
        self.assertEqual(c2.get("/api/plants/plant01").get_json()["water_ms"], 1500)
        self.assertTrue(c2.get("/api/session").get_json()["active"])        # kira sürerken oturum korunur
        self.assertEqual(c2.post("/api/session", json={"owner": "x"}, headers=KEY).status_code, 409)
        self.assertEqual(c2.post("/api/session", json={"session_id": sid}, headers=KEY).status_code, 200)


class ImageChainTests(Base):
    @staticmethod
    def analyzer(path):
        """Dosya içeriğindeki kare numarasına göre deterministik sonuç; 7. kare model hatası verir."""
        n = int(open(path, "rb").read()[3:12].decode().split("-")[1][:2])
        if n == 7:
            raise RuntimeError("model çöktü")
        return {"label": LABELS[n % 5], "score": round(n / 100, 2), "model_version": "m-1", "quality_flag": "ok"}

    def test_20_frames_end_to_end(self):
        self.bridge.stop()          # setUp köprüsü kilidi tutuyor; aynı portta ikinci köprü kurulamaz (doğru davranış)
        app, _ = self.build(analyzer=self.analyzer)
        c, images = app.test_client(), app.extensions["images"]
        c.put("/api/plants/plant01", json={"name": "x"}, headers=KEY)
        for i in range(20):
            r = c.post("/api/images", data=jpeg(i), content_type="image/jpeg",
                       headers={**KEY, "X-Image-Id": f"f{i:02d}", "X-Plant-Id": "plant01"})
            self.assertEqual(r.status_code, 202)
            time.sleep(0.002)
        while not images.q.empty():
            images.process(images.q.get_nowait())

        # Üst üste 20 karede görüntü-sonuç kimliği doğru eşleşmeli
        for i in range(20):
            j = c.get(f"/api/images/f{i:02d}").get_json()
            self.assertEqual(j["image_id"], f"f{i:02d}")
            if i == 7:
                self.assertEqual((j["status"], j["result_text_tr"], j["quality_flag"]),
                                 ("failed", "Değerlendirilemedi", "model_error:RuntimeError"))   # model hatası açıkça görünür
            else:
                self.assertEqual((j["status"], j["result_label"], j["model_version"]), ("done", LABELS[i % 5], "m-1"))
        self.assertEqual(c.get("/api/images/latest").get_json()["image_id"], "f19")

        # Panel yarısını gördü (çift sayılar), yarısı kapalıydı
        for i in range(0, 20, 2):
            c.post(f"/api/images/f{i:02d}/displayed", headers=KEY)
        self.assertEqual(images.archive_due(now=datetime.now(timezone.utc) + timedelta(seconds=6)), 20)
        self.assertEqual(images.archive_due(now=datetime.now(timezone.utc) + timedelta(seconds=60)), 0)   # çift arşiv yok
        rows = self.rows("SELECT * FROM images ORDER BY image_id")
        self.assertEqual(len(rows), 20)                                     # çift kayıt yok
        self.assertEqual(sum(r["display_failed"] for r in rows), 10)
        self.assertTrue(all(r["archived_utc"] for r in rows))
        arch = images.archive_dir
        self.assertEqual(len([f for f in os.listdir(arch) if f.endswith(".jpg")]), 20)
        self.assertEqual(len([f for f in os.listdir(arch) if f.endswith(".json")]), 20)
        self.assertEqual([f for f in os.listdir(images.tmp_dir)], [])       # geçici dosya kalmadı
        for i in (3, 7, 12):
            meta = json.load(open(os.path.join(arch, f"f{i:02d}.json"), encoding="utf-8"))
            self.assertEqual(meta["image_id"], f"f{i:02d}")
            self.assertEqual(open(os.path.join(arch, f"f{i:02d}.jpg"), "rb").read(), jpeg(i))   # içerik bozulmadı

    def test_background_worker_processes_and_archives_when_panel_closed(self):
        """Gerçek iş parçacığı: yükle -> kendiliğinden analiz -> panel kapalı -> süre dolunca arşiv + display_failed."""
        self.bridge.stop()
        app, _ = self.build(analyzer=self.analyzer, ENABLE_ANALYSIS=True, DISPLAY_TIMEOUT_S=0.3)
        c = app.test_client()
        c.post("/api/images", data=jpeg(4), content_type="image/jpeg", headers={**KEY, "X-Image-Id": "w1"})
        deadline = time.time() + 8
        row = None
        while time.time() < deadline:
            row = self.rows("SELECT * FROM images WHERE image_id='w1'")[0]
            if row["archived_utc"]:
                break
            time.sleep(0.1)
        app.extensions["images"].stop()
        self.assertEqual((row["status"], row["result_label"]), ("done", LABELS[4]))
        self.assertTrue(row["archived_utc"])
        self.assertEqual(row["display_failed"], 1)

    def test_images_survive_restart_and_unfinished_are_recovered(self):
        self.bridge.stop()
        app, _ = self.build(analyzer=self.analyzer)
        c = app.test_client()
        c.post("/api/images", data=jpeg(2), content_type="image/jpeg", headers={**KEY, "X-Image-Id": "p1"})
        # sunucu analiz bitmeden çöktü: kare 'analyzing' kaldı
        conn = db.connect(app.config["DB_PATH"]); conn.execute("UPDATE images SET status='analyzing'"); conn.commit(); conn.close()
        self.bridges[-1].stop()
        app2, _ = self.build(analyzer=self.analyzer)
        images2 = app2.extensions["images"]
        images2.recover()                                                   # açılışta start() bunu çağırır
        images2.process(images2.q.get_nowait())
        j = app2.test_client().get("/api/images/p1").get_json()
        self.assertEqual((j["status"], j["result_label"]), ("done", LABELS[2]))


if __name__ == "__main__":
    unittest.main()
