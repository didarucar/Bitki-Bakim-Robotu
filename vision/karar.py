# -*- coding: utf-8 -*-
"""
IoTProjem - 3. kisi - vision/karar.py
Model olasiliklarindan son karari veren ortak kural (tahmin.py ve train_v5.py ayni kurali kullanir).

v5 kurali (v4'ten farki):
  1) "bitki_yok" ancak olasiligi red_esik'i gecerse verilir. v4'te en yuksek sinif bitki_yok
     ise hemen "bitki yok" deniyordu; bu, bitki olan karelerin reddedilmesine yol aciyordu.
  2) Bitki varsa, bitki siniflari kendi aralarinda yeniden normallestirilir; en iyisinin
     olasiligi esik'in altindaysa "dusuk_guven" (bitki var ama hangi durum oldugu belirsiz).
  3) Iki bakis: ortadan kirpilmis kare + tum kare. Kenardaki bitki gozden kacmasin.
"""
import numpy as np
from torchvision import transforms


def gorunum_donusumleri(ayar):
    """Ayni goruntunun iki bakisi: orta kirpma ve tum kare."""
    norm = [transforms.ToTensor(), transforms.Normalize(ayar["ortalama"], ayar["sapma"])]
    orta = transforms.Compose([transforms.Resize(ayar["yeniden_boyut"]),
                               transforms.CenterCrop(ayar["kirpma"]), *norm])
    tum = transforms.Compose([transforms.Resize((ayar["kirpma"], ayar["kirpma"])), *norm])
    return [orta, tum]


def karar_ver(olas, siniflar, esik, red_esik=None, red_siniflari=("bitki_yok",)):
    """olas: sinif olasiliklari (toplami 1). Dondurur: (sonuc, skor, neden)
    sonuc: sinif adi ya da "degerlendirilemedi"; neden: None, "bitki_yok", "dusuk_guven"."""
    olas = np.asarray(olas, dtype=float)
    red_idx = [i for i, s in enumerate(siniflar) if s in red_siniflari]
    bitki_idx = [i for i, s in enumerate(siniflar) if s not in red_siniflari]

    if red_esik is None:                                   # eski (v3/v4) kural
        en_iyi = int(olas.argmax())
        if siniflar[en_iyi] in red_siniflari:
            return "degerlendirilemedi", float(olas[en_iyi]), "bitki_yok"
        if olas[en_iyi] < esik:
            return "degerlendirilemedi", float(olas[en_iyi]), "dusuk_guven"
        return siniflar[en_iyi], float(olas[en_iyi]), None

    p_red = float(olas[red_idx].sum()) if red_idx else 0.0
    if p_red >= red_esik:
        return "degerlendirilemedi", p_red, "bitki_yok"
    bitki = olas[bitki_idx]
    bitki = bitki / max(bitki.sum(), 1e-9)
    j = int(bitki.argmax())
    skor = float(bitki[j])
    if skor < esik:
        return "degerlendirilemedi", skor, "dusuk_guven"
    return siniflar[bitki_idx[j]], skor, None
