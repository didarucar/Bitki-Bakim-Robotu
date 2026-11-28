"""MQTT köprüsü (GÜN 2).

Görevleri:
  * telemetry / status / event / ack konularına abone olur ve DB'ye yazar,
  * dashboard'dan gelen komutu `cmd` konusuna yayınlar (QoS 1, retained=False),
  * bağlantı koparsa kendiliğinden yeniden bağlanır ve her bağlanışta yeniden abone olur,
  * aynı anda TEK köprü çalışsın diye yerel port kilidi kullanır (çift istemci engeli),
  * eski komutun sonradan yürütülmesini önler (açılışta bekleyen komutlar 'expired' yapılır).

paho-mqtt kendi iş parçacığında (loop_start) çalışır; handle_message() paho'dan bağımsız
olduğu için birim testlerde doğrudan çağrılabilir.
"""
import json
import logging
import math
import socket
import threading
import time
from datetime import datetime, timezone

import db

log = logging.getLogger("bridge")

NUM_FIELDS = ("temperature_c", "humidity_pct", "soil_pct", "light_pct", "distance_mm", "battery_v")
ACK_STATES = ("accepted", "rejected", "completed", "failed")
# Hangi ack hangi durumdan sonra kabul edilir (terminal durumlar asla geri alınmaz):
ACK_ALLOWED_FROM = {
    "accepted": ("queued",),
    "rejected": ("queued", "accepted"),
    "completed": ("queued", "accepted"),
    "failed": ("queued", "accepted"),
}


