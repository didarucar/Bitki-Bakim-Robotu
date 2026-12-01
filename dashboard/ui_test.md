# Bitki İzleme Robotu — Arayüz Testleri

Test ortamı: Chrome, VS Code Live Server, demo verileri.

| Test | Gözlenen sonuç |
|---|---|
| Sensör verilerini JSON'dan okuma | Nem, sıcaklık, ışık, mesafe ve batarya değerleri panelde gösterildi. |
| Işık sensörü kesintisi | Son başarılı 0 lx ölçümü ve 13:10 saati, veri alınamadığı uyarısıyla birlikte göründü. |
| Batarya verisini yenileme | JSON'daki ölçüm değiştiğinde panel yeni değeri ve ölçüm saatini gösterdi. |
| Demo sulama isteği | Güncel nem yokken düğme pasif kaldı. Sensör geri getirildiğinde demo isteği alınabildi. |
| Kamera ve analiz eşleştirme | Kare ve analiz kimlikleri aynı olduğunda sonuç, farklı olduğunda “Analiz sürüyor” mesajı gösterildi. |
| Geçmiş filtresi | Bitki veya tarih seçimi grafiği değiştirdi. Kayıt olmayan seçimde uyarı gösterildi. |
| Dar ekran önizlemesi | Kamera ve kumanda kartları tek sütuna geçti. Fotoğraf ve analiz metni kart içinde kaldı. |

## Ekip entegrasyonunda test edilecekler

- Gerçek API üzerinden telemetri ve bağlantı durumu
- Robot hareket komutları ve durma davranışı
- Gerçek kamera, analiz, geçmiş kayıtları ve sulama sonuçları