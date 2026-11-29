"""
IoTProjem - 3. kisi - vision/goruntu_alici.py

GELISTIRME ICIN basit goruntu alici.
Gercek sunucu (Flask API + veri tabani) 2. kisinindir. Bu dosya sadece
kamera kodunu test etmek ve veri seti icin fotograf toplamak icindir.
Adres ve alanlar ortak sozlesmeyle ayni: POST /api/images
(X-Image-Id, X-Captured-Utc; X-API-Key gelirse yok sayilir. Cevap 202.)
NOT: 2. kisinin sunucusu (backend/app.py) da 5000 portunu kullanir; ikisi ayni anda calismaz.

Calistirma:
    pip install flask
    python goruntu_alici.py

Sonra tarayicida:  http://localhost:5000
"""

import json
import re
import socket
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

KLASOR = Path(__file__).resolve().parent / "gelen_goruntuler"
KLASOR.mkdir(exist_ok=True)

MAX_BOYUT = 2 * 1024 * 1024          # 2 MB'tan buyuk goruntu kabul edilmez
ID_DESENI = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

app = Flask(__name__)


def _int_veya_none(deger):
    try:
        return int(deger)
    except (TypeError, ValueError):
        return None


@app.post("/api/images")
def goruntu_al():
    if request.mimetype != "image/jpeg":
        return jsonify(hata="Content-Type image/jpeg olmali"), 415

    veri = request.get_data()
    if not veri:
        return jsonify(hata="Bos goruntu"), 400
    if len(veri) > MAX_BOYUT:
        return jsonify(hata="Goruntu cok buyuk"), 413
    if not veri.startswith(b"\xff\xd8"):
        return jsonify(hata="Gecerli bir JPEG degil"), 400

    image_id = request.headers.get("X-Image-Id", "")
    if not ID_DESENI.match(image_id):
        return jsonify(hata="X-Image-Id eksik veya gecersiz"), 400

    jpg_yolu = KLASOR / f"{image_id}.jpg"
    if jpg_yolu.exists():
        return jsonify(hata="Bu image_id zaten var (tekrar gonderim)"), 409

    jpg_yolu.write_bytes(veri)

    yakalanma_ms = _int_veya_none(request.headers.get("X-Captured-At-Ms"))
    meta = {
        "captured_utc": request.headers.get("X-Captured-Utc"),
        "image_id": image_id,
        "robot_id": request.headers.get("X-Robot-Id"),
        "captured_at_ms": yakalanma_ms if yakalanma_ms else None,
        "received_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "width": _int_veya_none(request.headers.get("X-Width")),
        "height": _int_veya_none(request.headers.get("X-Height")),
        "bytes": len(veri),
        "firmware": request.headers.get("X-Firmware"),
        "analysis": None,  # Gorev 5'te model sonucu buraya gelecek
    }
    (KLASOR / f"{image_id}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"[ALINDI] {image_id}  {meta['width']}x{meta['height']}  {len(veri)} bayt")
    # 2. kisinin sunucusuyla ayni cevap kodu: 202 = alindi, analiz sonra
    return jsonify(durum="alindi", image_id=image_id, status="received"), 202


@app.get("/goruntu/<image_id>.jpg")
def goruntu_goster(image_id):
    if not ID_DESENI.match(image_id):
        abort(404)
    return send_from_directory(KLASOR, f"{image_id}.jpg")


@app.get("/")
def ana_sayfa():
    dosyalar = sorted(KLASOR.glob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
    kartlar = "".join(
        f'<figure><img src="/goruntu/{p.stem}.jpg"><figcaption>{p.stem}</figcaption></figure>'
        for p in dosyalar[:24]
    )
    return f"""<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="5"><title>Gelen goruntuler</title>
<style>
 body{{font-family:sans-serif;background:#111;color:#eee;margin:20px}}
 .izgara{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}}
 figure{{margin:0;background:#222;padding:8px;border-radius:8px}}
 img{{width:100%;border-radius:4px}} figcaption{{font-size:12px;margin-top:6px;color:#aaa}}
</style></head><body>
<h2>Gelen goruntuler ({len(dosyalar)} adet) - sayfa 5 sn'de bir yenilenir</h2>
<div class="izgara">{kartlar or "<p>Henuz goruntu yok.</p>"}</div>
</body></html>"""


def yerel_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    ip = yerel_ip()
    print("=" * 60)
    print(" Goruntu alici calisiyor")
    print(f" Goruntuler bu klasore kaydedilecek: {KLASOR}")
    print(f" Tarayicida izle:  http://localhost:5000")
    print(f" secrets.h icine yaz:  http://{ip}:5000/api/images")
    print("=" * 60)
    app.run(host="0.0.0.0", port=5000, debug=False)