def _num(v):
    """Sadece gerçek sayıyı kabul eder. bool, metin, NaN, sonsuz -> None (0'a ÇEVRİLMEZ)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return float(v)


def _ts_from_message(data, received_iso):
    """Robot saatini kullan (ts_utc ISO ya da ts_ms epoch); yoksa/geçersizse sunucu alış zamanı."""
    ts = data.get("ts_utc")
    if isinstance(ts, str) and db.parse_iso(ts):
        return ts
    ms = data.get("ts_ms")
    if isinstance(ms, (int, float)) and not isinstance(ms, bool) and ms > 1_600_000_000_000:
        return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return received_iso


class MqttBridge:
    def __init__(self, cfg):
        """cfg: Flask app.config (sözlük gibi okunur)."""
        self.cfg = cfg
        self.device = cfg["DEVICE_ID"]
        self.prefix = cfg["TOPIC_PREFIX"]
        self.db_path = cfg["DB_PATH"]
        self.writer = db.DbWriter.get(self.db_path)   # Gün 3: tüm yazmalar tek yazıcıdan
        self.client = None
        self.connected = False
        self.owner = False
        self.stopped = False
        self.error = None            # istemci oluşturulamadıysa (paho yok) neden
        self.last_connect_utc = None
        self.last_message_utc = None
        self._lock_sock = None
        self._sweeper = None

    # ------------------------------------------------------------------ konu adları
    def topic(self, kind):
        return f"{self.prefix}/{self.device}/{kind}"

    # ------------------------------------------------------------------ yaşam döngüsü
    def _acquire_lock(self):
        """Yerel porta bağlanarak tek köprü kilidi alır. İkinci süreç aynı portu alamaz."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", self.cfg["BRIDGE_LOCK_PORT"]))
        except OSError:
            s.close()
            return False
        self._lock_sock = s     # süreç bitince işletim sistemi kilidi bırakır
        return True

    def start(self, client_factory=None):
        """Köprüyü başlatır. Kilit alınamazsa (başka köprü çalışıyor) False döner, MQTT açılmaz.
        client_factory: testlerde sahte MQTT istemcisi vermek için; None ise gerçek paho istemcisi kurulur."""
        if not self._acquire_lock():
            log.warning("Başka bir köprü zaten çalışıyor; bu süreçte MQTT KAPALI (geliştirme yeniden yükleyicisi?).")
            return False
        self.owner = True
        self.expire_orphans()    # önceki çalışmadan kalan bekleyen komutları yürütme

        try:
            if client_factory is None:
                import paho.mqtt.client as mqtt   # tembel import: testler paho olmadan da çalışır

                def client_factory():
                    return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.cfg["MQTT_CLIENT_ID"])
            c = client_factory()
        except Exception as e:   # paho kurulu değil ya da sürüm uyumsuz: API yine çalışır, komutlar 503 döner
            self.error = f"{type(e).__name__}: {e}"
            log.error("MQTT istemcisi kurulamadı (pip install -r requirements.txt yapıldı mı?): %s", self.error)
            return False
        if self.cfg["MQTT_USERNAME"]:
            c.username_pw_set(self.cfg["MQTT_USERNAME"], self.cfg["MQTT_PASSWORD"])
        c.reconnect_delay_set(min_delay=1, max_delay=30)   # kopunca 1..30 sn aralıkla dener
        c.on_connect = self._on_connect
        c.on_disconnect = self._on_disconnect
        c.on_message = self._on_message
        self.client = c
        c.connect_async(self.cfg["MQTT_HOST"], self.cfg["MQTT_PORT"], keepalive=30)
        c.loop_start()

        self._sweeper = threading.Thread(target=self._sweep_loop, daemon=True)
        self._sweeper.start()
        return True

    def stop(self):
        self.stopped = True
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
        if self._lock_sock:
            self._lock_sock.close()
        self.connected = False

    # ------------------------------------------------------------------ paho geri çağrıları
    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("MQTT bağlantısı reddedildi: %s", reason_code)
            self.connected = False
            return
        self.connected = True
        self.last_connect_utc = db.utc_now_iso()
        log.info("MQTT bağlandı (%s)", self.cfg["MQTT_HOST"])
        # Temiz oturum olduğu için HER bağlanışta yeniden abone olunur (yeniden abonelik).
        for kind in ("telemetry", "status", "event", "ack"):
            client.subscribe(self.topic(kind), qos=1)

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties):
        self.connected = False
        log.warning("MQTT bağlantısı koptu: %s (paho otomatik yeniden deneyecek)", reason_code)

    def _on_message(self, client, userdata, msg):
        self.handle_message(msg.topic, msg.payload)

    # ------------------------------------------------------------------ mesaj işleme
    def handle_message(self, topic, payload):
        """Konuya göre ilgili işleyiciyi çağırır. Hiçbir hata köprüyü çökertmez."""
        try:
            self.last_message_utc = db.utc_now_iso()
            parts = topic.split("/")
            if len(parts) != 3 or parts[0] != self.prefix or parts[1] != self.device:
                log.warning("Beklenmeyen konu: %s", topic)
                return
            kind = parts[2]
            text = payload.decode("utf-8", errors="strict") if isinstance(payload, (bytes, bytearray)) else payload
            if kind == "status":
                self._handle_status(text)
                return
            data = json.loads(text)
            if not isinstance(data, dict):
                log.warning("%s: JSON nesnesi bekleniyordu", kind)
                return
            handler = {"telemetry": self._handle_telemetry, "event": self._handle_event,
                       "ack": self._handle_ack}.get(kind)
            if handler:
                handler(data)
        except (ValueError, UnicodeDecodeError) as e:     # bozuk JSON / bozuk bayt
            log.warning("Bozuk mesaj atıldı (%s): %s", topic, e)
        except Exception:                                  # beklenmeyen hata: logla, devam et
            log.exception("Mesaj işlenirken hata (%s)", topic)

    def _handle_telemetry(self, data):
        received = db.utc_now_iso()
        values = data.get("values") if isinstance(data.get("values"), dict) else data
        valid_in = data.get("valid") if isinstance(data.get("valid"), dict) else {}
        row, valid = {}, {}
        for f in NUM_FIELDS:
            v = _num(values.get(f))
            if valid_in.get(f) is False:      # robot "bu alan geçersiz" dediyse değer ne olursa olsun NULL
                v = None
            row[f] = v
            valid[f] = v is not None
        soil_raw = values.get("soil_raw")
        soil_raw = int(soil_raw) if isinstance(soil_raw, int) and not isinstance(soil_raw, bool) else None
        seq = data.get("seq") if isinstance(data.get("seq"), int) and not isinstance(data.get("seq"), bool) else None
        boot_id = data.get("boot_id") if isinstance(data.get("boot_id"), str) else None
        error_code = data.get("error_code") if isinstance(data.get("error_code"), str) else None
        plant_id = data.get("plant_id") if isinstance(data.get("plant_id"), str) else None

        def write(conn):
            if plant_id:   # bilinmeyen plant_id yabancı anahtar hatası vermesin diye otomatik oluştur
                conn.execute("INSERT OR IGNORE INTO plants(plant_id, name) VALUES (?, ?)", (plant_id, plant_id))
            cur = conn.execute(
                """INSERT OR IGNORE INTO telemetry(device_id, boot_id, seq, ts_utc, received_utc,
                   temperature_c, humidity_pct, soil_pct, soil_raw, light_pct, distance_mm, battery_v,
                   valid_json, error_code, plant_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (self.device, boot_id, seq, _ts_from_message(data, received), received,
                 row["temperature_c"], row["humidity_pct"], row["soil_pct"], soil_raw,
                 row["light_pct"], row["distance_mm"], row["battery_v"], json.dumps(valid), error_code, plant_id))
            if cur.rowcount == 0:
                log.info("Tekrarlanan telemetri yok sayıldı (boot=%s seq=%s)", boot_id, seq)
            else:
                conn.execute("UPDATE devices SET last_seen_utc=?, status='online' WHERE device_id=?",
                             (received, self.device))

        self.writer.run(write)

    def _handle_status(self, text):
        """Status düz metin ('online'/'offline') ya da JSON ({"state":"online"}) olabilir."""
        state = text.strip().strip('"').lower()
        if text.strip().startswith("{"):
            obj = json.loads(text)
            state = str(obj.get("state", obj.get("status", ""))).lower()
        if state not in ("online", "offline"):
            log.info("Status mesajı online/offline değil, yok sayıldı: %r", text[:80])
            return
        self.writer.run(lambda conn: conn.execute(
            "UPDATE devices SET status=?, last_seen_utc=? WHERE device_id=?",
            (state, db.utc_now_iso(), self.device)))

    def _handle_event(self, data):
        event_id, etype = data.get("event_id"), data.get("type")
        if not isinstance(event_id, str) or not isinstance(etype, str):
            log.warning("event: event_id ve type metin olmalı")
            return
        # event_id PRIMARY KEY + INSERT OR IGNORE -> aynı olay tekrar gelirse çift kayıt olmaz
        self.writer.run(lambda conn: conn.execute(
            "INSERT OR IGNORE INTO events(event_id, device_id, type, payload_json, ts_utc) VALUES (?,?,?,?,?)",
            (event_id, self.device, etype, json.dumps(data), _ts_from_message(data, db.utc_now_iso()))))

    def _handle_ack(self, data):
        cid, status = data.get("command_id"), data.get("status")
        if not isinstance(cid, str) or status not in ACK_STATES:
            log.warning("ack geçersiz: %s", data)
            return
        reason = data.get("reason") if isinstance(data.get("reason"), str) else None
        allowed = ACK_ALLOWED_FROM[status]
        # Sadece izinli önceki durumlardan geçiş: tamamlanmış/süresi dolmuş komut geri açılmaz.
        marks = ",".join("?" * len(allowed))
        cur = self.writer.run(lambda conn: conn.execute(
            f"UPDATE commands SET status=?, reason=?, updated_utc=? "
            f"WHERE command_id=? AND device_id=? AND status IN ({marks})",
            (status, reason, db.utc_now_iso(), cid, self.device, *allowed)))
        if cur.rowcount == 0:
            log.info("ack yok sayıldı (bilinmeyen komut ya da geçersiz geçiş): %s -> %s", cid, status)

    # ------------------------------------------------------------------ komut yayını
    def publish_command(self, cmd):
        """Komutu robota yollar. (başarılı_mı, neden) döndürür.
        Broker yoksa komut BEKLETİLMEZ: eski hareket komutunun sonradan çalışması tehlikelidir."""
        if not (self.owner and self.client and self.connected):
            return False, "broker_unavailable"
        payload = {k: cmd[k] for k in ("command_id", "session_id", "action", "direction", "speed_pct",
                                       "duration_ms", "issued_at_ms", "expires_at_ms") if cmd.get(k) is not None}
        info = self.client.publish(self.topic("cmd"), json.dumps(payload), qos=1, retain=False)
        if info.rc != 0:
            return False, "publish_failed"
        return True, None

    # ------------------------------------------------------------------ süre dolumu
    def expire_orphans(self):
        """Açılışta bekleyen (queued/accepted) komutları 'expired' yap: yeniden açılışta eski komut yürütülmez."""
        self.writer.run(lambda conn: conn.execute(
            "UPDATE commands SET status='expired', reason='server_restart', updated_utc=? "
            "WHERE status IN ('queued','accepted')", (db.utc_now_iso(),)))

    def expire_due(self, now_ms=None):
        """TTL'i dolmuş 'queued' komutu 'expired'; çok uzun süredir tamamlanmayan 'accepted' komutu 'failed' yapar."""
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        def write(conn):
            conn.execute("UPDATE commands SET status='expired', reason='ttl_elapsed', updated_utc=? "
                         "WHERE status='queued' AND expires_at_ms < ?", (db.utc_now_iso(), now_ms))
            conn.execute("UPDATE commands SET status='failed', reason='no_completion_ack', updated_utc=? "
                         "WHERE status='accepted' AND expires_at_ms < ?",
                         (db.utc_now_iso(), now_ms - self.cfg["ACK_COMPLETION_GRACE_MS"]))
        self.writer.run(write)

    def _sweep_loop(self):
        while not self.stopped:
            try:
                self.expire_due()
            except Exception:
                log.exception("expire_due hatası")
            time.sleep(1)

    # ------------------------------------------------------------------ /api/status için
    def status(self):
        if self.error:
            state = "error"
        elif not self.owner:
            state = "not_owner"
        elif self.stopped:
            state = "stopped"
        else:
            state = "connected" if self.connected else "disconnected"
        return {"state": state, "error": self.error, "last_connect_utc": self.last_connect_utc,
                "last_message_utc": self.last_message_utc, "host": self.cfg["MQTT_HOST"]}
