"""Kurulum öz-denetimi: 'sıfırdan kurulum' gününde ve her demo öncesi çalıştırın.  python tools/selfcheck.py
Her satır OK / UYARI / HATA yazar; HATA varsa çıkış kodu 1 olur."""
import importlib
import os
import socket
import sys
import threading
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

results = []


def check(name, status, detail=""):
    results.append(status)
    print(f"[{status:5}] {name}" + (f" — {detail}" if detail else ""))


check("Python >= 3.9", "OK" if sys.version_info >= (3, 9) else "HATA", sys.version.split()[0])
for mod in ("flask", "dotenv", "paho.mqtt.client"):
    try:
        importlib.import_module(mod)
        check(f"modül {mod}", "OK")
    except ImportError:
        check(f"modül {mod}", "HATA", "pip install -r requirements.txt")

from config import Config
check(".env dosyası", "OK" if os.path.exists(".env") else "UYARI", "yoksa .env.example'ı .env olarak kopyala")
pw_ok = bool(Config.MQTT_PASSWORD) and "BURAYA" not in Config.MQTT_PASSWORD
check("MQTT_PASSWORD", "OK" if pw_ok else "HATA", "" if pw_ok else "doldurulmamış (.env)")
tok_ok = bool(Config.API_TOKEN) and Config.API_TOKEN != "degistir-beni"
check("API_TOKEN", "OK" if tok_ok else "UYARI", "" if tok_ok else "boş/varsayılan: yazma uçları korumasız")
check("DEMO_MODE", "UYARI" if Config.DEMO_MODE else "OK",
      "açık: robot verisi yoksa DEMO veri gösterilir (gerçek demoda DEMO_MODE=false)" if Config.DEMO_MODE else "")

folder = os.path.dirname(Config.DB_PATH) or "."
os.makedirs(folder, exist_ok=True)
check("veritabanı klasörü yazılabilir", "OK" if os.access(folder, os.W_OK) else "HATA", folder)

try:
    socket.create_connection((Config.MQTT_HOST, Config.MQTT_PORT), 2).close()
    check(f"broker erişilebilir ({Config.MQTT_HOST}:{Config.MQTT_PORT})", "OK")
    try:
        import paho.mqtt.client as mqtt
        done, box = threading.Event(), {}

        def on_connect(c, u, f, rc, p):
            box["rc"] = rc
            done.set()
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="selfcheck")
        c.username_pw_set(Config.MQTT_USERNAME, Config.MQTT_PASSWORD)
        c.on_connect = on_connect
        c.connect(Config.MQTT_HOST, Config.MQTT_PORT, 5)
        c.loop_start()
        ok = done.wait(5) and not box["rc"].is_failure
        c.loop_stop(); c.disconnect()
        check("MQTT kullanıcı/parola girişi", "OK" if ok else "HATA", str(box.get("rc", "cevap yok")))
    except ImportError:
        pass
except OSError as e:
    check(f"broker erişilebilir ({Config.MQTT_HOST}:{Config.MQTT_PORT})", "HATA", f"{e} — Mosquitto çalışıyor mu?")

try:
    with urllib.request.urlopen("http://localhost:5000/api/status", timeout=3) as r:
        check("API (localhost:5000)", "OK", f"HTTP {r.status}")
except Exception as e:
    check("API (localhost:5000)", "UYARI", f"çalışmıyor olabilir: {e}")

errors = results.count("HATA")
print(f"\nÖzet: {results.count('OK')} OK, {results.count('UYARI')} uyarı, {errors} hata")
sys.exit(1 if errors else 0)
