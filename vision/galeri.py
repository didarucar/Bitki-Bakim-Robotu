# -*- coding: utf-8 -*-
"""
Kamera galerisi (3. kişi test aracı)
------------------------------------
Backend'e gelen son fotoğrafları, modelin sonucuyla birlikte tarayıcıda gösterir.
Sayfa 5 saniyede bir kendini yeniler.

Çalıştırma (backend ayrı bir pencerede açıkken):
    conda activate iot
    cd ...\\IoTProjem\\vision
    python galeri.py
Sonra tarayıcıda:  http://localhost:5050

Seçenekler:
    python galeri.py --sunucu http://localhost:5000 --adet 60 --port 5050
Backend'de API_TOKEN açıksa:  python galeri.py --anahtar <API_TOKEN>
"""
import argparse
import json
import urllib.error
import urllib.request

from flask import Flask, Response, jsonify

SAYFA = r"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<title>Kamera Galerisi</title>
<style>
 body{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f4f5f7;color:#222}
 header{background:#1f3a2e;color:#fff;padding:12px 20px;display:flex;gap:24px;align-items:center;flex-wrap:wrap}
 header h1{font-size:20px;margin:0}
 .ozet span{display:inline-block;margin-right:14px;font-size:14px}
 #durum{font-size:13px;opacity:.85}
 main{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px;padding:16px}
 .kart{background:#fff;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,.15);overflow:hidden;border-top:6px solid #999}
 .kart img{width:100%;aspect-ratio:4/3;object-fit:cover;display:block;cursor:zoom-in;background:#ddd}
 .bilgi{padding:8px 10px;font-size:13px;line-height:1.45}
 .etiket{font-weight:700;font-size:14px}
 .kucuk{color:#666;font-size:12px;word-break:break-all}
 .ok{border-color:#2e7d32}.uyari{border-color:#ef6c00}.red{border-color:#9e9e9e}.bekle{border-color:#1565c0}
 #buyuk{position:fixed;inset:0;background:rgba(0,0,0,.85);display:none;align-items:center;justify-content:center;flex-direction:column;color:#fff}
 #buyuk img{max-width:92vw;max-height:82vh}
 #hata{background:#fdecea;color:#b71c1c;padding:10px 20px;display:none}
</style></head><body>
<header><h1>📷 Kamera Galerisi</h1><div class="ozet" id="ozet"></div>
<label style="font-size:14px;cursor:pointer"><input type="checkbox" id="sadeceBitki" checked onchange="yenile()"> Sadece bitki bulunanları göster</label>
<div id="durum">yükleniyor…</div></header>
<div id="hata"></div>
<main id="liste"></main>
<div id="buyuk" onclick="this.style.display='none'"><img id="buyukimg"><div id="buyukyazi" style="margin-top:10px"></div></div>
<script>
const SUNUCU = "__SUNUCU__";
const TR = {no_symptom:"Belirgin belirti yok", powdery_mildew_suspect:"Külleme şüphesi",
  leaf_spot_sign:"Yaprak lekesi belirtisi", yellowing_sign:"Sararma belirtisi", not_assessable:"Değerlendirilemedi"};
const BAYRAK = {ok:"iyi", blurry:"bulanık", too_dark:"çok karanlık", too_bright:"çok parlak",
  no_leaf:"bitki yok", low_confidence:"düşük güven", unreadable:"okunamadı", no_model:"MODEL YOK (stub)"};
function sinif(g){
  if(g.status!=="done" && g.status!=="failed") return "bekle";
  if(g.result_label==="not_assessable") return "red";
  if(g.result_label==="no_symptom") return "ok";
  return "uyari";
}
function zaman(s){ if(!s) return "-"; const d=new Date(s); return d.toLocaleString("tr-TR"); }
async function yenile(){
  try{
    const r = await fetch("/veri"); const v = await r.json();
    if(v.hata){ throw new Error(v.hata); }
    document.getElementById("hata").style.display="none";
    const tum = v.images || [];
    const sadece = document.getElementById("sadeceBitki").checked;
    const liste = sadece ? tum.filter(g => g.status === "done" && g.result_label && g.result_label !== "not_assessable") : tum;
    const say = {}; liste.forEach(g=>{ const k = (g.status==="done"||g.status==="failed") ? (TR[g.result_label]||g.result_label) : "analiz ediliyor"; say[k]=(say[k]||0)+1; });
    document.getElementById("ozet").innerHTML = `<span><b>${liste.length}</b> fotoğraf` + (sadece ? ` (son ${tum.length} kareden)` : ``) + `</span>` +
      Object.entries(say).map(([k,n])=>`<span>${k}: <b>${n}</b></span>`).join("");
    document.getElementById("durum").textContent = "son yenileme: " + new Date().toLocaleTimeString("tr-TR");
    document.getElementById("liste").innerHTML = liste.map(g=>{
      const url = SUNUCU + "/api/images/" + encodeURIComponent(g.image_id) + "/file";
      const bitti = g.status==="done"||g.status==="failed";
      const etiket = bitti ? (TR[g.result_label]||g.result_label) : "analiz ediliyor…";
      const skor = (g.score===null||g.score===undefined) ? "-" : "%"+Math.round(g.score*100);
      const bayrak = BAYRAK[g.quality_flag] || g.quality_flag || "-";
      const alt = `${etiket} · güven ${skor} · kalite: ${bayrak}`;
      return `<div class="kart ${sinif(g)}">
        <img loading="lazy" src="${url}" onclick="buyut('${url}', '${g.image_id} — ${alt.replace(/'/g,"")}')">
        <div class="bilgi"><div class="etiket">${etiket}</div>
        güven: <b>${skor}</b> · kalite: <b>${bayrak}</b><br>
        <span class="kucuk">${g.image_id}<br>${zaman(g.captured_utc)} · model ${g.model_version||"-"}</span></div></div>`;
    }).join("");
  }catch(e){
    const h=document.getElementById("hata"); h.style.display="block";
    h.textContent = "Backend'e ulaşılamadı: " + e.message + " — backend (python app.py) açık mı?";
  }
}
function buyut(u, y){ document.getElementById("buyukimg").src=u; document.getElementById("buyukyazi").textContent=y;
  document.getElementById("buyuk").style.display="flex"; }
yenile(); setInterval(yenile, 5000);
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser(description="Backend'e gelen fotoğrafları gösteren galeri")
    ap.add_argument("--sunucu", default="http://localhost:5000", help="backend adresi")
    ap.add_argument("--adet", type=int, default=60, help="gösterilecek son fotoğraf sayısı")
    ap.add_argument("--port", type=int, default=5050, help="galeri sayfasının portu")
    ap.add_argument("--anahtar", default="", help="backend API_TOKEN (açıksa)")
    a = ap.parse_args()
    sunucu = a.sunucu.rstrip("/")

    app = Flask(__name__)

    @app.get("/")
    def sayfa():
        return Response(SAYFA.replace("__SUNUCU__", sunucu), mimetype="text/html")

    @app.get("/veri")
    def veri():
        istek = urllib.request.Request(f"{sunucu}/api/history?limit={a.adet}")
        if a.anahtar:
            istek.add_header("X-API-Key", a.anahtar)
        try:
            with urllib.request.urlopen(istek, timeout=5) as r:
                v = json.loads(r.read().decode("utf-8"))
            return jsonify({"images": v.get("images", [])})
        except urllib.error.HTTPError as e:
            return jsonify({"hata": f"HTTP {e.code}"})
        except Exception as e:  # backend kapalı vb.
            return jsonify({"hata": str(e)})

    print(f"Galeri hazır:  http://localhost:{a.port}   (backend: {sunucu})")
    app.run(host="127.0.0.1", port=a.port, debug=False)


if __name__ == "__main__":
    main()
