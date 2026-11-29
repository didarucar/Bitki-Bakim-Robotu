// ORNEK AYAR DOSYASI - Git'e bu eklenir, GERCEK BILGILER YAZILMAZ.
// Kullanim: Bu dosyanin kopyasini "secrets.h" adiyla ayni klasore kaydet ve
// kendi bilgilerini yaz. secrets.h .gitignore icindedir, Git'e eklenmez.
#pragma once

#define WIFI_SSID   "HDU"
#define WIFI_PASS   "88228688"

// Gelistirme (3. kisi):  python vision/goruntu_alici.py  -> ekranda yazan adres
// Birlestirme (2. kisi): backend app.py calisan bilgisayarin adresi
// Ikisi de ayni yolu kullanir: http://<bilgisayar-ip>:5000/api/images
#define SERVER_URL  " http://172.20.10.2:5000/api/images"

// 2. kisinin sunucusunda .env icindeki API_TOKEN doluysa ayni degeri yaz.
// goruntu_alici.py ile calisirken bos birakilabilir.
#define API_KEY     ""

// Istege bagli: kameranin baktigi saksi (sunucuda PUT /api/plants/<id> ile kayitli olmali).
// Bos ise gonderilmez.
#define PLANT_ID    ""
