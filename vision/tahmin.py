"""
IoTProjem - 3. kisi - vision/tahmin.py
GOREV 5: predict(image) fonksiyonu ve model yukleme kurallari.

Kullanim (baska koddan, ornegin 2. kisinin sunucusundan):
    from tahmin import Analizci
    analizci = Analizci()                       # model bir kez yuklenir
    sonuc = analizci.predict("foto.jpg", image_id="img-...-0001")

Donen sonuc (ornek):
    {"image_id": "img-...-0001", "sonuc": "kulleme_suphesi",
     "ekran_metni": "Külleme şüphesi", "skor": 0.91,
     "olasiliklar": {...}, "kalite": {"bulaniklik": 210.4, "parlaklik": 118.0},
     "neden": null, "aciklama": {...aciklamalar.json'dan...},
     "model_surumu": "v2.0", "sure_ms": 85}

sonuc "degerlendirilemedi" ise "neden" alani nedenini yazar:
    "bulanik", "cok_karanlik", "cok_parlak", "bitki_yok", "dusuk_guven" veya "okunamadi".

Komut satirindan bir klasoru toplu test etmek icin:
    python tahmin.py gelen_goruntuler
    python tahmin.py veri/ham/saksi/_bulanik
    python tahmin.py gelen_goruntuler --ayrinti     (olasi nedenler ve kontrol listesi)
Sonuclar ekrana yazilir ve sonuclar/toplu_tahmin.csv dosyasina kaydedilir.
"""

import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image, ImageOps
from torchvision import models, transforms


def _karar():
    """karar.py'yi hem paket icinden (backend: vision.tahmin) hem dogrudan calistirmada bul."""
    try:
        from . import karar
    except ImportError:
        import karar
    return karar

KLASOR = Path(__file__).resolve().parent

# Kalite kontrol sinirlari (27.11.2026, kendi veri setimizde olculdu:
# bulanik ornekler 18.7-61.8, kullanilan en bulanik ornek 36.4).
# OV2640 goruntuleriyle yeniden kontrol edilmeli.
BULANIKLIK_ALT_SINIR = 30.0
KARANLIK_SINIRI = 35.0
PARLAK_SINIRI = 225.0

EKRAN_METINLERI = {
    "belirgin_belirti_yok": "Belirgin belirti yok",
    "kulleme_suphesi": "Külleme şüphesi",
    "yaprak_lekesi_belirtisi": "Yaprak lekesi belirtisi",
    "sararma_belirtisi": "Sararma belirtisi",
    "degerlendirilemedi": "Değerlendirilemedi",
}

ACIKLAMA_DOSYASI = KLASOR / "aciklamalar.json"
ACIKLAMALAR = (json.loads(ACIKLAMA_DOSYASI.read_text(encoding="utf-8"))
               if ACIKLAMA_DOSYASI.exists() else {})


def kalite_olc(im):
    """Bulaniklik (Laplace varyansi) ve ortalama parlaklik. Buyuk deger = keskin."""
    gri = im.convert("L")
    gri.thumbnail((512, 512))
    a = np.asarray(gri, dtype=np.float32)
    lap = (-4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:])
    return float(lap.var()), float(a.mean())


