"""
IoTProjem - 3. kisi - vision/veri_ayir.py
GOREV 3: Veriyi egitim / dogrulama / test olarak ayirir.

Kurallar (gorev planindan):
  - Ayni bitki ve cekim serisinden fotograflar AYNI bolumde kalir (grup_id).
  - Yaklasik %70 egitim, %15 dogrulama, %15 test. Once grup butunlugu korunur.
  - Bolme her calistirmada ayni cikar (sabit tohum = SEED).

Girdi : metadata.csv  (durum = 'kullan' olan satirlar)
Cikti : split.csv        -> her fotografin hangi bolume gittigi
        split_ozet.json  -> sinif/bolum sayilari ve ayarlar

Calistirma:  python veri_ayir.py
Sadece Python'un kendi kutuphanelerini kullanir, ek kurulum gerekmez.
"""

import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
METADATA = KLASOR / "metadata.csv"
SPLIT_CSV = KLASOR / "split.csv"
OZET_JSON = KLASOR / "split_ozet.json"

SEED = 42
ORANLAR = {"egitim": 0.70, "dogrulama": 0.15, "test": 0.15}

# Bazi gruplari bilerek sabit bir bolume koyuyoruz.
# Saglikli sinifinda sadece 5 saksi (5 grup) var; rastgele secim
# testte hic tipik yesil yaprak birakmayabilir. Gerekce:
#   - Hastalikli ornekler Afrika menekşesi ve Baris cicegi; modelin "tur = hastalik"
#     ezberlememesi icin bu iki turun saglikli hali EGITIMDE olmali.
#   - Test: daha once hic gorulmemis bir bitki (antoryum) -> durust olcum.
#   - Dogrulama: dikenler taci.
SABIT_GRUPLAR = {
    "saksi-am": "egitim",
    "saksi-bc": "egitim",
    "saksi-sy": "egitim",
    "saksi-dt": "dogrulama",
    "saksi-an": "test",
}


def oku():
    with open(METADATA, encoding="utf-8-sig") as f:
        satirlar = [r for r in csv.DictReader(f, delimiter=";") if r["durum"] == "kullan"]
    if not satirlar:
        raise SystemExit("metadata.csv icinde durum='kullan' olan satir yok.")
    return satirlar


def grup_bol(satirlar):
    """Her sinif icin gruplari ayri ayri bolumlere dagitir (sinif dengesi korunur)."""
    rng = random.Random(SEED)
    sinif_gruplari = defaultdict(lambda: defaultdict(int))  # sinif -> grup -> adet
    for r in satirlar:
        sinif_gruplari[r["yeni_etiket"]][r["grup_id"]] += 1

    grup_bolum = {}
    for sinif in sorted(sinif_gruplari):
        gruplar = sinif_gruplari[sinif]
        toplam = sum(gruplar.values())
        doluluk = Counter()

        # 1) Sabit gruplar
        for g, adet in gruplar.items():
            if g in SABIT_GRUPLAR:
                grup_bolum[g] = SABIT_GRUPLAR[g]
                doluluk[SABIT_GRUPLAR[g]] += adet

        # 2) Kalan gruplar: karistir, buyukten kucuge, en cok eksigi olan bolume koy
        kalan = [g for g in gruplar if g not in grup_bolum]
        rng.shuffle(kalan)
        kalan.sort(key=lambda g: gruplar[g], reverse=True)
        for g in kalan:
            eksik = {b: ORANLAR[b] * toplam - doluluk[b] for b in ORANLAR}
            bolum = max(eksik, key=eksik.get)
            grup_bolum[g] = bolum
            doluluk[bolum] += gruplar[g]
    return grup_bolum


def kontrol_et(satirlar, grup_bolum):
    """Ayni grup iki farkli bolume dusmus mu? Dusmusse hata ver."""
    gorulen = defaultdict(set)
    for r in satirlar:
        gorulen[r["grup_id"]].add(grup_bolum[r["grup_id"]])
    sizinti = {g: b for g, b in gorulen.items() if len(b) > 1}
    if sizinti:
        raise SystemExit(f"HATA: Bazi gruplar birden fazla bolumde: {sizinti}")


def main():
    satirlar = oku()
    grup_bolum = grup_bol(satirlar)
    kontrol_et(satirlar, grup_bolum)

    with open(SPLIT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["dosya", "yeni_etiket", "bitki_turu", "grup_id", "bolum"])
        for r in satirlar:
            w.writerow([r["dosya"], r["yeni_etiket"], r["bitki_turu"], r["grup_id"], grup_bolum[r["grup_id"]]])

    tablo = defaultdict(Counter)
    for r in satirlar:
        tablo[r["yeni_etiket"]][grup_bolum[r["grup_id"]]] += 1
    bolum_toplam = Counter(grup_bolum[r["grup_id"]] for r in satirlar)

    ozet = {
        "seed": SEED,
        "oranlar": ORANLAR,
        "sabit_gruplar": SABIT_GRUPLAR,
        "toplam_goruntu": len(satirlar),
        "toplam_grup": len(grup_bolum),
        "bolum_toplamlari": dict(bolum_toplam),
        "sinif_bolum": {s: dict(c) for s, c in sorted(tablo.items())},
    }
    OZET_JSON.write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"{len(satirlar)} goruntu, {len(grup_bolum)} grup ayrildi. Grup sizintisi yok.\n")
    print(f"{'sinif':28s}{'egitim':>8s}{'dogrulama':>11s}{'test':>7s}")
    for s, c in sorted(tablo.items()):
        print(f"{s:28s}{c['egitim']:>8d}{c['dogrulama']:>11d}{c['test']:>7d}")
    print(f"{'TOPLAM':28s}{bolum_toplam['egitim']:>8d}{bolum_toplam['dogrulama']:>11d}{bolum_toplam['test']:>7d}")
    print(f"\nKaydedildi: {SPLIT_CSV.name}, {OZET_JSON.name}")


if __name__ == "__main__":
    main()
