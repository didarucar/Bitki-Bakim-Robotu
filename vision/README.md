# vision/ — Görüntü işleme ve model (3. kişi)

Robotun kamerasından gelen yaprak fotoğrafında **belirti sınıflandırması** yapar.
Teşhis koymaz; sonuçlar "şüphesi / belirtisi" diye sunulur ve **sulama başlatmaz**.

```
Kamera ESP32-S3 ──HTTP JPEG──▶ backend (2. kişi) ──▶ vision/predict.py ──▶ sonuç ──▶ dashboard (4. kişi) ──▶ arşiv
```

Model: MobileNetV2 (transfer öğrenme), sürüm **v3.0**. Ayrıntı ve sınırlamalar: [`model_card.md`](model_card.md).

## 1. Kurulum

```bash
conda create -n iot python=3.11 -y
conda activate iot
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

## 2. Sık kullanılan komutlar (bu klasörde, `conda activate iot` sonrası)

| Ne | Komut |
|---|---|
| Veriyi eğitim/doğrulama/test olarak ayır | `python veri_ayir.py` |
| Modeli eğit (~45 dk, CPU) | `python train.py` |
| Bir klasördeki fotoğrafları analiz et | `python tahmin.py <klasör>` |
| Aynısı, olası nedenler ve kontrol listesiyle | `python tahmin.py <klasör> --ayrinti` |
| Tek fotoğrafı sunucu sözleşmesiyle analiz et | `python predict.py foto.jpg` |
| Bitkisiz fotoğraf ekle (`veri/ham/bitki_yok/`) | `python bitki_yok_ekle.py` |
| Kamerayı sunucusuz dene (geliştirme alıcısı) | `python goruntu_alici.py` → http://localhost:5000 |
| 20 karelik uçtan uca test (backend çalışırken) | `python uctan_uca_test.py --anahtar <API_TOKEN>` |

## 3. Sunucuya (backend) bağlanma

2. kişinin sunucusu modeli `from vision.predict import predict` ile yükler.

- Sunucuyu **torch kurulu ortamda** çalıştırın: `conda activate iot` → `pip install -r ../backend/requirements.txt`.
- `vision/` reponun kök dizinindedir. Sunucu `backend/` içinden çalıştığı için kök dizin Python yoluna eklenmelidir.
  Backend bu düzeltmeyi içerene kadar:
  ```bash
  # Windows PowerShell (backend klasöründe)
  $env:PYTHONPATH = ".."; python app.py
  # Linux/Mac
  PYTHONPATH=.. python app.py
  ```
  Başlangıçta log'da `Analizör: vision.predict.predict yüklendi` görünmeli. `stub kullanılacak` görünüyorsa model bağlanmamıştır.

### predict() sözleşmesi

```python
predict(image_path) -> {"label": ..., "score": 0..1 | None, "model_version": "v3.0", "quality_flag": ...}
```

| `label` | Ekranda (4. kişi) | Not |
|---|---|---|
| `no_symptom` | Belirgin belirti yok | |
| `powdery_mildew_suspect` | Külleme şüphesi | |
| `leaf_spot_sign` | Yaprak lekesi belirtisi | |
| `yellowing_sign` | Sararma belirtisi | |
| `not_assessable` | Değerlendirilemedi | `score` her zaman `null` |

| `quality_flag` | Anlamı |
|---|---|
| `ok` | Normal sonuç |
| `blurry` | Bulanık (modele sorulmadı) |
| `too_dark` / `too_bright` | Çok karanlık / parlak (modele sorulmadı) |
| `no_leaf` | Karede bitki yok (model `bitki_yok` dedi) |
| `low_confidence` | Model kararsız (skor < eşik 0,65) |
| `unreadable` | Dosya okunamadı |

Olası nedenler, kontrol listesi ve öneri metinleri (panelde gösterilebilir): [`aciklamalar.json`](aciklamalar.json).
Skor "hastalık olasılığı" olarak gösterilmemelidir.

## 4. Dosya haritası

| Dosya | Görev |
|---|---|
| `predict.py` | Sunucu sözleşmesi (İngilizce kodlar) |
| `tahmin.py` | `Analizci`: model yükleme, kalite kontrolü, eşik, açıklamalar; toplu test |
| `train.py` | Eğitim + test metrikleri → `modeller/bitki_v3.pt`, `preprocessing.json`, `metrics.json`, `sonuclar/` |
| `veri_ayir.py` | Grup bazlı bölme → `split.csv`, `split_ozet.json` |
| `metadata.csv` | Her görüntünün kaynağı, lisansı, etiketi, grubu |
| `labels.md` | Sınıf tanımları, kaynaklar, kararlar |
| `aciklamalar.json` | Sonuç başına olası nedenler / kontrol listesi / öneriler |
| `model_card.md` | Yöntem, sonuçlar, sınırlamalar |
| `bitki_yok_ekle.py`, `negatif_olustur.py` | Bitkisiz sınıf verisi |
| `goruntu_alici.py` | Geliştirme için basit alıcı (backend ile aynı anda çalışmaz: ikisi de 5000 portu) |
| `uctan_uca_test.py` | Plan testi: 20 kare kimlik eşleşmesi, çift kayıt, bozuk kare, arşiv |

## 5. Teslim listesi (plan, Görev 3)

- [x] `firmware/camera/` — bkz. `../firmware/camera/README.md`
- [x] `vision/`, `train.py`, model dosyası (`modeller/bitki_v3.pt`), `preprocessing.json`
- [x] Veri kaynak/split listesi: `metadata.csv`, `split.csv`, `split_ozet.json`, `labels.md`
- [x] `model_card.md`, `metrics.json`
- [x] 2. kişiye örnek analiz sonucu ve çalıştırılabilir fonksiyon: `predict.py`
- [x] 4. kişiye etiket açıklamaları: yukarıdaki tablolar + `aciklamalar.json`
- [x] 20 kare uçtan uca test: `uctan_uca_test.py` → `sonuclar/uctan_uca_rapor.md`
- [ ] OV2640 ile robot üzerinde sistematik test (ortak birleştirme)

## 6. Sık sorunlar

| Belirti | Çözüm |
|---|---|
| `No module named 'torch'` | `conda activate iot` yapılmamış |
| `metadata.csv` sayıları farklı (`veri_ayir.py`) | Dosya güncel değil ya da `veri/ham/` klasörleri eksik |
| Sunucuda her kare "Değerlendirilemedi", `quality_flag: no_model` | Sunucu `vision.predict`'i bulamadı → bölüm 3 |
| Kamera `401` alıyor | `secrets.h` → `API_KEY` = sunucunun `API_TOKEN` değeri |
| Kamera `connection refused` | Sunucu kapalı veya `SERVER_URL` adresi değişti |
