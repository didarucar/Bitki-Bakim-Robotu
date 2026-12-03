# -*- coding: utf-8 -*-
"""
IoTProjem - 3. kisi - vision/train_v5.py
v5: PlantDoc ile buyutulmus veri (+2.073 gercek ortam fotografi) ve yeni karar kurali.

Veri:
  split.csv (v3 verisi, 971)  +  veri/ham/plantdoc/plantdoc.csv (2.073, kendi bolumleriyle)
  + veri/ham/difenbahya/ek_veri.csv (261, egitim)  + kamera bitkisiz kareler (8, egitim)
Egitim:
  v4 agirliklarindan baslar; ilk 6 katman donuk; egitimin yarisinda OV2640 benzetimi;
  sinif agirlikli kayip; secim = normal + kamera-benzetimli dogrulama ortalamasi.
Karar (karar.py): iki bakis (orta kirpma + tum kare) ortalamasi;
  red_esik ve esik dogrulamadan secilir.
Rapor: v3 testi, PlantDoc testi, ikisinin kamera-benzetimli hali ve gercek kamera kareleri;
  her biri icin makro F1, karar sonrasi dogruluk, "bitki var ama bitki_yok dendi" orani.

Calistirma:  python train_v5.py
Cikti     :  modeller/bitki_v5.pt, preprocessing.json, metrics.json,
             sonuclar/v5_test_raporu.md, sonuclar/v5_karisiklik_*.png, sonuclar/v5_kamera_testi.csv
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
from sklearn.metrics import confusion_matrix, f1_score
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

import train as T
from kamera_benzetimi import RastgeleKameraBenzetimi, ov2640_benzet
from karar import gorunum_donusumleri, karar_ver

MODEL_SURUMU = "v5.0"
KLASOR = Path(__file__).resolve().parent
ESKI_MODEL = KLASOR / "modeller" / "bitki_v4.pt"
YENI_MODEL = KLASOR / "modeller" / "bitki_v5.pt"
PLANTDOC = KLASOR / "veri" / "ham" / "plantdoc" / "plantdoc.csv"
EK_VERI = KLASOR / "veri" / "ham" / "difenbahya" / "ek_veri.csv"
KAMERA_EGITIM = KLASOR / "veri" / "ham" / "kamera_ov2640" / "bitki_yok_egitim"
KAMERA_TEST = KLASOR / "veri" / "ham" / "kamera_ov2640" / "test"
SONUC = KLASOR / "sonuclar"
import os
EPOK = int(os.environ.get("EPOK", 6))
LR = 2e-4
DONUK_KATMAN = 6
BATCH = 24
SEED = 42
KAMERA_BEKLENEN = {
    "tavan_0420.jpg": "bitki_yok",
    "bitki_0415.jpg": "bitki_var", "bitki_0418.jpg": "bitki_var", "bitki_0419.jpg": "bitki_var",
    "yaprak_0416.jpg": "belirgin_belirti_yok", "yaprak_0417.jpg": "belirgin_belirti_yok",
    "yaprak_elde.jpg": "bitki_var",
}


class Veri(Dataset):
    """benzet=True: sabit tohumlu kamera benzetimi (adil karsilastirma icin her seferinde ayni)."""

    def __init__(self, satirlar, donusumler, siniflar, benzet=False):
        self.s, self.d, self.k, self.benzet = satirlar, donusumler, siniflar, benzet

    def __len__(self):
        return len(self.s)

    def __getitem__(self, i):
        r = self.s[i]
        im = T.goruntu_ac(KLASOR / r["dosya"])
        if self.benzet:
            im = ov2640_benzet(im, rng=random.Random(1000 + i))
        if isinstance(self.d, list):
            x = torch.stack([d(im) for d in self.d])        # [gorunum, C, H, W]
        else:
            x = self.d(im)
        return x, self.k.index(r["yeni_etiket"]), i


def satirlari_oku():
    bol = {"egitim": [], "dogrulama": [], "test": []}
    with open(KLASOR / "split.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            r["kume"] = "v3"
            bol[r["bolum"]].append(r)
    with open(PLANTDOC, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            r["kume"] = "plantdoc"
            bol[r["bolum"]].append(r)
    with open(EK_VERI, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            bol["egitim"].append({"dosya": r["dosya"], "yeni_etiket": r["yeni_etiket"], "kume": "difenbahya"})
    for p in sorted(KAMERA_EGITIM.glob("*.jpg")):
        bol["egitim"].append({"dosya": p.relative_to(KLASOR).as_posix(), "yeni_etiket": "bitki_yok", "kume": "kamera"})
    return bol


def olasiliklar(model, satirlar, gorunumler, siniflar, benzet=False):
    """Iki bakisin ortalama olasiliklari."""
    yk = DataLoader(Veri(satirlar, gorunumler, siniflar, benzet), batch_size=32, shuffle=False, num_workers=0)
    model.eval()
    o, g = [], []
    with torch.no_grad():
        for x, y, _ in yk:
            b, v = x.shape[:2]
            p = torch.softmax(model(x.flatten(0, 1)), 1).view(b, v, -1).mean(1)
            o.append(p.numpy()); g.append(y.numpy())
    return np.concatenate(o), np.concatenate(g)


def esikleri_sec(o, g, siniflar):
    red = siniflar.index("bitki_yok")
    bitki = g != red
    en_iyi, red_esik = -1, 0.5
    for t in np.arange(0.30, 0.96, 0.05):
        dedi_yok = o[:, red] >= t
        puan = (bitki & ~dedi_yok).sum() / max(bitki.sum(), 1) + (~bitki & dedi_yok).sum() / max((~bitki).sum(), 1)
        if puan >= en_iyi - 1e-9:                # esitlikte daha yuksek esik: bitkiyi daha az reddet
            en_iyi, red_esik = puan, float(round(t, 2))
    gecen = bitki & (o[:, red] < red_esik)
    bidx = [i for i, s in enumerate(siniflar) if s != "bitki_yok"]
    ob = o[gecen][:, bidx]
    ob = ob / ob.sum(1, keepdims=True)
    gb = np.array([bidx.index(x) for x in g[gecen]])
    esik = T.esik_sec(ob, gb)
    return red_esik, esik


def degerlendir(ad, o, g, siniflar, esik, red_esik):
    red = siniflar.index("bitki_yok")
    kararlar = [karar_ver(p, siniflar, esik, red_esik) for p in o]
    sonuc = np.array([k[0] for k in kararlar]); neden = [k[2] for k in kararlar]
    gercek = np.array([siniflar[i] for i in g])
    bitki = g != red
    yanlis_red = sum(1 for i in range(len(g)) if bitki[i] and neden[i] == "bitki_yok")
    kacan_yok = sum(1 for i in range(len(g)) if (not bitki[i]) and neden[i] != "bitki_yok")
    kabul = sonuc != "degerlendirilemedi"
    dogru_kabul = int(np.sum(kabul & (sonuc == gercek)))
    r = {
        "goruntu": int(len(g)),
        "makro_f1_ham": round(float(f1_score(g, o.argmax(1), average="macro", labels=list(range(len(siniflar))))), 4),
        "dogruluk_ham": round(float((o.argmax(1) == g).mean()), 4),
        "bitki_olup_bitki_yok_denen": f"{yanlis_red}/{int(bitki.sum())}",
        "bitki_olmayip_bitki_denen": f"{kacan_yok}/{int((~bitki).sum())}",
        "sonuc_verilen_bitki_orani": round(float(kabul[bitki].mean()), 4) if bitki.any() else None,
        "sonuc_verilenlerde_dogruluk": round(dogru_kabul / max(int(kabul.sum()), 1), 4),
    }
    cm = confusion_matrix(g, o.argmax(1), labels=list(range(len(siniflar))))
    T.SINIFLAR[:] = siniflar
    T.karisiklik_ciz(cm, SONUC / f"v5_karisiklik_{ad}.png")
    print(f"{ad:28s} {r}", flush=True)
    return r


def main():
    T.tohum_ayarla(SEED)
    SONUC.mkdir(exist_ok=True)
    eski = torch.load(ESKI_MODEL, map_location="cpu", weights_only=False)
    siniflar = list(eski["siniflar"])
    T.SINIFLAR[:] = siniflar
    bol = satirlari_oku()
    for ad, s in bol.items():
        print(f"{ad:10s} {len(s):5d}  {dict(Counter(r['yeni_etiket'] for r in s))}", flush=True)

    ayar = {"yeniden_boyut": T.YENIDEN_BOYUT, "kirpma": T.GORUNTU_BOYUTU, "ortalama": T.ORTALAMA, "sapma": T.SAPMA}
    gorunumler = gorunum_donusumleri(ayar)
    egitim_d = transforms.Compose([
        RastgeleKameraBenzetimi(p=0.5),
        transforms.RandomResizedCrop(T.GORUNTU_BOYUTU, scale=(0.4, 1.0), ratio=(0.7, 1.45)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.25, contrast=0.25, saturation=0.25, hue=0.03),
        transforms.ToTensor(),
        transforms.Normalize(T.ORTALAMA, T.SAPMA),
    ])

    model = models.mobilenet_v2(weights=None)
    model.classifier[1] = nn.Linear(model.last_channel, len(siniflar))
    model.load_state_dict(eski["state_dict"])
    for p in model.features[:DONUK_KATMAN].parameters():
        p.requires_grad = False

    say = Counter(r["yeni_etiket"] for r in bol["egitim"])
    agirlik = torch.tensor([len(bol["egitim"]) / (len(siniflar) * say[s]) for s in siniflar], dtype=torch.float32)
    kayip_fn = nn.CrossEntropyLoss(weight=agirlik, label_smoothing=0.05)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOK)
    yk = DataLoader(Veri(bol["egitim"], egitim_d, siniflar), batch_size=BATCH, shuffle=True, num_workers=2)

    def puanla():
        o1, g1 = olasiliklar(model, bol["dogrulama"], gorunumler, siniflar)
        o2, g2 = olasiliklar(model, bol["dogrulama"], gorunumler, siniflar, benzet=True)
        return f1_score(g1, o1.argmax(1), average="macro"), f1_score(g2, o2.argmax(1), average="macro")

    f1, f2 = puanla()
    print(f"Baslangic (v4): dogrulama F1 {f1:.3f} | kamera-benzetimli {f2:.3f}", flush=True)
    en_iyi, en_iyi_epok = (f1 + f2) / 2, 0
    en_iyi_durum = {k: v.clone() for k, v in model.state_dict().items()}
    for ep in range(1, EPOK + 1):
        t0 = time.time()
        kayip = T.epok_egit(model, yk, kayip_fn, opt)
        sched.step()
        f1, f2 = puanla()
        print(f"Epok {ep}/{EPOK} kayip {kayip:.3f} dogrulama F1 {f1:.3f} kamera-benzetimli {f2:.3f} "
              f"({time.time() - t0:.0f} sn)", flush=True)
        if (f1 + f2) / 2 > en_iyi:
            en_iyi, en_iyi_epok = (f1 + f2) / 2, ep
            en_iyi_durum = {k: v.clone() for k, v in model.state_dict().items()}
            torch.save({"model_surumu": MODEL_SURUMU, "mimari": "mobilenet_v2", "siniflar": siniflar,
                        "state_dict": en_iyi_durum}, YENI_MODEL)          # ara kayit
    model.load_state_dict(en_iyi_durum)
    print(f"En iyi epok {en_iyi_epok} (ortalama F1 {en_iyi:.3f})", flush=True)

    o1, g1 = olasiliklar(model, bol["dogrulama"], gorunumler, siniflar)
    o2, g2 = olasiliklar(model, bol["dogrulama"], gorunumler, siniflar, benzet=True)
    red_esik, esik = esikleri_sec(np.concatenate([o1, o2]), np.concatenate([g1, g2]), siniflar)
    print(f"Secilen red_esik (bitki_yok) {red_esik}  esik {esik}", flush=True)

    rapor = {}
    for kume in ("v3", "plantdoc"):
        s = [r for r in bol["test"] if r["kume"] == kume]
        for benzet in (False, True):
            o, g = olasiliklar(model, s, gorunumler, siniflar, benzet=benzet)
            ad = f"test_{kume}" + ("_kamera_benzetimli" if benzet else "")
            rapor[ad] = degerlendir(ad, o, g, siniflar, esik, red_esik)

    # gercek kamera kareleri
    satir_k, dogru = [], 0
    for p in sorted(KAMERA_TEST.glob("*.jpg")):
        beklenen = KAMERA_BEKLENEN.get(p.name, "bitki_yok")
        im = T.goruntu_ac(p)
        with torch.no_grad():
            x = torch.stack([d(im) for d in gorunumler])
            ol = torch.softmax(model(x), 1).mean(0).numpy()
        sonuc, skor, neden = karar_ver(ol, siniflar, esik, red_esik)
        etiket = neden if sonuc == "degerlendirilemedi" else sonuc
        ok = (etiket != "bitki_yok") if beklenen == "bitki_var" else (etiket == beklenen)
        dogru += ok
        satir_k.append([p.name, beklenen, etiket, round(skor, 3), "DOGRU" if ok else "YANLIS"])
        print(f"  {p.name:34s} beklenen {beklenen:22s} sonuc {etiket:24s} {skor:.2f} {'OK' if ok else 'X'}")
    with open(SONUC / "v5_kamera_testi.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";"); w.writerow(["dosya", "beklenen", "sonuc", "skor", "degerlendirme"]); w.writerows(satir_k)
    rapor["gercek_kamera"] = {"dogru": dogru, "toplam": len(satir_k)}
    print(f"Gercek kamera: {dogru}/{len(satir_k)}")

    torch.save({"model_surumu": MODEL_SURUMU, "mimari": "mobilenet_v2", "siniflar": siniflar,
                "state_dict": model.state_dict()}, YENI_MODEL)
    on = json.load(open(KLASOR / "preprocessing.json", encoding="utf-8"))
    on.update({"model_surumu": MODEL_SURUMU, "model_dosyasi": "modeller/bitki_v5.pt", "siniflar": siniflar,
               "esik": esik, "red_esik": red_esik, "red_siniflari": ["bitki_yok"],
               "gorunumler": ["orta_kirpma", "tum_kare"], "esik_alti_sonuc": "degerlendirilemedi"})
    json.dump(on, open(KLASOR / "preprocessing.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({"model_surumu": MODEL_SURUMU, "tarih": time.strftime("%Y-%m-%d %H:%M"), "temel_model": "v4.0",
               "en_iyi_epok": en_iyi_epok, "esik": esik, "red_esik": red_esik,
               "veri": {k: dict(Counter(r["yeni_etiket"] for r in v)) for k, v in bol.items()}, **rapor},
              open(KLASOR / "metrics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Kaydedildi:", YENI_MODEL)


if __name__ == "__main__":
    main()
