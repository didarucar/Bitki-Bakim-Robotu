"""
IoTProjem - 3. kisi - vision/bitki_yok_ekle.py
"bitki_yok" sinifi icin toplanan fotograflari metadata.csv'ye ekler.

Ne yapmali?
  1. Bitki OLMAYAN fotograflari (duvar, tavan, zemin, masa, yuz, el, ekran,
     kapi, pencere...) su klasore koy:
         vision/veri/ham/bitki_yok/
     En iyisi robotun kamerasiyla (OV2640) cekilmis olanlardir.
     Hedef: en az 60, ideal 100+ fotograf.
  2. Calistir:   python bitki_yok_ekle.py
  3. Sonra:      python veri_ayir.py   ve   python train.py

Program ayni dosyayi iki kez eklemez; tekrar calistirmak guvenlidir.
"""

import csv
import re
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
METADATA = KLASOR / "metadata.csv"
BITKI_YOK = KLASOR / "veri" / "ham" / "bitki_yok"
UZANTILAR = {".jpg", ".jpeg", ".png"}
# img-20261128-164645-r01-0001 -> ayni 10 dakikalik cekim serisi ayni grup
OV_DESENI = re.compile(r"^img-(\d{8})-(\d{3})\d{3}-")


def main():
    BITKI_YOK.mkdir(parents=True, exist_ok=True)
    with open(METADATA, encoding="utf-8-sig") as f:
        okuyucu = csv.DictReader(f, delimiter=";")
        alanlar = okuyucu.fieldnames
        satirlar = list(okuyucu)
    mevcut = {r["dosya"] for r in satirlar}

    dosyalar = sorted(p for p in BITKI_YOK.iterdir() if p.suffix.lower() in UZANTILAR)
    if not dosyalar:
        raise SystemExit(f"Klasor bos: {BITKI_YOK}\nBitki olmayan fotograflari buraya koyup tekrar calistir.")

    eklenen = 0
    for p in dosyalar:
        yol = f"veri/ham/bitki_yok/{p.name}"
        if yol in mevcut:
            continue
        m = OV_DESENI.match(p.name)
        grup = f"by-{m.group(1)}-{m.group(2)}" if m else f"by-{p.stem[:40]}"
        satir = {a: "" for a in alanlar}
        satir.update({
            "dosya": yol,
            "orijinal_dosya": p.name,
            "kaynak": "Ekip OV2640 çekimi" if m else "Ekip çekimi",
            "lisans": "Ekibe ait",
            "bitki_turu": "yok",
            "yeni_etiket": "bitki_yok",
            "grup_id": grup,
            "durum": "kullan",
            "notlar": "Bitki olmayan sahne (reddetme sınıfı)",
        })
        satirlar.append(satir)
        eklenen += 1

    with open(METADATA, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=alanlar, delimiter=";")
        w.writeheader()
        w.writerows(satirlar)

    toplam = sum(1 for r in satirlar if r["yeni_etiket"] == "bitki_yok" and r["durum"] == "kullan")
    print(f"{eklenen} yeni fotograf eklendi. 'bitki_yok' sinifinda toplam {toplam} fotograf var.")
    if toplam < 60:
        print(f"UYARI: En az 60 fotograf onerilir ({60 - toplam} tane daha topla).")
    print("Simdi:  python veri_ayir.py   ardindan   python train.py")


if __name__ == "__main__":
    main()
