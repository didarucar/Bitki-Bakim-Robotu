
"""SQLite yardımcıları.
Okuma: her istek kendi bağlantısını açar (WAL sayesinde okuma yazmayı engellemez).
Yazma: HEPSİ DbWriter üzerinden geçer -> aynı anda tek yazan, sıralı ve atomik (Gün 3)."""
import os
import sqlite3
import threading
from datetime import datetime, timezone

SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")

# Eski (Gün 1-2) veritabanlarına sonradan eklenen sütunlar: CREATE IF NOT EXISTS bunları eklemez.
MIGRATIONS = {"images": [("analyzed_utc", "TEXT"), ("analysis_ms", "INTEGER")]}


def utc_now_iso():
    """Şu anki UTC zamanı 'YYYY-MM-DDTHH:MM:SS.mmmZ' biçiminde döndürür."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso(ts):
    """ISO metnini timezone'lu datetime'a çevirir; hatalıysa None."""
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def connect(db_path, shared=False):
    """Yeni bağlantı. WAL: okuma yazmayı engellemesin; foreign_keys: ilişkiler denetlensin.
    shared=True: bağlantı birden çok iş parçacığından kullanılacak (DbWriter içinde, kilitle korunur)."""
    folder = os.path.dirname(db_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10, check_same_thread=not shared)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(db_path, device_id="robot01"):
    """Tabloları (yoksa) oluşturur, eksik sütunları ekler, varsayılan cihazı yazar. Tekrar çalıştırmak güvenlidir."""
    conn = connect(db_path)
    try:
        with open(SCHEMA_PATH, encoding="utf-8") as f:
            conn.executescript(f.read())
        for table, cols in MIGRATIONS.items():
            have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            for name, typ in cols:
                if name not in have:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")
        conn.execute("INSERT OR IGNORE INTO devices(device_id, name) VALUES (?, ?)", (device_id, device_id))
        conn.commit()
    finally:
        conn.close()


class DbWriter:
    """Tek yazıcı: tüm yazma işleri bir kilit altında, TEK bağlantıyla sırayla çalışır.
    Kullanım:  writer.run(lambda conn: conn.execute(...))   # iş başarılıysa commit, hata olursa rollback.
    Aynı veritabanı yolu için hep aynı nesne döner (DbWriter.get), böylece API, MQTT köprüsü ve
    analiz iş parçacığı birbirini sıraya dizer; 'database is locked' hatası beklenmez."""
    _registry = {}
    _reg_lock = threading.Lock()

    @classmethod
    def get(cls, path):
        key = os.path.abspath(path)
        with cls._reg_lock:
            if key not in cls._registry:
                cls._registry[key] = cls(path)
            return cls._registry[key]

    @classmethod
    def close_all(cls):
        """Tüm yazıcıların bağlantısını kapatıp kayıttan siler (testler + temiz kapanış).
        Windows'ta açık SQLite/WAL dosyası silinemediği için testlerin tearDown'ında çağrılır."""
        with cls._reg_lock:
            writers = list(cls._registry.values())
            cls._registry.clear()
        for w in writers:
            w.close()

    def close(self):
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                finally:
                    self._conn = None

    def __init__(self, path):
        self.path = path
        self._lock = threading.RLock()
        self._conn = None

    def run(self, fn):
        with self._lock:
            if self._conn is None:
                self._conn = connect(self.path, shared=True)
            try:
                result = fn(self._conn)
                self._conn.commit()
                return result
            except BaseException:
                self._conn.rollback()
                raise
