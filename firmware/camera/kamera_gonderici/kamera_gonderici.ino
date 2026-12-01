/*
  IoTProjem - 3. kisi - firmware/camera
  Kamera Gonderici v0.1

  Ne yapar?
    - WiFi'ye baglanir, internetten UTC saati alir
    - Her 10 saniyede bir fotograf ceker
    - Fotografi JPEG'e cevirir ve bilgisayardaki sunucuya
      HTTP POST /api/images ile gonderir
    - Her fotografa benzersiz bir image_id verir
    - Seri Monitor'e 'c' yazip Enter'a basarsan hemen fotograf ceker
    - Sira numarasi kartin hafizasinda saklanir; kart kapanip acilinca
      kaldigi yerden devam eder. Seri Monitor'e 'r' yazarsan 0'a doner.

  Kart ayarlari (Araclar menusu):
    Kart: ESP32S3 Dev Module | PSRAM: OPI PSRAM
    Partition Scheme: Huge APP | Core Debug Level: None

  WiFi ve sunucu adresi secrets.h dosyasindadir (Git'e EKLENMEZ).
*/

#include <WiFi.h>
#include <HTTPClient.h>
#include <time.h>
#include <Preferences.h>
#include "esp_camera.h"
#include "img_converters.h"
#include "secrets.h"

// secrets.h'de tanimli degilse bos kabul et (eski secrets.h dosyalari da calissin)
#ifndef API_KEY
#define API_KEY ""      // 2. kisinin sunucusundaki API_TOKEN (.env). Bos ise gonderilmez.
#endif
#ifndef PLANT_ID
#define PLANT_ID ""     // Ornek "plant01". Sunucuda kayitli olmali; bos ise gonderilmez.
#endif

// ================== AYARLAR ==================
#define CEKIM_ARALIGI_MS  10000            // 10 saniyede bir fotograf
#define ROBOT_ID          "robot01"
#define FIRMWARE_SURUMU   "camera-0.4"

// Mevcut kameranin D2 hatti zayif oldugu icin:
//   - saat 8 MHz
//   - JPEG yerine YUV422 alip kartta JPEG'e ceviriyoruz
// Yeni kamera modulu takilinca: XCLK_HZ 20000000 ve PIXFORMAT_JPEG denenebilir.
#define XCLK_HZ           8000000
#define KAMERA_FORMATI    PIXFORMAT_YUV422  // Renkler bozuksa PIXFORMAT_RGB565 dene
#define KARE_BOYUTU       FRAMESIZE_VGA     // 640x480. Sorun olursa FRAMESIZE_QVGA (320x240)
#define JPEG_KALITESI     85                // 0-100, yuksek = daha iyi kalite
#define DIKEY_CEVIR       0                 // Goruntu ters ise 1 yap
#define YATAY_CEVIR       0                 // Goruntu ayna gibiyse 1 yap

// ============ PINLER (ESP32-S3 N16R8 CAM / ESP32S3_EYE) ============
#define PWDN_GPIO_NUM  -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM  15
#define SIOD_GPIO_NUM   4
#define SIOC_GPIO_NUM   5
#define Y9_GPIO_NUM    16
#define Y8_GPIO_NUM    17
#define Y7_GPIO_NUM    18
#define Y6_GPIO_NUM    12
#define Y5_GPIO_NUM    10
#define Y4_GPIO_NUM     8
#define Y3_GPIO_NUM     9
#define Y2_GPIO_NUM    11
#define VSYNC_GPIO_NUM  6
#define HREF_GPIO_NUM   7
#define PCLK_GPIO_NUM  13

uint32_t sira = 0;               // Kalici sira numarasi (kart kapansa da devam eder)
Preferences hafiza;               // Sira numarasini flash hafizada tutar
unsigned long sonCekim = 0;
bool saatVar = false;

// Robot modu: bilgisayar/seri ekran olmadan kendi kendini toparlar
#define WIFI_HATA_SINIRI   6        // ust uste bu kadar WiFi denemesi basarisizsa kart yeniden baslar
#define KARE_HATA_SINIRI   5        // ust uste bu kadar kare alinamazsa kart yeniden baslar
#define SAAT_TEKRAR_MS     60000    // saat alinamadiysa dakikada bir tekrar dene
int wifiHataSayisi = 0;
int kareHataSayisi = 0;
unsigned long sonSaatDenemesi = 0;

void yenidenBaslat(const char *neden) {
  Serial.printf("[YENIDEN BASLAT] %s\n", neden);
  Serial.flush();
  delay(2000);
  ESP.restart();
}