class Analizci:
    """Modeli bir kez yukler, sonra predict() ile her goruntuyu analiz eder."""

    def __init__(self, ayar_dosyasi=KLASOR / "preprocessing.json"):
        ayar_dosyasi = Path(ayar_dosyasi)
        if not ayar_dosyasi.exists():
            raise FileNotFoundError(f"{ayar_dosyasi} yok. Once train.py calistirilmali.")
        self.ayar = json.loads(ayar_dosyasi.read_text(encoding="utf-8"))
        kayit = torch.load(KLASOR / self.ayar["model_dosyasi"], map_location="cpu", weights_only=True)

        if kayit["siniflar"] != self.ayar["siniflar"]:
            raise ValueError("Model dosyasi ile preprocessing.json sinif listesi uyusmuyor.")
        if kayit["model_surumu"] != self.ayar["model_surumu"]:
            raise ValueError("Model dosyasi ile preprocessing.json surumu uyusmuyor.")

        self.siniflar = self.ayar["siniflar"]
        self.red_siniflari = set(self.ayar.get("red_siniflari", []))
        self.esik = float(self.ayar["esik"])
        # v5+: "bitki_yok" icin ayri esik ve iki bakis (orta kirpma + tum kare). Yoksa eski kural.
        self.red_esik = self.ayar.get("red_esik")
        self.iki_bakis = bool(self.ayar.get("gorunumler"))
        self.model_surumu = self.ayar["model_surumu"]

        model = models.mobilenet_v2(weights=None)
        model.classifier[1] = nn.Linear(model.last_channel, len(self.siniflar))
        model.load_state_dict(kayit["state_dict"])
        model.eval()
        self.model = model

        gorunum_donusumleri = _karar().gorunum_donusumleri
        self.gorunumler = gorunum_donusumleri(self.ayar)
        self.donusum = transforms.Compose([
            transforms.Resize(self.ayar["yeniden_boyut"]),
            transforms.CenterCrop(self.ayar["kirpma"]),
            transforms.ToTensor(),
            transforms.Normalize(self.ayar["ortalama"], self.ayar["sapma"]),
        ])

    def _sonuc(self, image_id, sonuc, baslangic, skor=None, olasiliklar=None, kalite=None, neden=None):
        return {
            "image_id": image_id,
            "sonuc": sonuc,
            "ekran_metni": EKRAN_METINLERI.get(sonuc, sonuc),
            "skor": None if skor is None else round(float(skor), 4),
            "olasiliklar": olasiliklar,
            "kalite": kalite,
            "neden": neden,
            "aciklama": ACIKLAMALAR.get(sonuc),
            "model_surumu": self.model_surumu,
            "sure_ms": int((time.perf_counter() - baslangic) * 1000),
        }

    def predict(self, image, image_id=None):
        """image: dosya yolu, bayt dizisi (JPEG) veya PIL.Image."""
        baslangic = time.perf_counter()
        try:
            if isinstance(image, Image.Image):
                im = image
            elif isinstance(image, (bytes, bytearray)):
                import io
                im = Image.open(io.BytesIO(image))
            else:
                im = Image.open(image)
                if image_id is None:
                    image_id = Path(image).stem
            im = ImageOps.exif_transpose(im).convert("RGB")
        except Exception as hata:  # bozuk / okunamayan dosya
            return self._sonuc(image_id, "degerlendirilemedi", baslangic, neden=f"okunamadi: {hata}")

        bulaniklik, parlaklik = kalite_olc(im)
        kalite = {"bulaniklik": round(bulaniklik, 1), "parlaklik": round(parlaklik, 1)}
        if parlaklik < KARANLIK_SINIRI:
            return self._sonuc(image_id, "degerlendirilemedi", baslangic, kalite=kalite, neden="cok_karanlik")
        if parlaklik > PARLAK_SINIRI:
            return self._sonuc(image_id, "degerlendirilemedi", baslangic, kalite=kalite, neden="cok_parlak")
        if bulaniklik < BULANIKLIK_ALT_SINIR:
            return self._sonuc(image_id, "degerlendirilemedi", baslangic, kalite=kalite, neden="bulanik")

        with torch.no_grad():
            if self.iki_bakis:
                x = torch.stack([d(im) for d in self.gorunumler])
                olas = torch.softmax(self.model(x), dim=1).mean(0).numpy()
            else:
                olas = torch.softmax(self.model(self.donusum(im).unsqueeze(0)), dim=1)[0].numpy()
        olasiliklar = {s: round(float(p), 4) for s, p in zip(self.siniflar, olas)}

        sonuc, skor, neden = _karar().karar_ver(olas, self.siniflar, self.esik, self.red_esik, tuple(self.red_siniflari))
        return self._sonuc(image_id, sonuc, baslangic, skor, olasiliklar, kalite, neden)


def toplu_tahmin(klasor, ayrinti=False):
    klasor = Path(klasor)
    if not klasor.is_absolute():
        klasor = KLASOR / klasor
    dosyalar = sorted(p for p in klasor.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not dosyalar:
        raise SystemExit(f"{klasor} icinde goruntu yok.")

    analizci = Analizci()
    print(f"Model {analizci.model_surumu}, esik {analizci.esik}, {len(dosyalar)} goruntu\n")
    (KLASOR / "sonuclar").mkdir(exist_ok=True)
    cikti = KLASOR / "sonuclar" / "toplu_tahmin.csv"
    sayim = {}
    with open(cikti, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["dosya", "sonuc", "skor", "neden", "bulaniklik", "parlaklik", "sure_ms"])
        for p in dosyalar:
            s = analizci.predict(p)
            k = s["kalite"] or {}
            w.writerow([p.name, s["sonuc"], s["skor"], s["neden"] or "", k.get("bulaniklik"),
                        k.get("parlaklik"), s["sure_ms"]])
            sayim[s["sonuc"]] = sayim.get(s["sonuc"], 0) + 1
            skor = "-" if s["skor"] is None else f"{s['skor']:.2f}"
            print(f"{p.name:45s} {s['ekran_metni']:26s} skor {skor:>5s}  {s['neden'] or ''}")
            if ayrinti and s["aciklama"] and s["sonuc"] != "belirgin_belirti_yok":
                a = s["aciklama"]
                print(f"    {a['ozet']}")
                if a["olasi_nedenler"]:
                    print("    Olası nedenler:")
                    for n in a["olasi_nedenler"]:
                        print(f"      - {n}")
                print("    Kontrol edin:")
                for n in a["kontrol_et"]:
                    print(f"      - {n}")
                print()
    print("\nOzet:", sayim)
    print(f"Kaydedildi: {cikti.relative_to(KLASOR)}")


if __name__ == "__main__":
    argumanlar = [a for a in sys.argv[1:] if a != "--ayrinti"]
    if len(argumanlar) != 1:
        raise SystemExit("Kullanim: python tahmin.py <goruntu_klasoru> [--ayrinti]")
    toplu_tahmin(argumanlar[0], ayrinti="--ayrinti" in sys.argv)
