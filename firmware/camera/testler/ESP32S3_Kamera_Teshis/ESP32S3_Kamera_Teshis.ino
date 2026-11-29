/*
  ESP32-S3 Kamera TESHIS Testi
  Kamera taniniyor ama kare yakalanamiyorsa bu kodu calistir.
  1) Uc farkli ayarla kare yakalamayi dener (JPEG / dusuk saat / RGB565)
  2) Kamera pinlerinde sinyal olup olmadigini tek tek olcer
  Sonuclar Seri Monitor'de (115200). Toplam ~30 saniye surebilir, bekle.
  Test sirasinda kamerayi aydinlik bir yere cevir.
*/

#include "esp_camera.h"

// ====== KARTINI SEC ======
#define KART_ESP32S3_EYE
// #define KART_XIAO_ESP32S3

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
#endif

bool kameraDene(const char *ad, pixformat_t format, framesize_t boyut, int xclkHz) {
  Serial.printf("\n--- %s ---\n", ad);

  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer   = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM;  c.pin_d1 = Y3_GPIO_NUM;
  c.pin_d2 = Y4_GPIO_NUM;  c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM;  c.pin_d5 = Y7_GPIO_NUM;
  c.pin_d6 = Y8_GPIO_NUM;  c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM;   c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM;   c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = xclkHz;
  c.pixel_format = format;
  c.frame_size   = boyut;
  c.jpeg_quality = 12;
  c.fb_count     = 1;
  c.fb_location  = CAMERA_FB_IN_PSRAM;
  c.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;

  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("[HATA] Baslatma hatasi 0x%x\n", err);
    return false;
  }

  int ok = 0;
  for (int i = 1; i <= 2; i++) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (fb) {
      Serial.printf("[OK]   Kare %d: %ux%u, %u bayt, ilk baytlar: %02X %02X %02X %02X\n",
                    i, fb->width, fb->height, fb->len,
                    fb->buf[0], fb->buf[1], fb->buf[2], fb->buf[3]);
      ok++;
      esp_camera_fb_return(fb);
    } else {
      Serial.printf("[HATA] Kare %d yakalanamadi\n", i);
    }
  }
  esp_camera_deinit();
  delay(300);
  return ok > 0;
}

void pinTest(const char *ad, int pin) {
  if (pin < 0) return;
  pinMode(pin, INPUT);
  int onceki = digitalRead(pin);
  uint32_t degisim = 0, high = 0, low = 0;
  unsigned long t0 = millis();
  while (millis() - t0 < 300) {
    int v = digitalRead(pin);
    if (v) high++; else low++;
    if (v != onceki) { degisim++; onceki = v; }
  }
  const char *durum = degisim > 10 ? "SINYAL VAR" : (high == 0 ? "HEP LOW (0)" : "HEP HIGH (1)");
  Serial.printf("  %-6s GPIO%-3d : %-13s (degisim: %lu)\n", ad, pin, durum, (unsigned long)degisim);
}

void setup() {
  Serial.begin(115200);
  delay(2000);
  Serial.println("\n===== ESP32-S3 KAMERA TESHIS =====");
  Serial.printf("PSRAM: %s\n", psramFound() ? "VAR" : "YOK");

  bool t1 = kameraDene("Test 1: JPEG VGA, XCLK 20 MHz", PIXFORMAT_JPEG,   FRAMESIZE_VGA,  20000000);
  bool t2 = kameraDene("Test 2: JPEG QVGA, XCLK 10 MHz", PIXFORMAT_JPEG,  FRAMESIZE_QVGA, 10000000);
  bool t3 = kameraDene("Test 3: RGB565 QVGA, XCLK 10 MHz", PIXFORMAT_RGB565, FRAMESIZE_QVGA, 10000000);

  // Pin aktivite testi: sensor son ayarinda calismaya devam etsin diye XCLK'i elle veriyoruz
  Serial.println("\n--- Test 4: Pin sinyal kontrolu ---");
  ledcAttach(XCLK_GPIO_NUM, 10000000, 1);
  ledcWrite(XCLK_GPIO_NUM, 1);
  delay(500);
  pinTest("VSYNC", VSYNC_GPIO_NUM);
  pinTest("HREF",  HREF_GPIO_NUM);
  pinTest("PCLK",  PCLK_GPIO_NUM);
  pinTest("D0/Y2", Y2_GPIO_NUM);
  pinTest("D1/Y3", Y3_GPIO_NUM);
  pinTest("D2/Y4", Y4_GPIO_NUM);
  pinTest("D3/Y5", Y5_GPIO_NUM);
  pinTest("D4/Y6", Y6_GPIO_NUM);
  pinTest("D5/Y7", Y7_GPIO_NUM);
  pinTest("D6/Y8", Y8_GPIO_NUM);
  pinTest("D7/Y9", Y9_GPIO_NUM);

  Serial.println("\n===== YORUM =====");
  if (t1)            Serial.println("Normal ayarla calisiyor. Kamera saglam.");
  else if (t2)       Serial.println("Sadece dusuk saat hizinda calisiyor -> kablo temasi zayif / sinyal kalitesi. XCLK 10 MHz kullan.");
  else if (t3)       Serial.println("RGB565 calisiyor ama JPEG calismiyor -> bazi VERI pinleri gelmiyor (kablo temasi ya da pin sirasi).");
  else               Serial.println("Hicbir ayarda kare yok -> VSYNC/HREF/PCLK gelmiyor: pin tanimlari kartinla uyusmuyor ya da kablo oturmamis.");
  Serial.println("Test 4'te 'HEP LOW/HEP HIGH' cikan pinler sorunlu olanlardir.");
}

void loop() {}
