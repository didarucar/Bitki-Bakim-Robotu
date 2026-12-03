"""Gün 3 testleri:  python -m unittest tests.test_day3 -v"""
import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone

from app import create_app
import db

JPEG = b"\xff\xd8\xff" + b"A" * 300 + b"\xff\xd9"          # sahte ama geçerli işaretli JPEG
GOOD = lambda path: {"label": "powdery_mildew_suspect", "score": 0.8, "model_version": "t-1", "quality_flag": "ok"}


class FakeBridge:
    def __init__(self):
        self.sent = []

    def publish_command(self, cmd):
        self.sent.append(cmd)
        return True, None

    def status(self):
        return {"state": "connected"}


class Base(unittest.TestCase):
    cfg = {}
    analyzer = staticmethod(GOOD)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dbp = os.path.join(self.tmp.name, "t.db")
        base = {"DB_PATH": self.dbp, "IMAGE_DIR": os.path.join(self.tmp.name, "img"), "ENABLE_BRIDGE": False,
                "ENABLE_ANALYSIS": False, "REQUIRE_CONTROL_SESSION": True, "DEMO_MODE": False, "API_TOKEN": ""}
        base.update(self.cfg)
        self.fb = FakeBridge()
        self.app = create_app(base, bridge=self.fb, analyzer=self.analyzer)
        self.c = self.app.test_client()
        self.images = self.app.extensions["images"]

    def tearDown(self):
        db.DbWriter.close_all()
        self.tmp.cleanup()

    def q(self, sql, *a):
        conn = db.connect(self.dbp)
        try:
            return conn.execute(sql, a).fetchall()
        finally:
            conn.close()

    def upload(self, data=JPEG, **headers):
        return self.c.post("/api/images", data=data, content_type="image/jpeg", headers=headers)


class AuthTests(Base):
    cfg = {"API_TOKEN": "sir", "REQUIRE_CONTROL_SESSION": False}

    def test_write_needs_key_read_open(self):
        self.assertEqual(self.c.post("/api/commands", json={"action": "stop"}).status_code, 401)
        self.assertEqual(self.c.post("/api/commands", json={"action": "stop"}, headers={"X-API-Key": "yanlis"}).status_code, 401)
        self.assertEqual(self.c.post("/api/commands", json={"action": "stop"}, headers={"X-API-Key": "sir"}).status_code, 202)
        self.assertEqual(self.c.get("/api/status").status_code, 200)
        self.assertTrue(self.c.get("/api/status").get_json()["auth_enabled"])

    def test_options_preflight_open(self):
        self.assertEqual(self.c.options("/api/commands").status_code, 204)
        self.assertEqual(self.c.options("/api/herhangi").status_code, 204)


class AuthReadsTests(Base):
    cfg = {"API_TOKEN": "sir", "REQUIRE_AUTH_FOR_READS": True}

    def test_reads_protected(self):
        self.assertEqual(self.c.get("/api/status").status_code, 401)
        self.assertEqual(self.c.get("/api/status", headers={"X-API-Key": "sir"}).status_code, 200)


