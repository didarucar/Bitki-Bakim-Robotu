# -*- coding: utf-8 -*-
"""
IoTProjem - 3. kisi - vision/ek_veri_olustur.py
Laboratuvardaki difenbahyanin telefon fotograflarindan, robottaki OV2640 kamerasinin
goruntusune benzetilmis ek egitim verisi uretir.

Her kaynak fotograf icin elle secilmis bolgeler (kutu) ve etiketleri asagidadir.
Her bolgeden rastgele kirpma + dondurme + kamera benzetimi ile ADET kadar ornek uretilir.
Ayni fotograftan gelen tum ornekler ayni grup_id'yi alir ve hepsi EGITIM bolumune gider
(dogrulama/test ile karismaz, ezber olcumu sismez).

Etiket kararlari (1 Aralik 2026, gozlem: ekip + gorsel inceleme):
  - Alacali acik sari/beyaz desen = difenbahyanin DOGAL rengi -> belirgin_belirti_yok
  - Kahverengi, kuru, kagit gibi doku (kenar kurumasi, kurumus yapraklar) -> yaprak_lekesi_belirtisi
  - Sarkmis, soluk, sarimsi yaprak -> sararma_belirtisi
  - Bitki icermeyen bolgeler (duvar, masa, klavye, sise) -> bitki_yok

Calistirma:
    python ek_veri_olustur.py --kaynak <foto klasoru> [--adet 18]
Cikti:
    veri/ham/difenbahya/<etiket>/dfb_*.jpg
    veri/ham/difenbahya/ek_veri.csv
    sonuclar/ek_veri_bolgeler.jpg   (kutularin kontrol gorseli)
"""
import argparse
import csv
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from kamera_benzetimi import ov2640_benzet

KLASOR = Path(__file__).resolve().parent
CIKTI = KLASOR / "veri" / "ham" / "difenbahya"

# kaynak dosya -> [(etiket, (x0, y0, x1, y1), aciklama[, zorunlu_kutu]), ...]  koordinatlar 1200x1600 fotografa gore
# zorunlu_kutu: belirtinin oldugu yer. Kirpma her zaman bu alani icerir; yoksa saglikli
# desen yanlislikla "leke" diye etiketlenirdi.
KURU_KENAR = (330, 1030, 720, 1260)   # dfb_01: kahverengi kuru kenar
BOLGELER = {
    "dfb_01_kenar_kurumasi.jpg": [
        ("yaprak_lekesi_belirtisi", (180, 860, 820, 1420), "kahverengi kuru kenar, yakindan", KURU_KENAR),
        ("yaprak_lekesi_belirtisi", (200, 280, 1000, 1500), "kenari kurumus yaprak, tamami", KURU_KENAR),
        ("bitki_yok", (1015, 560, 1200, 1250), "sagdaki cihazlar"),
    ],
    "dfb_02_saglikli_yaprak.jpg": [
        ("belirgin_belirti_yok", (80, 220, 1110, 1400), "alacali saglikli yaprak"),
    ],
    "dfb_03_bitki_tamami.jpg": [
        ("belirgin_belirti_yok", (0, 0, 1200, 1150), "bitkinin ust kismi"),
        ("belirgin_belirti_yok", (440, 0, 1030, 700), "ust yaprak"),
        ("belirgin_belirti_yok", (0, 420, 700, 920), "sol yaprak"),
        ("belirgin_belirti_yok", (660, 800, 1200, 1600), "sag yaprak"),
        ("bitki_yok", (0, 1180, 300, 1600), "klavye"),
    ],
    "dfb_04_sarkmis_yaprak.jpg": [
        ("sararma_belirtisi", (280, 40, 780, 1180), "sarkmis soluk yaprak"),
        ("sararma_belirtisi", (200, 0, 880, 900), "sarkmis yaprak, ust kisim"),
        ("bitki_yok", (790, 0, 1200, 1100), "duvar"),
        ("bitki_yok", (380, 1180, 1200, 1600), "masa ve sise"),
    ],
    "dfb_05_saglikli_yakin.jpg": [
        ("belirgin_belirti_yok", (100, 380, 950, 1600), "alacali saglikli yaprak yakin"),
        ("belirgin_belirti_yok", (100, 0, 800, 540), "ust yaprak"),
    ],
    "dfb_06_kurumus_yapraklar.jpg": [
        ("yaprak_lekesi_belirtisi", (340, 820, 1200, 1600), "saksida kurumus yapraklar"),
        ("bitki_yok", (300, 0, 1200, 480), "duvar"),
    ],
}


