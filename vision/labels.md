# Etiket Tanımları (labels.md) — TASLAK v0.1

**Sahibi:** 3. kişi (kamera ve görüntü işleme)
**Durum:** Taslak. Ekip onayından sonra v1.0 olacak.
**Son güncelleme:** 27 Kasım 2026

> Bu model **hastalık teşhisi koymaz**. Sadece yaprakta görünen belirtileri sınıflandırır.
> Sonuçlar ekranda "şüphesi" / "belirtisi" diye temkinli gösterilir.
> Kamera sonucu **tek başına sulama başlatmaz**.

---

## 1. Model sınıfları

| Sınıf kodu | Ekranda görünecek ad | Tanım | Sınıfa GİRER | Sınıfa GİRMEZ |
|---|---|---|---|---|
| `belirgin_belirti_yok` | Belirgin belirti yok | Yaprak yeşil, lekesiz, beyaz örtü yok | Doğal açık/koyu yeşil tonlar, damarlar, toz | Küçük de olsa leke, beyaz tabaka, yaygın sararma |
| `kulleme_suphesi` | Külleme şüphesi | Yaprak üstünde beyaz-gri, unlu/tozlu tabaka | Beyaz pudra gibi lekeler, yayılmış beyaz örtü | Işık yansıması, su damlası, beyaz böcek |
| `yaprak_lekesi_belirtisi` | Yaprak lekesi belirtisi | Kahverengi, siyah veya koyu halkalı belirgin lekeler | Yuvarlak/düzensiz koyu lekeler, kenarı sarı halkalı lekeler | Toprak/çamur, gölge, yaprağın doğal deseni |
| `sararma_belirtisi` | Sararma belirtisi | Yaprağın geniş bir bölümünün sararması | Yaprağın yaklaşık 1/4'ünden fazlası sarı | Tek küçük sarı nokta (→ leke), sarı ışık altında çekim |

## 2. Model sınıfı OLMAYAN sonuç

| Sonuç kodu | Ekranda | Ne zaman verilir |
|---|---|---|
| `degerlendirilemedi` | Değerlendirilemedi | Fotoğraf bulanıksa, çok karanlık/aydınlıksa, karede yaprak yoksa veya modelin en yüksek olasılığı eşik değerinin altındaysa |

Bu sonuç modelin eğitildiği bir sınıf değildir. Ön kontrol (bulanıklık, parlaklık) ve
eşik kuralıyla üretilir. Eşik değeri doğrulama verisinde belirlenecek (Görev 4).

## 3. Bir yaprakta birden fazla belirti varsa

İlk sürümde tek etiket verilir. Öncelik sırası:
`kulleme_suphesi` > `yaprak_lekesi_belirtisi` > `sararma_belirtisi`.
Kararsız kalınan fotoğraflar veri setine **alınmaz**, `metadata.csv` içinde `atlandi` notuyla kaydedilir.

## 4. Veri kaynakları

| Kaynak | Lisans | Özellik | Kullanım |
|---|---|---|---|
| PlantVillage (Hughes & Salathé, Mohanty vd. 2016) | CC0 1.0 | Laboratuvar, düz arka plan | Eğitim desteği |
| PlantDoc (Singh vd. 2020) | CC BY 4.0 (kaynak gösterilmeli) | Gerçek ortam | Eğitim + ek test |
| Kendi OV2640 çekimlerimiz | Ekibe ait | Robotun gerçek kamerası | Eğitim + **asıl test** |

## 5. Bitkiler ve mevcut veri (27 Kasım 2026)

**Saksılardaki bitkiler:** Afrika menekşesi (`afrika_meneksesi`), Barış çiçeği (`baris_cicegi`),
Dikenler tacı (`dikenler_taci`), Süs yoncası / uyku çiçeği (`sus_yoncasi`), Antoryum (`antoryum`).

Kullanılabilir + kontrol bekleyen görüntü sayıları:

