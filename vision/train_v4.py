# -*- coding: utf-8 -*-
"""
IoTProjem - 3. kisi - vision/train_v4.py
v4: v3 modelini robottaki OV2640 kamerasina uyarlar.

Neden: v3, gercek kamera karelerinde (1 Aralik 2026, laboratuvar difenbahyasi)
  - saksi/bitki gorunen karelere "bitki_yok" dedi,
  - difenbahyanin DOGAL alacali desenini "yaprak_lekesi" sandi.
Ne yapildi:
  1. v3 agirliklarindan baslanir (ImageNet indirmeye gerek yok).
  2. Egitim verisine eklenenler:
       - veri/ham/difenbahya/ek_veri.csv  (ek_veri_olustur.py: 6 telefon fotografindan,
         kamera benzetimli 261 ornek; hepsi egitimde)
       - veri/ham/kamera_ov2640/bitki_yok_egitim  (gercek kamera, bitkisiz 8 kare)
  3. Egitimde goruntulerin yarisina rastgele OV2640 benzetimi uygulanir (kamera_benzetimi.py).
  4. Model secimi: normal dogrulama F1 + kamera-benzetimli dogrulama F1 ortalamasi.
  5. Rapor: normal test, kamera-benzetimli test ve GERCEK kamera kareleri ayri ayri.
Ilk 10 katman donuk tutulur (CPU'da hiz + az veriyle asiri ogrenmeyi onler).

Calistirma:  python train_v4.py
Cikti     :  modeller/bitki_v4.pt, preprocessing.json, metrics.json,
             sonuclar/v4_kamera_testi.csv, sonuclar/karisiklik_matrisi.png
"""
import csv
import json
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

import train as T                      # v3 yardimcilari (goruntu_ac, esik_sec, karisiklik_ciz ...)
from kamera_benzetimi import RastgeleKameraBenzetimi, ov2640_benzet

MODEL_SURUMU = "v4.0"
KLASOR = Path(__file__).resolve().parent
ESKI_MODEL = KLASOR / "modeller" / "bitki_v3.pt"
YENI_MODEL = KLASOR / "modeller" / "bitki_v4.pt"
EK_VERI = KLASOR / "veri" / "ham" / "difenbahya" / "ek_veri.csv"
KAMERA_EGITIM = KLASOR / "veri" / "ham" / "kamera_ov2640" / "bitki_yok_egitim"
KAMERA_TEST = KLASOR / "veri" / "ham" / "kamera_ov2640" / "test"
EPOK = 7
LR = 1e-4
DONUK_KATMAN = 10
BATCH = 16
SEED = 42

# Gercek kamera test kareleri: beklenen sonuc.
#   "bitki_var" = bitki_yok DISINDA herhangi bir sonuc (ya da dusuk guven) kabul
KAMERA_BEKLENEN = {
    "tavan_0420.jpg": "bitki_yok",
    "bitki_0415.jpg": "bitki_var", "bitki_0418.jpg": "bitki_var", "bitki_0419.jpg": "bitki_var",
    "yaprak_0416.jpg": "belirgin_belirti_yok", "yaprak_0417.jpg": "belirgin_belirti_yok",
    "yaprak_elde.jpg": "bitki_var",
}


class Veri(Dataset):
    def __init__(self, satirlar, donusum, siniflar, benzet=False):
        self.s, self.d, self.k, self.benzet = satirlar, donusum, siniflar, benzet

    def __len__(self):
        return len(self.s)

    def __getitem__(self, i):
        r = self.s[i]
        im = T.goruntu_ac(KLASOR / r["dosya"])
        if self.benzet:   # sabit tohumla: her epokta ayni bozulma (adil karsilastirma)
            im = ov2640_benzet(im, rng=random.Random(1000 + i))
        return self.d(im), self.k.index(r["yeni_etiket"]), i