class SessionTests(Base):
    def move(self, sid=None, **kw):
        body = {"action": "move", "direction": "forward", "speed_pct": 20, "duration_ms": 300}
        if sid:
            body["session_id"] = sid
        body.update(kw)
        return self.c.post("/api/commands", json=body)

    def test_command_needs_session(self):
        self.assertEqual(self.move().status_code, 403)
        self.assertEqual(self.move("s-uydurma").status_code, 403)

    def test_single_holder(self):
        a = self.c.post("/api/session", json={"owner": "ali"})
        self.assertEqual(a.status_code, 201)
        sid = a.get_json()["session_id"]
        b = self.c.post("/api/session", json={"owner": "veli"})
        self.assertEqual(b.status_code, 409)
        self.assertEqual(b.get_json()["error"]["code"], "session_busy")
        self.assertEqual(self.move(sid).status_code, 202)
        self.assertEqual(self.move("s-baska").status_code, 409)               # başkasının oturumu
        self.assertNotIn("session_id", self.c.get("/api/session").get_json())  # id sızmaz

    def test_stop_always_allowed(self):
        self.c.post("/api/session", json={"owner": "ali"})
        r = self.c.post("/api/commands", json={"action": "stop"})              # oturumsuz ama durdurma
        self.assertEqual(r.status_code, 202)

    def test_renew_release_and_takeover(self):
        sid = self.c.post("/api/session", json={"owner": "ali"}).get_json()["session_id"]
        self.assertEqual(self.c.post("/api/session", json={"session_id": sid}).status_code, 200)
        self.assertEqual(self.c.delete("/api/session", json={"session_id": "yanlis"}).status_code, 403)
        self.assertEqual(self.c.delete("/api/session", json={"session_id": sid}).status_code, 200)
        self.assertEqual(self.c.post("/api/session", json={"owner": "veli"}).status_code, 201)

    def test_lease_expiry_frees_session(self):
        self.c.post("/api/session", json={"owner": "ali"})
        conn = db.connect(self.dbp)
        conn.execute("UPDATE control_session SET expires_ms=1"); conn.commit(); conn.close()
        self.assertFalse(self.c.get("/api/session").get_json()["active"])
        self.assertEqual(self.c.post("/api/session", json={"owner": "veli"}).status_code, 201)


class PlantTests(Base):
    def test_put_get_validate(self):
        ok = self.c.put("/api/plants/plant01", json={"name": "Fesleğen", "soil_dry_pct": 20, "soil_wet_pct": 60,
                                                   "water_ms": 1500, "min_wait_s": 3600})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.c.get("/api/plants/plant01").get_json()["water_ms"], 1500)
        self.assertEqual(len(self.c.get("/api/plants").get_json()["plants"]), 1)
        bad = [{"soil_dry_pct": 70, "soil_wet_pct": 60}, {"soil_dry_pct": 120}, {"water_ms": 99999},
               {"water_ms": 0}, {"min_wait_s": -1}, {"name": 5}]
        for b in bad:
            self.assertEqual(self.c.put("/api/plants/plant01", json=b).status_code, 400, b)
        self.assertEqual(self.c.put("/api/plants/Büyük Harf", json={}).status_code, 400)
        self.assertEqual(self.c.get("/api/plants/yok").status_code, 404)


class UploadTests(Base):
    def test_upload_ok_and_duplicate(self):
        r = self.upload(**{"X-Image-Id": "img1"})
        self.assertEqual(r.status_code, 202)
        self.assertEqual(self.upload(**{"X-Image-Id": "img1"}).status_code, 409)
        self.assertEqual(len(self.q("SELECT * FROM images")), 1)
        self.assertTrue(os.path.exists(os.path.join(self.images.tmp_dir, "img1.jpg")))
        r = self.c.get("/api/images/img1/file"); self.assertEqual(r.data, JPEG); r.close()

    def test_rejections(self):
        self.assertEqual(self.c.post("/api/images", data=b"x", content_type="text/plain").status_code, 415)
        self.assertEqual(self.upload(b"\xff\xd8\xff" + b"A" * 10).status_code, 400)            # çok küçük
        self.assertEqual(self.upload(b"PNG" + b"A" * 300).status_code, 400)                    # JPEG değil
        self.assertEqual(self.upload(b"\xff\xd8\xff" + b"A" * 300).status_code, 400)           # bitiş işareti yok
        self.assertEqual(self.upload(**{"X-Image-Id": "../etc/passwd"}).status_code, 400)       # yol gezintisi
        self.assertEqual(self.upload(**{"X-Plant-Id": "yok"}).status_code, 400)                # bilinmeyen saksı
        self.assertEqual(len(self.q("SELECT * FROM images")), 0)
        self.assertEqual([f for f in os.listdir(self.images.tmp_dir)], [])                     # artık dosya kalmadı

    def test_too_large(self):
        self.app.config["MAX_IMAGE_BYTES"] = 1000
        self.assertEqual(self.upload(b"\xff\xd8\xff" + b"A" * 2000 + b"\xff\xd9").status_code, 413)

    def test_multipart_and_plant(self):
        self.c.put("/api/plants/plant01", json={})
        import io
        r = self.c.post("/api/images", data={"image": (io.BytesIO(JPEG), "a.jpg"), "plant_id": "plant01"},
                        content_type="multipart/form-data")
        self.assertEqual(r.status_code, 202)
        self.assertEqual(self.q("SELECT plant_id FROM images")[0]["plant_id"], "plant01")

    def test_robot_state_downgrade(self):
        r = self.upload(**{"X-Image-Id": "a", "X-Robot-State": "stationary"})
        self.assertEqual(r.get_json()["robot_state"], "unknown")            # taze telemetri yok
        now = db.utc_now_iso()
        conn = db.connect(self.dbp)
        conn.execute("INSERT INTO telemetry(device_id,boot_id,seq,ts_utc,received_utc) VALUES ('robot01','b',1,?,?)", (now, now))
        conn.commit(); conn.close()
        r = self.upload(**{"X-Image-Id": "b", "X-Robot-State": "stationary"})
        self.assertEqual(r.get_json()["robot_state"], "stationary")