// ------------------------------------------------------------
bool kameraBaslat() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer   = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM;  c.pin_d1 = Y3_GPIO_NUM;
  c.pin_d2 = Y4_GPIO_NUM;  c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM;  c.pin_d5 = Y7_GPIO_NUM;
  c.pin_d6 = Y8_GPIO_NUM;  c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk  = XCLK_GPIO_NUM;  c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn  = PWDN_GPIO_NUM;  c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = XCLK_HZ;
  c.pixel_format = KAMERA_FORMATI;
  c.frame_size   = KARE_BOYUTU;
  c.jpeg_quality = 12;
  c.fb_count     = 1;
  c.fb_location  = CAMERA_FB_IN_PSRAM;
  c.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;

  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("[HATA] Kamera baslatilamadi: 0x%x\n", err);
    return false;
  }
  sensor_t *s = esp_camera_sensor_get();
  s->set_vflip(s, DIKEY_CEVIR);
  s->set_hmirror(s, YATAY_CEVIR);
  Serial.println("[OK]   Kamera hazir");
  return true;
}

// ------------------------------------------------------------
void wifiBaglan() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("[..]   WiFi'ye baglaniyor: %s ", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    wifiHataSayisi = 0;
    Serial.printf("[OK]   WiFi bagli. Kartin IP adresi: %s\n", WiFi.localIP().toString().c_str());
  } else {
    wifiHataSayisi++;
    Serial.printf("[HATA] WiFi'ye baglanilamadi (%d/%d). SSID/sifreyi ve 2.4 GHz oldugunu kontrol et.\n",
                  wifiHataSayisi, WIFI_HATA_SINIRI);
    WiFi.disconnect(true);
    if (wifiHataSayisi >= WIFI_HATA_SINIRI) yenidenBaslat("WiFi uzun suredir yok");
  }
}

// ------------------------------------------------------------
void saatAl() {
  sonSaatDenemesi = millis();
  configTime(0, 0, "pool.ntp.org", "time.google.com");  // UTC
  struct tm t;
  saatVar = getLocalTime(&t, 10000);
  if (saatVar) Serial.println("[OK]   Saat (UTC) internetten alindi");
  else         Serial.println("[UYARI] Saat alinamadi, image_id saatsiz uretilecek");
}

// ------------------------------------------------------------
// Ornek: img-20261126-154012-r01-0007
String imageIdUret(time_t simdi) {
  char buf[48];
  if (saatVar && simdi > 1700000000) {
    struct tm t;
    gmtime_r(&simdi, &t);
    snprintf(buf, sizeof(buf), "img-%04d%02d%02d-%02d%02d%02d-r01-%04lu",
             t.tm_year + 1900, t.tm_mon + 1, t.tm_mday,
             t.tm_hour, t.tm_min, t.tm_sec, (unsigned long)sira);
  } else {
    snprintf(buf, sizeof(buf), "img-nosaat-%010lu-r01-%04lu",
             (unsigned long)millis(), (unsigned long)sira);
  }
  return String(buf);
}

