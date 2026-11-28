"""3. KİŞİ İÇİN ÖRNEK: vision/predict.py şu imzaya uymalı (sunucu bunu otomatik yükler).
Bu dosyayı kopyalayıp vision/predict.py yapın ve gövdeyi gerçek modelle değiştirin.
Kurallar: 'label' sabit kodlardan biri; 'score' 0..1 ya da None (doğrulanmamış skor göstermeyin);
bulanık/yapraksız/kararsız karelerde label='not_assessable' ve quality_flag nedeni yazın.
Hata fırlatırsanız ya da geçersiz çıktı verirseniz kare 'failed' görünür (sessizce yutulmaz)."""

_MODEL = None   # modeli ilk çağrıda bir kez yükleyin (her kareyi yeniden yüklemeyin)


def predict(image_path: str) -> dict:
    return {
        "label": "not_assessable",      # no_symptom | powdery_mildew_suspect | leaf_spot_sign | yellowing_sign | not_assessable
        "score": None,
        "model_version": "example-0",
        "quality_flag": "ok",            # ok | blurry | no_leaf | ...
    }
