# Model Kartı — Bitki Belirti Sınıflandırıcı v4.0

**Sahibi:** 3. kişi (kamera ve görüntü işleme)
**Tarih:** 1 Aralık 2026 (v4.0) · 28 Kasım 2026 (v3.0)
**Dosyalar:** `modeller/bitki_v4.pt` (yedek: `modeller/bitki_v3.pt`, `preprocessing_v3.json`), `preprocessing.json`, `metrics.json`, `aciklamalar.json`

> ⚠️ Bu model **hastalık teşhisi koymaz**. Yaprakta görünen bazı belirtileri
> sınıflandırır. Sonuçlar "şüphesi / belirtisi" diye sunulmalı, **olasılık
> skoru "hastalık olasılığı" olarak gösterilmemeli**. Kamera sonucu tek başına
> sulama başlatmaz.


## v4.0 — Robot kamerasına (OV2640) uyarlama · 1 Aralık 2026

### Neden gerekti?
Laboratuvardaki difenbahya ile yapılan ilk gerçek kamera testinde v3:
- saksı ve bitkinin göründüğü karelere **"bitki yok"** dedi (0415, 0418, 0419),
- difenbahyanın **doğal alacalı desenini** "yaprak lekesi" sandı (0417: %92).

Nedeni: v3 yalnız telefon/internet fotoğraflarıyla eğitildi. OV2640 görüntüsü mavi/mor kaymalı,
soluk, düşük kontrastlı, geniş açılı ve düşük çözünürlüklü.

### Ne yapıldı?
| Adım | Dosya |
|---|---|
| OV2640 görüntüsünü taklit eden dönüşüm (renk kayması, soluklaştırma, fıçı bükülmesi, bulanıklık, gürültü, JPEG) | `kamera_benzetimi.py` |
| 6 telefon fotoğrafından (difenbahya) elle seçilen bölgelerden **261 kamera benzetimli örnek**. Belirti olan kırpmalar belirtiyi mutlaka içerir | `ek_veri_olustur.py`, `veri/ham/difenbahya/ek_veri.csv`, `sonuclar/ek_veri_bolgeler.jpg` |
| Gerçek kameradan 8 bitkisiz kare eğitime eklendi | `veri/ham/kamera_ov2640/bitki_yok_egitim/` |
| v3 ağırlıklarından ince ayar: ilk 10 katman donuk, 7 epok, eğitimin yarısında rastgele kamera benzetimi, sınıf ağırlıklı kayıp | `train_v4.py` |
| Model seçimi: normal doğrulama F1 + kamera benzetimli doğrulama F1 ortalaması (en iyi: epok 2) | `metrics.json` |

**Etiket kararları (difenbahya):** açık sarı/beyaz alacalı desen = doğal → `belirgin_belirti_yok`;
kahverengi kuru doku (kenar kuruması, kurumuş yapraklar) → `yaprak_lekesi_belirtisi`;
sarkmış, soluk yaprak → `sararma_belirtisi`. Ek örneklerin tamamı **yalnız eğitimde**; doğrulama ve test değişmedi.

### Sonuçlar (v3 → v4)
| Ölçüm | v3.0 | v4.0 |
|---|---|---|
| Test makro F1 (145 görüntü) | 0,917 | **0,919** |
| Test doğruluk | 0,910 | **0,917** |
| Eşik | 0,65 | **0,85** (daha temkinli) |
| Eşikle sonuç verilen oran | %97 | %88 |
| Sonuç verilenlerde doğruluk | %92 | **%95** |
| Kamera benzetimli test makro F1 | — (doğrulamada 0,825) | **0,891** |
| **Gerçek kamera kareleri (15)** | 10/15 | **15/15** |

Gerçek kamera ayrıntısı (`sonuclar/v4_kamera_testi.csv`): bitkisiz 9 karenin 9'u "bitki yok";
yakın sağlıklı yaprak 2/2 "belirgin belirti yok" (v3: leke/düşük güven); saksılı genel kareler
artık "bitki yok" değil (2'si düşük güven, 1'i sarkmış yaprak için "sararma belirtisi").

### v4 sınırlamaları (dürüst not)
- Gerçek kamera testi **küçük** (15 kare) ve bitki kareleri eğitimdeki fotoğraflarla **aynı bitkiden**.
  Başka türlerde kamera başarısı henüz ölçülmedi.
- Ek veri 6 fotoğraftan türetildi; aynı yaprakların farklı kırpmaları. Gerçek kamerayla
  çekilmiş etiketli kareler toplandıkça (hedef: sınıf başına 30+) yeniden eğitilmeli.
- Eşik yükseldiği için genel (uzak) karelerde "düşük güven" daha sık çıkar. Robot yaprağa
  20–30 cm yaklaşıp çektiğinde sonuç daha güvenilir.
- "Kenar kuruması" ayrı sınıf değil; `yaprak_lekesi_belirtisi` içinde. Panel metni
  "Leke / kuruma belirtisi" olarak güncellenebilir (2. kişi, `LABEL_TEXT_TR`).

