-- IoTProjem SQLite şeması. Zamanlar UTC (ISO-8601, 'Z' ile biter).
-- Bilinmeyen/geçersiz ölçüm 0 değil NULL saklanır.

CREATE TABLE IF NOT EXISTS devices (
    device_id     TEXT PRIMARY KEY,            -- örn. robot01
    name          TEXT,
    last_seen_utc TEXT,                        -- son telemetri/durum zamanı
    status        TEXT DEFAULT 'unknown'       -- online/offline/unknown (LWT'den)
);

CREATE TABLE IF NOT EXISTS plants (
    plant_id        TEXT PRIMARY KEY,          -- örn. plant01 (tür tanıma DEĞİLDİR)
    name            TEXT,
    species_note    TEXT,                      -- kullanıcının girdiği serbest not
    soil_dry_pct    REAL,                      -- bu saksıya özel nem profili
    soil_wet_pct    REAL,
    water_ms        INTEGER,                   -- bu saksı için ölçülmüş güvenli doz süresi
    min_wait_s      INTEGER                    -- iki sulama arası bekleme
);

CREATE TABLE IF NOT EXISTS telemetry (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id       TEXT NOT NULL REFERENCES devices(device_id),
    boot_id         TEXT,                      -- robot her açıldığında değişir
    seq             INTEGER,                   -- boot içinde sıra numarası
    ts_utc          TEXT NOT NULL,             -- robotun/sunucunun ölçüm zamanı
    received_utc    TEXT NOT NULL,             -- sunucuya ulaşma zamanı (bayatlık için)
    temperature_c   REAL,
    humidity_pct    REAL,
    soil_pct        REAL,                      -- kalibrasyona bağlı göreli yüzde
    soil_raw        INTEGER,
    light_pct       REAL,
    distance_mm     REAL,
    battery_v       REAL,
    valid_json      TEXT,                      -- {"temperature_c":true,...} alan geçerlilikleri
    error_code      TEXT,
    plant_id        TEXT REFERENCES plants(plant_id),
    -- aynı mesajın MQTT tekrarında çift kayıt olmasın:
    UNIQUE (device_id, boot_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_telemetry_dev_ts ON telemetry(device_id, ts_utc);

CREATE TABLE IF NOT EXISTS commands (
    command_id    TEXT PRIMARY KEY,
    session_id    TEXT,
    device_id     TEXT NOT NULL REFERENCES devices(device_id),
    action        TEXT NOT NULL,               -- move/stop/measure/water
    direction     TEXT,
    speed_pct     INTEGER,
    duration_ms   INTEGER,
    plant_id      TEXT,
    issued_at_ms  INTEGER NOT NULL,
    expires_at_ms INTEGER NOT NULL,
    -- queued: sıraya alındı (HTTP 202) | accepted/rejected/completed/failed: robot ack'i
    -- expired: süresi doldu, robot hiç cevap vermedi
    status        TEXT NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued','accepted','rejected','completed','failed','expired')),
    reason        TEXT,
    created_utc   TEXT NOT NULL,
    updated_utc   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_commands_dev_created ON commands(device_id, created_utc);

CREATE TABLE IF NOT EXISTS events (
    event_id    TEXT PRIMARY KEY,              -- robotun verdiği olay kimliği (tekrar kaydı önler)
    device_id   TEXT NOT NULL REFERENCES devices(device_id),
    type        TEXT NOT NULL,                 -- measure/water/fault/...
    payload_json TEXT,
    ts_utc      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_dev_ts ON events(device_id, ts_utc);

CREATE TABLE IF NOT EXISTS images (
    image_id        TEXT PRIMARY KEY,
    plant_id        TEXT REFERENCES plants(plant_id),
    captured_utc    TEXT NOT NULL,
    robot_state     TEXT,                      -- 'stationary'/'moving'/'unknown'
    file_path       TEXT,                      -- kalıcı JPEG
    json_path       TEXT,                      -- kalıcı analiz JSON
    status          TEXT NOT NULL DEFAULT 'received'
                    CHECK (status IN ('received','analyzing','done','failed')),
    result_label    TEXT,                      -- no_symptom/powdery_mildew_suspect/leaf_spot_sign/yellowing_sign/not_assessable
    score           REAL,                      -- doğrulanmadan "olasılık" diye sunulmaz
    model_version   TEXT,
    quality_flag    TEXT,                      -- ok/blurry/no_leaf/...
    analyzed_utc    TEXT,                      -- analiz bitiş zamanı
    analysis_ms     INTEGER,                   -- analiz süresi
    displayed_utc   TEXT,                      -- panel sonucu aldığında (POST /displayed)
    archived_utc    TEXT,
    display_failed  INTEGER NOT NULL DEFAULT 0 -- panel kapalıydı, yedek arşivlendi
);
CREATE INDEX IF NOT EXISTS idx_images_plant_ts ON images(plant_id, captured_utc);

-- Tek kontrol oturumu: tabloda en çok 1 satır (id=1). Aynı anda yalnız bir kişi robotu sürebilir.
CREATE TABLE IF NOT EXISTS control_session (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
    session_id    TEXT NOT NULL,
    owner         TEXT,
    acquired_utc  TEXT NOT NULL,
    expires_ms    INTEGER NOT NULL             -- kira bitişi (epoch ms); geçtiyse oturum boş sayılır
);