class AnalysisTests(Base):
    def row(self, i):
        return self.q("SELECT * FROM images WHERE image_id=?", i)[0]

    def test_done(self):
        self.upload(**{"X-Image-Id": "i1"}); self.images.process("i1")
        r = self.row("i1")
        self.assertEqual((r["status"], r["result_label"], r["model_version"]), ("done", "powdery_mildew_suspect", "t-1"))
        j = self.c.get("/api/images/i1").get_json()
        self.assertEqual(j["result_text_tr"], "Külleme şüphesi")
        self.assertNotIn("file_path", j)
        self.images.process("i1")                                      # ikinci çağrı zararsız
        self.assertEqual(self.row("i1")["status"], "done")

    def test_latest_does_not_reuse_old_result(self):
        self.upload(**{"X-Image-Id": "old"}); self.images.process("old")
        time.sleep(0.01)
        self.upload(**{"X-Image-Id": "new"})                           # henüz analiz edilmedi
        j = self.c.get("/api/images/latest").get_json()
        self.assertEqual((j["image_id"], j["status"], j["result_text_tr"]), ("new", "received", None))

    def test_model_exception_marks_failed(self):
        self.images.analyzer = lambda p: 1 / 0
        self.upload(**{"X-Image-Id": "e1"}); self.images.process("e1")
        r = self.row("e1")
        self.assertEqual((r["status"], r["result_label"], r["quality_flag"]), ("failed", "not_assessable", "model_error:ZeroDivisionError"))

    def test_invalid_output_marks_failed(self):
        for bad in ("metin", {"label": "ucan_kus", "model_version": "x"}, {"label": "no_symptom", "score": 7, "model_version": "x"}):
            self.images.analyzer = lambda p, b=bad: b
            iid = f"b{abs(hash(str(bad)))}"
            self.upload(**{"X-Image-Id": iid}); self.images.process(iid)
            self.assertEqual(self.row(iid)["status"], "failed")

    def test_timeout(self):
        self.app.config["ANALYSIS_TIMEOUT_S"] = 0.2
        self.images.analyzer = lambda p: time.sleep(2)
        self.upload(**{"X-Image-Id": "t1"}); self.images.process("t1")
        r = self.row("t1")
        self.assertEqual((r["status"], r["quality_flag"]), ("failed", "model_timeout"))

    def test_recover_requeues(self):
        self.upload(**{"X-Image-Id": "r1"})
        conn = db.connect(self.dbp); conn.execute("UPDATE images SET status='analyzing'"); conn.commit(); conn.close()
        self.images.recover()
        self.assertEqual(self.row("r1")["status"], "received")
        self.assertEqual(self.images.q.get_nowait(), "r1")
        os.remove(os.path.join(self.images.tmp_dir, "r1.jpg"))        # dosya kaybolduysa failed
        self.images.recover()
        self.assertEqual(self.row("r1")["quality_flag"], "file_missing")


