# ZyCrowd — `zycrowd-mcnn-fpga`

Digilent ZYBO rev. B (Zynq-7010) üzerinde kameradan gerçek zamanlı kişi sayımı: gri MCNN (CVPR 2016) yoğunluk haritası, INT8 kuantizasyon, Vitis HLS ile yazılmış tek parametrik konvolüsyon motoru (8×8 MAC) ve Cortex-A9 bare-metal yazılımı.

| Hedef | Değer |
| :--- | :--- |
| Kart | ZYBO rev. B, `xc7z010clg400-1` |
| Giriş | Gri 160×120 |
| Model | Gri MCNN, 127.953 parametre (yedek: MCNN-½, 36.279) |
| PL | `conv_engine`: conv + ReLU + requant + 2×2 max-pool, 64 INT8 MAC, 100 MHz |
| PS | Standalone (SDT + CMake), 1×1 fuse ve toplam float |
| Hedef hız | 160×120'de ≥ 10 FPS (analitik tahmin 11–14 FPS @ 100 MHz) |
| Araçlar | Vivado / Vitis HLS / Vitis Unified IDE 2024.1, Ubuntu 22.04, Python 3.10, PyTorch 2.5.1 (cu121) |

Mimari: `docs/ARCHITECTURE.md` · İkili sözleşme: `docs/MODEL_FORMAT.md` · Sözlük: `docs/VARIABLES_REFERENCE.md` · Fazlar: `docs/PHASES.md` · AI asistan kuralları: `CLAUDE.md`

## Paketler

| Paket | Ortam | Görev |
| :--- | :--- | :--- |
| `zc_ml/` | Antigravity IDE (Python) | Veri, yoğunluk haritası, float MCNN, eğitim, katman tablosu |
| `zc_quant/` | Antigravity IDE (Python) | Kalibrasyon / QAT, requant, paketleme, `model.bin` export, golden model, vektörler |
| `zc_contract/` | Ortak C | `model_format.h`, CRC32, katman zamanlayıcısı (HLS TB + PS aynı kod) |
| `zc_hls_conv/` | Vitis HLS 2024.1 | `conv_engine` IP, bit-exact C-sim / Co-sim testbench |
| `zc_vivado_bd/` | Vivado 2024.1 | Tcl ile BD, bitstream, XSA |
| `zc_ps_app/` | Vitis Unified 2024.1 | Bare-metal uygulama (sürücü, cache, SD, scheduler backend, kamera, fuse) |
| `zc_verify/` | Python | Sözleşme testleri, kart karşılaştırma, UART benchmark, MAE/MSE raporu |

## İlk gün (Ubuntu 22.04)

```bash
# 0) Sistem paketleri (Vivado kurulumunun takilmamasi icin libtinfo5/libncurses5 dahil)
sudo apt update
sudo apt install -y git build-essential cmake rsync unzip python3.10-venv python3-pip libtinfo5 libncurses5

# 1) Repo
mkdir -p ~/work && cd ~/work
unzip ~/Downloads/zycrowd-mcnn-fpga.zip
cd zycrowd-mcnn-fpga
git init -b main

# 2) Digilent board dosyalari (Vivado 2024.1 icin)
git clone https://github.com/Digilent/vivado-boards ~/vivado-boards

# 3) Python ortami: .venv, torch 2.5.1 + cu121, requirements, pip -e ., pytest, Vivado_init.tcl
bash scripts/zc_setup.sh
source .venv/bin/activate

# 4) Egitimsiz bring-up modeli ile tum sozlesme zincirini dene
make export-random vectors sync test

# 5) Ilk commit ve GitHub
git add -A
git commit -m "chore: ZyCrowd monorepo iskeleti (v0.0.1)"
git remote add origin git@github.com:<github-kullanici-adiniz>/zycrowd-mcnn-fpga.git
git push -u origin main
git tag v0.0.1 && git push origin v0.0.1

# 6) Xilinx ortami (her terminalde; varsayilan kurulum yolu /tools/Xilinx)
source /tools/Xilinx/Vivado/2024.1/settings64.sh
source /tools/Xilinx/Vitis/2024.1/settings64.sh
which vivado vitis vitis-run v++

# 7) Antigravity IDE: File -> Open Folder -> ~/work/zycrowd-mcnn-fpga
```

## Günlük akış

```bash
make train eval                 # Faz 1: float MCNN (data/shanghaitech gerekir)
make calib export vectors sync  # Faz 2: INT8 + golden + HLS/PS/SD kopyalari
make test                       # sozlesme + requant + golden testleri
make hls                        # Faz 3-4: C-sim + sentez + IP paketi -> build/hls/ip_repo
make vivado                     # Faz 5: build/vivado/zycrowd.xsa
make vitis                      # Faz 5: build/vitis_ws (zc_platform + zc_ps_app)
ZC_SD_MOUNT=/media/$USER/SDKART make sync   # MODEL.BIN + IMG*.PGM -> SD:/ZYCROWD
```

Kart üzerinde UART (115200, `/dev/ttyUSB1`) satırları `ZC_CRC`, `ZC_CNT`, `ZC_PROF` ile başlar; `python -m zc_verify.compare_dump --log uart.log` golden ile karşılaştırır.

## Git kuralları

- Dallar `feat/<paket>-<konu>`, commit'ler `feat(<paket>): ...` (Conventional Commits), `main`'e squash-merge.
- `model_format.h` değişirse aynı PR'da `ZC_FORMAT_VERSION`, `zc_quant/fmt.py`, `docs/MODEL_FORMAT.md`, `docs/VARIABLES_REFERENCE.md` güncellenir; `make test` bunu denetler.
- İkili dosyalar (`.bit`, `.xsa`, `model.bin`, `BOOT.BIN`) repoya girmez; etiket başına GitHub Releases'e yüklenir.

## Bu sürümün doğrulama durumu

`make test` 21 test geçiyor (torch gerektiren 1 test torch kurulunca çalışır). HLS motoru ve testbench, `ap_int`'in g++ taklidiyle derlenip iki sentetik vektörde 12 katmanın tamamında golden ile bayt bayt aynı çıktı verdi. Gerçek Vitis HLS / Vivado / Vitis derlemeleri Faz 3–5'te yapılacak; araç üzerinde henüz doğrulanmamış noktalar `docs/ARCHITECTURE.md` Bölüm 7'de listelenmiştir.
