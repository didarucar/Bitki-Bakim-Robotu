"""Test istemcisi 1 (ABONE): iotprojem/# konularını dinler ve ekrana yazar.
Kullanım:  python tools/mqtt_test_sub.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paho.mqtt.client as mqtt
from config import Config


def on_connect(client, userdata, flags, reason_code, properties):
    print("Bağlandı:", reason_code)           # 'Success' görmelisin
    client.subscribe("iotprojem/#", qos=1)


def on_message(client, userdata, msg):
    print(f"[{msg.topic}] qos={msg.qos} retain={msg.retain} -> {msg.payload.decode(errors='replace')}")


# Her istemcinin KENDİ client_id'si olmalı; aynı id iki bağlantıyı birbirine attırır.
c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-sub-1")
c.username_pw_set(Config.MQTT_USERNAME, Config.MQTT_PASSWORD)
c.on_connect, c.on_message = on_connect, on_message
c.connect(Config.MQTT_HOST, Config.MQTT_PORT, keepalive=30)
c.loop_forever()
