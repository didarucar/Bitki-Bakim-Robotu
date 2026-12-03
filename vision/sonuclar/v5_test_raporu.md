# Goruntu isleme v5 test raporu

Model: **v5.0** (temel: v4.0), en iyi epok 5, esik 0.6, bitki_yok esigi 0.3.

v4 sutunu ayni test setlerinde, ayni yeni karar kuraliyla (iki bakis + ayri bitki_yok esigi) olculdu; boylece fark yalniz modelin yeni veriyle egitilmesinden gelir.

## Veri

| Bolum | belirgin_belirti_yok | kulleme_suphesi | yaprak_lekesi_belirtisi | sararma_belirtisi | bitki_yok | Toplam |
|---|---|---|---|---|---|---|
| egitim | 1018 | 221 | 954 | 187 | 180 | 2560 |
| dogrulama | 167 | 39 | 152 | 27 | 27 | 412 |
| test | 142 | 30 | 116 | 26 | 27 | 341 |

Kaynaklar: v3 verisi (971), PlantDoc (2.073, CC BY 4.0), laboratuvar difenbahyasi ek verisi (261, yalniz egitim), gercek kamera bitkisiz kareleri (8, yalniz egitim).

## Eski test seti (145 foto, sade arka plan)

| Olcu | v4 | v5 |
|---|---|---|
| Makro F1 (siniflar arasi denge) | 0.9385 | **0.9674** |
| Ham dogruluk | 0.931 | **0.9724** |
| Bitki VAR ama 'bitki yok' denen | 0/118 | **0/118** |
| Bitki YOK ama bitki denen | 2/27 | **0/27** |
| Bitkilerde sonuc verme orani | 0.8475 | **0.9322** |
| Sonuc verdiginde dogruluk | 0.9216 | **1.0** |

Karisiklik matrisi: `sonuclar/v5_karisiklik_test_v3.png`

## Eski test seti, kamera benzetimli

| Olcu | v4 | v5 |
|---|---|---|
| Makro F1 (siniflar arasi denge) | 0.9053 | **0.9614** |
| Ham dogruluk | 0.9103 | **0.9655** |
| Bitki VAR ama 'bitki yok' denen | 0/118 | **0/118** |
| Bitki YOK ama bitki denen | 1/27 | **0/27** |
| Bitkilerde sonuc verme orani | 0.822 | **0.9068** |
| Sonuc verdiginde dogruluk | 0.9388 | **0.9907** |

Karisiklik matrisi: `sonuclar/v5_karisiklik_test_v3_kamera_benzetimli.png`

## PlantDoc test seti (196 foto, gercek ortam)

| Olcu | v4 | v5 |
|---|---|---|
| Makro F1 (siniflar arasi denge) | 0.7637 | **0.9445** |
| Ham dogruluk | 0.8418 | **0.9541** |
| Bitki VAR ama 'bitki yok' denen | 10/196 | **3/196** |
| Bitki YOK ama bitki denen | 0/0 | **0/0** |
| Bitkilerde sonuc verme orani | 0.8112 | **0.9235** |
| Sonuc verdiginde dogruluk | 0.9434 | **0.9724** |

Karisiklik matrisi: `sonuclar/v5_karisiklik_test_plantdoc.png`

## PlantDoc test seti, kamera benzetimli

| Olcu | v4 | v5 |
|---|---|---|
| Makro F1 (siniflar arasi denge) | 0.7077 | **0.9059** |
| Ham dogruluk | 0.7959 | **0.9439** |
| Bitki VAR ama 'bitki yok' denen | 9/196 | **0/196** |
| Bitki YOK ama bitki denen | 0/0 | **0/0** |
| Bitkilerde sonuc verme orani | 0.7755 | **0.9184** |
| Sonuc verdiginde dogruluk | 0.9342 | **0.9889** |

Karisiklik matrisi: `sonuclar/v5_karisiklik_test_plantdoc_kamera_benzetimli.png`

## Gercek robot kamerasi kareleri

v4: 15/15 · v5: **15/15**

| Dosya | Beklenen | v5 sonucu | Skor | |
|---|---|---|---|---|
| bitki_0415.jpg | bitki_var | sararma_belirtisi | 0.655 | DOGRU |
| bitki_0418.jpg | bitki_var | sararma_belirtisi | 0.829 | DOGRU |
| bitki_0419.jpg | bitki_var | sararma_belirtisi | 0.819 | DOGRU |
| img-20261129-125147-r01-0086.jpg | bitki_yok | bitki_yok | 0.993 | DOGRU |
| img-20261129-125157-r01-0087.jpg | bitki_yok | bitki_yok | 0.988 | DOGRU |
| img-20261129-125207-r01-0088.jpg | bitki_yok | bitki_yok | 0.837 | DOGRU |
| img-20261129-125217-r01-0089.jpg | bitki_yok | bitki_yok | 0.762 | DOGRU |
| img-20261129-125227-r01-0090.jpg | bitki_yok | bitki_yok | 0.949 | DOGRU |
| img-20261129-125237-r01-0091.jpg | bitki_yok | bitki_yok | 0.965 | DOGRU |
| img-20261129-125247-r01-0092.jpg | bitki_yok | bitki_yok | 0.973 | DOGRU |
| img-20261129-125257-r01-0093.jpg | bitki_yok | bitki_yok | 0.935 | DOGRU |
| tavan_0420.jpg | bitki_yok | bitki_yok | 0.928 | DOGRU |
| yaprak_0416.jpg | belirgin_belirti_yok | belirgin_belirti_yok | 0.864 | DOGRU |
| yaprak_0417.jpg | belirgin_belirti_yok | belirgin_belirti_yok | 0.693 | DOGRU |
| yaprak_elde.jpg | bitki_var | yaprak_lekesi_belirtisi | 0.62 | DOGRU |

## Sinirlamalar

- PlantDoc fotograflari internetten toplanmistir; bir kisminda filigran ve etiket gurultusu vardir.
- bitki_yok ornekleri hala az (180); bitkisiz sahnelerde gercek kamera ile daha fazla ornek toplanmali.
- Gercek kamera testi 15 kare ve tek bitki (difenbahya); baska turlerde kamera ile olculmedi.
- Difenbahyanin uzaktan cekilen 3 karesine v5 'sararma belirtisi' dedi (v4: 2'si dusuk guven). Bunlardan ikisi
  gercekten sarkmis/soluk yapragi gosteriyor; ucuncusunde dogal sari-beyaz desen sararma sanilmis olabilir.
  Yakin cekim saglikli yapraklar (2/2) dogru. Kamerayla etiketli difenbahya kareleri toplanip v6'da duzeltilmeli.
- Model teshis koymaz; sonuclar 'supheli belirti' olarak sunulmalidir.
