/*
  ESP32-S3 Kamera Donanim Testi
  - WiFi GEREKMEZ. Sonuclar Seri Monitor'de (115200 baud) gorunur.
  - Kontrol edilenler: PSRAM, kamera baslatma, sensor modeli,
    kare yakalama, JPEG gecerliligi ve yaklasik FPS.

  Arduino IDE ayarlari (Araclar menusu):
    Kart              : ESP32S3 Dev Module (veya kartinin kendi adi, orn. XIAO_ESP32S3)
    PSRAM             : OPI PSRAM  (N16R8 / N8R8 modullerde)  -> calismazsa QSPI PSRAM dene
    Flash Size        : 8MB veya 16MB (modulune gore)
    Partition Scheme  : Huge APP (3MB No OTA/1MB SPIFFS)
    USB CDC On Boot   : Enabled  (USB'den seri cikti almak icin)
*/

#include "esp_camera.h"

// ====== KARTINI SEC (sadece birini acik birak) ======
#define KART_ESP32S3_EYE      // Freenove ESP32-S3-WROOM CAM, ESP32-S3-EYE ve cogu "ESP32-S3-CAM" kart
// #define KART_XIAO_ESP32S3  // Seeed XIAO ESP32S3 Sense

#if defined(KART_ESP32S3_EYE)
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
#elif defined(KART_XIAO_ESP32S3)
  #define PWDN_GPIO_NUM  -1
  #define RESET_GPIO_NUM -1
  #define XCLK_GPIO_NUM  10
  #define SIOD_GPIO_NUM  40
  #define SIOC_GPIO_NUM  39
  #define Y9_GPIO_NUM    48
  #define Y8_GPIO_NUM    11
  #define Y7_GPIO_NUM    12
  #define Y6_GPIO_NUM    14
  #define Y5_GPIO_NUM    16
  #define Y4_GPIO_NUM    18
  #define Y3_GPIO_NUM    17
  #define Y2_GPIO_NUM    15
  #define VSYNC_GPIO_NUM 38
  #define HREF_GPIO_NUM  47
  #define PCLK_GPIO_NUM  13
#else
  #error "Bir kart secmelisin!"
#endif

void hataIpucu(esp_err_t err) {
  switch (err) {
    case 0x105: // ESP_ERR_NOT_FOUND
      Serial.println("  -> Kamera sensoru BULUNAMADI.");
      Serial.println("     * Serit kabloyu cikarip tekrar tak (kontaklar dogru yone bakmali, kilit kapali).");
      Serial.println("     * Kart secimi / pin tanimlari kartinla uyumlu mu?");
      Serial.println("     * Kamera modulu arizali olabilir.");
      break;
    case 0x101: // ESP_ERR_NO_MEM
      Serial.println("  -> Bellek yetersiz. Araclar > PSRAM ayarini ac (OPI veya QSPI).");
      break;
    case 0x103: // ESP_ERR_INVALID_STATE
      Serial.println("  -> Gecersiz durum. Kart resetle, kamera iki kez baslatilmis olabilir.");
      break;
    default:
      Serial.println("  -> Bilinmeyen hata. Guc kaynagini ve kabloyu kontrol et.");
  }
}

void setup() {
  Serial.begin(115200);
  delay(2000);
  Serial.println();
  Serial.println("===== ESP32-S3 KAMERA TESTI =====");

  // 1) PSRAM kontrolu
  bool psram = psramFound();
  if (psram) {
    Serial.printf("[OK]    PSRAM bulundu: %u KB\n", ESP.getPsramSize() / 1024);
  } else {
    Serial.println("[UYARI] PSRAM YOK! Dusuk cozunurlukle denenecek. Araclar > PSRAM ayarini kontrol et.");
  }

  // 2) Kamera ayarlari
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.grab_mode    = CAMERA_GRAB_LATEST;

  if (psram) {
    config.frame_size   = FRAMESIZE_VGA;   // 640x480
    config.jpeg_quality = 12;
    config.fb_count     = 2;
    config.fb_location  = CAMERA_FB_IN_PSRAM;
  } else {
    config.frame_size   = FRAMESIZE_QVGA;  // 320x240
    config.jpeg_quality = 15;
    config.fb_count     = 1;
    config.fb_location  = CAMERA_FB_IN_DRAM;
  }

  // 3) Kamerayi baslat
  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("[HATA]  Kamera baslatilamadi! Hata kodu: 0x%x\n", err);
    hataIpucu(err);
    return;
  }
  Serial.println("[OK]    Kamera baslatildi.");

  // 4) Sensor modeli
  sensor_t *s = esp_camera_sensor_get();
  if (s) {
    Serial.printf("[OK]    Sensor PID: 0x%x -> ", s->id.PID);
    switch (s->id.PID) {
      case 0x26:   Serial.println("OV2640"); break;
      case 0x3660: Serial.println("OV3660"); break;
      case 0x5640: Serial.println("OV5640"); break;
      default:     Serial.println("Diger/Bilinmeyen sensor"); break;
    }
  }

  // Ilk birkac kare genelde karanlik/bozuk olur, atiyoruz
  for (int i = 0; i < 3; i++) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (fb) esp_camera_fb_return(fb);
  }

  // 5) Kare yakalama testi
  int basarili = 0;
  for (int i = 1; i <= 5; i++) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) {
      Serial.printf("[HATA]  Kare %d yakalanamadi!\n", i);
      continue;
    }
    bool jpegOk = fb->len > 4 && fb->buf[0] == 0xFF && fb->buf[1] == 0xD8;
    Serial.printf("[%s]  Kare %d: %ux%u, %u bayt, JPEG %s\n",
                  jpegOk ? "OK  " : "HATA", i, fb->width, fb->height, fb->len,
                  jpegOk ? "gecerli" : "BOZUK");
    if (jpegOk) basarili++;
    esp_camera_fb_return(fb);
    delay(200);
  }

  // 6) FPS olcumu
  unsigned long t0 = millis();
  int kare = 0;
  for (int i = 0; i < 20; i++) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (fb) { kare++; esp_camera_fb_return(fb); }
  }
  float fps = kare * 1000.0 / (millis() - t0);
  Serial.printf("[BILGI] Yaklasik hiz: %.1f FPS\n", fps);

  Serial.println("=================================");
  if (basarili == 5) Serial.println("SONUC: KAMERA CALISIYOR :)");
  else               Serial.println("SONUC: Kamera sorunlu, yukaridaki hatalari incele.");
}

void loop() {
  // Test setup() icinde tek sefer yapilir. Tekrar icin RESET'e bas.
}
