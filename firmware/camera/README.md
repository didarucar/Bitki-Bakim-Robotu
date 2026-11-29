# firmware/camera/ — Kamera ESP32-S3 yazılımı (3. kişi)

**Kart:** ESP32-S3 N16R8 CAM (OV2640, pinler ESP32S3_EYE düzeni) · **Sürüm:** camera-0.3

Her 10 saniyede bir fotoğraf çeker, JPEG'e çevirir ve HTTP ile sunucuya gönderir:
`POST /api/images` (2. kişinin backend'i ya da geliştirmede `vision/goruntu_alici.py`).

## Kurulum

1. Arduino IDE → Kart Yöneticisi → **esp32 (Espressif)**.
2. `kamera_gonderici/secrets.example.h` dosyasını aynı klasöre **`secrets.h`** adıyla kopyala ve doldur.
   `secrets.h` Git'e eklenmez (`.gitignore`).
3. Araçlar menüsü:

| Ayar | Değer |
|---|---|
| Board | ESP32S3 Dev Module |
| PSRAM | OPI PSRAM |
| Partition Scheme | Huge APP (3MB No OTA/1MB SPIFFS) |
| Flash Size | 16MB |
| Core Debug Level | None |

4. Yükle, Seri Monitör'ü aç (115200).

## Gönderilen HTTP başlıkları

| Başlık | Değer |
|---|---|
| `Content-Type` | `image/jpeg` |
| `X-Image-Id` | `img-YYYYMMDD-HHMMSS-r01-NNNN` (UTC zaman + kalıcı sıra no) |
| `X-Captured-Utc` | ISO-8601 UTC (NTP alınamazsa gönderilmez) |
| `X-API-Key` | `secrets.h` → `API_KEY` (boşsa gönderilmez) |
| `X-Plant-Id` | `secrets.h` → `PLANT_ID` (boşsa gönderilmez; sunucuda kayıtlı olmalı) |
| `X-Robot-Id`, `X-Width`, `X-Height`, `X-Firmware`, `X-Captured-At-Ms` | Bilgi amaçlı |

`X-Robot-State` gönderilmez: kamera robotun durup durmadığını bilmez (plan: bilinmiyorsa "dururken çekildi" işaretlenmez).

## Seri Monitör komutları

| Yaz + Enter | Etki |
|---|---|
| `c` | Hemen bir fotoğraf çek ve gönder |
| `r` | Sıra numarasını sıfırla (sonraki 0001) |

## Bu karttaki kamera hakkında önemli not

Testte kameranın **D2 veri hattının (GPIO8) zayıf** olduğu ölçüldü (diğer hatlara göre ~15 kat az sinyal).
Bu yüzden JPEG modu çalışmıyor. Geçici çözüm kodda ayarlı:
- `XCLK_HZ 8000000` (8 MHz)
- `PIXFORMAT_YUV422` alınıp kartta JPEG'e çevriliyor (D2 hatası YUV'de yalnız küçük parlaklık farkı yaratıyor)

Yeni bir OV2640 modülü takılırsa `XCLK_HZ 20000000` ve `PIXFORMAT_JPEG` denenebilir (daha hızlı, daha büyük kare).
Kamera arızası şüphesinde: `testler/ESP32S3_Kamera_Test` (PSRAM, sensör, kare yakalama) ve
`testler/ESP32S3_Kamera_Teshis` (JPEG/RGB565 denemesi + her veri pininde sinyal ölçümü).

## Sorun giderme

| Seri Monitör | Neden / çözüm |
|---|---|
| `connection refused` | Sunucu kapalı ya da `SERVER_URL` IP'si değişti (sunucu açılışta adresini yazar) |
| `HTTP 401` | `API_KEY` sunucunun `API_TOKEN`'ı ile aynı değil |
| `HTTP 400` + PLANT_ID uyarısı | `PLANT_ID` sunucuda kayıtlı değil |
| `HTTP 409` | Aynı `image_id` daha önce gönderilmiş |
| `WiFi'ye baglanilamadi` | SSID/şifre; ağ **2,4 GHz** olmalı; okul ağları cihazlar arası trafiği engelleyebilir (telefon hotspot'u dene) |
| `Kamera baslatilamadi: 0x105` | Şerit kablo / pin düzeni |
