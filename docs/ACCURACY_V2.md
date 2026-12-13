# Doğruluk iyileştirmesi v2 (yalnız model.bin değişir)

Bitstream, HLS IP ve PS C kodu **değişmez**. Yeni model aynı mimaride (12 PL + 1 fuse katmanı, 160×120) olduğu için
kartta yalnızca `MODEL.BIN` (veya gömülü `model_params.h`) değiştirilir; CRC/altın model doğrulama zinciri aynen geçerlidir.

## Neden

Eski eğitimde 360 Part B görüntüsünün her biri **tek ölçekte** (tam kare → 160×120) ve yalnız yatay çevirme ile
görülüyordu; sabit öğrenme oranı ve yalnız piksel MSE kullanılıyordu. Sonuç: MAE 35,2 ve >300 kişide sistematik düşük tahmin.

| Değişiklik | Dosya | Beklenen etki |
|---|---|---|
| Çok ölçekli 4:3 rastgele kırpma (0,3–1,0) + %30 tam kare | `zc_ml/data/augment.py` | Farklı baş boyutları, 4× daha çeşitli örnek; parçalı sayıma hazırlık |
| Fotometrik artırım (kontrast, parlaklık, gama, bulanıklık, gürültü) | `augment.py` | Kamera/ışık farklarına dayanıklılık |
| Anlık yoğunluk haritası (çekirdek önbellekli, eskisiyle eşdeğer) | `zc_ml/data/density.py` | Kırpmaya göre doğru hedef; eskisinden 4–8× hızlı |
| Part A + Part B karışık eğitim (Part B öncelikli) | `zc_ml/data/shanghaitech.py` | Yoğun sahnelerde tavan etkisinin azalması |
| Kosinüs LR + ısınma, ağırlık EMA'sı, sayım L1 kaybı | `zc_ml/train.py` | Daha kararlı yakınsama, sayım hatasına doğrudan baskı |

Varsayılan değerler eski davranışı birebir korur; eski `configs/mcnn_gray_160x120.yaml` aynı sonucu verir.
Doğrulama (val) görüntüleri eski eğitimle **aynıdır**; sonuçlar doğrudan karşılaştırılabilir.

## Deneyler

| Ad | Config | İçerik |
|---|---|---|
| baseline | `mcnn_gray_160x120.yaml` | Mevcut model (eğitim yok, yalnız ölçüm) |
| v2b | `mcnn_gray_160x120_v2b.yaml` | Part B + artırım + kosinüs + EMA |
| v2b_cnt | `mcnn_gray_160x120_v2b_cnt.yaml` | v2b + sayım kaybı (w=100) |
| v2ab | `mcnn_gray_160x120_v2ab.yaml` | Part B (×4) + Part A (×2) + artırım + sayım kaybı; seçim Part B val ile |

## Çalıştırma

```bash
source .venv/bin/activate
make test                                   # yeni testler dahil hepsi geçmeli
make experiments                            # baseline v2b v2b_cnt v2ab (Part A yoksa v2ab atlanır)
make experiments EXPS="v2b"                 # tek deney
make exp-summary                            # tablo: artifacts/exp/summary.csv
bash scripts/zc_experiments.sh promote v2b  # seçilen modeli etkin yap (eski model yedeklenir)
make vectors IMAGES="data/shanghaitech/part_B/test_data/images/*.jpg" N_SYN=0 && make sync
```

Eğitimi sonuna kadar tamamlanmış bir deney yeniden çalıştırılırsa eğitim atlanır, yalnız ölçüm yapılır (`FORCE=1` ile yeniden eğitilir). Yarıda kesilmiş (bilgisayar kapanmış) bir deney baştan eğitilir; bitmiş deneyler korunur.

## Tabloyu okuma

- **iB MAE** (INT8, Part B) kartın vereceği sonuçtur; karar bu sütuna göre verilir.
- **0-100 / 100-250 / 250+**: gerçek sayım aralığına göre MAE. 250+ sütunu yoğun sahne/tavan etkisini gösterir.
- **fA / iA MAE**: Part A test (yoğun). MCNN makalesi (tam çözünürlük, Part A ile eğitim): 110,2.
- fB ≈ iB beklenir (nicemleme kaybı küçük). iB belirgin şekilde kötüyse kalibrasyon (`act_percentile`) gözden geçirilmeli.
