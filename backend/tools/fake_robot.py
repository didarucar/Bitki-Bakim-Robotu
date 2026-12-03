
"""SAHTE ROBOT: gerçek ESP32 yokken köprüyü uçtan uca test eder.
  * her 2 sn telemetri yayınlar (seq artar, boot_id sabit),
  * 'online' durumunu retained yayınlar; kopunca broker LWT ile 'offline' yazar,
  * cmd konusunu dinler: süresi dolmuş/tekrar komutu reddeder, geçerliyi kabul edip tamamlar.
Kullanım:  python tools/fake_robot.py            (normal)
           python tools/fake_robot.py --no-ack   (ack göndermez -> 'failed/no_completion_ack' testi)
Robot için ayrı MQTT kullanıcısı varsa .env'ye ROBOT_MQTT_USERNAME / ROBOT_MQTT_PASSWORD ekle."""
import argparse
import json
import os
import sys
import threading
import time
import uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paho.mqtt.client as mqtt
from config import Config

ap = argparse.ArgumentParser()
ap.add_argument("--no-ack", action="store_true")
args = ap.parse_args()

DEV = Config.DEVICE_ID
T = lambda kind: f"iotprojem/{DEV}/{kind}"
boot_id, seq, seen = uuid.uuid4().hex[:8], 0, set()   # seen: işlenmiş command_id'ler (tekrar reddi)

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fake-robot-1")
c.username_pw_set(os.getenv("ROBOT_MQTT_USERNAME", Config.MQTT_USERNAME),
                  os.getenv("ROBOT_MQTT_PASSWORD", Config.MQTT_PASSWORD))
c.will_set(T("status"), "offline", qos=1, retain=True)       # LWT: ani kopmada broker 'offline' yayınlar


def ack(cid, status, reason=None):
    body = {"command_id": cid, "status": status}
    if reason:
        body["reason"] = reason
    c.publish(T("ack"), json.dumps(body), qos=1)
    print(f"  ack -> {body}")


def on_connect(cl, ud, flags, rc, props):
    print("Sahte robot bağlandı:", rc)
    cl.subscribe(T("cmd"), qos=1)
    cl.publish(T("status"), "online", qos=1, retain=True)


def on_message(cl, ud, msg):
    try:
        cmd = json.loads(msg.payload)
        cid = cmd["command_id"]
    except (ValueError, KeyError, TypeError):
        print("Bozuk komut yok sayıldı"); return
    print("Komut geldi:", cmd)
    if args.no_ack:
        return
    if cid in seen:
        ack(cid, "rejected", "duplicate"); return
    seen.add(cid)
    if int(time.time() * 1000) > cmd.get("expires_at_ms", 0):
        ack(cid, "rejected", "expired"); return
    ack(cid, "accepted")
    dur = cmd.get("duration_ms", 100) / 1000 if cmd.get("action") in ("move", "water") else 0.1
    threading.Timer(dur, ack, args=(cid, "completed")).start()   # hareket süresi bitince tamamlandı


c.on_connect, c.on_message = on_connect, on_message
c.connect(Config.MQTT_HOST, Config.MQTT_PORT, keepalive=10)
c.loop_start()
try:
    while True:
        seq += 1
        c.publish(T("telemetry"), json.dumps({
            "boot_id": boot_id, "seq": seq,
            "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "values": {"temperature_c": 24.0, "humidity_pct": 45.0, "soil_pct": 37.5,
                       "light_pct": 60.0, "distance_mm": 320, "battery_v": 11.8}}), qos=1)
        time.sleep(2)
except KeyboardInterrupt:
    c.publish(T("status"), "offline", qos=1, retain=True).wait_for_publish()   # temiz kapanış
    c.loop_stop(); c.disconnect()
