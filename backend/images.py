"""Görüntü servisi (GÜN 3): yükleme kaydı -> analiz kuyruğu -> panel bildirimi -> kalıcı JPEG/JSON arşivi.

Akış (plan):  geçici görüntü (tmp/) -> analiz (3. kişinin predict fonksiyonu) -> panel 'displayed' bildirimi
              -> arşiv (archive/<image_id>.jpg + .json).  Panel kapalıysa DISPLAY_TIMEOUT_S sonra yine
              arşivlenir ve display_failed=1 kaydı tutulur.

3. kişinin vision/predict.py dosyasında şu sözleşmeye uyan bir fonksiyon olmalı:
    predict(image_path: str) -> {"label": <etiket kodu>, "score": 0..1 ya da None,
                                  "model_version": "v1", "quality_flag": "ok|blurry|no_leaf|..."}
Etiket kodları: no_symptom, powdery_mildew_suspect, leaf_spot_sign, yellowing_sign, not_assessable.
Bu dosya yoksa 'stub' kullanılır: her kare 'not_assessable' (model yok) olur.
"""
import json
import logging
import os
import queue
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone

import db
from demo_data import LABEL_TEXT_TR

log = logging.getLogger("images")
LABELS = tuple(LABEL_TEXT_TR.keys())


class DuplicateImage(Exception):
    """Aynı image_id ikinci kez yüklendi."""


def stub_predict(image_path):
    """Gerçek model yokken kullanılan yer tutucu: dürüstçe 'değerlendirilemedi' der."""
    return {"label": "not_assessable", "score": None, "model_version": "stub-0", "quality_flag": "no_model"}

def load_default_analyzer():
    """vision/predict.py içindeki predict'i yüklemeyi dener; olmazsa stub."""
    import sys
    here = os.path.dirname(os.path.abspath(__file__))     # backend/
    for yol in (os.path.dirname(here), here):             # repo kökü, sonra backend/
        if yol not in sys.path:
            sys.path.insert(0, yol)                        # PYTHONPATH olmadan vision/ bulunsun
    try:
        from vision.predict import predict
        log.info("Analizör: vision.predict.predict yüklendi")
        return predict
    except Exception as e:   # ImportError ya da modelin yükleme hatası
        log.warning("vision.predict yüklenemedi (%s); stub kullanılacak", e)
        return stub_predict


def validate_result(r):
    """Analizör çıktısını denetler. (normalize_sözlük, None) ya da (None, hata_metni)."""
    if not isinstance(r, dict):
        return None, "invalid_model_output"
    label, score = r.get("label"), r.get("score")
    if label not in LABELS:
        return None, "invalid_label"
    if score is not None and (isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 1):
        return None, "invalid_score"
    version = r.get("model_version")
    if not isinstance(version, str) or not version:
        return None, "invalid_model_version"
    flag = r.get("quality_flag") if isinstance(r.get("quality_flag"), str) else "ok"
    return {"label": label, "score": None if score is None else float(score),
            "model_version": version, "quality_flag": flag}, None


