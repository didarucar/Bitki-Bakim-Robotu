# Uçtan uca görüntü testi — 2026-11-29 16:13

Sunucu: `http://127.0.0.1:5000` · Model: `v3.0` · Çalışma: `e2e-131257`

**Sonuç: GEÇTİ ✅**

| Ölçüt | Sonuç |
|---|---|
| Görüntü–sonuç kimlik eşleşmesi | 20/20 |
| Arşiv (panel gösterdi / kapalı) | 20/20 |
| Aynı image_id tekrar gönderimi | 409 ile reddedildi |
| Geçmişte çift kayıt | 0 |
| Bozuk kare | Değerlendirilemedi (çökmedi) |
| Model doğruluğu (bilgi amaçlı) | 17/20 |

| # | image_id | Gerçek | Sonuç | Kalite | Skor | Kimlik | Arşiv | Panel | Süre (sn) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `e2e-131257-01` | belirgin_belirti_yok | no_symptom | ok | 0.949 | ✅ | ✅ | kapalı | 0.64 |
| 2 | `e2e-131257-02` | bitki_yok | not_assessable | no_leaf | None | ✅ | ✅ | gösterdi | 0.56 |
| 3 | `e2e-131257-03` | kulleme_suphesi | powdery_mildew_suspect | ok | 1.0 | ✅ | ✅ | kapalı | 0.6 |
| 4 | `e2e-131257-04` | sararma_belirtisi | yellowing_sign | ok | 0.9978 | ✅ | ✅ | gösterdi | 0.57 |
| 5 | `e2e-131257-05` | yaprak_lekesi_belirtisi | leaf_spot_sign | ok | 0.9882 | ✅ | ✅ | kapalı | 0.6 |
| 6 | `e2e-131257-06` | belirgin_belirti_yok | no_symptom | ok | 0.9912 | ✅ | ✅ | gösterdi | 0.57 |
| 7 | `e2e-131257-07` | bitki_yok | not_assessable | no_leaf | None | ✅ | ✅ | kapalı | 0.59 |
| 8 | `e2e-131257-08` | kulleme_suphesi | powdery_mildew_suspect | ok | 0.9983 | ✅ | ✅ | gösterdi | 0.56 |
| 9 | `e2e-131257-09` | sararma_belirtisi | no_symptom | ok | 0.6675 | ✅ | ✅ | kapalı | 0.61 |
| 10 | `e2e-131257-10` | yaprak_lekesi_belirtisi | leaf_spot_sign | ok | 0.9986 | ✅ | ✅ | gösterdi | 0.56 |
| 11 | `e2e-131257-11` | belirgin_belirti_yok | no_symptom | ok | 0.9989 | ✅ | ✅ | kapalı | 0.64 |
| 12 | `e2e-131257-12` | bitki_yok | not_assessable | no_leaf | None | ✅ | ✅ | gösterdi | 0.61 |
| 13 | `e2e-131257-13` | kulleme_suphesi | powdery_mildew_suspect | ok | 0.9933 | ✅ | ✅ | kapalı | 0.58 |
| 14 | `e2e-131257-14` | sararma_belirtisi | yellowing_sign | ok | 0.9911 | ✅ | ✅ | gösterdi | 0.59 |
| 15 | `e2e-131257-15` | yaprak_lekesi_belirtisi | leaf_spot_sign | ok | 1.0 | ✅ | ✅ | kapalı | 0.58 |
| 16 | `e2e-131257-16` | belirgin_belirti_yok | leaf_spot_sign | ok | 0.8697 | ✅ | ✅ | gösterdi | 0.6 |
| 17 | `e2e-131257-17` | bitki_yok | not_assessable | no_leaf | None | ✅ | ✅ | kapalı | 0.59 |
| 18 | `e2e-131257-18` | kulleme_suphesi | powdery_mildew_suspect | ok | 0.9999 | ✅ | ✅ | gösterdi | 0.62 |
| 19 | `e2e-131257-19` | sararma_belirtisi | yellowing_sign | ok | 0.9992 | ✅ | ✅ | kapalı | 0.59 |
| 20 | `e2e-131257-20` | yaprak_lekesi_belirtisi | no_symptom | ok | 0.6949 | ✅ | ✅ | gösterdi | 0.58 |

Sorun yok.
