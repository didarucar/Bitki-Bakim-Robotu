"""
IoTProjem - 3. kisi - vision/uctan_uca_test.py
PLAN TESTI: "Uste uste 20 karede goruntu-sonuc kimligi dogru eslesmeli;
dusuk kalite ve model hatasi acikca gosterilmeli." (Gorev 3, Ortak son test: Goruntu / arsiv)

2. kisinin sunucusu (backend/app.py) calisirken bu program:
  1. Test kumesinden 20 goruntu secer (saglikli, hastalikli, bitkisiz karisik)
  2. Her birini benzersiz image_id ile POST /api/images'e gonderir
  3. Sonucu GET /api/images/<id> ile bekler; kimlik ve durum kontrolu yapar
  4. Ciftlerde sonucu alir almaz panel "gosterildi" bildirimi yollar, teklerde panel kapali kalir
  5. Ayni image_id'yi tekrar yollar (409 beklenir: cift kayit yok)
  6. Bozuk bir kare yollar (cokmeden 'Degerlendirilemedi' beklenir)
  7. Arsivleri kontrol eder ve sonuclar/uctan_uca_rapor.md yazar

Calistirma (sunucu baska pencerede calisiyorken, vision klasorunde):
    python uctan_uca_test.py --anahtar <API_TOKEN>
    python uctan_uca_test.py --sunucu http://10.28.2.171:5000 --anahtar <API_TOKEN>
API_TOKEN bos ise --anahtar verilmeyebilir.
"""

import argparse
import csv
import io
import json
import random
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageOps

KLASOR = Path(__file__).resolve().parent
KOD_ESLEME = {  # bizim etiket -> sunucu kodu
    "belirgin_belirti_yok": "no_symptom",
    "kulleme_suphesi": "powdery_mildew_suspect",
    "yaprak_lekesi_belirtisi": "leaf_spot_sign",
    "sararma_belirtisi": "yellowing_sign",
    "bitki_yok": "not_assessable",
}
GECERLI_KODLAR = set(KOD_ESLEME.values())


def istek(yontem, url, govde=None, basliklar=None, zaman_asimi=15):
    req = urllib.request.Request(url, data=govde, headers=basliklar or {}, method=yontem)
    try:
        with urllib.request.urlopen(req, timeout=zaman_asimi) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except ValueError:
            return e.code, {}


def jpeg_yap(yol):
    im = ImageOps.exif_transpose(Image.open(yol)).convert("RGB")
    im.thumbnail((640, 640))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    return b.getvalue()


def ornek_sec(adet, seed):
    """Test kumesinden siniflari karisik secer."""
    with open(KLASOR / "split.csv", encoding="utf-8-sig") as f:
        test = [r for r in csv.DictReader(f, delimiter=";") if r["bolum"] == "test"]
    rng = random.Random(seed)
    sinif = {}
    for r in test:
        sinif.setdefault(r["yeni_etiket"], []).append(r)
    for v in sinif.values():
        rng.shuffle(v)
    secim = []
    while len(secim) < adet and any(sinif.values()):
        for k in sorted(sinif):
            if sinif[k] and len(secim) < adet:
                secim.append(sinif[k].pop())
    return secim


