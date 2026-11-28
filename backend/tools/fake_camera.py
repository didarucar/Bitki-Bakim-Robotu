"""SAHTE KAMERA: 3. kişinin ESP32-S3'ü yokken görüntü yükleme zincirini dener (yalnız standart kütüphane).
Kullanım:  python tools/fake_camera.py [dosya.jpg] [--plant plant01]
Dosya verilmezse küçük sahte bir JPEG üretilir (analiz stub'ı 'Değerlendirilemedi' der; gerçek model vision/predict.py ile gelir)."""
import argparse
import os
import sys
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Config

ap = argparse.ArgumentParser()
ap.add_argument("file", nargs="?")
ap.add_argument("--plant", default=None)
ap.add_argument("--url", default="http://localhost:5000/api/images")
args = ap.parse_args()

data = open(args.file, "rb").read() if args.file else b"\xff\xd8\xff" + os.urandom(400) + b"\xff\xd9"
headers = {"Content-Type": "image/jpeg", "X-Robot-State": "stationary"}
if Config.API_TOKEN:
    headers["X-API-Key"] = Config.API_TOKEN
if args.plant:
    headers["X-Plant-Id"] = args.plant
req = urllib.request.Request(args.url, data=data, headers=headers, method="POST")
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        print(r.status, r.read().decode())
except urllib.error.HTTPError as e:
    print(e.code, e.read().decode())
