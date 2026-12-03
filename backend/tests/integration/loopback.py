
"""Bellekte çalışan SAHTE BROKER + SAHTE ROBOT (firmware benzetimi).
Gerçek Mosquitto/ESP32 olmadan köprü + API + veritabanı zincirini uçtan uca sınamak için.
Senkron çalışır: publish edilen mesaj aynı çağrıda abonelere teslim edilir (testler deterministik olur)."""
import json
import time


class RC:
    """paho ReasonCode benzeri: yalnız is_failure ve metin gösterimi gerekir."""
    def __init__(self, failure=False):
        self.is_failure = failure

    def __str__(self):
        return "Failure" if self.is_failure else "Success"


class Msg:
    def __init__(self, topic, payload, qos=0, retain=False):
        self.topic, self.payload, self.qos, self.retain = topic, payload, qos, retain


class Info:
    def __init__(self, rc):
        self.rc = rc

    def wait_for_publish(self):
        pass


class FakeBroker:
    def __init__(self):
        self.clients, self.up, self.log = [], True, []

    def publish(self, sender, topic, payload, qos, retain):
        if not self.up:
            return Info(4)                       # MQTT_ERR_NO_CONN
        data = payload.encode() if isinstance(payload, str) else payload
        self.log.append((topic, data))
        for c in list(self.clients):
            if c.connected and any(c.matches(s, topic) for s in c.subs):
                c.on_message(c, None, Msg(topic, data, qos, retain))
        return Info(0)

    def drop(self):
        """Broker kapandı: tüm istemcilerin bağlantısı kopar (paho on_disconnect çağırır)."""
        self.up = False
        for c in self.clients:
            if c.connected:
                c.connected = False
                if c.on_disconnect:
                    c.on_disconnect(c, None, None, RC(True), None)

    def restore(self):
        """Broker geri geldi: paho otomatik yeniden bağlanır; temiz oturum -> abonelikler SIFIRLANMIŞTIR."""
        self.up = True
        for c in self.clients:
            if c.started and not c.connected:
                c._connect()

    def redeliver_last(self, kind):
        """QoS 1 'en az bir kez' teslimatını taklit eder: son mesajı AYNEN bir kez daha teslim et."""
        for topic, data in reversed(self.log):
            if topic.endswith("/" + kind):
                for c in list(self.clients):
                    if c.connected and any(c.matches(s, topic) for s in c.subs):
                        c.on_message(c, None, Msg(topic, data, 1, False))
                return True
        return False


class FakeClient:
    """paho Client'ın köprü/robotun kullandığı kısmının sahtesi."""
    def __init__(self, broker):
        self.broker = broker
        self.connected = self.started = False
        self.subs, self.subscribe_calls = [], 0
        self.on_connect = self.on_disconnect = self.on_message = None
        self.will = None
        broker.clients.append(self)

    # --- paho arayüzü
    def username_pw_set(self, *a, **k): pass
    def reconnect_delay_set(self, *a, **k): pass
    def connect_async(self, *a, **k): pass
    def connect(self, *a, **k): pass
    def will_set(self, topic, payload=None, qos=0, retain=False): self.will = (topic, payload, qos, retain)

    def loop_start(self):
        self.started = True
        if self.broker.up:
            self._connect()

    def loop_stop(self): self.started = False

    def disconnect(self):
        self.connected = False

    def subscribe(self, topic, qos=0):
        self.subs.append(topic)
        self.subscribe_calls += 1

    def publish(self, topic, payload=None, qos=0, retain=False):
        return self.broker.publish(self, topic, payload, qos, retain)

    # --- yardımcılar
    def _connect(self):
        self.connected = True
        self.subs = []                            # temiz oturum: yeniden bağlanınca abonelikler yok
        if self.on_connect:
            self.on_connect(self, None, None, RC(False), None)

    @staticmethod
    def matches(sub, topic):
        return sub == topic or (sub.endswith("/#") and topic.startswith(sub[:-1]))


class FakeRobot:
    """Plandaki sözleşmeye uyan robot firmware benzetimi: süresi dolmuş/tekrar komutu REDDEDER, geçerliyi kabul edip tamamlar.
    auto=False: gelen komutlar bekletilir; process_pending() ile (örn. gecikmeli) işlenir."""
    def __init__(self, broker, device="robot01", auto=True):
        self.device, self.auto = device, auto
        self.seen, self.executed, self.pending = set(), [], []
        self.client = FakeClient(broker)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.will_set(self.t("status"), "offline", 1, True)
        self.client.loop_start()

    def t(self, kind):
        return f"iotprojem/{self.device}/{kind}"

    def _on_connect(self, c, u, f, rc, p):
        c.subscribe(self.t("cmd"), 1)
        c.publish(self.t("status"), "online", 1, True)

    def _on_message(self, c, u, msg):
        cmd = json.loads(msg.payload)
        if self.auto:
            self.handle(cmd)
        else:
            self.pending.append(cmd)

    def process_pending(self):
        items, self.pending = self.pending, []
        for cmd in items:
            self.handle(cmd)

    def ack(self, cid, status, reason=None):
        body = {"command_id": cid, "status": status}
        if reason:
            body["reason"] = reason
        self.client.publish(self.t("ack"), json.dumps(body), 1)

    def handle(self, cmd):
        cid = cmd["command_id"]
        if cid in self.seen:
            return self.ack(cid, "rejected", "duplicate")
        self.seen.add(cid)
        if int(time.time() * 1000) > cmd.get("expires_at_ms", 0):
            return self.ack(cid, "rejected", "expired")
        self.ack(cid, "accepted")
        self.executed.append(cmd)                 # HAREKET/SULAMA gerçekten burada başlardı
        self.ack(cid, "completed")

    def telemetry(self, seq, boot="boot-1", **values):
        body = {"boot_id": boot, "seq": seq, "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                "values": {"temperature_c": 24.0, "humidity_pct": 45.0, "soil_pct": 37.5, "light_pct": 60.0,
                           "distance_mm": 320, "battery_v": 11.8, **values}}
        self.client.publish(self.t("telemetry"), json.dumps(body), 1)

    def status(self, state):
        self.client.publish(self.t("status"), state, 1, True)

    def event(self, event_id, etype="water", **extra):
        self.client.publish(self.t("event"), json.dumps({"event_id": event_id, "type": etype, **extra}), 1)