| Sınıf | İnternet | Saksı (telefon) | Toplam | Durum |
|---|---|---|---|---|
| `belirgin_belirti_yok` | 0 | 102 (10'u kontrol) | 102 | ✅ İlk sürüm için yeterli |
| `kulleme_suphesi` | 32 (4'ü kontrol) | 0 | 32 | ⚠️ Az, hepsi Afrika menekşesi |
| `yaprak_lekesi_belirtisi` | 23 (4'ü kontrol) | 0 | 23 | ⚠️ Az, hepsi Barış çiçeği |
| `sararma_belirtisi` | 1 | 1 | 2 | ❌ Yetersiz |

Ayrıca 4 bulanık saksı fotoğrafı `_bulanik` klasöründe tutuluyor: eğitime girmez,
`degerlendirilemedi` kuralını test etmek için kullanılacak.

⚠️ **Dikkat:** Hastalıklı örneklerin hepsi internetten, sağlıklı örneklerin hepsi
telefon çekimi. Model "hastalık" yerine "internet fotoğrafı mı, telefon fotoğrafı mı"
farkını öğrenebilir. Bunu önlemek için gerçek saksılardan hastalıklı yaprak çekimi
ve internetten sağlıklı Afrika menekşesi / Barış çiçeği fotoğrafı eklenmeli.

Notlar:
- Roboflow dışa aktarımındaki 32 görüntü, `külleme` klasöründeki 32 görüntünün **kopyasıydı**. Aynı görüntü iki kez sayılmasın diye yalnızca bir kopya tutuldu.
- Bir yağış deney düzeneği şeması ve bir kurumuş çiçek fotoğrafı veri setinden çıkarıldı.
- Her görüntünün kaynağı ve lisansı `metadata.csv` içinde doldurulmalı.

PlantVillage ve PlantDoc bu iki bitki türünü içermiyor. Yalnızca genel belirti örneği olarak, aşağıdaki eşlemeyle destek amaçlı kullanılabilirler (öneri):

| Orijinal etiket (örnek) | Bizim sınıf | Not |
|---|---|---|
| `*___healthy`, `* leaf` (PlantDoc sağlıklı) | `belirgin_belirti_yok` | |
| `Squash___Powdery_mildew`, `Cherry___Powdery_mildew`, `Squash Powdery mildew leaf` | `kulleme_suphesi` | |
| `Tomato___Septoria_leaf_spot`, `Tomato___Bacterial_spot`, `Tomato Septoria leaf spot` | `yaprak_lekesi_belirtisi` | |
| `Tomato___Tomato_Yellow_Leaf_Curl_Virus`, `Tomato leaf yellow virus` | `sararma_belirtisi` | ⚠️ Kıvrılma da içeriyor; uygunluğu tartışılmalı |

**Karar bekleyen sorular:**
1. ~~Sararma sınıfı ilk sürümde çıkarılsın mı?~~ **KARAR (27.11):** Evet. Yalnızca 2 örnek var; v1 modeli 3 sınıflı (`belirgin_belirti_yok`, `kulleme_suphesi`, `yaprak_lekesi_belirtisi`). Sararma örnekleri `kapsam_disi_v1` olarak saklanıyor.
2. Uç kuruması / yanık görünen Barış çiçeği yaprakları `yaprak_lekesi_belirtisi` sayılsın mı?
3. Saksılardaki sağlıklı Afrika menekşesi ve Barış çiçeği yapraklarından her biri için en az 40-50 OV2640 çekimi kim, ne zaman yapacak?

---

## 6. Sürüm 2 güncellemesi (28 Kasım 2026)

**Sınıflar (v2, 4 sınıf):** `belirgin_belirti_yok`, `kulleme_suphesi`, `yaprak_lekesi_belirtisi`, `sararma_belirtisi`

**Yeni kaynak:** PlantDoc veri setinden 631 görüntü eklendi.

> PlantDoc: D. Singh, N. Jain, P. Jain, P. Kayal, S. Kumawat, N. Batra,
> "PlantDoc: A Dataset for Visual Plant Disease Detection", CoDS-COMAD 2020.
> https://github.com/pratikkayal/PlantDoc-Dataset — Lisans: CC BY 4.0.
> Görüntüler 640 piksele küçültülmüştür.

| PlantDoc sınıfı | Bizim sınıf | Alınan |
|---|---|---|
| Squash Powdery mildew leaf | `kulleme_suphesi` | 128 |
| Tomato Septoria leaf spot, Tomato leaf bacterial spot, Bell_pepper leaf spot | `yaprak_lekesi_belirtisi` | 180 (60'ar) |
| Tomato leaf yellow virus | `sararma_belirtisi` | 73 |
| Tomato, Raspberry, Strawberry, Bell_pepper, grape leaf (sağlıklı) | `belirgin_belirti_yok` | 250 (50'şer) |

**Alınmayanlar ve nedeni:** Peach/Apple/Cherry/Blueberry leaf (çoğunlukla meyve ve kırmızı
sonbahar yaprağı fotoğrafı), Soyabean leaf (sağlıklı sınıfında sararmış yapraklar).

**Temizlik:** Mevcut setle aynı veya birebir tekrar olan 10 görüntü atlandı (görsel benzerlik özeti ile).

**Toplam (kullan):** sağlıklı 352, külleme 160, yaprak lekesi 203, sararma 75 → **790**

⚠️ `sararma_belirtisi` örneklerinin çoğu domates sarı yaprak kıvırcıklığı virüsü fotoğrafıdır
(sararma + kıvrılma). Barış çiçeği gibi geniş yapraklı bitkilerdeki düz sararmayı tanıması sınırlı olabilir.

**Ayrıntılı açıklama:** Her sonuç için olası nedenler, kontrol listesi ve öneriler `aciklamalar.json`
dosyasındadır. Model nedeni görmez; bu metinler kullanıcının kontrol etmesi içindir, teşhis değildir.

---

## 7. Reddetme sınıfı: `bitki_yok` (28 Kasım 2026)

Duvar, tavan, zemin, masa, yüz gibi **bitki olmayan** kareler için. Model bu sınıfı seçerse
sonuç `degerlendirilemedi`, neden `bitki_yok` olur; hastalık analizi yapılmaz.

| Kaynak | Adet | Not |
|---|---|---|
| COCO 2017, coco128 alt kümesi (Lin vd. 2014) | 66 | Saksı bitkisi/brokoli etiketli ve yoğun yeşillik içeren görüntüler çıkarıldı |
| Aynı görüntülerin OV2640 benzeri bozulmuş kopyaları | 66 | Düşük çözünürlük, gürültü, renk kayması; orijinaliyle **aynı grupta** |
| Program ile üretilmiş duvar/tavan/zemin/masa | 46 | `negatif_olustur.py` |
| Ekip çekimi (bitki yok) | 3 | |
| **Toplam** | **181** | |

⚠️ Robotun gerçek ortamında OV2640 ile çekilmiş bitki olmayan fotoğraflar eklendikçe
(`veri/ham/bitki_yok/` + `python bitki_yok_ekle.py`) bu sınıf güçlenecektir.
