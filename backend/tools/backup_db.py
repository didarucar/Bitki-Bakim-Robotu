"""Çalışırken güvenli veritabanı yedeği (SQLite backup API; WAL ile uyumlu).
Kullanım:  python tools/backup_db.py [--keep 10]
Yedekler data/backups/ altına yazılır, en yeni --keep tanesi saklanır. Demo öncesi bir kez çalıştırın."""
import argparse
import glob
import os
import sqlite3
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Config

ap = argparse.ArgumentParser()
ap.add_argument("--keep", type=int, default=10)
args = ap.parse_args()

if not os.path.exists(Config.DB_PATH):
    sys.exit(f"Veritabanı yok: {Config.DB_PATH}")
out_dir = os.path.join(os.path.dirname(Config.DB_PATH) or ".", "backups")
os.makedirs(out_dir, exist_ok=True)
dest = os.path.join(out_dir, "iotprojem-" + time.strftime("%Y%m%d-%H%M%S") + ".db")
src, dst = sqlite3.connect(Config.DB_PATH), sqlite3.connect(dest)
with dst:
    src.backup(dst)
src.close(); dst.close()
print("Yedek alındı:", dest, f"({os.path.getsize(dest)} bayt)")
for old in sorted(glob.glob(os.path.join(out_dir, "iotprojem-*.db")))[:-args.keep]:
    os.remove(old); print("Eski yedek silindi:", old)
