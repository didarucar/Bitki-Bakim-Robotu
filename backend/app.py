
"""IoTProjem Flask API — GÜN 3 sürümü.

Akış (plan): Dashboard -> Flask API -> MQTT broker -> kontrol ESP32.  Robot -> telemetri/ack -> MQTT -> sunucu -> dashboard.
Görüntü: Kamera ESP32-S3 -> HTTP -> geçici dosya -> analiz kuyruğu -> dashboard -> kalıcı JPEG/JSON arşivi.
HTTP 202 yalnız "sıraya alındı" demektir; tamamlandı yalnızca robot ack'inden sonra gösterilir.
Tüm DB YAZMALARI db.DbWriter üzerinden (tek yazıcı); okumalar istek başına bağlantıyla.
"""
import atexit
import hmac
import json
import logging
import os
import re
import time
import uuid

from flask import Flask, jsonify, request, g, send_file

from config import Config
import db
import demo_data
from bridge import MqttBridge
from images import ImageService, DuplicateImage

log = logging.getLogger("api")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")        # image_id/command_id: dosya adı ve URL için güvenli
PLANT_RE = re.compile(r"^[a-z0-9_-]{1,32}$")


def now_ms():
    return int(time.time() * 1000)


def create_app(overrides=None, bridge=None, analyzer=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)   # testlerde geçici DB vermek için
    # Flask'ın kendi istek boyutu sınırı: dev bir yükleme belleğe alınmadan 413 ile reddedilir.
    app.config["MAX_CONTENT_LENGTH"] = app.config["MAX_IMAGE_BYTES"] + 65536

    db.init_db(app.config["DB_PATH"], app.config["DEVICE_ID"])
    writer = db.DbWriter.get(app.config["DB_PATH"])
    app.extensions["writer"] = writer

    if not app.config["API_TOKEN"]:
        log.warning("API_TOKEN boş: kimlik doğrulama KAPALI (yalnız yerel geliştirme için)")

    if bridge is None and app.config["ENABLE_BRIDGE"]:
        bridge = MqttBridge(app.config)
        bridge.start()
    app.extensions["bridge"] = bridge

    images = ImageService(app.config, writer, analyzer=analyzer)
    app.extensions["images"] = images
    if app.config["ENABLE_ANALYSIS"]:
        images.start()

    # ------------------------------------------------------------------ yardımcılar
    def conn():
        """İstek başına tek OKUMA bağlantısı (istek bitince kapanır)."""
        if "conn" not in g:
            g.conn = db.connect(app.config["DB_PATH"])
        return g.conn

    @app.teardown_appcontext
    def close_conn(_exc):
        c = g.pop("conn", None)
        if c is not None:
            c.close()

    def error(code, message, http=400, **extra):
        """Tüm hatalar aynı biçimde: {"error": {"code":..., "message":...}}."""
        body = {"error": {"code": code, "message": message}}
        body.update(extra)
        return jsonify(body), http

    @app.errorhandler(404)
    def _404(_e):
        return error("not_found", "Adres bulunamadı", 404)

    @app.errorhandler(405)
    def _405(_e):
        return error("method_not_allowed", "Bu adres bu yöntemi desteklemiyor", 405)

    @app.errorhandler(413)
    def _413(_e):
        return error("too_large", f"İstek en çok {app.config['MAX_IMAGE_BYTES']} bayt olabilir", 413)

    # ------------------------------------------------------------------ CORS + kimlik doğrulama
    @app.after_request
    def add_cors(resp):
        """İzinli kaynaklar ALLOWED_ORIGINS ile sınırlanır ('*' = herkes, sadece geliştirme)."""
        origins = [o.strip() for o in app.config["ALLOWED_ORIGINS"].split(",") if o.strip()]
        origin = request.headers.get("Origin")
        if "*" in origins:
            resp.headers["Access-Control-Allow-Origin"] = "*"
        elif origin in origins:
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Vary"] = "Origin"
        resp.headers["Access-Control-Allow-Headers"] = ("Content-Type, X-API-Key, X-Session-Id, X-Image-Id, "
                                                        "X-Plant-Id, X-Robot-State, X-Captured-Utc")
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        return resp

    @app.before_request
    def check_auth():
        """Yazma yöntemleri (POST/PUT/DELETE) X-API-Key ister; GET'ler yalnız REQUIRE_AUTH_FOR_READS açıksa."""
        if request.method == "OPTIONS" and request.path.startswith("/api/"):
            return ("", 204)    # CORS preflight: anahtarsız cevaplanır (tarayıcı preflight'ta başlık gönderemez)
        token = app.config["API_TOKEN"]
        if not token or not request.path.startswith("/api/"):
            return None
        if request.method == "GET" and not app.config["REQUIRE_AUTH_FOR_READS"]:
            return None
        given = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(given.encode(), token.encode()):   # sabit zamanlı karşılaştırma
            return error("unauthorized", "Geçersiz veya eksik X-API-Key", 401)
        return None

    # ------------------------------------------------------------------ telemetri yardımcıları
    def telemetry_row_to_dict(row):
        """DB satırını sözleşmedeki telemetri JSON'una çevirir. NULL değerler null kalır (0 yapılmaz)."""
        received = db.parse_iso(row["received_utc"])
        age = None
        if received:
            age = round((db.parse_iso(db.utc_now_iso()) - received).total_seconds(), 2)
        valid = json.loads(row["valid_json"]) if row["valid_json"] else None
        return {
            "demo": False, "device_id": row["device_id"], "boot_id": row["boot_id"], "seq": row["seq"],
            "ts_utc": row["ts_utc"], "age_s": age,
            "values": {"temperature_c": row["temperature_c"], "humidity_pct": row["humidity_pct"],
                       "soil_pct": row["soil_pct"], "light_pct": row["light_pct"],
                       "distance_mm": row["distance_mm"], "battery_v": row["battery_v"]},
            "valid": valid, "error_code": row["error_code"], "units": demo_data.demo_telemetry()["units"],
        }

    def latest_real_telemetry():
        row = conn().execute("SELECT * FROM telemetry WHERE device_id=? ORDER BY ts_utc DESC, id DESC LIMIT 1",
                             (app.config["DEVICE_ID"],)).fetchone()
        return telemetry_row_to_dict(row) if row else None

    def latest_telemetry():
        """Gerçek son telemetri varsa onu, yoksa (DEMO_MODE açıksa) demo veriyi döndürür."""
        real = latest_real_telemetry()
        if real:
            return real
        return demo_data.demo_telemetry(app.config["DEVICE_ID"]) if app.config["DEMO_MODE"] else None

    def row_dict(row):
        return {k: row[k] for k in row.keys()}

    # ------------------------------------------------------------------ GET /api/status
    @app.get("/api/status")
    def api_status():
        """Üç ayrı durum: sunucu, broker, robot verisi tazeliği (plan 2/5)."""
        tel = latest_telemetry()
        stale_limit = app.config["STALE_TELEMETRY_S"]
        dev = conn().execute("SELECT status FROM devices WHERE device_id=?", (app.config["DEVICE_ID"],)).fetchone()
        dev_status = dev["status"] if dev else "unknown"
        if tel is None:
            robot = {"state": "offline" if dev_status == "offline" else "unknown", "telemetry_age_s": None, "stale": True}
        elif tel["demo"]:
            robot = {"state": "demo", "telemetry_age_s": 0.0, "stale": False}
        else:
            stale = tel["age_s"] is None or tel["age_s"] > stale_limit
            if not stale:
                state = "online"
            else:
                state = "offline" if dev_status == "offline" else "stale"
            robot = {"state": state, "telemetry_age_s": tel["age_s"], "stale": stale}
        br = app.extensions.get("bridge")
        broker = br.status() if br else {"state": "disabled", "note": "köprü kapalı (ENABLE_BRIDGE=false)"}
        return jsonify({"server": {"state": "ok", "time_utc": db.utc_now_iso()}, "broker": broker, "robot": robot,
                        "demo_mode": app.config["DEMO_MODE"], "stale_threshold_s": stale_limit,
                        "auth_enabled": bool(app.config["API_TOKEN"]), "control_session": session_public()})

    @app.get("/api/telemetry")
    def api_telemetry():
        tel = latest_telemetry()
        return jsonify(tel) if tel else error("no_data", "Henüz telemetri yok", 404)

    # ------------------------------------------------------------------ tek kontrol oturumu
    def session_public():
        """Oturum bilgisi; session_id GİZLİ tutulur (sadece sahibine verilir)."""
        row = conn().execute("SELECT * FROM control_session WHERE id=1").fetchone()
        left = (row["expires_ms"] - now_ms()) / 1000 if row else 0
        if row and left > 0:
            return {"active": True, "owner": row["owner"], "expires_in_s": round(left, 1)}
        return {"active": False, "owner": None, "expires_in_s": 0}

    @app.get("/api/session")
    def api_session_get():
        return jsonify(session_public())

    @app.post("/api/session")
    def api_session_post():
        """Kontrol oturumu alır ya da (session_id ile) yeniler. Aynı anda tek kişi sürebilir."""
        body = request.get_json(silent=True) or {}
        owner = str(body.get("owner", "dashboard"))[:40]
        want = body.get("session_id")
        lease = app.config["SESSION_LEASE_S"]

        def write(c):
            now = now_ms()
            row = c.execute("SELECT * FROM control_session WHERE id=1").fetchone()
            if row and row["expires_ms"] > now:
                if want and want == row["session_id"]:   # sahibi yeniliyor
                    c.execute("UPDATE control_session SET expires_ms=? WHERE id=1", (now + lease * 1000,))
                    return "renewed", row["session_id"], row["owner"], 0
                return "busy", None, row["owner"], (row["expires_ms"] - now) // 1000
            sid = "s-" + uuid.uuid4().hex[:10]
            c.execute("INSERT INTO control_session(id, session_id, owner, acquired_utc, expires_ms) VALUES (1,?,?,?,?) "
                      "ON CONFLICT(id) DO UPDATE SET session_id=excluded.session_id, owner=excluded.owner, "
                      "acquired_utc=excluded.acquired_utc, expires_ms=excluded.expires_ms",
                      (sid, owner, db.utc_now_iso(), now + lease * 1000))
            return "created", sid, owner, 0

        kind, sid, who, retry = writer.run(write)
        if kind == "busy":
            return error("session_busy", f"Kontrol şu an {who} kişisinde", 409, owner=who, retry_after_s=retry)
        return jsonify({"session_id": sid, "owner": who, "lease_s": lease}), (201 if kind == "created" else 200)

    @app.delete("/api/session")
    def api_session_delete():
        body = request.get_json(silent=True) or {}
        sid = body.get("session_id") or request.headers.get("X-Session-Id")

        def write(c):
            row = c.execute("SELECT * FROM control_session WHERE id=1").fetchone()
            if row and sid and sid == row["session_id"]:
                c.execute("UPDATE control_session SET expires_ms=0 WHERE id=1")
                return True
            return False
        if writer.run(write):
            return jsonify({"released": True})
        return error("not_holder", "Bu oturum kontrolü elinde tutmuyor", 403)

    # ------------------------------------------------------------------ komut doğrulama
    def int_in(v, lo, hi):
        return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi

    def validate_command(p):
        """Gelen JSON'u denetler. (temiz_sözlük, hata_metni) döndürür. Sınırlar config'ten gelir."""
        if not isinstance(p, dict):
            return None, "JSON nesnesi bekleniyor"
        action = p.get("action")
        if action not in app.config["ALLOWED_ACTIONS"]:
            return None, f"action şunlardan biri olmalı: {list(app.config['ALLOWED_ACTIONS'])}"
        c = {"action": action, "direction": None, "speed_pct": None, "duration_ms": None, "plant_id": p.get("plant_id")}
        if action == "move":
            if p.get("direction") not in app.config["ALLOWED_DIRECTIONS"]:
                return None, f"direction şunlardan biri olmalı: {list(app.config['ALLOWED_DIRECTIONS'])}"
            if not int_in(p.get("speed_pct"), 1, app.config["MAX_SPEED_PCT"]):
                return None, f"speed_pct 1..{app.config['MAX_SPEED_PCT']} arasında tam sayı olmalı"
            if not int_in(p.get("duration_ms"), 1, app.config["MAX_MOVE_DURATION_MS"]):
                return None, f"duration_ms 1..{app.config['MAX_MOVE_DURATION_MS']} arasında tam sayı olmalı"
            c.update(direction=p["direction"], speed_pct=p["speed_pct"], duration_ms=p["duration_ms"])
        elif action == "water":
            if not int_in(p.get("duration_ms"), 1, app.config["MAX_WATER_DURATION_MS"]):
                return None, f"water için duration_ms 1..{app.config['MAX_WATER_DURATION_MS']} olmalı"
            c["duration_ms"] = p["duration_ms"]
        if p.get("command_id") is not None and not (isinstance(p["command_id"], str) and ID_RE.match(p["command_id"])):
            return None, "command_id harf/rakam/-/_ içeren en çok 64 karakter olmalı"
        return c, None

    # ------------------------------------------------------------------ POST /api/commands
    @app.post("/api/commands")
    def api_commands_post():
        payload = request.get_json(silent=True)
        clean, err = validate_command(payload)
        if err:
            return error("invalid_command", err, 400)
        command_id = payload.get("command_id") or f"c-{uuid.uuid4().hex[:12]}"
        session_id = payload.get("session_id") if isinstance(payload.get("session_id"), str) else None
        require = app.config["REQUIRE_CONTROL_SESSION"]
        lease_ms = app.config["SESSION_LEASE_S"] * 1000

        def write(c):
            now = now_ms()
            existing = c.execute("SELECT * FROM commands WHERE command_id=?", (command_id,)).fetchone()
            if existing:
                return "dup", row_dict(existing), None
            if require:
                srow = c.execute("SELECT * FROM control_session WHERE id=1").fetchone()
                active = bool(srow and srow["expires_ms"] > now)
                holder = active and session_id == srow["session_id"]
                # DURDURMA komutu güvenlik için oturumsuz da kabul edilir; diğerleri oturum sahibinden gelmeli.
                if clean["action"] != "stop" and not holder:
                    return ("busy", srow["owner"], None) if active else ("nosession", None, None)
                if holder:   # her komut oturum kirasını uzatır
                    c.execute("UPDATE control_session SET expires_ms=? WHERE id=1", (now + lease_ms,))
            ts = db.utc_now_iso()
            c.execute(
                """INSERT INTO commands(command_id, session_id, device_id, action, direction, speed_pct,
                   duration_ms, plant_id, issued_at_ms, expires_at_ms, status, created_utc, updated_utc)
                   VALUES (?,?,?,?,?,?,?,?,?,?, 'queued', ?, ?)""",
                (command_id, session_id or "s-01", app.config["DEVICE_ID"], clean["action"], clean["direction"],
                 clean["speed_pct"], clean["duration_ms"], clean["plant_id"], now, now + app.config["COMMAND_TTL_MS"], ts, ts))
            return "ok", row_dict(c.execute("SELECT * FROM commands WHERE command_id=?", (command_id,)).fetchone()), None

        kind, data, _ = writer.run(write)
        if kind == "dup":
            return error("duplicate_command", "Bu command_id zaten var", 409, command=data)
        if kind == "busy":
            return error("session_busy", f"Kontrol şu an {data} kişisinde", 409, owner=data)
        if kind == "nosession":
            return error("session_required", "Önce POST /api/session ile kontrol oturumu alın", 403)

        br = app.extensions.get("bridge")
        if br is None:   # köprü kapalı (geliştirme/test): komut sadece kaydedilir
            return jsonify({"command_id": command_id, "status": "queued", "demo": True,
                            "note": "köprü kapalı; komut robota gönderilmedi"}), 202
        ok, reason = br.publish_command(data)   # önce DB'ye yazıldı, SONRA yayınlanır (ack hızlı gelirse kayıt hazır)
        if not ok:
            writer.run(lambda c: c.execute("UPDATE commands SET status='failed', reason=?, updated_utc=? WHERE command_id=?",
                                           (reason, db.utc_now_iso(), command_id)))
            return error(reason, "Komut robota iletilemedi", 503, command_id=command_id, status="failed")
        return jsonify({"command_id": command_id, "status": "queued", "demo": False,
                        "note": "202 = sıraya alındı; robot ack'i gelmeden tamamlandı sayılmaz"}), 202

    def command_view(row):
        d = row_dict(row)
        if d["status"] == "queued" and now_ms() > d["expires_at_ms"]:   # süresi dolmuş komut yürütülmez
            d["status"] = "expired"
        return d

    @app.get("/api/commands/<command_id>")
    def api_commands_get(command_id):
        row = conn().execute("SELECT * FROM commands WHERE command_id=?", (command_id,)).fetchone()
        return jsonify(command_view(row)) if row else error("not_found", "Komut bulunamadı", 404)

    @app.get("/api/commands")
    def api_commands_list():
        """Son komutlar (en yeni önce). ?limit=50 (en çok 500). Dashboard komut geçmişi için."""
        try:
            limit = max(1, min(int(request.args.get("limit", 50)), 500))
        except ValueError:
            return error("invalid_param", "limit sayı olmalı", 400)
        rows = conn().execute("SELECT * FROM commands ORDER BY created_utc DESC, rowid DESC LIMIT ?", (limit,)).fetchall()
        return jsonify({"commands": [command_view(r) for r in rows]})

    @app.get("/api/time")
    def api_time():
        """Sunucu saati. Robot/dashboard saat eşlemesi için (komutlar mutlak epoch ms kullanır; saat yoksa sürüş açılmaz)."""
        return jsonify({"epoch_ms": now_ms(), "utc": db.utc_now_iso()})

    # ------------------------------------------------------------------ saksı profilleri
    def validate_plant(p):
        """PUT gövdesini denetler. Eksik alan NULL olur (PUT = tam değiştirme)."""
        if not isinstance(p, dict):
            return None, "JSON nesnesi bekleniyor"
        out = {}
        for key, maxlen in (("name", 64), ("species_note", 200)):
            v = p.get(key)
            if v is not None and (not isinstance(v, str) or len(v) > maxlen):
                return None, f"{key} en çok {maxlen} karakterlik metin olmalı"
            out[key] = v
        for key in ("soil_dry_pct", "soil_wet_pct"):
            v = p.get(key)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100):
                return None, f"{key} 0..100 arasında sayı olmalı"
            out[key] = v
        if out["soil_dry_pct"] is not None and out["soil_wet_pct"] is not None and out["soil_dry_pct"] >= out["soil_wet_pct"]:
            return None, "soil_dry_pct, soil_wet_pct'den küçük olmalı"
        if p.get("water_ms") is not None and not int_in(p["water_ms"], 1, app.config["MAX_WATER_DURATION_MS"]):
            return None, f"water_ms 1..{app.config['MAX_WATER_DURATION_MS']} arasında tam sayı olmalı"
        if p.get("min_wait_s") is not None and not int_in(p["min_wait_s"], 0, 86400):
            return None, "min_wait_s 0..86400 arasında tam sayı olmalı"
        out["water_ms"], out["min_wait_s"] = p.get("water_ms"), p.get("min_wait_s")
        return out, None

    @app.get("/api/plants")
    def api_plants_list():
        return jsonify({"plants": [row_dict(r) for r in conn().execute("SELECT * FROM plants ORDER BY plant_id")]})

    @app.get("/api/plants/<plant_id>")
    def api_plants_get(plant_id):
        row = conn().execute("SELECT * FROM plants WHERE plant_id=?", (plant_id,)).fetchone()
        return jsonify(row_dict(row)) if row else error("not_found", "Saksı bulunamadı", 404)

    @app.put("/api/plants/<plant_id>")
    def api_plants_put(plant_id):
        """Saksı profili oluşturur/günceller. plant_id otomatik tür tanıma anlamına GELMEZ; sadece saksı kimliğidir."""
        if not PLANT_RE.match(plant_id):
            return error("invalid_plant_id", "plant_id küçük harf/rakam/-/_ olmalı (en çok 32)", 400)
        p, err = validate_plant(request.get_json(silent=True))
        if err:
            return error("invalid_plant", err, 400)
        writer.run(lambda c: c.execute(
            """INSERT INTO plants(plant_id, name, species_note, soil_dry_pct, soil_wet_pct, water_ms, min_wait_s)
               VALUES (?,?,?,?,?,?,?) ON CONFLICT(plant_id) DO UPDATE SET name=excluded.name,
               species_note=excluded.species_note, soil_dry_pct=excluded.soil_dry_pct,
               soil_wet_pct=excluded.soil_wet_pct, water_ms=excluded.water_ms, min_wait_s=excluded.min_wait_s""",
            (plant_id, p["name"], p["species_note"], p["soil_dry_pct"], p["soil_wet_pct"], p["water_ms"], p["min_wait_s"])))
        return jsonify(row_dict(conn().execute("SELECT * FROM plants WHERE plant_id=?", (plant_id,)).fetchone()))

    # ------------------------------------------------------------------ görüntüler
    def image_row_to_dict(row):
        """Görüntü satırı -> API JSON'u. Sunucu dosya yolları dışarı verilmez."""
        d = {k: row[k] for k in row.keys() if k not in ("file_path", "json_path")}
        done = d["status"] in ("done", "failed")
        d.update(demo=False, display_failed=bool(d["display_failed"]), image_url=f"/api/images/{d['image_id']}/file",
                 # analiz sürerken sonuç metni yok: dashboard eski sonucu yeni kareye yapıştırmamalı
                 result_text_tr=(demo_data.LABEL_TEXT_TR.get(d["result_label"], "Değerlendirilemedi") if done else None))
        return d

    def fresh_telemetry_exists():
        t = latest_real_telemetry()
        return bool(t and t["age_s"] is not None and t["age_s"] <= app.config["STALE_TELEMETRY_S"])

    @app.post("/api/images")
    def api_images_post():
        """Kamera (3. kişi) JPEG yükler. İki biçim: ham gövde (Content-Type: image/jpeg) ya da multipart 'image' alanı.
        Başlıklar (hepsi opsiyonel): X-Image-Id, X-Plant-Id, X-Robot-State (stationary|moving|unknown), X-Captured-Utc."""
        if "image" in request.files:
            data = request.files["image"].read()
        elif request.mimetype == "image/jpeg":
            data = request.get_data()
        else:
            return error("unsupported_media_type", "image/jpeg gövdesi ya da multipart 'image' alanı bekleniyor", 415)
        if len(data) > app.config["MAX_IMAGE_BYTES"]:
            return error("too_large", f"Görüntü en çok {app.config['MAX_IMAGE_BYTES']} bayt olabilir", 413)
        if len(data) < app.config["MIN_IMAGE_BYTES"]:
            return error("image_too_small", "Görüntü çok küçük/boş", 400)
        if not (data[:3] == b"\xff\xd8\xff" and data.rstrip(b"\x00")[-2:] == b"\xff\xd9"):   # JPEG başlangıç/bitiş işareti
            return error("not_a_jpeg", "Dosya geçerli bir JPEG değil", 400)

        image_id = request.headers.get("X-Image-Id") or request.form.get("image_id") or images.new_image_id()
        if not ID_RE.match(image_id):
            return error("invalid_image_id", "image_id harf/rakam/-/_ olmalı (en çok 64)", 400)
        plant_id = request.headers.get("X-Plant-Id") or request.form.get("plant_id") or None
        if plant_id and not conn().execute("SELECT 1 FROM plants WHERE plant_id=?", (plant_id,)).fetchone():
            return error("unknown_plant", "Bilinmeyen plant_id; önce PUT /api/plants/<id> ile oluşturun", 400)
        robot_state = request.headers.get("X-Robot-State", "unknown").lower()
        if robot_state not in ("stationary", "moving", "unknown"):
            robot_state = "unknown"
        # Güncel robot durumu bilinmiyorsa "dururken çekildi" diye işaretlenmez (plan 10).
        if robot_state == "stationary" and not fresh_telemetry_exists():
            robot_state = "unknown"
        captured = request.headers.get("X-Captured-Utc")
        if not (captured and db.parse_iso(captured)):
            captured = db.utc_now_iso()
        try:
            images.save_upload(data, image_id, plant_id, robot_state, captured)
        except DuplicateImage:
            return error("duplicate_image", "Bu image_id zaten kayıtlı", 409, image_id=image_id)
        images.enqueue(image_id)
        return jsonify({"image_id": image_id, "status": "received", "robot_state": robot_state}), 202

    @app.get("/api/images/latest")
    def api_images_latest():
        """En yeni görüntü (her durumda). status 'received/analyzing' ise sonuç yoktur: eski sonucu bu kareye yapıştırma."""
        plant_id = request.args.get("plant_id")
        q, args = "SELECT * FROM images WHERE 1=1", []
        if plant_id:
            q += " AND plant_id=?"
            args.append(plant_id)
        row = conn().execute(q + " ORDER BY captured_utc DESC, rowid DESC LIMIT 1", args).fetchone()
        if row:
            return jsonify(image_row_to_dict(row))
        if app.config["DEMO_MODE"]:
            return jsonify(demo_data.demo_image(plant_id or "plant01"))
        return error("no_image", "Henüz görüntü yok", 404)

    @app.get("/api/images/<image_id>")
    def api_images_get(image_id):
        row = conn().execute("SELECT * FROM images WHERE image_id=?", (image_id,)).fetchone()
        return jsonify(image_row_to_dict(row)) if row else error("not_found", "image_id bulunamadı", 404)

    @app.get("/api/images/<image_id>/file")
    def api_images_file(image_id):
        row = conn().execute("SELECT file_path FROM images WHERE image_id=?", (image_id,)).fetchone()
        if not row or not row["file_path"] or not os.path.exists(row["file_path"]):
            return error("not_found", "Görüntü dosyası yok", 404)
        return send_file(row["file_path"], mimetype="image/jpeg")

    @app.post("/api/images/<image_id>/displayed")
    def api_images_displayed(image_id):
        """Dashboard 'sonucu aldım' der; 3. kişinin arşiv akışı bunu kullanır. İlk bildirim geçerlidir (tekrar zararsız)."""
        cur = writer.run(lambda c: c.execute(
            "UPDATE images SET displayed_utc=COALESCE(displayed_utc, ?) WHERE image_id=?", (db.utc_now_iso(), image_id)))
        if cur.rowcount == 0:
            return error("not_found", "image_id bulunamadı", 404)
        return jsonify({"image_id": image_id, "displayed": True})

    # ------------------------------------------------------------------ GET /api/history
    @app.get("/api/history")
    def api_history():
        """Parametreler: plant_id, from, to (ISO UTC), limit (varsayılan 200, en çok 1000)."""
        try:
            limit = max(1, min(int(request.args.get("limit", 200)), 1000))
        except ValueError:
            return error("invalid_param", "limit sayı olmalı", 400)
        frm, to, plant_id = request.args.get("from"), request.args.get("to"), request.args.get("plant_id")

        def window(col, q, args, plant=True):
            if frm:
                q += f" AND {col} >= ?"; args.append(frm)
            if to:
                q += f" AND {col} <= ?"; args.append(to)
            if plant_id and plant:      # events tablosunda plant_id yok
                q += " AND plant_id=?"; args.append(plant_id)
            return q, args

        q, a = window("ts_utc", "SELECT * FROM telemetry WHERE device_id=?", [app.config["DEVICE_ID"]])
        tel_rows = conn().execute(q + " ORDER BY ts_utc DESC LIMIT ?", a + [limit]).fetchall()
        q, a = window("captured_utc", "SELECT * FROM images WHERE 1=1", [])
        img_rows = conn().execute(q + " ORDER BY captured_utc DESC LIMIT ?", a + [limit]).fetchall()

        q, a = window("ts_utc", "SELECT * FROM events WHERE device_id=?", [app.config["DEVICE_ID"]], plant=False)
        ev_rows = conn().execute(q + " ORDER BY ts_utc DESC LIMIT ?", a + [limit]).fetchall()
        q, a = window("created_utc", "SELECT * FROM commands WHERE device_id=?", [app.config["DEVICE_ID"]])
        cmd_rows = conn().execute(q + " ORDER BY created_utc DESC LIMIT ?", a + [limit]).fetchall()

        def event_view(r):
            try:
                payload = json.loads(r["payload_json"]) if r["payload_json"] else None
            except ValueError:
                payload = None
            return {"event_id": r["event_id"], "type": r["type"], "ts_utc": r["ts_utc"], "payload": payload}

        telemetry = [telemetry_row_to_dict(r) for r in reversed(tel_rows)]   # eskiden yeniye
        demo = False
        if not telemetry and app.config["DEMO_MODE"]:
            telemetry, demo = demo_data.demo_history(), True
        return jsonify({"demo": demo, "telemetry": telemetry, "images": [image_row_to_dict(r) for r in img_rows],
                        "events": [event_view(r) for r in ev_rows], "commands": [command_view(r) for r in cmd_rows]})

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # host 0.0.0.0: aynı Wi-Fi'deki diğer 3 kişi de bu bilgisayardaki API'ye erişebilsin.
    _app = create_app()

    @atexit.register
    def _shutdown():
        """Ctrl+C / kapanışta köprüyü ve analiz iş parçacığını düzgün durdur (MQTT bağlantısı temiz kapanır)."""
        br = _app.extensions.get("bridge")
        if br:
            br.stop()
        _app.extensions["images"].stop()
    _app.run(host="0.0.0.0", port=5000, debug=False)