class ArchiveTests(Base):
    def prep(self, iid="a1"):
        self.upload(**{"X-Image-Id": iid}); self.images.process(iid)

    def test_archive_after_displayed(self):
        self.prep()
        self.assertEqual(self.images.archive_due(), 0)                  # panel henüz görmedi, süre dolmadı
        self.assertEqual(self.c.post("/api/images/a1/displayed").status_code, 200)
        self.assertEqual(self.images.archive_due(), 1)
        a = self.images.archive_dir
        self.assertTrue(os.path.exists(os.path.join(a, "a1.jpg")) and os.path.exists(os.path.join(a, "a1.json")))
        self.assertFalse(os.path.exists(os.path.join(self.images.tmp_dir, "a1.jpg")))    # geçici silindi/taşındı
        meta = json.load(open(os.path.join(a, "a1.json"), encoding="utf-8"))
        self.assertEqual((meta["display_failed"], meta["result_label"]), (0, "powdery_mildew_suspect"))
        self.assertEqual(self.images.archive_due(), 0)                  # ikinci kez arşivlenmez
        r = self.c.get("/api/images/a1/file"); self.assertEqual(r.data, JPEG); r.close()  # arşivden hâlâ servis edilir

    def test_archive_when_panel_closed(self):
        self.prep()
        later = datetime.now(timezone.utc) + timedelta(seconds=6)
        self.assertEqual(self.images.archive_due(now=later), 1)
        r = self.q("SELECT display_failed, archived_utc FROM images")[0]
        self.assertEqual(r["display_failed"], 1)
        self.assertIsNotNone(r["archived_utc"])
        meta = json.load(open(os.path.join(self.images.archive_dir, "a1.json"), encoding="utf-8"))
        self.assertEqual(meta["display_failed"], 1)

    def test_failed_images_archived_too(self):
        self.images.analyzer = lambda p: None
        self.prep()
        self.assertEqual(self.images.archive_due(now=datetime.now(timezone.utc) + timedelta(seconds=6)), 1)

    def test_displayed_unknown_404_and_idempotent(self):
        self.assertEqual(self.c.post("/api/images/yok/displayed").status_code, 404)
        self.prep()
        self.c.post("/api/images/a1/displayed")
        first = self.q("SELECT displayed_utc FROM images")[0][0]
        time.sleep(0.01)
        self.c.post("/api/images/a1/displayed")
        self.assertEqual(self.q("SELECT displayed_utc FROM images")[0][0], first)


class WriterTests(Base):
    def test_many_threads_no_lock_errors(self):
        errors = []

        def work(n):
            try:
                for k in range(15):
                    self.app.extensions["writer"].run(lambda c: c.execute(
                        "INSERT INTO events(event_id,device_id,type,ts_utc) VALUES (?,?,?,?)",
                        (f"e{n}-{k}", "robot01", "t", db.utc_now_iso())))
            except Exception as e:
                errors.append(e)
        ts = [threading.Thread(target=work, args=(i,)) for i in range(12)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(errors, [])
        self.assertEqual(len(self.q("SELECT * FROM events")), 180)

    def test_rollback_on_error(self):
        w = self.app.extensions["writer"]

        def bad(c):
            c.execute("INSERT INTO events(event_id,device_id,type,ts_utc) VALUES ('x','robot01','t','z')")
            raise RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            w.run(bad)
        self.assertEqual(len(self.q("SELECT * FROM events")), 0)


class ErrorFormatTests(Base):
    def test_json_errors(self):
        r = self.c.get("/api/yok")
        self.assertEqual((r.status_code, r.get_json()["error"]["code"]), (404, "not_found"))
        self.assertEqual(self.c.delete("/api/status").status_code, 405)


if __name__ == "__main__":
    unittest.main()