class ImageService:
    def __init__(self, cfg, writer, analyzer=None):
        self.cfg, self.writer = cfg, writer
        self.analyzer = analyzer or load_default_analyzer()
        base = cfg["IMAGE_DIR"]
        self.tmp_dir = os.path.join(base, "tmp")
        self.archive_dir = os.path.join(base, "archive")
        os.makedirs(self.tmp_dir, exist_ok=True)
        os.makedirs(self.archive_dir, exist_ok=True)
        self.q = queue.Queue()
        self._thread, self._stop = None, False

    # ------------------------------------------------------------------ yükleme
    @staticmethod
    def new_image_id():
        return "img-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:4]

    def save_upload(self, data, image_id, plant_id, robot_state, captured_utc):
        """JPEG'i tmp/ altına yazar ve images tablosuna 'received' olarak ekler.
        Aynı image_id varsa DuplicateImage fırlatır (çift kayıt yok)."""
        part = os.path.join(self.tmp_dir, f"{image_id}.jpg.part")
        final = os.path.join(self.tmp_dir, f"{image_id}.jpg")
        with open(part, "wb") as f:
            f.write(data)

        def write(conn):
            try:
                conn.execute("INSERT INTO images(image_id, plant_id, captured_utc, robot_state, file_path, status) "
                             "VALUES (?,?,?,?,?, 'received')", (image_id, plant_id, captured_utc, robot_state, final))
            except sqlite3.IntegrityError as e:
                if "UNIQUE" in str(e).upper() or "PRIMARY" in str(e).upper():
                    raise DuplicateImage(image_id)
                raise
        try:
            self.writer.run(write)
        except BaseException:
            os.remove(part)
            raise
        os.replace(part, final)    # atomik: yarım dosya hiçbir zaman final adıyla görünmez

    def enqueue(self, image_id):
        self.q.put(image_id)

    # ------------------------------------------------------------------ analiz
    def _run_analyzer(self, path):
        """Analizörü ayrı iş parçacığında zaman aşımıyla çalıştırır. (sonuç_ya_da_None, hata_ya_da_None, süre_ms)."""
        box = {}

        def target():
            try:
                box["r"] = self.analyzer(path)
            except Exception as e:
                box["e"] = f"model_error:{type(e).__name__}"
        t0 = time.monotonic()
        th = threading.Thread(target=target, daemon=True)
        th.start()
        th.join(self.cfg["ANALYSIS_TIMEOUT_S"])
        ms = int((time.monotonic() - t0) * 1000)
        if th.is_alive():
            return None, "model_timeout", ms
        if "e" in box:
            return None, box["e"], ms
        result, err = validate_result(box.get("r"))
        return result, err, ms

    def process(self, image_id):
        """Tek görüntüyü analiz eder. received -> analyzing -> done/failed. Zaten işlenmişse dokunmaz."""
        def claim(conn):
            cur = conn.execute("UPDATE images SET status='analyzing' WHERE image_id=? AND status='received'", (image_id,))
            if cur.rowcount == 0:
                return None
            return conn.execute("SELECT file_path FROM images WHERE image_id=?", (image_id,)).fetchone()["file_path"]
        path = self.writer.run(claim)
        if path is None:
            return
        if not os.path.exists(path):
            result, err, ms = None, "file_missing", 0
        else:
            result, err, ms = self._run_analyzer(path)

        def finish(conn):
            if result:
                conn.execute("UPDATE images SET status='done', result_label=?, score=?, model_version=?, quality_flag=?,"
                             " analyzed_utc=?, analysis_ms=? WHERE image_id=?",
                             (result["label"], result["score"], result["model_version"], result["quality_flag"],
                              db.utc_now_iso(), ms, image_id))
            else:   # model hatası/zaman aşımı açıkça 'failed' görünür; etiket 'değerlendirilemedi'
                conn.execute("UPDATE images SET status='failed', result_label='not_assessable', quality_flag=?,"
                             " analyzed_utc=?, analysis_ms=? WHERE image_id=?", (err, db.utc_now_iso(), ms, image_id))
        self.writer.run(finish)

    # ------------------------------------------------------------------ arşiv
    def archive_due(self, now=None):
        """Analizi bitmiş görüntülerden: panel gösterdiyse ya da süre dolduysa arşivler. Kaç tane arşivlendiğini döndürür."""
        now = now or datetime.now(timezone.utc)
        conn = db.connect(self.cfg["DB_PATH"])
        try:
            rows = conn.execute("SELECT * FROM images WHERE status IN ('done','failed') AND archived_utc IS NULL").fetchall()
        finally:
            conn.close()
        count = 0
        for row in rows:
            analyzed = db.parse_iso(row["analyzed_utc"] or "")
            waited = (now - analyzed).total_seconds() if analyzed else 1e9
            if row["displayed_utc"] or waited >= self.cfg["DISPLAY_TIMEOUT_S"]:
                self._archive(row, display_failed=0 if row["displayed_utc"] else 1)
                count += 1
        return count

    def _archive(self, row, display_failed):
        image_id = row["image_id"]
        jpg = os.path.join(self.archive_dir, f"{image_id}.jpg")
        js = os.path.join(self.archive_dir, f"{image_id}.json")
        if os.path.exists(row["file_path"]):
            os.replace(row["file_path"], jpg)           # geçici -> kalıcı (taşı, kopya bırakma)
        elif not os.path.exists(jpg):
            log.error("Arşivlenecek dosya yok: %s", image_id)
        meta = {k: row[k] for k in row.keys() if k not in ("file_path", "json_path")}
        meta.update(archived_utc=db.utc_now_iso(), display_failed=display_failed, result_text_tr=LABEL_TEXT_TR.get(row["result_label"]))
        with open(js + ".part", "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        os.replace(js + ".part", js)

        # WHERE archived_utc IS NULL: aynı görüntü iki kez arşivlenmiş sayılmaz (çift kayıt yok).
        self.writer.run(lambda conn: conn.execute(
            "UPDATE images SET archived_utc=?, display_failed=?, file_path=?, json_path=? "
            "WHERE image_id=? AND archived_utc IS NULL", (meta["archived_utc"], display_failed, jpg, js, image_id)))

    # ------------------------------------------------------------------ açılış kurtarma + iş parçacığı
    def recover(self):
        """Çökme sonrası: 'analyzing' kalanları yeniden sıraya al; dosyası olmayanı 'failed' yap."""
        def fix(conn):
            conn.execute("UPDATE images SET status='received' WHERE status='analyzing'")
            return [r for r in conn.execute("SELECT image_id, file_path FROM images WHERE status='received'")]
        for r in self.writer.run(fix):
            if os.path.exists(r["file_path"]):
                self.enqueue(r["image_id"])
            else:
                self.writer.run(lambda c, i=r["image_id"]: c.execute(
                    "UPDATE images SET status='failed', result_label='not_assessable', quality_flag='file_missing',"
                    " analyzed_utc=? WHERE image_id=?", (db.utc_now_iso(), i)))

    def start(self):
        self.recover()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop = True

    def _loop(self):
        while not self._stop:
            try:
                self.process(self.q.get(timeout=1))
            except queue.Empty:
                pass
            except Exception:
                log.exception("Analiz döngüsü hatası")  
            try:
                self.archive_due()
            except Exception:
                log.exception("Arşiv hatası")