def satirlari_oku():
    with open(KLASOR / "split.csv", encoding="utf-8-sig") as f:
        satirlar = list(csv.DictReader(f, delimiter=";"))
    bol = {"egitim": [], "dogrulama": [], "test": []}
    for r in satirlar:
        bol[r["bolum"]].append(r)
    with open(EK_VERI, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            bol["egitim"].append({"dosya": r["dosya"], "yeni_etiket": r["yeni_etiket"],
                                  "bitki_turu": r["bitki_turu"], "grup_id": r["grup_id"], "bolum": "egitim"})
    for p in sorted(KAMERA_EGITIM.glob("*.jpg")):
        bol["egitim"].append({"dosya": p.relative_to(KLASOR).as_posix(), "yeni_etiket": "bitki_yok",
                              "bitki_turu": "-", "grup_id": "kamera-2911", "bolum": "egitim"})
    return bol


def tahmin(model, satirlar, donusum, siniflar, benzet=False):
    yk = DataLoader(Veri(satirlar, donusum, siniflar, benzet), batch_size=32, shuffle=False, num_workers=0)
    return T.tahmin_et(model, yk)


def main():
    T.tohum_ayarla(SEED)
    torch.set_num_threads(max(1, torch.get_num_threads()))
    eski = torch.load(ESKI_MODEL, map_location="cpu", weights_only=False)
    siniflar = list(eski["siniflar"])
    T.SINIFLAR[:] = siniflar
    bol = satirlari_oku()
    for ad, s in bol.items():
        print(f"{ad:10s} {len(s):4d}  {dict(Counter(r['yeni_etiket'] for r in s))}")

    egitim_d = transforms.Compose([
        RastgeleKameraBenzetimi(p=0.5),
        transforms.RandomResizedCrop(T.GORUNTU_BOYUTU, scale=(0.55, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.25, contrast=0.25, saturation=0.25, hue=0.03),
        transforms.ToTensor(),
        transforms.Normalize(T.ORTALAMA, T.SAPMA),
    ])
    _, deg_d = T.donusumler()

    model = models.mobilenet_v2(weights=None)
    model.classifier[1] = nn.Linear(model.last_channel, len(siniflar))
    model.load_state_dict(eski["state_dict"])
    for p in model.features[:DONUK_KATMAN].parameters():
        p.requires_grad = False

    # sinif dengesizligi: kayipta ters frekans agirligi
    say = Counter(r["yeni_etiket"] for r in bol["egitim"])
    agirlik = torch.tensor([len(bol["egitim"]) / (len(siniflar) * say[s]) for s in siniflar], dtype=torch.float32)
    kayip_fn = nn.CrossEntropyLoss(weight=agirlik)
    opt = torch.optim.Adam([p for p in model.parameters() if p.requires_grad], lr=LR)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOK)
    yk = DataLoader(Veri(bol["egitim"], egitim_d, siniflar), batch_size=BATCH, shuffle=True, num_workers=0)

    def dogrulama_puani():
        o1, g1, _ = tahmin(model, bol["dogrulama"], deg_d, siniflar)
        o2, g2, _ = tahmin(model, bol["dogrulama"], deg_d, siniflar, benzet=True)
        f1 = f1_score(g1, o1.argmax(1), average="macro")
        f2 = f1_score(g2, o2.argmax(1), average="macro")
        return f1, f2

    f1, f2 = dogrulama_puani()
    print(f"Baslangic (v3): dogrulama F1 {f1:.3f} | kamera-benzetimli dogrulama F1 {f2:.3f}", flush=True)
    en_iyi, en_iyi_epok, en_iyi_durum = (f1 + f2) / 2, 0, {k: v.clone() for k, v in model.state_dict().items()}
    for ep in range(1, EPOK + 1):
        t0 = time.time()
        kayip = T.epok_egit(model, yk, kayip_fn, opt)
        sched.step()
        f1, f2 = dogrulama_puani()
        puan = (f1 + f2) / 2
        print(f"Epok {ep}/{EPOK}  kayip {kayip:.3f}  dogrulama F1 {f1:.3f}  kamera-benzetimli F1 {f2:.3f}  "
              f"({time.time() - t0:.0f} sn)", flush=True)
        if puan > en_iyi:
            en_iyi, en_iyi_epok = puan, ep
            en_iyi_durum = {k: v.clone() for k, v in model.state_dict().items()}
    model.load_state_dict(en_iyi_durum)
    print(f"En iyi epok: {en_iyi_epok} (ortalama F1 {en_iyi:.3f})")

    # esik: normal + benzetimli dogrulamanin birlesimi
    o1, g1, _ = tahmin(model, bol["dogrulama"], deg_d, siniflar)
    o2, g2, _ = tahmin(model, bol["dogrulama"], deg_d, siniflar, benzet=True)
    esik = T.esik_sec(np.concatenate([o1, o2]), np.concatenate([g1, g2]))
    print("Secilen esik:", esik)

    # testler
    rapor = {}
    for ad, benzet in (("test", False), ("test_kamera_benzetimli", True)):
        o, g, _ = tahmin(model, bol["test"], deg_d, siniflar, benzet=benzet)
        t = o.argmax(1)
        kabul = o.max(1) >= esik
        rapor[ad] = {
            "makro_f1": round(f1_score(g, t, average="macro"), 4),
            "dogruluk": round(float((t == g).mean()), 4),
            "esik_ile_kapsama": round(float(kabul.mean()), 4),
            "esik_ile_kabul_edilenlerde_dogruluk": round(float((t[kabul] == g[kabul]).mean()), 4) if kabul.any() else None,
            "sinif_bazinda": classification_report(g, t, labels=list(range(len(siniflar))),
                                                   target_names=siniflar, output_dict=True, zero_division=0),
        }
        print(f"{ad}: makro F1 {rapor[ad]['makro_f1']}  dogruluk {rapor[ad]['dogruluk']}")
        if not benzet:
            T.karisiklik_ciz(confusion_matrix(g, t, labels=list(range(len(siniflar)))),
                             KLASOR / "sonuclar" / "karisiklik_matrisi.png")

    # gercek kamera kareleri
    model.eval()
    satir_k, dogru, toplam = [], 0, 0
    for p in sorted(KAMERA_TEST.glob("*.jpg")):
        beklenen = KAMERA_BEKLENEN.get(p.name, "bitki_yok")
        with torch.no_grad():
            ol = torch.softmax(model(deg_d(T.goruntu_ac(p)).unsqueeze(0)), 1)[0].numpy()
        tah = siniflar[int(ol.argmax())]
        guv = float(ol.max())
        sonuc = tah if (guv >= esik or tah == "bitki_yok") else "dusuk_guven"
        if beklenen == "bitki_var":
            ok = sonuc != "bitki_yok"
        else:
            ok = sonuc == beklenen
        dogru += ok; toplam += 1
        satir_k.append([p.name, beklenen, sonuc, round(guv, 3), "DOGRU" if ok else "YANLIS"])
        print(f"  {p.name:34s} beklenen {beklenen:22s} sonuc {sonuc:24s} {guv:.2f}  {'OK' if ok else 'X'}")
    with open(KLASOR / "sonuclar" / "v4_kamera_testi.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["dosya", "beklenen", "sonuc", "guven", "degerlendirme"])
        w.writerows(satir_k)
    rapor["gercek_kamera"] = {"dogru": dogru, "toplam": toplam}
    print(f"Gercek kamera kareleri: {dogru}/{toplam} dogru")

    torch.save({"model_surumu": MODEL_SURUMU, "mimari": "mobilenet_v2", "siniflar": siniflar,
                "state_dict": model.state_dict()}, YENI_MODEL)
    on = json.load(open(KLASOR / "preprocessing.json", encoding="utf-8")) if (KLASOR / "preprocessing.json").exists() else {}
    on.update({"model_surumu": MODEL_SURUMU, "model_dosyasi": "modeller/bitki_v4.pt", "mimari": "mobilenet_v2",
               "siniflar": siniflar, "yeniden_boyut": T.YENIDEN_BOYUT, "kirpma": T.GORUNTU_BOYUTU,
               "ortalama": T.ORTALAMA, "sapma": T.SAPMA, "renk": "RGB", "esik": esik,
               "esik_alti_sonuc": "degerlendirilemedi", "red_siniflari": ["bitki_yok"]})
    json.dump(on, open(KLASOR / "preprocessing.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({"model_surumu": MODEL_SURUMU, "tarih": time.strftime("%Y-%m-%d %H:%M"),
               "temel_model": "v3.0", "en_iyi_epok": en_iyi_epok, "esik": esik,
               "veri": {k: dict(Counter(r["yeni_etiket"] for r in v)) for k, v in bol.items()},
               **rapor}, open(KLASOR / "metrics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Kaydedildi:", YENI_MODEL)


if __name__ == "__main__":
    main()
