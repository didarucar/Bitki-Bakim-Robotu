
"""Robot hazır değilken dashboard (4. kişi) çalışsın diye ürettiğimiz örnek veriler.
Hepsi "demo": true ile işaretlidir; dashboard bunları gerçek veri gibi göstermemelidir."""
import math
import random
from datetime import datetime, timedelta, timezone

from db import utc_now_iso


def demo_telemetry(device_id="robot01"):
    """Zamanla yavaşça değişen, gerçekçi görünen tek bir telemetri örneği."""
    t = datetime.now(timezone.utc).timestamp()
    return {
        "demo": True,
        "device_id": device_id,
        "boot_id": "demo-boot",
        "seq": int(t) % 100000,
        "ts_utc": utc_now_iso(),
        "age_s": 0.0,
        "values": {
            "temperature_c": round(23.5 + 1.5 * math.sin(t / 60), 1),
            "humidity_pct": round(45 + 5 * math.sin(t / 90), 1),
            "soil_pct": round(38 + 4 * math.sin(t / 120), 1),
            "light_pct": round(60 + 10 * math.sin(t / 45), 1),
            "distance_mm": round(300 + 50 * math.sin(t / 10)),
            "battery_v": round(11.8 - ((t % 3600) / 3600) * 0.2, 2),
        },
        # Hangi alan geçerli? Gerçekte robot sensör hatasında false/null gönderir.
        "valid": {k: True for k in
                  ("temperature_c", "humidity_pct", "soil_pct", "light_pct", "distance_mm", "battery_v")},
        "units": {"temperature_c": "°C", "humidity_pct": "%RH", "soil_pct": "% (kalibrasyona bağlı)",
                  "light_pct": "%", "distance_mm": "mm", "battery_v": "V"},
    }


def demo_history(points=30, step_s=60):
    """Grafik çizimi için geriye dönük örnek seri (en eskiden yeniye)."""
    now = datetime.now(timezone.utc)
    rng = random.Random(42)  # sabit tohum: her çağrıda aynı şekil
    series = []
    for i in range(points):
        ts = now - timedelta(seconds=step_s * (points - 1 - i))
        series.append({
            "demo": True,
            "ts_utc": ts.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "temperature_c": round(23 + rng.uniform(-1, 1), 1),
            "humidity_pct": round(45 + rng.uniform(-4, 4), 1),
            "soil_pct": round(40 - i * 0.2 + rng.uniform(-1, 1), 1),
            "light_pct": round(60 + rng.uniform(-8, 8), 1),
            "distance_mm": round(300 + rng.uniform(-40, 40)),
            "battery_v": round(11.9 - i * 0.003, 2),
        })
    return series


def demo_image(plant_id="plant01"):
    """Dashboard için örnek analiz sonucu. Etiketler kesin teşhis değil, temkinli ifadedir."""
    return {
        "demo": True,
        "image_id": "img-demo-001",
        "plant_id": plant_id,
        "captured_utc": utc_now_iso(),
        "status": "done",
        "result_label": "no_symptom",
        "result_text_tr": "Belirgin belirti yok",
        "score": None,            # model doğrulanmadan skor gösterilmez
        "model_version": "demo-0",
        "quality_flag": "ok",
        "image_url": None,        # gerçek görüntü Gün 3'te /api/images/<id>/file ile gelecek
        "displayed_utc": None,
    }


# Etiket kodu -> ekranda gösterilecek temkinli Türkçe metin (3. ve 4. kişiyle ortak)
LABEL_TEXT_TR = {
    "no_symptom": "Belirgin belirti yok",
    "powdery_mildew_suspect": "Külleme şüphesi",
    "leaf_spot_sign": "Yaprak lekesi belirtisi",
    "yellowing_sign": "Sararma belirtisi",
    "not_assessable": "Değerlendirilemedi",
}
