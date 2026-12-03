[README.md](https://github.com/user-attachments/files/35819696/README.md)

# IoTProjem — Sunucu / MQTT / API / Veritabanı (2. kişi)

Bitki izleme robotu için sunucu altyapısı: **Flask API + Mosquitto/paho-mqtt köprüsü + SQLite + görüntü analiz/arşiv kuyruğu**.
Sözleşme için `api_contract.md` (diğer 3 kişiye verilecek belge), şema için `schema.sql`.

```
Dashboard (4) ──HTTP──▶ Flask API ──▶ MQTT köprüsü ──MQTT──▶ Mosquitto ◀──▶ Kontrol ESP32 (1)
Kamera ESP32-S3 (3) ──HTTP JPEG──▶ API ──▶ analiz kuyruğu (vision/predict.py) ──▶ arşiv
                                   └──────────── SQLite (tek yazıcı) + data/images ───────────┘
```

## 1. Kurulum (sıfırdan)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate        Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                     # Windows: copy .env.example .env
# .env içinde MQTT_PASSWORD ve API_TOKEN değerlerini doldur; gerçek demoda DEMO_MODE=false yap
```
**Mosquitto** (Windows: mosquitto.org/download · Ubuntu: `sudo apt install mosquitto mosquitto-clients`):
```bash
mosquitto_passwd -c mosquitto/passwd iotprojem_server      # parola = .env'deki MQTT_PASSWORD
mosquitto_passwd    mosquitto/passwd iotprojem_robot       # 1. kişinin firmware'i bu kullanıcıyı kullanır
mosquitto -c mosquitto/mosquitto.conf -v                   # backend/ klasöründen çalıştır
```
Aynı Wi-Fi'deki diğer 3 kişinin erişmesi için güvenlik duvarında **1883** (MQTT) ve **5000** (API) portlarını aç.

## 2. Çalıştırma
```bash
python tools/selfcheck.py     # her şey hazır mı? (paket, .env, broker, giriş)
python app.py                 # API + köprü + analiz iş parçacığı  ->  http://localhost:5000/api/status
```
Log'da `MQTT bağlandı` görmelisin. Ctrl+C ile kapatırsan köprü temiz kapanır.

## 3. Robot/kamera yokken uçtan uca deneme
```bash
python tools/fake_robot.py                       # sahte robot: telemetri + komut/ack  (--no-ack: ack vermez)
python tools/fake_camera.py --plant plant01      # sahte kamera: JPEG yükler
KEY="X-API-Key: <.env'deki API_TOKEN>"
curl -X PUT  localhost:5000/api/plants/plant01 -H "$KEY" -H "Content-Type: application/json" -d '{"name":"Feslegen","water_ms":1500}'
curl -X POST localhost:5000/api/session   -H "$KEY" -H "Content-Type: application/json" -d '{"owner":"ben"}'        # session_id al
curl -X POST localhost:5000/api/commands  -H "$KEY" -H "Content-Type: application/json" \
     -d '{"session_id":"<id>","action":"move","direction":"forward","speed_pct":25,"duration_ms":300}'
curl localhost:5000/api/commands/<command_id>    # queued -> accepted -> completed
curl localhost:5000/api/images/latest            # received -> analyzing -> done
curl -X POST localhost:5000/api/images/<image_id>/displayed -H "$KEY"      # panel gösterdi -> data/images/archive/
```
Denemeler: `fake_robot.py --no-ack` (≈15 sn sonra `failed`) · brokerı kapat (komut 503) · fake_robot'u Ctrl+C (status offline) · `app.py`'yi iki kez aç (ikincisinde MQTT KAPALI).

## 4. Testler
```bash
python -m unittest discover -s tests -t . -v      # 71 test, broker/ESP32 gerekmez (~4 sn)
python -m unittest tests.integration.test_integration -v   # yalnız uçtan uca senaryolar
```
`tests/integration/` bellek içi sahte broker + sahte robotla şunları sınar: komut yaşam döngüsü, QoS 1 tekrar teslim, süresi geçmiş komut,
broker kopması + yeniden abonelik, sunucu yeniden açılışı (eski komut yürütülmez, geçmiş okunur), bayat/offline, tek köprü,
**20 karelik görüntü zinciri** (kimlik eşleşmesi, model hatası, panel kapalıyken arşiv, çift kayıt yok).

## 5. Dosya haritası
| Dosya | Görev |
|---|---|
| `app.py` | Flask API (status, telemetry, commands, session, plants, images, history, time) |
| `bridge.py` | MQTT köprüsü: abonelik, DB yazımı, komut yayını, ack takibi, süre dolumu, tek köprü kilidi |
| `images.py` | Görüntü kaydı, analiz kuyruğu (zaman aşımlı), arşiv, çökme kurtarma |
| `db.py` / `schema.sql` | SQLite, `DbWriter` (tek yazıcı), şema ve otomatik sütun ekleme |
| `config.py` / `.env.example` | Tüm ayarlar (sır yok) |
| `demo_data.py` | DEMO veri (`demo:true`) |
| `mosquitto/` | broker ayarı + konu bazlı yetki (ACL) |
| `tools/` | `selfcheck`, `fake_robot`, `fake_camera`, `mqtt_test_pub/sub`, `backup_db`, `example_predict` |
| `docs/integration_log.md` | Ortak birleştirme kayıt şablonu + hata ayıklama sırası |

## 6. Demo günü kontrol listesi (20. gün: sıfırdan kurulum)
- [ ] Temiz klasörde kurulum adımları (1) çalıştı, `selfcheck.py` HATA vermiyor
- [ ] `.env`: `DEMO_MODE=false`, `API_TOKEN` dolu, `ALLOWED_ORIGINS` dashboard adresi
- [ ] `/api/status`: broker `connected`, robot `online`, `demo_mode:false`
- [ ] Robot kapanınca `offline`/`stale`, geri gelince `online` (dashboard ayrı uyarı gösteriyor)
- [ ] Komut: `queued → accepted → completed`; tarayıcı/Wi-Fi/broker kapatılınca robot ≤500 ms'de duruyor (1. kişi ölçer)
- [ ] 20 kare: kare-sonuç kimliği doğru, çift kayıt yok, `archive/` dolu
- [ ] `app.py` yeniden başlatıldı: geçmiş görünüyor, eski komut çalışmadı
- [ ] `python tools/backup_db.py` ile yedek alındı
- [ ] Herkes kendi README'sini ve `docs/integration_log.md` kaydını tamamladı

## 7. Sık sorunlar
| Belirti | Neden / çözüm |
|---|---|
| `broker.state: error` | `pip install -r requirements.txt` yapılmamış (paho yok) |
| `broker.state: disconnected` | Mosquitto kapalı, parola/kullanıcı yanlış ya da 1883 kapalı → `selfcheck.py` |
| `broker.state: not_owner` | Başka bir `app.py` çalışıyor (tek köprü kuralı); eskisini kapat |
| Komut `queued` takılı | Robot ack göndermiyor (1. kişi) ya da robot `cmd` konusuna abone değil |
| 401 | `X-API-Key` yok/yanlış · 403 `session_required` · 409 `session_busy` (başkası sürüyor) |
| Dashboard'da CORS hatası | `.env` → `ALLOWED_ORIGINS=http://<dashboard-adresi>:<port>` |
| Görüntü hep "Değerlendirilemedi" | `vision/predict.py` yok → stub çalışıyor (3. kişinin modeli bekleniyor) |
| `database is locked` | Aynı DB'ye ikinci süreç yazıyor; yalnız tek `app.py` çalışmalı |

## 8. Sınırlar
Gerçek Mosquitto/ESP32 ile henüz denenmedi (sunucu tarafı bellek içi benzetimle sınandı) · ACL sınanmadı · TLS yok, API anahtarı
dashboard'da görünür (yerel demo) · Flask geliştirme sunucusu (demo yeterli) · tek süreç varsayımı. Ayrıntı: `api_contract.md` sonu.

## 9. Sahiplik
Bu klasördeki sunucu/API/DB hatalarından 2. kişi sorumludur; robot (1), kamera/model (3) ve dashboard (4) hataları sahiplerindedir.
Ortak birleştirmede önce hangi sınırda veri kaybolduğu birlikte bulunur (`docs/integration_log.md`).
