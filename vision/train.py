"""
IoTProjem - 3. kisi - vision/train.py
GOREV 4: Modeli egit ve degerlendir.

Yontem: Transfer ogrenme. ImageNet'te egitilmis MobileNetV2 alinir,
son katmani bizim siniflarimiza gore yeniden egitilir.
  Asama 1: Govde donuk, sadece son katman egitilir.
  Asama 2: Tum ag kucuk ogrenme hiziyla ince ayarlanir.
En iyi model DOGRULAMA verisindeki makro-F1'e gore secilir.
Esik degeri (degerlendirilemedi kurali) DOGRULAMA verisinde belirlenir.
TEST verisi sadece en sonda, bir kez kullanilir.

Girdi : split.csv (veri_ayir.py uretir), veri/ klasoru
Cikti : modeller/bitki_v1.pt
        preprocessing.json
        metrics.json
        sonuclar/karisiklik_matrisi.png
        sonuclar/test_hatalari.csv

Calistirma (Anaconda PowerShell):
    conda activate iot
    python train.py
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
from PIL import Image, ImageOps
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

# ======================== AYARLAR ========================
MODEL_SURUMU = "v3.0"
TEMEL_SINIFLAR = ["belirgin_belirti_yok", "kulleme_suphesi", "yaprak_lekesi_belirtisi", "sararma_belirtisi"]
# "bitki_yok": duvar, tavan, yuz vb. Model bunu secerse sonuc "degerlendirilemedi" olur.
# Veri setinde bu sinifin ornegi yoksa otomatik olarak devre disi kalir.
RED_SINIFI = "bitki_yok"
SINIFLAR = list(TEMEL_SINIFLAR)  # split_oku() icinde RED_SINIFI eklenebilir
SEED = 42
GORUNTU_BOYUTU = 224
YENIDEN_BOYUT = 256
BATCH = 16
ASAMA1_EPOK = 8      # sadece son katman
ASAMA2_EPOK = 12     # tum ag
LR1 = 1e-3
LR2 = 1e-4
# Esik secimi: yanlis bir sonuc vermek, "degerlendirilemedi" demekten
# YANLIS_CEZASI kat daha kotu sayilir.
YANLIS_CEZASI = 2.0
VARSAYILAN_ESIK = 0.6
# =========================================================

KLASOR = Path(__file__).resolve().parent
SPLIT_CSV = KLASOR / "split.csv"
MODEL_KLASORU = KLASOR / "modeller"
SONUC_KLASORU = KLASOR / "sonuclar"
MODEL_DOSYASI = MODEL_KLASORU / f"bitki_{MODEL_SURUMU.split('.')[0]}.pt"
ORTALAMA = [0.485, 0.456, 0.406]   # ImageNet
SAPMA = [0.229, 0.224, 0.225]


def tohum_ayarla(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def goruntu_ac(yol):
    """Telefon fotograflarindaki EXIF donmesini duzeltip RGB acar."""
    with Image.open(yol) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


class BitkiVeriSeti(Dataset):
    def __init__(self, satirlar, donusum):
        self.satirlar = satirlar
        self.donusum = donusum

    def __len__(self):
        return len(self.satirlar)

    def __getitem__(self, i):
        r = self.satirlar[i]
        x = self.donusum(goruntu_ac(KLASOR / r["dosya"]))
        y = SINIFLAR.index(r["yeni_etiket"])
        return x, y, i


def donusumler():
    egitim = transforms.Compose([
        transforms.RandomResizedCrop(GORUNTU_BOYUTU, scale=(0.6, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.25, contrast=0.25, saturation=0.2, hue=0.02),
        transforms.ToTensor(),
        transforms.Normalize(ORTALAMA, SAPMA),
    ])
    degerlendirme = transforms.Compose([
        transforms.Resize(YENIDEN_BOYUT),
        transforms.CenterCrop(GORUNTU_BOYUTU),
        transforms.ToTensor(),
        transforms.Normalize(ORTALAMA, SAPMA),
    ])
    return egitim, degerlendirme


def split_oku():
    if not SPLIT_CSV.exists():
        raise SystemExit("split.csv bulunamadi. Once 'python veri_ayir.py' calistir.")
    with open(SPLIT_CSV, encoding="utf-8-sig") as f:
        satirlar = list(csv.DictReader(f, delimiter=";"))
    if any(r["yeni_etiket"] == RED_SINIFI for r in satirlar) and RED_SINIFI not in SINIFLAR:
        SINIFLAR.append(RED_SINIFI)
    # Egitimde hic ornegi olmayan sinif egitilemez: uyar ve cikar
    egitimdeki = {r["yeni_etiket"] for r in satirlar if r["bolum"] == "egitim"}
    for s in list(SINIFLAR):
        if s not in egitimdeki:
            print(f"UYARI: '{s}' sinifinin egitimde hic ornegi yok, bu sinif atlaniyor. "
                  f"metadata.csv guncel mi? (python veri_ayir.py ciktisini kontrol et)")
            SINIFLAR.remove(s)
    bolumler = {"egitim": [], "dogrulama": [], "test": []}
    for r in satirlar:
        if r["yeni_etiket"] in SINIFLAR:
            bolumler[r["bolum"]].append(r)
    eksik = [r["dosya"] for r in satirlar if not (KLASOR / r["dosya"]).exists()]
    if eksik:
        raise SystemExit(f"{len(eksik)} dosya bulunamadi, ornek: {eksik[0]}")
    return bolumler


def model_olustur():
    agirlik = models.MobileNet_V2_Weights.IMAGENET1K_V1
    model = models.mobilenet_v2(weights=agirlik)
    model.classifier[1] = nn.Linear(model.last_channel, len(SINIFLAR))
    return model


def tahmin_et(model, yukleyici):
    model.eval()
    olasiliklar, etiketler, indeksler = [], [], []
    with torch.no_grad():
        for x, y, i in yukleyici:
            olasiliklar.append(torch.softmax(model(x), dim=1).numpy())
            etiketler.append(y.numpy())
            indeksler.append(i.numpy())
    return np.concatenate(olasiliklar), np.concatenate(etiketler), np.concatenate(indeksler)


def epok_egit(model, yukleyici, kayip_fn, optimizer):
    model.train()
    toplam, n = 0.0, 0
    for x, y, _ in yukleyici:
        optimizer.zero_grad()
        kayip = kayip_fn(model(x), y)
        kayip.backward()
        optimizer.step()
        toplam += kayip.item() * len(y)
        n += len(y)
    return toplam / n


def esik_sec(olas, gercek):
    """Dogrulama verisinde: dogru kabul +1, yanlis kabul -YANLIS_CEZASI, red 0.
    Esit puanli esikler arasinda EN YUKSEK (en temkinli) esik secilir:
    boylece dogrulamada hic hata yoksa bile, dogru cevaplari kaybetmeden
    mumkun olan en temkinli esik kullanilir."""
    en_iyi_esik, en_iyi_puan = VARSAYILAN_ESIK, -1e9
    tahmin = olas.argmax(1)
    guven = olas.max(1)
    for esik in np.arange(0.40, 0.96, 0.05):
        kabul = guven >= esik
        dogru = np.sum(kabul & (tahmin == gercek))
        yanlis = np.sum(kabul & (tahmin != gercek))
        puan = dogru - YANLIS_CEZASI * yanlis
        if puan >= en_iyi_puan:
            en_iyi_puan, en_iyi_esik = puan, float(round(esik, 2))
    return en_iyi_esik


def karisiklik_ciz(cm, yol):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    kisa = ["saglikli", "kulleme", "yaprak lekesi", "sararma", "bitki yok"][:len(cm)]
    fig, ax = plt.subplots(figsize=(6.2, 5))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(kisa)), kisa, rotation=20)
    ax.set_yticks(range(len(kisa)), kisa)
    ax.set_xlabel("Model tahmini")
    ax.set_ylabel("Gercek etiket")
    for a in range(cm.shape[0]):
        for b in range(cm.shape[1]):
            ax.text(b, a, int(cm[a, b]), ha="center", va="center",
                    color="white" if cm[a, b] > cm.max() / 2 else "black")
    ax.set_title(f"Test karisiklik matrisi ({MODEL_SURUMU})")
    fig.tight_layout()
    fig.savefig(yol, dpi=130)
    plt.close(fig)


def main():
    baslangic = time.time()
    tohum_ayarla(SEED)
    MODEL_KLASORU.mkdir(exist_ok=True)
    SONUC_KLASORU.mkdir(exist_ok=True)

    bolumler = split_oku()
    for ad, s in bolumler.items():
        print(f"{ad:10s}: {len(s):3d} goruntu  {dict(Counter(r['yeni_etiket'] for r in s))}")

    egitim_d, deg_d = donusumler()
    egitim_y = DataLoader(BitkiVeriSeti(bolumler["egitim"], egitim_d), batch_size=BATCH,
                          shuffle=True, num_workers=0,
                          generator=torch.Generator().manual_seed(SEED))
    dogr_y = DataLoader(BitkiVeriSeti(bolumler["dogrulama"], deg_d), batch_size=BATCH, num_workers=0)
    test_y = DataLoader(BitkiVeriSeti(bolumler["test"], deg_d), batch_size=BATCH, num_workers=0)

    # Sinif dengesizligi: az ornekli siniflara daha yuksek agirlik
    sayim = Counter(r["yeni_etiket"] for r in bolumler["egitim"])
    agirliklar = torch.tensor([len(bolumler["egitim"]) / (len(SINIFLAR) * sayim[s]) for s in SINIFLAR],
                              dtype=torch.float32)
    kayip_fn = nn.CrossEntropyLoss(weight=agirliklar)

    print("\nModel indiriliyor/yukleniyor (ilk seferde internetten ~14 MB indirir)...")
    model = model_olustur()

    en_iyi_f1, en_iyi_durum, en_iyi_epok = -1.0, None, 0
    gecmis = []

    def asama(ad, epok_sayisi, parametreler, lr, epok_baslangic):
        nonlocal en_iyi_f1, en_iyi_durum, en_iyi_epok
        optimizer = torch.optim.Adam(parametreler, lr=lr)
        for e in range(epok_sayisi):
            epok = epok_baslangic + e + 1
            kayip = epok_egit(model, egitim_y, kayip_fn, optimizer)
            olas, gercek, _ = tahmin_et(model, dogr_y)
            f1 = f1_score(gercek, olas.argmax(1), average="macro", labels=list(range(len(SINIFLAR))),
                          zero_division=0)
            gecmis.append({"epok": epok, "asama": ad, "kayip": round(kayip, 4), "dogrulama_makro_f1": round(f1, 4)})
            isaret = ""
            if f1 > en_iyi_f1:
                en_iyi_f1, en_iyi_epok = f1, epok
                en_iyi_durum = {k: v.clone() for k, v in model.state_dict().items()}
                isaret = "  <- en iyi"
            print(f"[{ad}] epok {epok:2d}  kayip {kayip:.3f}  dogrulama makro-F1 {f1:.3f}{isaret}")

    # Asama 1: sadece son katman
    for p in model.features.parameters():
        p.requires_grad = False
    asama("1", ASAMA1_EPOK, model.classifier.parameters(), LR1, 0)

    # Asama 2: tum ag
    for p in model.parameters():
        p.requires_grad = True
    asama("2", ASAMA2_EPOK, model.parameters(), LR2, ASAMA1_EPOK)

    model.load_state_dict(en_iyi_durum)
    print(f"\nEn iyi model: epok {en_iyi_epok}, dogrulama makro-F1 {en_iyi_f1:.3f}")

    # Esik: dogrulama verisinde
    d_olas, d_gercek, _ = tahmin_et(model, dogr_y)
    esik = esik_sec(d_olas, d_gercek)
    print(f"Secilen esik (degerlendirilemedi kurali): {esik}")

    # TEST: bir kez
    t_olas, t_gercek, t_idx = tahmin_et(model, test_y)
    t_tahmin = t_olas.argmax(1)
    t_guven = t_olas.max(1)
    etiket_listesi = list(range(len(SINIFLAR)))
    rapor = classification_report(t_gercek, t_tahmin, labels=etiket_listesi, target_names=SINIFLAR,
                                  output_dict=True, zero_division=0)
    cm = confusion_matrix(t_gercek, t_tahmin, labels=etiket_listesi)
    kabul = t_guven >= esik
    kapsama = float(kabul.mean())
    kabul_dogruluk = float((t_tahmin[kabul] == t_gercek[kabul]).mean()) if kabul.any() else None

    print("\n================ TEST SONUCLARI ================")
    print(classification_report(t_gercek, t_tahmin, labels=etiket_listesi, target_names=SINIFLAR,
                                zero_division=0))
    print("Karisiklik matrisi (satir = gercek, sutun = tahmin):")
    print(cm)
    print(f"\nEsik {esik} ile: testin %{kapsama*100:.0f}'ina sonuc verildi, "
          f"geri kalani 'degerlendirilemedi'.")
    if kabul_dogruluk is not None:
        print(f"Sonuc verilen goruntulerde dogruluk: %{kabul_dogruluk*100:.0f}")

    # Hata ornekleri
    test_satirlar = bolumler["test"]
    with open(SONUC_KLASORU / "test_hatalari.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["dosya", "bitki_turu", "gercek", "tahmin", "guven", "esik_ustu"])
        for k, i in enumerate(t_idx):
            if t_tahmin[k] != t_gercek[k]:
                r = test_satirlar[i]
                w.writerow([r["dosya"], r["bitki_turu"], SINIFLAR[t_gercek[k]], SINIFLAR[t_tahmin[k]],
                            f"{t_guven[k]:.2f}", bool(kabul[k])])
    karisiklik_ciz(cm, SONUC_KLASORU / "karisiklik_matrisi.png")

    # Kaydet
    torch.save({"model_surumu": MODEL_SURUMU, "mimari": "mobilenet_v2", "siniflar": SINIFLAR,
                "state_dict": model.state_dict()}, MODEL_DOSYASI)
    on_isleme = {
        "model_surumu": MODEL_SURUMU,
        "model_dosyasi": f"modeller/{MODEL_DOSYASI.name}",
        "mimari": "mobilenet_v2",
        "siniflar": SINIFLAR,
        "yeniden_boyut": YENIDEN_BOYUT,
        "kirpma": GORUNTU_BOYUTU,
        "ortalama": ORTALAMA,
        "sapma": SAPMA,
        "renk": "RGB",
        "esik": esik,
        "esik_alti_sonuc": "degerlendirilemedi",
        "red_siniflari": [RED_SINIFI] if RED_SINIFI in SINIFLAR else [],
    }
    (KLASOR / "preprocessing.json").write_text(json.dumps(on_isleme, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
    metrikler = {
        "model_surumu": MODEL_SURUMU,
        "tarih": time.strftime("%Y-%m-%d %H:%M"),
        "veri": {b: dict(Counter(r["yeni_etiket"] for r in s)) for b, s in bolumler.items()},
        "en_iyi_epok": en_iyi_epok,
        "dogrulama_makro_f1": round(en_iyi_f1, 4),
        "esik": esik,
        "test": {
            "sinif_bazinda": {s: {k: round(v, 4) if isinstance(v, float) else v
                                  for k, v in rapor[s].items()} for s in SINIFLAR},
            "makro_f1": round(rapor["macro avg"]["f1-score"], 4),
            "dogruluk": round(rapor["accuracy"], 4),
            "karisiklik_matrisi": cm.tolist(),
            "esik_ile_kapsama": round(kapsama, 4),
            "esik_ile_kabul_edilenlerde_dogruluk": None if kabul_dogruluk is None else round(kabul_dogruluk, 4),
        },
        "egitim_gecmisi": gecmis,
        "sure_sn": round(time.time() - baslangic, 1),
    }
    (KLASOR / "metrics.json").write_text(json.dumps(metrikler, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nKaydedildi: {MODEL_DOSYASI.relative_to(KLASOR)}, preprocessing.json, metrics.json, sonuclar/")
    print(f"Toplam sure: {metrikler['sure_sn']} sn")


if __name__ == "__main__":
    main()
