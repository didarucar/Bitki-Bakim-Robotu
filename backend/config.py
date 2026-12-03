"""Ortak ayarlar. Tüm değerler .env dosyasından okunur; sır (parola/anahtar) kodda yazmaz."""
import os
from dotenv import load_dotenv

# .env varsa ortam değişkenlerine yükler. Testler IOTPROJEM_NO_DOTENV=1 verir (bkz. tests/__init__.py):
# böylece kişisel .env (API_TOKEN, DEMO_MODE vb.) test sonuçlarını bozmaz.
if os.getenv("IOTPROJEM_NO_DOTENV") != "1":
    load_dotenv()


def _bool(name, default):
    """'true/1/yes' benzeri metni bool'a çevirir."""
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "evet")


class Config:
    # --- MQTT (Gün 2'de köprü kullanacak) ---
    MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
    MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
    MQTT_USERNAME = os.getenv("MQTT_USERNAME", "")
    MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
    DEVICE_ID = os.getenv("DEVICE_ID", "robot01")

    # --- Depolama ---
    DB_PATH = os.getenv("DB_PATH", "data/iotprojem.db")
    IMAGE_DIR = os.getenv("IMAGE_DIR", "data/images")

    # --- Güvenlik (Gün 3) ---
    API_TOKEN = os.getenv("API_TOKEN", "")

    # --- Davranış ---
    DEMO_MODE = _bool("DEMO_MODE", True)
    STALE_TELEMETRY_S = float(os.getenv("STALE_TELEMETRY_S", "5"))

    # --- Komut sınırları (sunucu tarafı ilk savunma; asıl sınır robot firmware'inde) ---
    MAX_SPEED_PCT = int(os.getenv("MAX_SPEED_PCT", "50"))
    MAX_MOVE_DURATION_MS = int(os.getenv("MAX_MOVE_DURATION_MS", "500"))
    MAX_WATER_DURATION_MS = int(os.getenv("MAX_WATER_DURATION_MS", "3000"))
    COMMAND_TTL_MS = int(os.getenv("COMMAND_TTL_MS", "500"))

    # --- Sözleşme sabitleri (ortak teknik sözleşmeyle aynı) ---
    TOPIC_PREFIX = "iotprojem"
    ALLOWED_ACTIONS = ("move", "stop", "measure", "water")
    ALLOWED_DIRECTIONS = ("forward", "backward", "left", "right")

    # --- Gün 2: MQTT köprüsü ---
    ENABLE_BRIDGE = _bool("ENABLE_BRIDGE", True)           # testlerde False
    MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "iotprojem-server-bridge")  # her cihazın id'si farklı olmalı
    BRIDGE_LOCK_PORT = int(os.getenv("BRIDGE_LOCK_PORT", "47231"))  # tek köprü kilidi (yerel port)
    ACK_COMPLETION_GRACE_MS = int(os.getenv("ACK_COMPLETION_GRACE_MS", "15000"))  # accepted'dan sonra completed için tolerans

    # --- Gün 3 ---
    ENABLE_ANALYSIS = _bool("ENABLE_ANALYSIS", True)                 # analiz/arşiv iş parçacığı (testlerde False)
    REQUIRE_CONTROL_SESSION = _bool("REQUIRE_CONTROL_SESSION", True)  # tek kontrol oturumu zorunlu mu
    SESSION_LEASE_S = int(os.getenv("SESSION_LEASE_S", "15"))         # oturum kirası; her komut/yenileme uzatır
    REQUIRE_AUTH_FOR_READS = _bool("REQUIRE_AUTH_FOR_READS", False)   # GET'ler de anahtar istesin mi
    ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*")               # virgülle ayrılmış dashboard adresleri
    MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", "2000000"))
    MIN_IMAGE_BYTES = int(os.getenv("MIN_IMAGE_BYTES", "128"))
    DISPLAY_TIMEOUT_S = float(os.getenv("DISPLAY_TIMEOUT_S", "5"))    # panel kapalıysa bu süre sonra arşivle
    ANALYSIS_TIMEOUT_S = float(os.getenv("ANALYSIS_TIMEOUT_S", "30"))