def bekle(sunucu, image_id, basliklar, sure=90):
    son = None
    bitis = time.time() + sure
    while time.time() < bitis:
        kod, d = istek("GET", f"{sunucu}/api/images/{image_id}", basliklar=basliklar)
        if kod == 200:
            son = d
            if d.get("status") in ("done", "failed"):
                return d
        time.sleep(0.5)
    return son


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sunucu", default="http://localhost:5000")
    ap.add_argument("--anahtar", default="", help="sunucunun API_TOKEN degeri")
    ap.add_argument("--adet", type=int, default=20)
    ap.add_argument("--panel-bekleme", type=float, default=8.0,
                    help="panel kapaliyken arsiv icin beklenecek sn (sunucu DISPLAY_TIMEOUT_S + pay)")
    args = ap.parse_args()
    sunucu = args.sunucu.rstrip("/")
    yaz_basliklari = {"X-API-Key": args.anahtar} if args.anahtar else {}

    kod, durum = istek("GET", f"{sunucu}/api/status")
    if kod != 200:
        raise SystemExit(f"Sunucuya ulasilamadi ({sunucu}). backend/app.py calisiyor mu?")
    print(f"Sunucu: {sunucu}  durum: {durum.get('server', {}).get('state')}\n")

    calisma = datetime.now(timezone.utc).strftime("%H%M%S")
    secim = ornek_sec(args.adet, seed=int(calisma))
    satirlar, sorunlar = [], []

    # 1-3: gonder ve sonucu bekle
    for i, r in enumerate(secim, 1):
        image_id = f"e2e-{calisma}-{i:02d}"
        basliklar = dict(yaz_basliklari, **{
            "Content-Type": "image/jpeg", "X-Image-Id": image_id,
            "X-Captured-Utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")})
        t0 = time.time()
        kod, d = istek("POST", f"{sunucu}/api/images", jpeg_yap(KLASOR / r["dosya"]), basliklar)
        if kod != 202:
            sorunlar.append(f"{image_id}: yukleme {kod} {d}")
            satirlar.append(dict(no=i, image_id=image_id, gercek=r["yeni_etiket"], yukleme=kod))
            continue
        sonuc = bekle(sunucu, image_id, yaz_basliklari) or {}
        sure = time.time() - t0
        kimlik_ok = sonuc.get("image_id") == image_id
        if not kimlik_ok:
            sorunlar.append(f"{image_id}: donen kimlik {sonuc.get('image_id')}")
        if sonuc.get("status") not in ("done", "failed"):
            sorunlar.append(f"{image_id}: analiz bitmedi (durum {sonuc.get('status')})")
        if sonuc.get("result_label") not in GECERLI_KODLAR:
            sorunlar.append(f"{image_id}: gecersiz etiket {sonuc.get('result_label')}")
        beklenen = KOD_ESLEME[r["yeni_etiket"]]
        satirlar.append(dict(
            no=i, image_id=image_id, gercek=r["yeni_etiket"], yukleme=kod, durum=sonuc.get("status"),
            sonuc=sonuc.get("result_label"), metin=sonuc.get("result_text_tr"), skor=sonuc.get("score"),
            kalite=sonuc.get("quality_flag"), model=sonuc.get("model_version"),
            kimlik_ok=kimlik_ok, dogru=(sonuc.get("result_label") == beklenen), sure_s=round(sure, 2)))
        s = satirlar[-1]
        # 4: panel bildirimi - gercek panel gibi sonucu gorur gormez (cift numaralarda)
        if i % 2 == 0 and sonuc.get("status") in ("done", "failed"):
            kod_d, _ = istek("POST", f"{sunucu}/api/images/{image_id}/displayed", b"", yaz_basliklari)
            if kod_d != 200:
                sorunlar.append(f"{image_id}: displayed bildirimi {kod_d}")
        print(f"{i:2d}. {image_id}  gercek={s['gercek']:24s} sonuc={str(s['sonuc']):24s} "
              f"kalite={str(s['kalite']):14s} kimlik={'OK' if kimlik_ok else 'HATA'}  {s['sure_s']} sn")

    # 5: cift kayit denemesi
    ilk = satirlar[0]["image_id"]
    kod, _ = istek("POST", f"{sunucu}/api/images", jpeg_yap(KLASOR / secim[0]["dosya"]),
                   dict(yaz_basliklari, **{"Content-Type": "image/jpeg", "X-Image-Id": ilk}))
    cift_ok = kod == 409
    if not cift_ok:
        sorunlar.append(f"Ayni image_id tekrar gonderildi, 409 yerine {kod} geldi")
    print(f"\nCift kayit denemesi ({ilk}): {kod} {'OK (reddedildi)' if cift_ok else 'HATA'}")

    # 6: bozuk kare (JPEG isaretleri var, icerik bozuk)
    bozuk_id = f"e2e-{calisma}-bozuk"
    govde = b"\xff\xd8\xff" + bytes(random.Random(1).randrange(256) for _ in range(600)) + b"\xff\xd9"
    kod, _ = istek("POST", f"{sunucu}/api/images", govde,
                   dict(yaz_basliklari, **{"Content-Type": "image/jpeg", "X-Image-Id": bozuk_id}))
    bozuk = bekle(sunucu, bozuk_id, yaz_basliklari) if kod == 202 else {}
    bozuk_ok = bool(bozuk) and bozuk.get("result_label") == "not_assessable"
    if not bozuk_ok:
        sorunlar.append(f"Bozuk kare: {kod} {bozuk}")
    print(f"Bozuk kare: yukleme {kod}, sonuc {bozuk.get('result_label') if bozuk else '-'} "
          f"({bozuk.get('status') if bozuk else '-'}, {bozuk.get('quality_flag') if bozuk else '-'}) "
          f"{'OK' if bozuk_ok else 'HATA'}")

    # 7: arsiv kontrolu
    print(f"\nPanel kapali karelerin arsivlenmesi icin {args.panel_bekleme} sn bekleniyor...")
    time.sleep(args.panel_bekleme)
    arsiv_ok = 0
    for s in satirlar:
        if not s.get("durum"):
            continue
        _, d = istek("GET", f"{sunucu}/api/images/{s['image_id']}", basliklar=yaz_basliklari)
        s["arsiv"] = bool(d.get("archived_utc"))
        s["panel_kapali"] = bool(d.get("display_failed"))
        beklenen_kapali = s["no"] % 2 == 1
        if not s["arsiv"]:
            sorunlar.append(f"{s['image_id']}: arsivlenmedi")
        elif s["panel_kapali"] != beklenen_kapali:
            sorunlar.append(f"{s['image_id']}: display_failed={s['panel_kapali']} beklenen {beklenen_kapali}")
        else:
            arsiv_ok += 1

    _, gecmis = istek("GET", f"{sunucu}/api/history?limit=1000", basliklar=yaz_basliklari)
    idler = [g["image_id"] for g in gecmis.get("images", []) if g["image_id"].startswith(f"e2e-{calisma}-")]
    tekrar = len(idler) - len(set(idler))
    if tekrar:
        sorunlar.append(f"Gecmiste {tekrar} cift kayit var")

    # Ozet
    n = len(satirlar)
    kimlik = sum(1 for s in satirlar if s.get("kimlik_ok"))
    dogru = sum(1 for s in satirlar if s.get("dogru"))
    gecti = not sorunlar
    print("\n================ OZET ================")
    print(f"Kimlik eslesmesi : {kimlik}/{n}")
    print(f"Arsiv            : {arsiv_ok}/{n} (ciftler panel gosterdi, tekler panel kapali)")
    print(f"Cift kayit       : {'yok' if cift_ok and not tekrar else 'VAR'}")
    print(f"Bozuk kare       : {'Degerlendirilemedi' if bozuk_ok else 'HATA'}")
    print(f"Model dogrulugu  : {dogru}/{n} (bilgi amacli; test kumesi ornekleri)")
    print(f"SONUC            : {'GECTI' if gecti else 'KALDI'}")
    for s in sorunlar:
        print("  - " + s)

    (KLASOR / "sonuclar").mkdir(exist_ok=True)
    rapor = KLASOR / "sonuclar" / "uctan_uca_rapor.md"
    tablo = "\n".join(
        f"| {s['no']} | `{s['image_id']}` | {s['gercek']} | {s.get('sonuc')} | {s.get('kalite')} | "
        f"{s.get('skor')} | {'✅' if s.get('kimlik_ok') else '❌'} | {'✅' if s.get('arsiv') else '❌'} | "
        f"{'kapalı' if s.get('panel_kapali') else 'gösterdi'} | {s.get('sure_s')} |" for s in satirlar)
    rapor.write_text(f"""# Uçtan uca görüntü testi — {datetime.now().strftime('%Y-%m-%d %H:%M')}

Sunucu: `{sunucu}` · Model: `{satirlar[0].get('model') if satirlar else '-'}` · Çalışma: `e2e-{calisma}`

**Sonuç: {'GEÇTİ ✅' if gecti else 'KALDI ❌'}**

| Ölçüt | Sonuç |
|---|---|
| Görüntü–sonuç kimlik eşleşmesi | {kimlik}/{n} |
| Arşiv (panel gösterdi / kapalı) | {arsiv_ok}/{n} |
| Aynı image_id tekrar gönderimi | {'409 ile reddedildi' if cift_ok else 'HATA'} |
| Geçmişte çift kayıt | {tekrar} |
| Bozuk kare | {'Değerlendirilemedi (çökmedi)' if bozuk_ok else 'HATA'} |
| Model doğruluğu (bilgi amaçlı) | {dogru}/{n} |

| # | image_id | Gerçek | Sonuç | Kalite | Skor | Kimlik | Arşiv | Panel | Süre (sn) |
|---|---|---|---|---|---|---|---|---|---|
{tablo}

{"**Sorunlar:**" + chr(10) + chr(10).join("- " + s for s in sorunlar) if sorunlar else "Sorun yok."}
""", encoding="utf-8")
    print(f"\nRapor: {rapor.relative_to(KLASOR)}")


if __name__ == "__main__":
    main()
