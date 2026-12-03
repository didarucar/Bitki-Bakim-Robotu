# -*- coding: utf-8 -*-
"""
IoTProjem - 3. kisi - vision/plantdoc_ekle.py
PlantDoc veri setini (gercek ortam yaprak fotograflari) bizim 4 sinifa esleyip ekler.

Kaynak : https://github.com/pratikkayal/PlantDoc-Dataset
Lisans : CC BY 4.0  (kaynak gostermek sartiyla kullanilabilir)
Atif   : Singh, D. ve dig. "PlantDoc: A Dataset for Visual Plant Disease Detection",
         CoDS-COMAD 2020.

Neden  : v4'un egitim verisi cogunlukla tek yaprak / sade arka planli fotograflardi.
         PlantDoc fotograflari internetten, gercek ortamda (bahce, sera, el, saksi)
         cekilmis; robot kamerasinin gorecegi daginik arka planlara daha yakin.
         Bu da "bitki var ama model bitki_yok diyor" hatasini azaltmak icin.

Esleme kararlari:
  saglikli yapraklar (elma, biber, yaban mersini, kiraz, seftali, ahududu, soya,
      cilek, domates, uzum)                                  -> belirgin_belirti_yok
  kabak kulleme                                              -> kulleme_suphesi
  leke tipi hastaliklar (elma karalekesi ve pas, biber lekesi, misir gri leke ve pas,
      domates septoria / bakteriyel leke / erken yaniklik, patates erken yaniklik,
      uzum kara curuklugu)                                   -> yaprak_lekesi_belirtisi
  domates sari yaprak kivirciklik virusu, domates mozaik     -> sararma_belirtisi
  KULLANILMAYANLAR (belirtileri bizim siniflarla net ortusmuyor):
      misir yaprak yanikligi, domates/patates gec yaniklik, domates yaprak kufu,
      kirmizi orumcek (2 foto)

Bolumler: PlantDoc'un kendi test klasoru -> test; egitim klasorunun ~%15'i
(dosya adina gore sabit secim) -> dogrulama; kalani -> egitim.
Fotograflar uzun kenari 640 piksel olacak sekilde kucultulur (egitim hizi).

Calistirma:
    python plantdoc_ekle.py --kaynak <PlantDoc-Dataset klasoru>
Cikti:
    veri/ham/plantdoc/<etiket>/pd_*.jpg
    veri/ham/plantdoc/plantdoc.csv
"""
import argparse
import csv
import hashlib
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

KLASOR = Path(__file__).resolve().parent
CIKTI = KLASOR / "veri" / "ham" / "plantdoc"
UZUN_KENAR = 640

ESLEME = {
    "Apple leaf": "belirgin_belirti_yok",
    "Bell_pepper leaf": "belirgin_belirti_yok",
    "Blueberry leaf": "belirgin_belirti_yok",
    "Cherry leaf": "belirgin_belirti_yok",
    "Peach leaf": "belirgin_belirti_yok",
    "Raspberry leaf": "belirgin_belirti_yok",
    "Soyabean leaf": "belirgin_belirti_yok",
    "Strawberry leaf": "belirgin_belirti_yok",
    "Tomato leaf": "belirgin_belirti_yok",
    "grape leaf": "belirgin_belirti_yok",
    "Squash Powdery mildew leaf": "kulleme_suphesi",
    "Apple Scab Leaf": "yaprak_lekesi_belirtisi",
    "Apple rust leaf": "yaprak_lekesi_belirtisi",
    "Bell_pepper leaf spot": "yaprak_lekesi_belirtisi",
    "Corn Gray leaf spot": "yaprak_lekesi_belirtisi",
    "Corn rust leaf": "yaprak_lekesi_belirtisi",
    "Tomato Septoria leaf spot": "yaprak_lekesi_belirtisi",
    "Tomato leaf bacterial spot": "yaprak_lekesi_belirtisi",
    "Tomato Early blight leaf": "yaprak_lekesi_belirtisi",
    "Potato leaf early blight": "yaprak_lekesi_belirtisi",
    "grape leaf black rot": "yaprak_lekesi_belirtisi",
    "Tomato leaf yellow virus": "sararma_belirtisi",
    "Tomato leaf mosaic virus": "sararma_belirtisi",
}


def bolum_sec(kaynak_bolum, dosya_adi):
    if kaynak_bolum == "test":
        return "test"
    h = int(hashlib.md5(dosya_adi.encode("utf-8")).hexdigest(), 16) % 100
    return "dogrulama" if h < 15 else "egitim"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaynak", required=True)
    a = ap.parse_args()
    kaynak = Path(a.kaynak)
    satirlar, atlanan, bozuk = [], Counter(), 0
    gorulen_ozet = set()
    for kb in ("train", "test"):
        for sinif_klasor in sorted((kaynak / kb).iterdir()):
            if not sinif_klasor.is_dir():
                continue
            etiket = ESLEME.get(sinif_klasor.name)
            if etiket is None:
                atlanan[sinif_klasor.name] += len(list(sinif_klasor.iterdir()))
                continue
            for p in sorted(sinif_klasor.iterdir()):
                try:
                    ham = p.read_bytes()
                    ozet = hashlib.md5(ham).hexdigest()
                    if ozet in gorulen_ozet:        # birebir ayni dosya: tekrar ekleme
                        atlanan["birebir_tekrar"] += 1
                        continue
                    im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
                    if min(im.size) < 64:
                        atlanan["cok_kucuk"] += 1
                        continue
                except Exception:
                    bozuk += 1
                    continue
                gorulen_ozet.add(ozet)
                im.thumbnail((UZUN_KENAR, UZUN_KENAR))
                hedef_klasor = CIKTI / etiket
                hedef_klasor.mkdir(parents=True, exist_ok=True)
                ad = f"pd_{ozet[:12]}.jpg"
                im.save(hedef_klasor / ad, quality=90)
                bolum = bolum_sec(kb, ozet)
                satirlar.append({
                    "dosya": (hedef_klasor / ad).relative_to(KLASOR).as_posix(),
                    "orijinal_dosya": f"{kb}/{sinif_klasor.name}/{p.name}",
                    "kaynak": "PlantDoc (github.com/pratikkayal/PlantDoc-Dataset)",
                    "lisans": "CC BY 4.0",
                    "bitki_turu": sinif_klasor.name.split(" ")[0].split("_")[0].lower(),
                    "orijinal_etiket": sinif_klasor.name,
                    "yeni_etiket": etiket,
                    "grup_id": f"pd-{ozet[:12]}",
                    "bolum": bolum,
                    "durum": "kullan",
                    "notlar": "",
                })
    CIKTI.mkdir(parents=True, exist_ok=True)
    with open(CIKTI / "plantdoc.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(satirlar[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(satirlar)
    print(f"Eklenen: {len(satirlar)}  bozuk: {bozuk}")
    for b in ("egitim", "dogrulama", "test"):
        print(f"  {b:10s}", dict(Counter(r['yeni_etiket'] for r in satirlar if r['bolum'] == b)))
    print("Atlanan:", dict(atlanan))


if __name__ == "__main__":
    main()
