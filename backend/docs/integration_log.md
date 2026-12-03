[integration_log.md](https://github.com/user-attachments/files/35818944/integration_log.md)
# integration_log.md — ortak birleştirme kaydı

Her ortak oturumun sonunda doldurulur (plan 08). **Kayıt görevi dönüşümlüdür**; bu oturumda kaydı tutan: ______
Açık hata için TEK kod sahibi ve yeniden deneme zamanı yazılır. Kod sahipleri: 1 = robot firmware, 2 = sunucu/API/DB, 3 = kamera/analiz, 4 = dashboard.

| Tarih/saat (TR) | Sınır (ör. MQTT→API) | Beklenen | Görülen | command_id / image_id | Sürüm (commit) | Hata? | Kod sahibi | Yeniden deneme |
|---|---|---|---|---|---|---|---|---|
| | | | | | | | | |

## Hızlı hata ayıklama: veri hangi sınırda kayboluyor?
1. **Robot → MQTT:** `python tools/mqtt_test_sub.py` ile `iotprojem/#` konularında mesaj var mı?
2. **MQTT → API:** `curl localhost:5000/api/telemetry` — `age_s` küçük mü, `demo:false` mi? `/api/status` içinde `broker.state` = connected mı?
3. **Komut:** `curl localhost:5000/api/commands/<id>` — `queued` takılı kalıyorsa robot ack'i gelmiyor (1. kişi); `rejected` + `reason` robotun nedenini söyler.
4. **Görüntü:** `curl localhost:5000/api/images/<id>` — `received` takılıysa analiz kuyruğu/model (3. kişi); `failed` ise `quality_flag` nedenini yazar.
5. **API → Dashboard:** tarayıcı geliştirici araçları > Network: 401 (X-API-Key), 409 (oturum), 403 (oturum yok), CORS hatası (ALLOWED_ORIGINS).
t:5000/api/commands/<id>` — `queued` takılı kalıyorsa robot ack'i gelmiyor (1. kişi); `rejected` + `reason` robotun nedenini söyler.
4. **Görüntü:** `curl localhost:5000/api/images/<id>` — `received` takılıysa analiz kuyruğu/model (3. kişi); `failed` ise `quality_flag` nedenini yazar.
5. **API → Dashboard:** tarayıcı geliştirici araçları > Network: 401 (X-API-Key), 409 (oturum), 403 (oturum yok), CORS hatası (ALLOWED_ORIGINS).
