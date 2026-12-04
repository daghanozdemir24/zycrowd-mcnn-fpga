# Faz 1 & Faz 2 Deney ve Karar Kaydı

## 1. Giriş Çözünürlüğü Kararı (`160x120` vs `240x180`)

ShanghaiTech Part B (400 epoch, FP32) karşılaştırması:

| Çözünürlük | En İyi Val MAE | Test MAE | Test MSE | Hesaplama Yükü | Satır Tamponu (`ZC_MAX_W`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `160x120` (Seçilen) | `29.61` | `36.16` | `58.03` | `1.00x` | `160` |
| `240x180` (Deney) | `26.63` | `31.86` | `50.10` | `2.25x` | `240` (`1.50x` BRAM) |

**Karar:** `160x120` kilitlendi. `%11.9` MAE kazancı için işlem gecikmesini `2.25x` artırmak ve satır tamponu BRAM ihtiyacını `1.50x` büyütmek, XC7Z010 (60 BRAM / 80 DSP) üzerinde `>= 10 FPS` ve Faz 7 HDMI-in/VDMA bütçesi açısından uygun değil.

## 2. Faz 2 INT8 PTQ Doğrulama Özeti

* **Kalibrasyon:** 200 eğitim görüntüsü, `act_percentile = 99.99`, `zc_quant/calibrate.py` içinde `L3` katmanındaki 5 düşük genlikli kanal (`[1, 3, 4, 7, 9]`) için `255/M < 2^24` donanım şartını koruyan `s_w_min` alt sınırı eklendi.
* **Üretilen Model:** `artifacts/model/model.bin` (`146240 B`, `v0x0100`, `160x120`, `CRC32=0x735E182E`), shift aralığı `sh = [23, 30]` (donanım sınırı `[1, 47]`).
* **Birim Testleri:** `pytest zc_verify/tests` -> `22 passed`.
* **Test Seti (316 görüntü):**
  * FP32 (`float_eval.csv`): `MAE = 36.16`, `MSE = 58.03`
  * INT8 Golden (`int8_eval.csv`): `MAE = 35.48`, `MSE = 56.89` (eşik `<= 37.97`, QAT gerekmedi).
