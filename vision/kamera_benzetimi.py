# -*- coding: utf-8 -*-
"""
IoTProjem - 3. kisi - vision/kamera_benzetimi.py
Telefon/internet fotografini robottaki OV2640 kamerasinin cektigi gibi gosterir.

Robottaki kamera goruntusunun ozellikleri (gercek karelerden olculdu):
  - mavi/mor renk kaymasi (B kanali telefona gore belirgin yuksek)
  - soluk renkler (doygunluk dusuk), dusuk kontrast, siyahlar griye kayik
  - genis acili lens: kenarlarda hafif fici (barrel) bukulmesi
  - 640x480 ve altinda cozunurluk, hafif bulaniklik, gurultu, JPEG kaybi
Egitimde bu donusum rastgele uygulanir; boylece model hem telefon hem kamera
goruntusunde ayni bitkiyi tanimayi ogrenir.
"""
import io
import random

import numpy as np
from PIL import Image, ImageFilter


def _fici_bukulmesi(a, k):
    """Genis acili lens taklidi. k: 0 (yok) .. 0.2 (belirgin)."""
    h, w = a.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    xn, yn = (x - w / 2) / (w / 2), (y - h / 2) / (h / 2)
    r2 = xn ** 2 + yn ** 2
    olcek = 1 + k * r2
    xs = np.clip((xn / olcek * (1 + k * 0.5)) * (w / 2) + w / 2, 0, w - 1).astype(np.int32)
    ys = np.clip((yn / olcek * (1 + k * 0.5)) * (h / 2) + h / 2, 0, h - 1).astype(np.int32)
    return a[ys, xs]


def ov2640_benzet(im, rng=None, guc=1.0):
    """PIL RGB goruntu alir, kamera gibi gorunen PIL RGB goruntu dondurur.
    guc: 0 = degisiklik yok, 1 = tipik kamera, >1 = daha agir bozulma."""
    rng = rng or random
    im = im.convert("RGB")

    # 1) Cozunurluk: once kucult (kamera detayi kaybeder), sonra 640 genislige getir
    w, h = im.size
    hedef_w = int(rng.uniform(220, 420))
    im = im.resize((hedef_w, max(1, int(h * hedef_w / w))), Image.BILINEAR)
    im = im.resize((640, max(1, int(640 * im.height / im.width))), Image.BILINEAR)

    a = np.asarray(im).astype(np.float32) / 255.0

    # 2) Genis acili lens
    if rng.random() < 0.7:
        a = _fici_bukulmesi(a, rng.uniform(0.03, 0.15) * guc)

    # 3) Renk: doygunluk dusur
    gri = a.mean(axis=2, keepdims=True)
    doygunluk = 1 - rng.uniform(0.10, 0.40) * guc
    a = gri + (a - gri) * doygunluk

    # 4) Mavi/mor kayma (kanal kazanclari)
    kazanc = np.array([rng.uniform(0.95, 1.05),
                       rng.uniform(0.92, 1.00),
                       rng.uniform(1.02, 1.18)], dtype=np.float32)
    kazanc = 1 + (kazanc - 1) * guc
    a = a * kazanc

    # 5) Kontrast dusur, siyahlari kaldir, gama
    kontrast = 1 - rng.uniform(0.05, 0.25) * guc
    a = (a - 0.5) * kontrast + 0.5 + rng.uniform(0.0, 0.06) * guc
    a = np.clip(a, 0, 1) ** rng.uniform(0.85, 1.15)

    # 6) Kenar karartmasi (vinyet)
    if rng.random() < 0.6:
        h2, w2 = a.shape[:2]
        y, x = np.mgrid[0:h2, 0:w2]
        r = np.sqrt(((x - w2 / 2) / (w2 / 2)) ** 2 + ((y - h2 / 2) / (h2 / 2)) ** 2)
        a = a * (1 - rng.uniform(0.05, 0.25) * guc * np.clip(r - 0.4, 0, 1))[..., None]

    # 7) Sensor gurultusu
    a = a + np.random.normal(0, rng.uniform(0.005, 0.025) * guc, a.shape).astype(np.float32)

    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))

    # 8) Hafif bulaniklik
    if rng.random() < 0.6:
        im = im.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.0) * guc))

    # 9) JPEG kaybi (kamera kartta JPEG'e ceviriyor)
    tampon = io.BytesIO()
    im.save(tampon, "JPEG", quality=int(rng.uniform(55, 88)))
    tampon.seek(0)
    return Image.open(tampon).convert("RGB")


class RastgeleKameraBenzetimi:
    """torchvision donusumlerine eklenebilen surum: olasilik p ile uygular."""

    def __init__(self, p=0.5, guc=1.0):
        self.p, self.guc = p, guc

    def __call__(self, im):
        return ov2640_benzet(im, guc=self.guc) if random.random() < self.p else im