## 1. Model ne yapar?

Bir fotoğrafı aşağıdaki sonuçlardan birine ayırır:

| Sonuç | Ekranda |
|---|---|
| `belirgin_belirti_yok` | Belirgin belirti yok |
| `kulleme_suphesi` | Külleme şüphesi |
| `yaprak_lekesi_belirtisi` | Yaprak lekesi belirtisi |
| `sararma_belirtisi` | Sararma belirtisi |
| `degerlendirilemedi` | Değerlendirilemedi (neden: `bitki_yok`, `bulanik`, `cok_karanlik`, `cok_parlak`, `dusuk_guven`) |

Her sonuçla birlikte `aciklamalar.json`'dan **olası nedenler, kontrol listesi ve öneriler**
döner (örneğin yaprak lekesinde mantar/bakteri lekesi ile güneş yanığını ayırt etme ipuçları).
Bu metinler kullanıcının kontrol etmesi içindir; model nedeni görmez.

## 2. Yöntem

- **Mimari:** MobileNetV2 (ImageNet ön eğitimli), son katman 5 sınıfa değiştirildi
  (4 belirti sınıfı + `bitki_yok` reddetme sınıfı).
- **Eğitim:** 8 epok yalnızca son katman (lr 1e-3) + 12 epok tüm ağ (lr 1e-4), Adam,
  sınıf ağırlıklı çapraz entropi. En iyi epok doğrulama makro-F1'e göre seçildi (epok 20).
- **Veri artırma (yalnızca eğitimde):** rastgele kırpma, yatay çevirme, ±15° döndürme, renk oynatma.
- **Ön işleme:** 256 → 224 merkez kırpma → ImageNet normalizasyonu (`preprocessing.json`).
- **Değerlendirilemedi kuralları (sırayla):**
  1. Parlaklık < 35 veya > 225 → `cok_karanlik` / `cok_parlak`
  2. Bulanıklık (Laplace varyansı) < 30 → `bulanik`
  3. Model `bitki_yok` seçerse → `bitki_yok`
  4. En yüksek olasılık < **0,65** → `dusuk_guven`
  Eşik, doğrulama verisinde "doğru +1, yanlış −2, red 0" puanını en yüksek yapan en temkinli değerdir.
- **Tekrarlanabilirlik:** Sabit tohum (42), grup bazlı sabit bölme.
- **Eğitim süresi:** ~45 dk (dizüstü bilgisayar, yalnızca CPU).

## 3. Veri (toplam 971 görüntü)

| Sınıf | Eğitim | Doğrulama | Test | Kaynaklar |
|---|---|---|---|---|
| Belirgin belirti yok | 246 | 53 | 53 | Ekip saksı fotoğrafları (5 tür) + PlantDoc |
| Külleme şüphesi | 112 | 24 | 24 | İnternet (Afrika menekşesi) + PlantDoc (kabak) |
| Yaprak lekesi belirtisi | 142 | 31 | 30 | İnternet (Barış çiçeği) + PlantDoc (domates, biber) |
| Sararma belirtisi | 53 | 11 | 11 | PlantDoc (domates) + 2 ekip/internet |
| Bitki yok | 127 | 27 | 27 | COCO, OV2640 benzeri kopyalar, yapay yüzeyler, ekip |

- Ayrıntılar ve lisanslar: `labels.md`, `metadata.csv`. Bölme: `split.csv`, `split_ozet.json`.
- Aynı saksı / çekim serisi / görüntünün bozulmuş kopyası iki bölüme düşmez.
- Testteki ekip sağlıklı örnekleri, **eğitimde hiç görülmemiş bir bitkidir** (Antoryum).

## 4. Sonuçlar (test, 145 görüntü)

| Sınıf | Precision | Recall | F1 | Örnek |
|---|---|---|---|---|
| Belirgin belirti yok | 0,84 | 0,92 | 0,88 | 53 |
| Külleme şüphesi | 1,00 | 0,92 | 0,96 | 24 |
| Yaprak lekesi belirtisi | 0,87 | 0,90 | 0,89 | 30 |
| Sararma belirtisi | 1,00 | 0,82 | 0,90 | 11 |
| Bitki yok | 1,00 | 0,93 | 0,96 | 27 |
| **Makro ortalama** | **0,94** | **0,90** | **0,92** | 145 |

Doğruluk: **%91**. Eşik 0,65 ile testin %97'sine sonuç verildi; sonuç verilenlerde doğruluk %92.

Karışıklık matrisi (satır = gerçek, sütun = tahmin; sırayla sağlıklı, külleme, leke, sararma, bitki yok):

```
[[49  0  4  0  0]
 [ 2 22  0  0  0]
 [ 3  0 27  0  0]
 [ 2  0  0  9  0]
 [ 2  0  0  0 25]]
```

