[api_contract.md](https://github.com/user-attachments/files/35819780/api_contract.md)
# IoTProjem API Sözleşmesi (v1.0 — Gün 4 sonu; en altta Gün 2-4 ekleri var)

Taban adres: `http://<demo-bilgisayar-ip>:5000`. Zamanlar UTC ISO-8601 (`...Z`); panelde Türkiye saati gösterilir.
Bilinmeyen/geçersiz ölçüm **null**'dır, asla 0 değildir. `demo: true` olan veri gerçek veri gibi gösterilmez.
Hata biçimi: `{"error":{"code":"...","message":"..."}}`

## GET /api/status
```json
{"server":{"state":"ok","time_utc":"..."},
 "broker":{"state":"not_connected"},
 "robot":{"state":"demo|online|stale|unknown","telemetry_age_s":0.4,"stale":false},
 "demo_mode":true,"stale_threshold_s":5.0}
```
Üç ayrı durum: sunucu / broker / robot verisi tazeliği (4. kişi ayrı uyarı gösterir).

## GET /api/telemetry
```json
{"demo":true,"device_id":"robot01","boot_id":"...","seq":123,"ts_utc":"...","age_s":0.0,
 "values":{"temperature_c":23.5,"humidity_pct":45.0,"soil_pct":38.0,"light_pct":60.0,"distance_mm":300,"battery_v":11.8},
 "valid":{"temperature_c":true,"...":true},
 "units":{"temperature_c":"°C","humidity_pct":"%RH","soil_pct":"% (kalibrasyona bağlı)","light_pct":"%","distance_mm":"mm","battery_v":"V"}}
```

## POST /api/commands  → 202
İstek:
```json
{"action":"move","direction":"forward","speed_pct":25,"duration_ms":300,"session_id":"s-01","command_id":"opsiyonel"}
```
- `action`: move | stop | measure | water
- move: `direction` forward|backward|left|right, `speed_pct` 1..50, `duration_ms` 1..500
- water: `duration_ms` 1..3000 (üst sınırlar test ayarıdır; asıl sınır firmware'dedir)
- stop/measure: ek alan yok
Cevap 202: `{"command_id":"c-...","status":"queued"}` — **202 yalnız "sıraya alındı"**dır.
Aynı `command_id` tekrar gelirse 409. Geçersiz alan 400.

## GET /api/commands/{id}
Durumlar: `queued → accepted → completed` | `rejected` | `failed` | `expired`.
Tamamlandı yalnız robot ack'inden sonra (Gün 2).

## GET /api/images/latest?plant_id=
`result_label`: `no_symptom | powdery_mildew_suspect | leaf_spot_sign | yellowing_sign | not_assessable`
`result_text_tr`: Belirgin belirti yok / Külleme şüphesi / Yaprak lekesi belirtisi / Sararma belirtisi / Değerlendirilemedi
Alanlar: image_id, plant_id, captured_utc, status, score (doğrulanmadıkça null), model_version, quality_flag, displayed_utc.

## POST /api/images  → 202   (3. kişi kamera → 2. kişi)
Ham gövde `Content-Type: image/jpeg` **ya da** multipart `image` alanı. Başlıklar (opsiyonel):
`X-Image-Id` (yoksa sunucu üretir; harf/rakam/-/_ en çok 64), `X-Plant-Id` (kayıtlı saksı olmalı), `X-Robot-State` (stationary|moving|unknown), `X-Captured-Utc`.
Denetimler: JPEG işaretleri (FFD8FF … FFD9), 128 B – 2 MB; aynı `image_id` → 409; geçersiz → 400/413/415.
Taze telemetri yoksa `stationary` beyanı `unknown`a düşürülür ("dururken çekildi" diye işaretlenmez).
Cevap: `{"image_id":"...","status":"received","robot_state":"unknown"}`. Analiz arka planda; durumlar `received → analyzing → done | failed`.
## GET /api/images/{id}  ·  GET /api/images/{id}/file (JPEG)
`failed` = model hatası/zaman aşımı (quality_flag nedeni yazar: `model_error:…`, `model_timeout`, `file_missing`), etiket `not_assessable`.
`result_text_tr` yalnız `done/failed` iken doludur; **analiz sürerken `null`** → dashboard eski sonucu yeni kareye yapıştırmamalı.
`/api/images/latest` her durumdaki en yeni kareyi döndürür (analizdeki kare dahil).
## POST /api/images/{id}/displayed
4. kişi "sonucu panelde gösterdim" bildirir → 3. kişinin arşiv akışına aktarılır.

## GET /api/history?plant_id=&from=&to=&limit=
`{"demo":bool,"telemetry":[...eskiden yeniye...],"images":[...]}`

## MQTT konuları (Gün 2)
`iotprojem/robot01/{cmd,ack,telemetry,status,event}` — plan PDF'sindeki sözleşmeyle aynıdır.

---
# GÜN 2 EKLERİ — MQTT mesaj biçimleri (1. kişi bunlara göre firmware yazar)

Tüm mesajlar UTF-8 JSON (status hariç düz metin de olur). QoS 1. `cmd` retained=**false**.

## iotprojem/robot01/cmd  (sunucu → robot)
```json
{"command_id":"c-ab12","session_id":"s-01","action":"move","direction":"forward",
 "speed_pct":25,"duration_ms":300,"issued_at_ms":1795420800000,"expires_at_ms":1795420800500}
```
`water` için `duration_ms`; `stop`/`measure` için yalnız command_id/session_id/action. Zamanlar sunucu saatidir.
Robot: `expires_at_ms` geçtiyse, `command_id` daha önce geldiyse veya geçersizse **reddeder**. Kabul edilen hareket yerel zamanlayıcıyla biter.

## iotprojem/robot01/ack  (robot → sunucu)
`{"command_id":"c-ab12","status":"accepted|rejected|completed|failed","reason":"expired"}`
Geçişler: `queued→accepted→completed`; `queued/accepted→rejected|failed|completed`. Tamamlanmış/süresi dolmuş komut geri açılmaz.
`accepted` sonrası 15 sn içinde `completed` gelmezse sunucu `failed / no_completion_ack` yazar.

## iotprojem/robot01/telemetry  (robot → sunucu, ~2 sn)
```json
{"boot_id":"a1b2c3","seq":42,"ts_utc":"2026-11-25T10:00:00.000Z",
 "values":{"temperature_c":24.1,"humidity_pct":46,"soil_pct":null,"soil_raw":2100,"light_pct":61,"distance_mm":320,"battery_v":11.8},
 "valid":{"soil_pct":false},"error_code":"soil_open","plant_id":"plant01"}
```
- Sensör hatası = `null` (asla 0 değil). Sayı olmayan/NaN değer sunucuda NULL olur.
- `boot_id + seq` aynıysa tekrar sayılır ve yok sayılır. Saat yoksa `ts_utc` atlanır → sunucu alış zamanını kullanır (`ts_ms` epoch da kabul).
## iotprojem/robot01/status  (retained, LWT)
`online` / `offline` (düz metin) ya da `{"state":"online"}`. Robot bağlanınca `online` yayınlar, LWT `offline`'dır.
Retained durum tek başına güvenilmez; panel veri tazeliğine (`robot.stale`) ayrıca bakar.
## iotprojem/robot01/event
`{"event_id":"e-001","type":"water|measure|fault","ts_utc":"...", ...}` — `event_id` aynıysa çift kayıt olmaz.

## API değişiklikleri
- `POST /api/commands`: broker kopuksa **503** `broker_unavailable`, komut `failed` olur (bekletilmez).
- `GET /api/status` → `broker.state`: connected | disconnected | not_owner | disabled; `robot.state`: demo | online | stale | offline | unknown.


---
# GÜN 3 EKLERİ

## Kimlik doğrulama
`.env` içinde `API_TOKEN` doluysa **POST/PUT/DELETE** çağrıları `X-API-Key: <anahtar>` başlığı ister (yoksa 401). GET'ler açık
(`REQUIRE_AUTH_FOR_READS=true` ile onlar da kapanır). Kamera ve dashboard aynı anahtarı kullanır; anahtarı koda/Git'e yazmayın.
CORS: `ALLOWED_ORIGINS` ile dashboard adresi sınırlanır (`*` yalnız geliştirme).

## Tek kontrol oturumu (4. kişi için)
- `POST /api/session` `{"owner":"ayse"}` → 201 `{"session_id","lease_s":15}`; başkasında oturum varsa **409 session_busy**.
- Sürerken her komut kirayı uzatır; boştayken `POST /api/session {"session_id":...}` ile yenile (heartbeat, ~5 sn'de bir).
- `DELETE /api/session {"session_id":...}` bırakır. `GET /api/session` → `{"active","owner","expires_in_s"}` (id sızmaz).
- `POST /api/commands` gövdesine `session_id` konur. Oturum yoksa **403 session_required**, başkasınınsa **409 session_busy**.
- **`stop` komutu oturumsuz da kabul edilir** (güvenlik). `/api/status` içinde `control_session` özeti vardır.

## Saksı profilleri
`GET /api/plants`, `GET /api/plants/{id}`, `PUT /api/plants/{id}` (tam değiştirme):
`{"name","species_note","soil_dry_pct":20,"soil_wet_pct":60,"water_ms":1500,"min_wait_s":3600}` — dry < wet, water_ms ≤ 3000.
`plant_id` küçük harf/rakam/-/_ (en çok 32); **tür tanıma değildir**. Bu değerler firmware güvenlik koşullarını aşmaz (1. kişi sınırı belirler).

## Görüntü arşivi
`tmp/<id>.jpg` → analiz → panel `POST /api/images/{id}/displayed` → `archive/<id>.jpg + .json`.
Panel 5 sn (DISPLAY_TIMEOUT_S) içinde bildirmezse yine arşivlenir ve `display_failed=true` kaydı tutulur. Arşivleme bir kez yapılır (çift kayıt yok).

## vision/predict.py sözleşmesi (3. kişi)
`predict(image_path) -> {"label","score"(0..1|None),"model_version","quality_flag"}` — örnek: `tools/example_predict.py`.

## Hata biçimi
Artık bilinmeyen adres 404, yanlış yöntem 405, büyük gövde 413 — hepsi `{"error":{"code","message"}}`.

---
# GÜN 4 EKLERİ (sözleşmenin SON hali: v1.0)

## Yeni/değişen uçlar
- `GET /api/time` → `{"epoch_ms":..., "utc":"..."}`. Robot/dashboard saat eşlemesi için. Komutlar mutlak epoch ms taşır; robotun saati yoksa uzaktan sürüş açılmaz (plan 10). Robot ya NTP kullanır ya da açılışta bu uçla saatini ayarlar.
- `GET /api/commands?limit=50` → `{"commands":[...en yeni önce...]}` (komut geçmişi; süresi dolmuş `queued` komut `expired` görünür).
- `GET /api/history` artık `{"demo","telemetry","images","events","commands"}` döndürür (`from`/`to`/`limit`; `plant_id` telemetri/görüntü/komutlara uygulanır, olaylara uygulanmaz).
- `GET /api/status` → `broker.state`: `connected | disconnected | not_owner | error | disabled`. `error` = paho-mqtt kurulu değil (API çalışır, komutlar 503).

## Güvence özeti (sunucu tarafı, testlerle doğrulandı)
| Durum | Sunucu davranışı |
|---|---|
| Aynı komut iki kez teslim (QoS 1) | Robot reddeder; DB'de tamamlanmış komut geri açılmaz |
| Komut süresi geçti | Robot reddeder; sunucu 1 sn içinde `expired` yapar; geç ack yok sayılır |
| Broker kapalı | Komut 503 + `failed`; **bekletilmez** (eski hareket sonradan çalışmaz) |
| Broker geri geldi | Otomatik yeniden bağlanma + 4 konuya yeniden abonelik |
| Sunucu yeniden açıldı | Bekleyen komutlar `expired/server_restart`; yeniden yayınlanmaz; geçmiş, saksı ve oturum korunur |
| Telemetri tekrarı | `boot_id+seq` ile tek kayıt; sensör hatası `null` |
| Bayat veri | `robot.state` = `stale`; LWT `offline` gelince `offline` |
| Model hatası/zaman aşımı | Kare `failed` + `quality_flag` nedeni; sessizce yutulmaz |
| Panel kapalı | 5 sn sonra arşiv + `display_failed=true`; arşiv bir kez yazılır |
| İkinci `app.py` | Tek köprü kilidi: ikincisinde MQTT kapalı (`not_owner`) |

## Sınırlar (dürüst liste)
- Gerçek Mosquitto/ESP32 ile denenmedi; sunucu tarafı bellek içi sahte broker/robotla sınandı (`tests/integration/`). İlk gerçek bağlantıda `tools/selfcheck.py` ve `fake_robot.py` kullanın.
- Mosquitto ACL dosyası (`mosquitto/acl.conf`) yazıldı ama sınanmadı.
- HTTP üzerinden düz metin (TLS yok), API anahtarı dashboard JS'inde görünür: yalnız yerel Wi-Fi demosu içindir.
- Tek süreç varsayımı: veritabanına yazan tek bir `app.py` olmalıdır.