def kontrol_gorseli(kaynak, yol):
    renk = {"belirgin_belirti_yok": "lime", "yaprak_lekesi_belirtisi": "orange",
            "sararma_belirtisi": "yellow", "bitki_yok": "red"}
    kareler = []
    for ad, bolgeler in BOLGELER.items():
        im = ImageOps.exif_transpose(Image.open(kaynak / ad)).convert("RGB")
        d = ImageDraw.Draw(im)
        for etiket, k, *_ in bolgeler:
            d.rectangle(k, outline=renk[etiket], width=12)
            d.text((k[0] + 20, k[1] + 20), etiket, fill=renk[etiket])
        kareler.append(im.resize((300, 400)))
    s = Image.new("RGB", (300 * len(kareler), 400), "white")
    for i, k in enumerate(kareler):
        s.paste(k, (i * 300, 0))
    yol.parent.mkdir(parents=True, exist_ok=True)
    s.save(yol, quality=90)


def uret(kaynak, adet, tohum=7):
    rng = random.Random(tohum)
    satirlar = []
    for ad, bolgeler in BOLGELER.items():
        im = ImageOps.exif_transpose(Image.open(kaynak / ad)).convert("RGB")
        grup = "dfb-" + ad.split("_")[1]
        for b, (etiket, (x0, y0, x1, y1), aciklama, *z) in enumerate(bolgeler):
            zorunlu = z[0] if z else None
            klasor = CIKTI / etiket
            klasor.mkdir(parents=True, exist_ok=True)
            n = adet if etiket != "bitki_yok" else max(6, adet // 2)
            for i in range(n):
                # 4:3 (kamera kadraji) rastgele kirpma, bolgenin %65-100'u
                w, h = x1 - x0, y1 - y0
                w_max = min(w, h / 0.75)
                cw = w_max * rng.uniform(0.65, 1.0)
                pay = 0.10                         # donme sonrasi kesilecek kenar payi
                if zorunlu:
                    zx0, zy0, zx1, zy1 = zorunlu
                    gerek = max((zx1 - zx0) / (1 - 2 * pay - 0.06), (zy1 - zy0) / 0.75 / (1 - 2 * pay - 0.06))
                    cw = min(w_max, max(cw, gerek))
                cw = int(cw); ch = int(cw * 0.75)
                if zorunlu:
                    m = int(cw * (pay + 0.03))
                    lo_x, hi_x = max(x0, zx1 + m - cw), min(x1 - cw, zx0 - m)
                    lo_y, hi_y = max(y0, zy1 + m - ch), min(y1 - ch, zy0 - m)
                    cx = rng.randint(lo_x, hi_x) if lo_x <= hi_x else (lo_x + hi_x) // 2
                    cy = rng.randint(lo_y, hi_y) if lo_y <= hi_y else (lo_y + hi_y) // 2
                else:
                    cx = x0 + rng.randint(0, max(0, w - cw))
                    cy = y0 + rng.randint(0, max(0, h - ch))
                parca = im.crop((cx, cy, cx + cw, cy + ch))
                if rng.random() < 0.5:
                    parca = ImageOps.mirror(parca)
                # dondur, siyah koseler kalmasin diye kenar payini kirp
                parca = parca.rotate(rng.uniform(-8, 8), resample=Image.BILINEAR, expand=False)
                pw, ph = parca.size
                parca = parca.crop((int(pw * pay), int(ph * pay), int(pw * (1 - pay)), int(ph * (1 - pay))))
                cikti = ov2640_benzet(parca, rng=rng, guc=rng.uniform(0.6, 1.3))
                dosya = klasor / f"{Path(ad).stem}_b{b}_{i:02d}.jpg"
                cikti.save(dosya, quality=90)
                satirlar.append({
                    "dosya": dosya.relative_to(KLASOR).as_posix(),
                    "orijinal_dosya": ad, "kaynak": "laboratuvar telefon fotografi (ekip)",
                    "lisans": "ekip cekimi", "bitki_turu": "difenbahya" if etiket != "bitki_yok" else "-",
                    "orijinal_etiket": aciklama, "yeni_etiket": etiket, "grup_id": grup,
                    "durum": "kullan", "notlar": "OV2640 benzetimi ile uretildi",
                })
    with open(CIKTI / "ek_veri.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(satirlar[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(satirlar)
    return satirlar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaynak", required=True, help="dfb_01..dfb_06 telefon fotograflarinin klasoru")
    ap.add_argument("--adet", type=int, default=18, help="her bolgeden uretilecek ornek")
    ap.add_argument("--sadece-kontrol", action="store_true")
    a = ap.parse_args()
    kaynak = Path(a.kaynak)
    kontrol_gorseli(kaynak, KLASOR / "sonuclar" / "ek_veri_bolgeler.jpg")
    print("Kontrol gorseli: sonuclar/ek_veri_bolgeler.jpg")
    if a.sadece_kontrol:
        return
    s = uret(kaynak, a.adet)
    from collections import Counter
    print(f"{len(s)} ornek uretildi:", dict(Counter(r['yeni_etiket'] for r in s)))


if __name__ == "__main__":
    main()
