# -*- coding: utf-8 -*-
"""v4 ve v5'i ayni test setlerinde karsilastiran rapor: sonuclar/v5_test_raporu.md"""
import csv
import json
from pathlib import Path

K = Path(__file__).resolve().parent
v4 = json.load(open(K / "metrics_v4_yeni_testler.json", encoding="utf-8"))
v5 = json.load(open(K / "metrics.json", encoding="utf-8"))
# PlantDoc testinde bitki_yok ornegi yok; makro F1 yalniz mevcut 4 sinif uzerinden (adil karsilastirma)
_f = json.load(open(K / "sonuclar" / "plantdoc_f1_4sinif.json", encoding="utf-8"))
for _ad, _m in (("v4", v4), ("v5", v5)):
    _m["test_plantdoc"]["makro_f1_ham"] = _f[f"{_ad}_plantdoc"]
    _m["test_plantdoc_kamera_benzetimli"]["makro_f1_ham"] = _f[f"{_ad}_plantdoc_kamera"]

ADLAR = {
    "test_v3": "Eski test seti (145 foto, sade arka plan)",
    "test_v3_kamera_benzetimli": "Eski test seti, kamera benzetimli",
    "test_plantdoc": "PlantDoc test seti (196 foto, gercek ortam)",
    "test_plantdoc_kamera_benzetimli": "PlantDoc test seti, kamera benzetimli",
}
OLCU = [
    ("makro_f1_ham", "Makro F1 (siniflar arasi denge)"),
    ("dogruluk_ham", "Ham dogruluk"),
    ("bitki_olup_bitki_yok_denen", "Bitki VAR ama 'bitki yok' denen"),
    ("bitki_olmayip_bitki_denen", "Bitki YOK ama bitki denen"),
    ("sonuc_verilen_bitki_orani", "Bitkilerde sonuc verme orani"),
    ("sonuc_verilenlerde_dogruluk", "Sonuc verdiginde dogruluk"),
]

s = ["# Goruntu isleme v5 test raporu", "",
     f"Model: **{v5['model_surumu']}** (temel: {v5['temel_model']}), en iyi epok {v5['en_iyi_epok']}, "
     f"esik {v5['esik']}, bitki_yok esigi {v5['red_esik']}.", "",
     "v4 sutunu ayni test setlerinde, ayni yeni karar kuraliyla (iki bakis + ayri bitki_yok esigi) olculdu; "
     "boylece fark yalniz modelin yeni veriyle egitilmesinden gelir.", "",
     "## Veri", "", "| Bolum | " + " | ".join(["belirgin_belirti_yok", "kulleme_suphesi", "yaprak_lekesi_belirtisi", "sararma_belirtisi", "bitki_yok"]) + " | Toplam |",
     "|---|---|---|---|---|---|---|"]
for b in ("egitim", "dogrulama", "test"):
    d = v5["veri"][b]
    sat = [d.get(c, 0) for c in ["belirgin_belirti_yok", "kulleme_suphesi", "yaprak_lekesi_belirtisi", "sararma_belirtisi", "bitki_yok"]]
    s.append(f"| {b} | " + " | ".join(map(str, sat)) + f" | {sum(sat)} |")
s += ["", "Kaynaklar: v3 verisi (971), PlantDoc (2.073, CC BY 4.0), laboratuvar difenbahyasi ek verisi (261, yalniz egitim), "
      "gercek kamera bitkisiz kareleri (8, yalniz egitim).", ""]
for anahtar, baslik in ADLAR.items():
    s += [f"## {baslik}", "", "| Olcu | v4 | v5 |", "|---|---|---|"]
    for o, ad in OLCU:
        s.append(f"| {ad} | {v4[anahtar].get(o)} | **{v5[anahtar].get(o)}** |")
    s += ["", f"Karisiklik matrisi: `sonuclar/v5_karisiklik_{anahtar}.png`", ""]
s += ["## Gercek robot kamerasi kareleri", "",
      f"v4: {v4['gercek_kamera']['dogru']}/{v4['gercek_kamera']['toplam']} · "
      f"v5: **{v5['gercek_kamera']['dogru']}/{v5['gercek_kamera']['toplam']}**", "",
      "| Dosya | Beklenen | v5 sonucu | Skor | |", "|---|---|---|---|---|"]
with open(K / "sonuclar" / "v5_kamera_testi.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f, delimiter=";"):
        s.append(f"| {r['dosya']} | {r['beklenen']} | {r['sonuc']} | {r['skor']} | {r['degerlendirme']} |")
s += ["", "## Sinirlamalar", "",
      "- PlantDoc fotograflari internetten toplanmistir; bir kisminda filigran ve etiket gurultusu vardir.",
      "- bitki_yok ornekleri hala az (180); bitkisiz sahnelerde gercek kamera ile daha fazla ornek toplanmali.",
      "- Gercek kamera testi 15 kare ve tek bitki (difenbahya); baska turlerde kamera ile olculmedi.",
      "- Difenbahyanin uzaktan cekilen 3 karesine v5 'sararma belirtisi' dedi (v4: 2'si dusuk guven). Bunlardan ikisi",
      "  gercekten sarkmis/soluk yapragi gosteriyor; ucuncusunde dogal sari-beyaz desen sararma sanilmis olabilir.",
      "  Yakin cekim saglikli yapraklar (2/2) dogru. Kamerayla etiketli difenbahya kareleri toplanip v6'da duzeltilmeli.",
      "- Model teshis koymaz; sonuclar 'supheli belirti' olarak sunulmalidir."]
(K / "sonuclar" / "v5_test_raporu.md").write_text("\n".join(s) + "\n", encoding="utf-8")
print("\n".join(s))
