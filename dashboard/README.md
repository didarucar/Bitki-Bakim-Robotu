# Bitki İzleme Robotu — Dashboard

Robotun sensör ölçümlerini, kamera görüntüsünü, görüntü analizini ve nem geçmişini gösteren web paneli. Bu sürüm örnek verilerle DEMO modunda çalışır.

## Çalıştırma

1. Projenin `dashboard` klasörünü VS Code’da aç.
2. Extensions bölümünden Ritwick Dey’in **Live Server** eklentisini kur.
3. `index.html` dosyasına sağ tıkla ve **Open with Live Server** seç.
4. Tarayıcıda açılan yerel adrese git. Örnek adres `http://127.0.0.1:5500/index.html`.

## Dosyalar

- `index.html` — Panelin HTML, CSS ve JavaScript kodu.
- `telemetri-demo.json` — Örnek sensör, bağlantı, kamera ve sulama verileri.
- Kamera fotoğrafı — JSON’daki `kamera.fotograf` alanında adı yazan dosya. `index.html` ile aynı klasörde yer alır.
- `ui_test.md` — Arayüzde yapılan denemeler ve ekipçe yapılacak testler.

## Demoda neler denenebilir?

- **Sensörler:** JSON’daki değerleri değiştirip kaydet. Panel sensör verilerini yaklaşık saniyede bir okur. Ölçüm kesilirse varsa son başarılı değer ve ölçüm saati uyarıyla birlikte görünür.
- **Sulama:** Üstteki **Toprak sensörünü geri getir** düğmesine bas. Su varsa ve bekleme süresi `0` ise **Demo sulama isteği** etkinleşir. Bu işlem panelde bir onay mesajı gösterir.
- **Kamera:** Kare ve analiz kimlikleri eşleştiğinde analiz bilgileri görünür. Kimlikler farklıysa panel **Analiz sürüyor (demo)** yazar.
- **Geçmiş:** Bitki ve tarih seçerek örnek nem kayıtlarını incele. Kayıt bulunmayan seçim için panel mesaj gösterir.

## Ekip entegrasyonu

Gerçek telemetri, bağlantı durumu, kamera, geçmiş ve robot komutları ekip API’si üzerinden bağlanacak. Hareket ve sulama komutlarının sonuçları robotla yapılan ortak testlerde doğrulanacak.