import csv, io, random, shutil, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
vision = Path(sys.argv[1]); aday = Path(sys.argv[2]).read_text().split('\n'); yuklenen = sys.argv[3:]
hedef = vision/'veri/ham/bitki_yok'; hedef.mkdir(parents=True, exist_ok=True)
rng = random.Random(11); nrng = np.random.default_rng(11)
CIKAR = {14, 26, 30, 38, 46}

def ov2640_gibi(im):
    """Dusuk cozunurluk + gurultu + renk kaymasi + kuvvetli JPEG."""
    im = im.convert('RGB'); im.thumbnail((640, 640))
    w, h = im.size
    k = im.resize((max(1, w//2), max(1, h//2)), Image.BILINEAR).resize((w, h), Image.BILINEAR)
    a = np.asarray(k, dtype=np.float32)
    a = a * np.array([rng.uniform(.85, 1.1), rng.uniform(.9, 1.15), rng.uniform(.8, 1.1)]) + rng.uniform(-20, 20)
    a = a + nrng.normal(0, rng.uniform(4, 10), a.shape)
    k = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    b = io.BytesIO(); k.save(b, 'JPEG', quality=rng.randint(30, 60)); return Image.open(io.BytesIO(b.getvalue())).convert('RGB')

def sentetik(tip):
    W, H = 640, 480
    renkler = {'duvar': [(235,230,220),(220,215,200),(200,200,205),(190,205,220),(230,220,200)],
               'tavan': [(240,240,238),(225,225,222)], 'zemin': [(150,110,80),(120,120,120),(180,170,150)],
               'masa': [(140,100,65),(90,70,55),(215,210,200)]}
    c = np.array(rng.choice(renkler[tip]), dtype=np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    egim = 1 + rng.uniform(-.35, .1) * (xx/W) + rng.uniform(-.35, .1) * (yy/H)
    a = c[None, None, :] * egim[..., None]
    if tip in ('zemin', 'masa') and rng.random() < .7:   # ahsap damar
        a = a * (1 + 0.08*np.sin(yy/ rng.uniform(3, 9) + np.sin(xx/40)*2))[..., None]
    a = a + nrng.normal(0, 6, a.shape)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    if tip == 'tavan':   # karolu tavan
        aralik = rng.randint(70, 130); renk = tuple(int(x*.7) for x in c)
        for x in range(rng.randint(0, aralik), W, aralik): d.line([(x, 0), (x + rng.randint(-60, 60), H)], fill=renk, width=2)
        for y in range(rng.randint(0, aralik), H, aralik): d.line([(0, y), (W, y + rng.randint(-30, 30))], fill=renk, width=2)
        if rng.random() < .6:
            x0, y0 = rng.randint(0, 400), rng.randint(0, 300); d.rectangle([x0, y0, x0+220, y0+50], fill=(250, 250, 245), outline=(150, 110, 70), width=6)
    if tip == 'duvar':
        if rng.random() < .5:   # kose / kapi kasasi
            x = rng.randint(80, 560); d.line([(x, 0), (x, H)], fill=tuple(int(v*.75) for v in c), width=rng.randint(2, 14))
        if rng.random() < .4:   # priz / anahtar
            x, y = rng.randint(50, 560), rng.randint(150, 400); d.rectangle([x, y, x+45, y+70], fill=(245, 245, 240), outline=(170, 170, 170), width=2)
        if rng.random() < .3:   # supurgelik
            y = rng.randint(380, 450); d.rectangle([0, y, W, H], fill=(200, 195, 185))
    if tip == 'masa' and rng.random() < .5:   # masada esya
        x, y = rng.randint(50, 450), rng.randint(50, 300); d.rectangle([x, y, x+rng.randint(80, 180), y+rng.randint(40, 120)], fill=tuple(rng.randint(20, 230) for _ in range(3)))
    return im.filter(ImageFilter.GaussianBlur(rng.uniform(0, 1.2)))

satirlar = []
def ekle(ad, im, kaynak, lisans, grup, notu):
    im.convert('RGB').save(hedef/ad, quality=88)
    satirlar.append(dict(dosya=f'veri/ham/bitki_yok/{ad}', orijinal_dosya='', kaynak=kaynak, lisans=lisans,
        bitki_turu='yok', orijinal_etiket='', yeni_etiket='bitki_yok', grup_id=grup, durum='kullan', notlar=notu))

COCO_K = 'COCO 2017 (Lin vd. 2014), coco128 alt kümesi (github.com/ultralytics/assets)'
COCO_L = 'Görüntüler Flickr kullanım koşullarına tabi; eğitim/araştırma amaçlı'
for j, yol in enumerate(aday):
    if j in CIKAR or not yol: continue
    p = Path(yol); im = Image.open(p).convert('RGB'); im.thumbnail((640, 640))
    ekle(f'coco_{p.stem}.jpg', im, COCO_K, COCO_L, f'by-coco-{p.stem}', 'Bitki içermeyen sahne')
    ekle(f'coco_{p.stem}_ov.jpg', ov2640_gibi(im), COCO_K, COCO_L, f'by-coco-{p.stem}', 'OV2640 benzeri bozulmuş kopya')

for tip, adet in [('duvar', 20), ('tavan', 10), ('zemin', 8), ('masa', 8)]:
    for i in range(1, adet+1):
        im = sentetik(tip)
        if rng.random() < .6: im = ov2640_gibi(im)
        ekle(f'sentetik_{tip}_{i:02d}.jpg', im, 'Program ile üretildi (negatif_olustur.py)', 'Ekibe ait',
             f'by-sent-{tip}-{(i-1)//5}', f'Yapay {tip} görüntüsü')

for i, y in enumerate(yuklenen, 1):
    im = ImageOps.exif_transpose(Image.open(y)).convert('RGB'); im.thumbnail((640, 640))
    ekle(f'ekip_bitkisiz_{i:02d}.jpg', im, 'Ekip çekimi (sohbete yüklenen)', 'Ekibe ait', f'by-ekip-{i:02d}', 'Gerçek ortam, bitki yok')

with open(vision/'metadata.csv', encoding='utf-8-sig') as f:
    r = csv.DictReader(f, delimiter=';'); alan = r.fieldnames; eski = [x for x in r if x['yeni_etiket'] != 'bitki_yok']
with open(vision/'metadata.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=alan, delimiter=';'); w.writeheader(); w.writerows(eski + satirlar)
from collections import Counter
print(len(satirlar), Counter(s['notlar'] for s in satirlar))
