"""Test istemcisi 2 (YAYINCI): örnek bir telemetri mesajı yayınlar.
Kullanım:  python tools/mqtt_test_pub.py"""
import json
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paho.mqtt.client as mqtt
from config import Config

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-pub-1")
c.username_pw_set(Config.MQTT_USERNAME, Config.MQTT_PASSWORD)
c.connect(Config.MQTT_HOST, Config.MQTT_PORT, keepalive=30)
c.loop_start()

msg = {"boot_id": "test-boot", "seq": int(time.time()) % 100000,
       "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
       "values": {"temperature_c": 24.1, "humidity_pct": 46.0, "soil_pct": None,   # None = sensör hatası, 0 değil!
                  "light_pct": 61.0, "distance_mm": 320, "battery_v": 11.8}}
info = c.publish(f"iotprojem/{Config.DEVICE_ID}/telemetry", json.dumps(msg), qos=1, retain=False)
info.wait_for_publish()
print("Yayınlandı:", msg)
c.loop_stop()
c.disconnect()
