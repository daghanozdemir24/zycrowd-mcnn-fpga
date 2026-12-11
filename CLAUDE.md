# CLAUDE.md — ZyCrowd (zycrowd-mcnn-fpga) AI asistan kuralları

Bu repoda kod yazan veya değiştiren her asistan (Claude, Antigravity agent) aşağıdaki kurallara uyar. Kurallar `docs/ARCHITECTURE.md` ile çelişirse ARCHITECTURE.md geçerlidir.

## Donanım sınırları (ZYBO rev. B, xc7z010clg400-1)

- PL: 80 DSP48E1, 240 KB BRAM (60 × BRAM36), ~17.600 LUT, 35.200 FF. Tasarım bütçesi: **DSP: HLS tahmini ≤ 76 (ölçülen 74); Vivado yerleşimi küçük çarpımları DSP'ye taşıyabildiği için implementasyon sonrası 80/80 görülebilir, zamanlama kapandığı sürece kabul. BRAM36 ≤ 36–40, LUT ≤ 11.000**.
- PS: 2 × Cortex-A9 @ 650 MHz, 512 MB DDR3 @ 525 MHz. FCLK_CLK0 = 100 MHz (hedef 125 MHz). 150 MHz hedeflenmez.
- DSP48E1'de INT8 çift paketleme yoktur: 1 DSP = 1 MAC/çevrim. MAC dizisi 8×8 = 64 DSP, requant 8 DSP.
- Tüm AXI adresleri 32 bittir (`syn.interface.m_axi_addr64=false`). HP portları cache-coherent değildir.

## Değişmez sözleşmeler

- Tek ikili sözleşme `model.bin`; tanımı `zc_contract/include/model_format.h`, Python aynası `zc_quant/fmt.py`. Bir alan değişirse aynı commit'te `ZC_FORMAT_VERSION`, `fmt.py`, `docs/MODEL_FORMAT.md`, `docs/VARIABLES_REFERENCE.md` güncellenir ve `make test` geçmelidir.
- 13 tanımlayıcı: 0–11 PL (`L1..S4`), 12 = `F` (`ZC_FLAG_PSONLY`, PS'te float).
- Paylaşılan sabitler her yerde aynı adla ve değerle kullanılır: `ZC_TN = 8`, `ZC_TM = 8`, `ZC_IMG_W = 160`, `ZC_IMG_H = 120`, `ZC_DENSITY_SCALE = 100`, `ZC_X8_PAD = 4`, `ZC_FM_SLOT_BYTES = 0x80000`, `MODEL_BASE = 0x1800_0000`. Yeni kopya sabit eklemeyin; başlığı include edin.
- Requant formülü tek: `y = clamp(((min(max(acc,0),2^24-1)*m + 2^(sh-1)) >> sh), 0, 255)`, `mq = (sh<<16)|m`. Python'da float yuvarlama (`np.round`) kullanılmaz.
- Bit-exact zincir: NumPy golden (`zc_quant/golden.py`) == HLS C-sim == co-sim == kart. Golden'ı değiştiren her PR, HLS testbench'in hâlâ geçtiğini gösterir.
- `conv_engine` çıkış düzleminin tamamını (sıfır dolgu dahil) yazar; slot yeniden kullanımı buna dayanır.

## Vitis / Vivado 2024.1 kuralları

- Gömülü akış Vitis Unified IDE 2024.1, **SDT + CMake**: sürücüler `X*_LookupConfig(BaseAddress)` ile başlatılır; `*_DEVICE_ID` makroları yoktur. 2022 ve öncesi SDK / Vitis Classic örneklerini kopyalarken bu farkı uygulayın.
- HLS bileşeni `zc_hls_conv/hls_config.cfg` ile tanımlıdır; komutlar `vitis-run --mode hls --csim|--cosim|--package` ve `v++ -c --mode hls`. Klasik `vitis_hls` GUI projesi oluşturmayın.
- Vivado projesi yalnızca `zc_vivado_bd/tcl/build.tcl` ile üretilir. GUI'de yapılan kalıcı değişiklik önce Tcl'e geri yazılır. AXI otomasyonunda `intc_ip {New AXI Interconnect}` (SmartConnect değil). Board part `digilentinc.com:zybo:*` (Zybo Z7 değil).
- Vitis workspace yalnızca `zc_ps_app/scripts/create_ws.py` ile üretilir; uygulama kaynakları repodaki `zc_ps_app/app/src` dosyalarıdır.

## Cache kuralları (bare-metal)

1. PS yazar → PL okur: `zc_cache_flush()` (model bir kez, x8 her kare).
2. PL'nin yazacağı tampon: PL başlamadan önce `zc_cache_invalidate()`.
3. PL yazdı → PS okur: `ap_done` sonrası `zc_cache_invalidate()`.
Tamponlar 64 B hizalı, invalidate uzunlukları 32 B'nin katı. `NORM_NONCACHE` kullanılmaz.

## Paket sınırları

| Paket | Bağımlı olabileceği | Asla |
| :--- | :--- | :--- |
| `zc_ml` | numpy, scipy, cv2, yaml, torch | `zc_quant`, `zc_verify` import etmez |
| `zc_quant` | `zc_ml.config`, numpy | torch'u yalnız `calibrate.py` / `qat.py` içinde kullanır |
| `zc_contract` | yalnız `<stdint.h>`, `<stddef.h>` | Xilinx başlığı, malloc, printf |
| `zc_hls_conv` | `zc_contract` başlıkları, `ap_int.h` | dinamik bellek, `std::vector` (sentezlenen kodda) |
| `zc_ps_app` | BSP (xil_*, xilffs, xscugic), `zc_contract` | heap'te büyük tampon (tamponlar `zc_memmap.h` adreslerinde) |
| `zc_verify` | tüm Python paketleri, gcc | üretim koduna mantık eklemez |

## Repo hijyeni

- Git'e ikili dosya girmez (`.bit`, `.xsa`, `.bin`, `.elf`, `BOOT.BIN`, `.pt`, `.npy`); hepsi `build/` veya `artifacts/` altında üretilir.
- Her değişiklikten sonra `make test`; HLS dokunulduysa `make hls-csim`.
- Yorumlar Türkçe ve her sabit/alan için "Görevi | Birim | Bağımlılık" biçimindedir.
- Doğrulanmamış URL eklenmez; doğrulanamayan kaynak "doğrulanamadı" diye işaretlenir.
