"""
IoTProjem - 3. kisi - vision/predict.py
SUNUCU SOZLESMESI (backend/api_contract.md, "vision/predict.py sozlesmesi"):

    predict(image_path: str) -> {"label": <kod>, "score": 0..1 | None,
                                 "model_version": "v3.0", "quality_flag": "<neden>"}

Etiket kodlari (2. kisinin sunucusu ve 4. kisinin paneli bunlari kullanir):
    no_symptom              -> Belirgin belirti yok
    powdery_mildew_suspect  -> Kulleme supesi
    leaf_spot_sign          -> Yaprak lekesi belirtisi
    yellowing_sign          -> Sararma belirtisi
    not_assessable          -> Degerlendirilemedi

quality_flag:
    ok              normal sonuc
    blurry          bulanik (modele sorulmadi)
    too_dark        cok karanlik (modele sorulmadi)
    too_bright      cok parlak (modele sorulmadi)
    no_leaf         karede bitki yok (model 'bitki_yok' dedi)
    low_confidence  model kararsiz (skor esigin altinda)
    unreadable      dosya okunamadi

Bu dosya modeli YALNIZCA ILK cagrida bir kez yukler. Asil is tahmin.py'deki Analizci'dedir;
burasi sadece ortak sozlesmeye ceviri yapar. Turkce kodlar ve ayrintili aciklamalar
icin tahmin.py / aciklamalar.json kullanilir.
"""

import threading

try:                                   # sunucu "from vision.predict import predict" ile yukler
    from .tahmin import Analizci
except ImportError:                    # vision klasorunden dogrudan calistirildiysa
    from tahmin import Analizci

ETIKET_ESLEME = {
    "belirgin_belirti_yok": "no_symptom",
    "kulleme_suphesi": "powdery_mildew_suspect",
    "yaprak_lekesi_belirtisi": "leaf_spot_sign",
    "sararma_belirtisi": "yellowing_sign",
    "degerlendirilemedi": "not_assessable",
}

NEDEN_ESLEME = {
    None: "ok",
    "bulanik": "blurry",
    "cok_karanlik": "too_dark",
    "cok_parlak": "too_bright",
    "bitki_yok": "no_leaf",
    "dusuk_guven": "low_confidence",
}

_ANALIZCI = None
_KILIT = threading.Lock()


def _analizci():
    """Modeli bir kez yukler (birden fazla is parcacigi ayni anda cagirsa bile)."""
    global _ANALIZCI
    if _ANALIZCI is None:
        with _KILIT:
            if _ANALIZCI is None:
                _ANALIZCI = Analizci()
    return _ANALIZCI


def sozlesmeye_cevir(sonuc):
    """tahmin.py sonucunu sunucu sozlesmesine cevirir."""
    neden = sonuc.get("neden")
    if neden and neden.startswith("okunamadi"):
        flag = "unreadable"
    else:
        flag = NEDEN_ESLEME.get(neden, "ok")
    label = ETIKET_ESLEME.get(sonuc["sonuc"], "not_assessable")
    skor = sonuc.get("skor")
    # "Degerlendirilemedi" sonucunda skor gosterilmez (panelde "Degerlendirilemedi - 0.97"
    # gibi yaniltici bir goruntu olmasin). Kalite kontrolune takilan karelerde zaten skor yok.
    if label == "not_assessable" or skor is None:
        skor = None
    else:
        skor = min(1.0, max(0.0, float(skor)))
    return {
        "label": label,
        "score": skor,
        "model_version": sonuc["model_surumu"],
        "quality_flag": flag,
    }


def predict(image_path: str) -> dict:
    return sozlesmeye_cevir(_analizci().predict(image_path))


if __name__ == "__main__":
    import json
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("Kullanim: python predict.py <goruntu.jpg>")
    print(json.dumps(predict(sys.argv[1]), ensure_ascii=False, indent=2))
