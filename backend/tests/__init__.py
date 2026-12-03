"""Testleri kişisel ortamdan yalıtır: .env okunmaz, Config ile ilgili ortam değişkenleri temizlenir.
Bu dosya, test modülleri `config`i içe aktarmadan ÖNCE çalışır (python -m unittest ... ile)."""
import os

os.environ["IOTPROJEM_NO_DOTENV"] = "1"
for _k in ("MQTT_HOST", "MQTT_PORT", "MQTT_USERNAME", "MQTT_PASSWORD", "MQTT_CLIENT_ID", "DEVICE_ID",
           "ENABLE_BRIDGE", "BRIDGE_LOCK_PORT", "DB_PATH", "IMAGE_DIR", "API_TOKEN", "REQUIRE_AUTH_FOR_READS",
           "ALLOWED_ORIGINS", "DEMO_MODE", "STALE_TELEMETRY_S", "MAX_SPEED_PCT", "MAX_MOVE_DURATION_MS",
           "MAX_WATER_DURATION_MS", "COMMAND_TTL_MS", "ACK_COMPLETION_GRACE_MS", "REQUIRE_CONTROL_SESSION",
           "SESSION_LEASE_S", "ENABLE_ANALYSIS", "MAX_IMAGE_BYTES", "MIN_IMAGE_BYTES", "DISPLAY_TIMEOUT_S",
           "ANALYSIS_TIMEOUT_S"):
    os.environ.pop(_k, None)