// ------------------------------------------------------------
void fotografCekVeGonder() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("[HATA] WiFi yok, fotograf gonderilmedi");
    return;
  }

  // Tampondaki eski kareyi at, taze kare al
  camera_fb_t *fb = esp_camera_fb_get();
  if (fb) esp_camera_fb_return(fb);
  fb = esp_camera_fb_get();
  if (!fb) {
    kareHataSayisi++;
    Serial.printf("[HATA] Kare yakalanamadi (%d/%d)\n", kareHataSayisi, KARE_HATA_SINIRI);
    if (kareHataSayisi >= KARE_HATA_SINIRI) yenidenBaslat("Kamera kare vermiyor");
    return;
  }
  kareHataSayisi = 0;

  time_t simdi;
  time(&simdi);
  sira++;
  hafiza.putUInt("sira", sira);   // kalici olarak kaydet
  String imageId = imageIdUret(simdi);
  int genislik = fb->width, yukseklik = fb->height;

  // JPEG'e cevir (kamera zaten JPEG veriyorsa dogrudan kullan)
  uint8_t *jpg = nullptr;
  size_t jpgBoyut = 0;
  bool ayriBellek = false;
  if (fb->format == PIXFORMAT_JPEG) {
    jpg = fb->buf;
    jpgBoyut = fb->len;
  } else {
    if (!frame2jpg(fb, JPEG_KALITESI, &jpg, &jpgBoyut)) {
      Serial.println("[HATA] JPEG'e cevrilemedi");
      esp_camera_fb_return(fb);
      return;
    }
    ayriBellek = true;
  }

  char zamanMs[24];
  snprintf(zamanMs, sizeof(zamanMs), "%llu",
           saatVar ? (unsigned long long)simdi * 1000ULL : 0ULL);
  // Sunucu sozlesmesi: X-Captured-Utc = ISO-8601 UTC, ornek 2026-11-29T11:45:02.000Z
  char zamanIso[32] = "";
  if (saatVar) {
    struct tm tu;
    gmtime_r(&simdi, &tu);
    strftime(zamanIso, sizeof(zamanIso), "%Y-%m-%dT%H:%M:%S.000Z", &tu);
  }

  HTTPClient http;
  http.begin(SERVER_URL);
  http.setTimeout(10000);
  http.addHeader("Content-Type", "image/jpeg");
  http.addHeader("X-Image-Id", imageId);
  http.addHeader("X-Robot-Id", ROBOT_ID);
  http.addHeader("X-Captured-At-Ms", zamanMs);
  if (zamanIso[0]) http.addHeader("X-Captured-Utc", zamanIso);
  if (strlen(API_KEY) > 0) http.addHeader("X-API-Key", API_KEY);
  if (strlen(PLANT_ID) > 0) http.addHeader("X-Plant-Id", PLANT_ID);
  http.addHeader("X-Width", String(genislik));
  http.addHeader("X-Height", String(yukseklik));
  http.addHeader("X-Firmware", FIRMWARE_SURUMU);

  unsigned long t0 = millis();
  int kod = http.POST(jpg, jpgBoyut);
  unsigned long sure = millis() - t0;

  if (kod > 0) {
    Serial.printf("[%s] %s  %dx%d  %u bayt  -> HTTP %d (%lu ms)\n",
                  (kod >= 200 && kod < 300) ? "OK  " : "HATA",
                  imageId.c_str(), genislik, yukseklik,
                  (unsigned)jpgBoyut, kod, sure);
    if (kod >= 300) Serial.println("       Sunucu cevabi: " + http.getString());
    if (kod == 401) Serial.println("       -> secrets.h icindeki API_KEY, sunucunun API_TOKEN degeriyle ayni mi?");
    if (kod == 409) Serial.println("       -> Bu image_id zaten var. Seri Monitor'e 'r' yazdiysan eski numaralar tekrar ediyor olabilir.");
    if (kod == 400 && strlen(PLANT_ID) > 0) Serial.println("       -> PLANT_ID sunucuda kayitli mi? (PUT /api/plants/<id>)");
  } else {
    Serial.printf("[HATA] %s gonderilemedi: %s\n", imageId.c_str(),
                  http.errorToString(kod).c_str());
    Serial.println("       Bilgisayardaki sunucu calisiyor mu? SERVER_URL dogru mu?");
  }
  http.end();

  if (ayriBellek) free(jpg);
  esp_camera_fb_return(fb);
}

// ------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n===== KAMERA GONDERICI " FIRMWARE_SURUMU " =====");
  Serial.printf("PSRAM: %s\n", psramFound() ? "VAR" : "YOK!");

  hafiza.begin("kamera", false);
  sira = hafiza.getUInt("sira", 0);
  Serial.printf("Sira numarasi %lu'den devam ediyor (sifirlamak icin 'r')\n", (unsigned long)sira + 1);

  if (!kameraBaslat()) {
    // Robotta kimse RESET'e basamaz: 2 sn bekleyip kendini yeniden baslatir
    yenidenBaslat("Kamera baslatilamadi (serit kablo yerinde mi?)");
  }
  wifiBaglan();
  if (WiFi.status() == WL_CONNECTED) saatAl();
  Serial.printf("Sunucu: %s\n", SERVER_URL);
  Serial.println("Her 10 saniyede bir fotograf gonderilecek. Hemen cekmek icin 'c', numarayi sifirlamak icin 'r' yaz.\n");
}

void loop() {
  // WiFi koparsa yeniden baglan
  if (WiFi.status() != WL_CONNECTED) {
    wifiBaglan();
    if (WiFi.status() == WL_CONNECTED && !saatVar) saatAl();
  }
  // Saat alinamadiysa dakikada bir tekrar dene
  if (!saatVar && WiFi.status() == WL_CONNECTED && millis() - sonSaatDenemesi >= SAAT_TEKRAR_MS) {
    saatAl();
  }

  // Seri Monitor'den 'c' gelirse hemen cek
  bool elleCek = false;
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == 'c' || ch == 'C') elleCek = true;
    if (ch == 'r' || ch == 'R') {
      sira = 0;
      hafiza.putUInt("sira", 0);
      Serial.println("[OK]   Sira numarasi sifirlandi, sonraki fotograf 0001 olacak");
    }
  }

  if (elleCek || millis() - sonCekim >= CEKIM_ARALIGI_MS) {
    sonCekim = millis();
    fotografCekVeGonder();
  }
  delay(20);
}