**Hata türleri:**
- **Kaçırılan belirti (7):** 2 külleme, 3 leke, 2 sararma "belirgin belirti yok" sanıldı. En önemli hata türü.
- **Yanlış alarm (4):** 4 sağlıklı yaprağa "yaprak lekesi" dendi.
- **Bitkisiz kare kaçağı (2):** 2 bitkisiz görüntüye "belirgin belirti yok" dendi.
- Hata örnekleri: `sonuclar/test_hatalari.csv`, matris görseli: `sonuclar/karisiklik_matrisi.png`.

### Sürüm karşılaştırması

| | v1.0 | v3.0 |
|---|---|---|
| Sınıf sayısı | 3 | 4 + bitki yok |
| Toplam veri | 157 | 971 |
| Test görüntüsü (hastalıklı) | 32 (8) | 145 (65) |
| Test doğruluğu | %94 | %91 |
| Makro F1 | 0,88 | 0,92 |

v1'in testi çok küçük olduğu için (8 hastalıklı örnek) sonuçları güvenilir değildi.
v3'ün ölçümü daha zor bir görevde ve 8 kat daha fazla hastalıklı örnekle yapıldı.

**OV2640 ön testi (v1 ile, 27.11):** Ekrandan çekilen lekeli yaprak doğru tanındı; güven skorları
telefon fotoğraflarına göre düşüktü (0,37–0,68). v3 ile OV2640 testi tekrarlanmalı.

## 5. Bilinen sınırlamalar

1. **Robotun gerçek kamerasıyla (OV2640) sistematik test henüz yapılmadı.**
2. **Tür kısıtı:** Hastalıklı örneklerin çoğu kabak, domates, biber; ekibin saksılarındaki
   türlerde (Afrika menekşesi, Barış çiçeği vb.) hastalıklı örnek az.
3. **Sararma sınıfı** çoğunlukla domates sarı yaprak kıvırcıklığı virüsü fotoğraflarından oluşur;
   geniş yapraklı bitkilerdeki düz sararmayı tanıması sınırlı olabilir. Testte yalnızca 11 örnek var.
4. **Güneş yanığı ayrı bir sınıf değildir.** Leke ve sararma sonuçlarında olası neden olarak
   açıklama metninde listelenir.
5. **Bitkisiz sınıfı** gerçek robot ortamı yerine çoğunlukla COCO ve yapay görüntülerle eğitildi.
   Robotun ortamından OV2640 fotoğrafları eklenmeli (`bitki_yok_ekle.py`).
6. **Bulanıklık kontrolü kısmi:** orta derecede bulanık görüntüler bu kontrolden geçebilir.
7. PlantDoc ve internet görüntülerinde etiket hatası ve filigran bulunabilir.

## 6. Kullanım

```python
from tahmin import Analizci
analizci = Analizci()
sonuc = analizci.predict("foto.jpg", image_id="img-20261128-164645-r01-0001")
```

Toplu test: `python tahmin.py <klasör> --ayrinti`

**Sunucu (2. kişi) sözleşmesi:** `vision/predict.py` → `predict(image_path)` İngilizce kodlar döndürür
(`no_symptom`, `powdery_mildew_suspect`, `leaf_spot_sign`, `yellowing_sign`, `not_assessable`) ve
`quality_flag` (`ok`, `blurry`, `too_dark`, `too_bright`, `no_leaf`, `low_confidence`, `unreadable`).
2. kişinin backend'iyle 20 karelik uçtan uca test **gerçek v3.0 modeliyle GEÇTİ** (29.11.2026):
kimlik eşleşmesi 20/20, arşiv 20/20 (panel açık/kapalı), çift kayıt yok (409), bozuk kare çökmeden
"Değerlendirilemedi" (`unreadable`), analiz süresi kare başına ~0,6 sn. Model doğruluğu 17/20; hatalar:
1 sararma → belirgin belirti yok, 1 yaprak lekesi → belirgin belirti yok, 1 sağlıklı → yaprak lekesi
(bölüm 4'teki hata türleriyle uyumlu). Rapor: `sonuclar/uctan_uca_rapor.md`.
Ayrıca kamera ESP32-S3 (camera-0.3) fotoğrafları doğrudan backend'e gönderdi ve `202` aldı.

Çıktı alanları: `image_id`, `sonuc`, `ekran_metni`, `skor`, `olasiliklar`, `kalite`,
`neden`, `aciklama`, `model_surumu`, `sure_ms`.

## 7. Sonraki adımlar

- [ ] OV2640 ile **gerçek saksılardan** 20+ fotoğraf çekip v3 ile değerlendirme (29.11'deki kamera
      fotoğrafları yalnızca ekran/klavye/kişi içeriyordu; bunlarda bitkisiz ve bulanık kareler doğru reddedildi)
- [ ] Robot ortamından OV2640 bitkisiz fotoğraflar ekleyip yeniden eğitme
- [ ] Ekip saksılarındaki türlerden hastalıklı örnek toplama
- [ ] Kaçırılan belirti oranını düşürmek için sınıf ağırlıklarını / eşiği gözden geçirme
