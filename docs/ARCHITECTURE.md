# ZyCrowd: ZYBO Zynq-7010 Üzerinde MCNN Kalabalık Sayımı — Kesin Mimari (v0.0.1)

Bu belge araştırma aşamasını kapatan mimari raporun eksiksiz hâlidir ve bu repodaki dosyalarla birebir eşleşen **dondurulmuş** sürümüdür. Rapordan sonra repo üretilirken yapılan kesinleştirmeler Bölüm 7'de tek tabloda listelenmiştir; Bölüm 1–6'daki metin bu kesinleştirmeleri zaten içerir.

- Proje adı: **ZyCrowd**
- GitHub repo adı: **`zycrowd-mcnn-fpga`**
- Kısa alternatifler (kullanılmayacak): `DenseZyn`, `CrowdLens-Z7010`
- Kart: Digilent ZYBO rev. B, `xc7z010clg400-1` (80 DSP48E1, 240 KB BRAM = 60 × BRAM36, 4.400 slice ≈ 17.600 LUT, 512 MB DDR3 @ 525 MHz, 2 × Cortex-A9 @ 650 MHz)
- Araçlar: Vivado 2024.1, Vitis HLS 2024.1, Vitis Unified IDE 2024.1 (Standalone, SDT + CMake), Ubuntu 22.04, Python 3.10, PyTorch 2.5.1 (CUDA 12.1), Google Antigravity IDE

---

## 1. Proje İsimlendirmesi ve Kesin Sistem Mimarisi

**Karar:** Tüm kod tek bir monorepo içinde, yedi pakete bölünür: `zc_ml`, `zc_quant`, `zc_contract`, `zc_hls_conv`, `zc_vivado_bd`, `zc_ps_app`, `zc_verify`. Python, HLS ve ARM tarafı arasındaki tek ikili sözleşme, 13 katman tanımlayıcısı içeren little-endian `model.bin` dosyasıdır. Biçimini `zc_contract/include/model_format.h` belirler.

### 1.1 Uçtan uca veri, dosya ve versiyon kontrol akışı

```
              GitHub: zycrowd-mcnn-fpga  (main + feat/* dallari, v0.<faz>.<n> etiketleri)
                              ^ push/pull (Antigravity entegre terminal: git)
+-----------------------------+------------------------------------------------------------+
| Ubuntu 22.04 + RTX 4050 -- Google Antigravity IDE (workspace = repo koku)                |
|  data/shanghaitech (git disi) --zc_ml.data.density (KDTree+Gauss)--> configs/*.yaml (git)|
|  zc_ml.train --> artifacts/ckpt/mcnn_float.pt --> zc_quant.calibrate | zc_quant.qat      |
|                                 --> artifacts/model/qparams.npz                          |
|  zc_quant.export --> artifacts/model/model.bin        (TEK SOZLESME)                     |
|                 \--> artifacts/model/model_params.h  (ayni baytlar, C dizisi)            |
|  zc_quant.golden (NumPy int64, model.bin'i kendisi okur, DDR slotlarini taklit eder)     |
|  zc_quant.vectors --> artifacts/vectors/<img>/x8.bin, L1..S4.bin, F.bin, count.txt       |
|  zc_verify (pytest, MAE/MSE, sozlesme duzeni testi, UART karsilastirma)                  |
|  scripts/zc_sync.sh (CRC32 kontrolu, kopyalama, list.txt, SD hazirlama, sha256)          |
+-------+------------------------------+-----------------------------------+---------------+
        | zc_hls_conv/tb/tb_data/      | zc_ps_app/app/src/generated/      | artifacts/sdcard/ZYCROWD/
        v (git disi)                   | (git disi)                        v
+-----------------------------+        |                     +----------------------------+
| Vitis HLS 2024.1            |        |                     | microSD FAT32 (SD0)        |
| hls_config.cfg, csim/cosim  |        |                     | MODEL.BIN, IMG0001.PGM ... |
| vitis-run --package -> IP   |        |                     +-------------+--------------+
+-------------+---------------+        |                                   | xilffs f_read
              | build/hls/ip_repo      |                                   v
              v                        |                     +----------------------------+
+-----------------------------+        |                     | ZYBO rev.B PS (Cortex-A9)  |
| Vivado 2024.1 (batch Tcl)   |        |                     | zc_ps_app.elf              |
| PS7 preset, GP0/HP0/HP1     |        |                     |  zc_sd -> 0x1800_0000      |
| write_hw_platform -> .xsa   |        |                     |  layer_scheduler ->        |
+-------------+---------------+        |                     |   zc_backend_pl/zc_conv_drv|
              | build/vivado/zycrowd.xsa                     |  zc_fuse (1x1 float)       |
              v                        v                     |   GP0 |  ^ HP0 / HP1       |
+---------------------------------------------------+        |       v  |                  |
| Vitis Unified IDE 2024.1 (SDT + CMake, standalone)|------->| PL: conv_engine (8x8 MAC)  |
| zc_platform (XSA->SDT->BSP: standalone + xilffs)  |        +----------------------------+
| zc_ps_app: UserConfig.cmake, lscript.ld, src/*.c  | JTAG / UART1 (115200)
+---------------------------------------------------+
```

**Kural:** Git'e yalnızca kaynak, konfigürasyon ve yeniden üretim betikleri girer. `.bit`, `.xsa`, `model.bin`, vektörler ve Vivado/Vitis klasörleri `make` ile yeniden üretilir ve etiket başına GitHub Releases'e yüklenir.

### 1.2 Monorepo klasör ağacı (kesin)

```
zycrowd-mcnn-fpga/
|-- README.md  CLAUDE.md  LICENSE  .gitignore  Makefile  pyproject.toml  requirements.txt
|-- configs/        mcnn_gray_160x120.yaml  quant_int8.yaml
|-- zc_ml/          config.py  train.py  evaluate.py
|   |-- data/       shanghaitech.py  density.py  transforms.py
|   `-- models/     mcnn.py
|-- zc_quant/       fmt.py requant.py pack.py golden.py export.py vectors.py calibrate.py qat.py
|-- zc_contract/    include/{model_format.h, layer_scheduler.h, zc_crc32.h}
|                   src/{layer_scheduler.c, zc_crc32.c}
|-- zc_hls_conv/    hls_config.cfg  run_hls.sh  src/{conv_engine.h, conv_engine.cpp}
|                   tb/{tb_conv_engine.cpp, tb_data/ (git disi)}
|-- zc_vivado_bd/   tcl/{build.tcl, bd_zycrowd.tcl, export_xsa.tcl}  constraints/zycrowd_hdmi.xdc
|-- zc_ps_app/      scripts/create_ws.py
|                   app/{UserConfig.cmake, lscript.ld, src/...}
|-- zc_verify/      check_model.py compare_dump.py bench_uart.py report.py  tests/
|-- scripts/        zc_setup.sh  zc_sync.sh
|-- docs/           ARCHITECTURE.md  VARIABLES_REFERENCE.md  MODEL_FORMAT.md  PHASES.md
|-- artifacts/      (git disi) ckpt/ model/ vectors/ sdcard/ reports/
|-- data/           (git disi) shanghaitech/ cache/
`-- build/          (git disi) hls/ vivado/ vitis_ws/
```

### 1.3 Git'te tutulacaklar ve `.gitignore`

Git'te tutulanlar: `*.py`, `*.yaml`, `pyproject.toml`, `requirements.txt`, `zc_contract/**/*.h|*.c`, `zc_hls_conv/src|tb/*.cpp|*.h`, `hls_config.cfg`, `run_hls.sh`, `zc_vivado_bd/tcl/*.tcl`, `*.xdc`, `zc_ps_app/app/UserConfig.cmake`, `lscript.ld`, `zc_ps_app/app/src/**/*.c|*.h`, `zc_ps_app/scripts/create_ws.py`, `scripts/*.sh`, `Makefile`, `docs/*.md`, boş klasörlerdeki `.gitkeep`.

Git dışı: `data/`, `artifacts/`, `build/`, `zc_hls_conv/tb/tb_data/`, `zc_ps_app/app/src/generated/` içerikleri; `.bit`, `.xsa`, `.bin`, `.elf`, `BOOT.BIN`, `.npy`, `.pt` ve tüm Vivado/Vitis ara klasörleri. Tam dosya repodaki `.gitignore`'dur; boş klasörler `/<klasor>/**` + `!/<klasor>/**/` + `!**/.gitkeep` desenleriyle tutulur (raporun ilk taslağındaki `data/` ve `**/build/` desenleri `.gitkeep`'in Git'e girmesini engellediği için bu biçime çevrildi).

---

## 2. Önceki Rapordaki Benzer Projelerin Derinlemesine Mimari İncelemesi

**Sonuç:** İncelenen projelerin hiçbiri bizim hedeflediğimiz dört özelliği birlikte taşımıyor: tek bir ikili sözleşme dosyası (header + CRC), tek repo, betikle yeniden üretilebilen 2024.1 akışı ve bare-metal SDT. Her projeden bir parça alınıyor. En sık görülen hata `.bit`/`.xsa`/boot dosyalarının repoya konması; bu hata tekrarlanmıyor.

| Proje & doğrulanmış link | Hedef | 1. Klasör/paket mimarisi | 2. Python ↔ HLS ↔ C aktarımı | 3. AL / ALMA |
| :--- | :--- | :--- | :--- | :--- |
| zybo-mini-NPU — https://github.com/CharbelAbouafech/zybo-mini-NPU | Zybo Z7-10 (aynı 7010), INT8 systolic RTL, Linux | `src/` RTL+XDC, `sim/` TB+vektör, `scripts/` (`create.tcl`, BD Tcl), `sw/baremetal/`, `sw/linux/`, `linux/` PetaLinux, `python/` (eğitim, golden, export), `release/` (bitstream, .xsa, SD) | Python golden ile bit-exact doğrulama; kontrol Linux'tan | **AL:** Tcl proje üretimi, golden + bit-exact zinciri, bare-metal duman testinin ayrı tutulması. **ALMA:** `release/` içinde ikili dosyalar; README'de mimari ve register map'in "TODO" bırakılması |
| zynq-mnist-cnn-hls-accelerator — https://github.com/Joonhyuk-Song/zynq-mnist-cnn-hls-accelerator | "Zynq-7000 Zybo", Vitis HLS, 2 katmanlı CNN + FNN | `docs/ driver/ hls/ hardware/(XSA) weights/ host/` | Ağırlıklar `weights/` altında; görüntü PC'den Python ile **UART** üzerinden | **AL:** HLS / sürücü / host araçlarının ayrı klasörlerde olması. **ALMA:** repoda `.xsa`; ana veri yolu olarak UART. 115200 baud ≈ 11,5 KB/s olduğundan 160×120 gri bir kare (19.200 B) ≈ 1,7 s sürer ve 10 FPS hedefiyle bağdaşmaz |
| zynq-yolov4-tiny — https://github.com/AZPiggy/zynq-yolov4-tiny | Zynq-7020, **bare-metal** YOLOv4-Tiny | `hls_prj/top`, `docs/`, aynı C++ çıkarım kodunun x86 derlemesi | PyTorch checkpoint → `folded_weights/` ağacı → SD'ye `yolov4_tiny_weights/` | **AL:** aynı kodun host'ta ve kartta derlenmesi, ağırlıkların SD'den yüklenmesi, BN'nin Python'da katlanması. **ALMA:** bütünlük kontrolü olmayan çok dosyalı SD ağacı (bizde tek `MODEL.BIN` + CRC32); 7020 kaynak varsayımları |
| crowdcount-mcnn — https://github.com/svishwa/crowdcount-mcnn | MCNN'in resmî olmayan PyTorch uygulaması (MIT) | `data_preparation/`, `src/`, `train.py`, `test.py`; model `.h5` | Yalnızca float; GT `ground_truth_csv`; export yok | **AL:** sütun tanımı, ShanghaiTech hazırlığı, MAE/MSE döngüsü. **ALMA:** Python 2.7 dönemi API'ler (IndigoPurple portu bunu 3.6'ya taşıdığını yazıyor), `.h5` checkpoint, sabit kodlanmış yollar |
| Digilent ZYBO `hdmi_in` — https://github.com/Digilent/ZYBO/blob/master/Projects/hdmi_in/sdk/HDMI_IN/src/video_capture/video_capture.c ; https://digilent.com/reference/learn/programmable-logic/tutorials/zybo-hdmi-input-demo/start | ZYBO (orijinal) HDMI-in → VGA | `repo/digilent/ip/dvi2rgb_v1_6`, `sdk/HDMI_IN/src/video_capture/` | DVI2RGB → Video In to AXI4-Stream → AXI VDMA → 3 kare tamponu; UART menü | **AL:** Faz 7 kamera zinciri ve `video_capture` sürücü yapısı. **ALMA:** SDK dönemi DeviceId tabanlı başlatma; 2024.1'de SDT/BaseAddress'e port edilmesi gerekir |
| ov7670-camera-porting-zybo-with-OS — https://github.com/jubaer-pantho/ov7670-camera-porting-zybo-with-OS | ZYBO + OV7670, işletim sistemli | `boot-files-with-vdma-transfer/`, `zybo-lauri-vdma/` (VHDL) | Kamera → VDMA → Linux, Python betiği | **AL:** VDMA ile DDR'ye kare yazma kavramı. **ALMA:** boot dosyalarının repoda olması, OS bağımlılığı; OV7670 bizim kamera kararımız değil |
| zybo_yolo — https://github.com/LukiBa/zybo_yolo ; https://github.com/LukiBa/zybo_yolo_vivado | Zybo Z7-20, Intuitus IP, Linux + Python | Converter, arayüz ve Vivado projesi ayrı repolarda; `create_project.tcl -tclargs` | Python converter → Linux arayüz kütüphanesi → IP | **AL:** IP yolunu `-tclargs` ile alan Tcl. **ALMA:** çoklu repo (sürüm kayması), lisanslı MIPI CSI-2 IP |
| zynqnet — https://github.com/dgschwend/zynqnet | XC7Z045, HLS; Gschwend'in tezine göre (arXiv:2005.06892) tasarım 200 MHz'de %80–90 cihaz kullanımına ulaşıyor, hızlandırıcı pratikte yarı hızda çalışıyor ve kare başına 1955 ms (0,51 FPS) harcıyor | `_HLS_CODE`, `_BITSTREAM`, `_FIRMWARE` | HLS C++ + ARM firmware | **AL:** topolojiyi FPGA'ya göre şekillendirme (bizde MCNN-½ yedeği). **ALMA:** 7045 kaynak varsayımı, repoda bitstream |
| CNN-Training-on-ZYNQ7020 — https://github.com/JayeshLovesCode/CNN-Training-on-ZYNQ7020 | Zynq-7020, **Vitis HLS 2024.1** | `hls/*.cpp`, `src/helloworld.c`, `src/mnist_data.h` | Veri C header'a gömülü; DMA'lar `axi_mem_intercon` → HP0 | **AL:** SD öncesi header'a gömülü test (bizde `model_params.h`). **ALMA:** yalnızca GUI ile build, betik yok |
| zynq-tiny-yolo — https://github.com/MicheleSulis/zynq-tiny-yolo | Zynq-7020, FINN + bare-metal | `firmware/`, `hardware/`, `software/`, aşamalı `board-projects/` | Görüntü hazırlama ve sonuç işleme host'ta | **AL:** aşamalı bring-up (bizde Faz 0–8 etiketleri). **ALMA:** `hardware/` içinde bitstream |
| yolo-zybo-gemm — https://github.com/medm3alem/yolo-zybo-gemm | Zybo Z7-20, int8 GEMM IP | `carte/` SD dağıtım, `pipeline/` JTAG ölçüm, `sw_sd/` xsct Tcl | SD'ye görüntü + BOOT.bin; ARM ve IP benchmark | **AL:** "dağıt → ölç → rapor" boru hattı. **ALMA:** `xsct` (Classic 2023.1); 2024.1 Unified'da Vitis Python API kullanılır |

**ZyCrowd'a yansıyan kararlar:**

1. **Sözleşme önce gelir.** `model_format.h` + `docs/MODEL_FORMAT.md` + `zc_verify/tests/test_contract_layout.py` üçlüsü kullanılır. Test, Python `struct` düzenini `gcc` ile derlenen bir C programının `sizeof`/`offsetof` çıktısıyla karşılaştırır ve C `zc_model_validate`'in Python'un ürettiği `model.bin`'i kabul ettiğini dener.
2. **Aynı C, iki hedef.** `layer_scheduler.c` hem HLS testbench'te hem ARM'da derlenir; yalnızca backend ortama göre değişir.
3. **İkili dosyalar repoya girmez.** İncelenen 11 projenin en az 6'sı bu hatayı yapıyor. Bizde ikili dosyalar yalnızca `build/` ve `artifacts/` altında üretilir ve Releases'e eklenir.
4. **Kamera:** ZYBO rev. B'de HDMI portu PL'ye bağlı olduğu için bare-metal kamera katmanı HDMI-in/VDMA olarak sabitlendi. Erken fazlarda görüntü kaynağı SD dosyası (`IMG*.PGM`) ve test desenidir.

---

## 3. Paket Sistemi İsimlendirmesi ve Her Paketin/Ortamın İç Mimarisi

| Paket | Ortam | Sorumluluk sınırı | Çıktı |
| :--- | :--- | :--- | :--- |
| `zc_ml` | Antigravity IDE | Veri, yoğunluk haritası, float MCNN, eğitim, katman tablosu (`MCNN_LAYERS`) | `artifacts/ckpt/mcnn_float.pt` |
| `zc_quant` | Antigravity IDE | Kalibrasyon/QAT, requant, paketleme, export, golden, vektörler | `model.bin`, `model_params.h`, `vectors/` |
| `zc_contract` | Antigravity → HLS TB + PS | `model_format.h`, scheduler, CRC32 | Kaynak (git) |
| `zc_hls_conv` | Vitis HLS 2024.1 | `conv_engine` IP, C-sim/Co-sim | `build/hls/ip_repo/conv_engine` |
| `zc_vivado_bd` | Vivado 2024.1 | BD, adres haritası, bit, XSA | `build/vivado/zycrowd.xsa` |
| `zc_ps_app` | Vitis Unified 2024.1 | Bare-metal PS yazılımı | `zc_ps_app.elf` |
| `zc_verify` | Antigravity (+ UART) | Testler, karşılaştırma, FPS/MAE raporu | `artifacts/reports/` |

### Paket: `zc_ml`

- **Ortam:** Antigravity IDE (Python 3.10, CUDA)
- **Dosya ağacı:** `config.py`, `data/{shanghaitech.py, density.py, transforms.py}`, `models/mcnn.py`, `train.py`, `evaluate.py`
- **İç mimari:**
  - `config.py`: mimari sabitler (`IMG_W=160`, `IMG_H=120`, `DENSITY_SCALE=100.0`, `GAUSS_BETA=0.3`, ...), katman tablosu `MCNN_LAYERS` (`LayerSpec(name, column, index, cin, cout, k, pool, level)`), `layer_specs(variant)` (`mcnn` 127.953 / `mcnn_half` 36.279 parametre), `@dataclass DataCfg/ModelCfg/TrainCfg/ZcConfig`, `load_config(path)` (PyYAML `safe_load`, tanınmayan anahtarda hata). Torch import etmez.
  - `density.py`: `density_map(points, src_wh, dst_wh, mode)`; önce nokta ölçekleme, sonra Gauss. `scipy.spatial.KDTree` ile σ = β·d̄ (uyarlamalı) veya Part B sabit σ; her çekirdek kendi toplamına normalize edilir (sayım korunur). `scipy.ndimage.gaussian_filter` kullanılır; eski `scipy.ndimage.filters` ad alanı kullanılmaz. `downsample_sum()` 1/4 çözünürlüğe toplamı koruyarak iner.
  - `transforms.py`: `to_gray_resized(img_bgr, w, h)` (INTER_AREA), kartın tamsayı gri ve blok ortalama ikizleri (`to_gray_q8`, `block_mean`), `resize_density`.
  - `shanghaitech.py`: `ShanghaiTechGray(Dataset)` → `(x = piksel/255 [1,H,W], y = yoğunluk·100 [1,H/4,W/4])`; haritalar `data/cache/*.npy`'de önbelleğe alınır. `make_loaders(cfg)`.
  - `mcnn.py`: `MCNN(variant)`; bloklar `L1..L4`, `M1..M4`, `S1..S4` adlarıyla (sözleşmedeki adlarla birebir), `fuse = nn.Conv2d(30,1,1)`, `export_state()`.
  - `train.py` / `evaluate.py`: AdamW + MSE (AMP); en iyi val MAE checkpoint'i `artifacts/ckpt/mcnn_float.pt`; sonuçlar `artifacts/reports/train_log.csv`, `float_eval.csv`.

### Paket: `zc_quant`

- **Ortam:** Antigravity IDE
- **Dosya ağacı:** `fmt.py`, `requant.py`, `pack.py`, `golden.py`, `export.py`, `vectors.py`, `calibrate.py`, `qat.py`
- **İç mimari:**
  - `fmt.py`: `ZC_*` sabitlerinin aynası, `HDR_FMT = "<IHHHHBBHIIII8I"` (64 B), `DESC_FMT = "<8B4H2I3I2BH2f4I"` (64 B); `ModelHeader`/`LayerDesc` dataclass'ları (`pack/unpack`, türetilmiş `cin_g`, `taps`, `out_bytes`); `FLAG_POOL=1, FLAG_RELU=2, FLAG_X8IN=4, FLAG_PSONLY=8`.
  - `requant.py`: `compute_mq(M) -> (m, sh)` (`m ∈ [2^14,2^15)`, `1 ≤ sh ≤ 47`, `255/M < 2^24` denetimi), `pack_mq` (`mq=(sh<<16)|m`), `requant(acc,m,sh)` = `clamp(((min(max(acc,0),2^24−1)·m + 2^(sh−1)) >> sh),0,255)`.
  - `pack.py`: `pack_weights(W)` (8'e pad → `(G,Tm,Hc,Tn,Ky,Kx)` → `(G,Ky,Kx,Hc,Tm,Tn)` → flatten), `pack_weights_x8`, `pack_q`, `to_nchw8c(fm, pad)`, `make_x8(gray, pad)` (`x8[y][x][j]=gray[y][x+j]`).
  - `golden.py`: `GoldenModel(path)`. Önce `check_blob` (magic/sürüm/CRC/yerleşim; C `zc_model_validate` ikizi). `run(gray)` her PL katmanının NCHW8c çıkışını DDR slot taklidiyle üretir; `F` float32 ile hesaplanır ve `count` döner. `conv_direct_int` paketlemeden bağımsız referanstır.
  - `export.py`: `build_descs` (slot ve dolgu kuralları), `assemble` (header + 13×64 B tanımlayıcı + 64 B hizalı blob; CRC32 `[desc_off, blob_off+blob_bytes)`), `write_params_h` (`static const uint8_t zc_model_bin[] __attribute__((aligned(64)))`), `make_random_qmodel` (eğitimsiz bring-up modeli), `load_qparams` (`qparams.npz`).
  - `vectors.py`: `x8.bin`, `L1.bin … S4.bin` (dolgulu NCHW8c), `F.bin`, `count.txt`, `input.pgm`; `--synthetic N` veya `--images "glob"`.
  - `calibrate.py` (PTQ) / `qat.py` (Brevitas): `qparams.npz` üretir (`<ad>_wq`, `<ad>_bias`, `<ad>_m`, `<ad>_sh`, `<ad>_s_in`, `<ad>_s_out`, `F_w`, `F_b`). Torch gerektiren adımlar dosyalarda `TODO` olarak adım adım yazılıdır.

### Paket: `zc_contract`

- **Ortam:** Antigravity (üretici) → HLS testbench ve PS (tüketici); Python aynası `zc_quant/fmt.py`.
- **12 / 13 katman uzlaştırması (tek karar):** `n_layers = 13`. İndeks 0–11 PL'de çalışan konvolüsyonlardır (`L1..S4`). İndeks 12 `F` (1×1, 30→1) `FLAG_PSONLY` taşır ve yalnızca PS'te float çalışır. Bu katmanda `w_off` alanı `float32 w[32]`'yi (30 kullanılan, sütun ölçekleri katlanmış), `q_off` alanı `float32 bias` değerini gösterir.
- **Yapılar:** `zc_model_header_t` (64 B: magic, version, n_layers, in_w, in_h, tn, tm, density_scale, desc_off, blob_off, blob_bytes, crc32, reserved[8]) ve `zc_layer_desc_t` (64 B: column, index, k, flags, kx_step, kx_taps, pad_in, pad_out, cin_pad, cout_pad, w, h, in_stride, out_stride, w_off, w_bytes, q_off, in_slot, out_slot, reserved0, s_in, s_out, reserved[4]). Ayrıntı: `docs/MODEL_FORMAT.md`.
- **Bellek düzeni:** `[0,64)` header, `[64,896)` 13 tanımlayıcı, `blob_off = 896`, her bölüm 64 B hizalı. Alanlar doğal hizalı olduğu için `pack(1)` düzeni değiştirmez ve A9'da hizasız erişim oluşmaz.
- **Ortak scheduler (`layer_scheduler.h/.c`):** `zc_backend_t {run_pl_layer, run_ps_fuse, on_layer_done, ctx}`, `zc_model_validate`, `zc_model_desc`, `zc_x8_offset_bytes`, `zc_sched_run(model, model_addr, slot_addr[8], be, &count)`. Scheduler yalnızca 32-bit cihaz adresleri hesaplar. HLS testbench backend'i bu adresleri `sim_ddr[addr/8]` dizisine çevirir; PS backend'i adresleri doğrudan register'lara yazar.
- **Slot planı:** `0` x8 (L1/M1/S1 ortak), `1` ara A, `2` ara B, `3` ikinci x8 (performans fazı), `4` yedek, `5/6/7` L4/M4/S4 çıkışları. Sütun içi sıra: seviye 0 → A, 1 → B, 2 → A, 3 → çıkış slotu.

### Paket: `zc_hls_conv`

- **Ortam:** Vitis HLS 2024.1 (`vitis-run --mode hls`, `v++ -c --mode hls`)
- **Dosya ağacı:** `hls_config.cfg`, `run_hls.sh`, `src/conv_engine.h` (`TN`, `TM`, `TH=8`, `MAX_W`, `MAX_K`, `IBUF_DEPTH=3072`, `WBUF_DEPTH=512`, `OBUF_DEPTH=1280`, `MAX_COUT=48`, tipler `word_t/act_t/wt_t/acc_t/mq_t`), `src/conv_engine.cpp`, `tb/tb_conv_engine.cpp`, `tb/tb_data/` (git dışı)
- **Üst fonksiyon (kesin):**

```cpp
void conv_engine(const word_t *fm_in, const word_t *wq, const word_t *qp, word_t *fm_out,
                 ap_uint<8> k, ap_uint<8> flags, ap_uint<8> kx_step, ap_uint<8> kx_taps,
                 ap_uint<8> pad_in, ap_uint<8> pad_out, ap_uint<16> cin_pad, ap_uint<16> cout_pad,
                 ap_uint<16> w, ap_uint<16> h, ap_uint<32> in_stride, ap_uint<32> out_stride);
// fm_in, wq, qp -> m_axi gmem0 -> HP0 ; fm_out -> m_axi gmem1 -> HP1 ; tum skalerler + return -> s_axilite control
```

- **Alt modüller:** `load_weights` (`wbuf[8][WBUF_DEPTH]`, `bq[48]`, `mqb[48]`), `write_pad_rows` (çıkış düzleminin üst/alt dolgu satırları), `load_tile` (`ibuf[IBUF_DEPTH]`, düzlem başına tek burst), `compute_tile` (düzleştirilmiş piksel×dokunuş döngüsü, `PIPELINE II=1`, `m`/`n` için `UNROLL`, `ARRAY_PARTITION complete dim=1`, MAC'lerde `BIND_OP mul impl=dsp`, adres aritmetiğinde `impl=fabric`, requant aynı döngüde), `store_tile` (2×2 maxpool + sol/sağ dolgu dahil tam satır burst). **Motor çıkış düzleminin tamamını (sıfır dolgu dahil) yazar;** bu sayede slot yeniden kullanımı güvenlidir (aksi hâlde L3, L1'den kalan veriyi dolgu olarak okurdu). `DATAFLOW` yalnızca performans fazında açılır.
- **Kaynak bütçesi (tahmin, sentezle doğrulanacak):** 64 MAC = 64 DSP + 8 requant DSP → ≤ 76 / 80 DSP. `wbuf` ≈ 8 BRAM36, `ibuf` ≈ 6 BRAM36, `obuf` ≈ 3 BRAM36; m_axi FIFO'larıyla hedef ≤ 36 / 60 BRAM36. LUT hedefi ≤ 11.000 / 17.600.
- **Komutlar (`run_hls.sh`):** `vitis-run --mode hls --csim` → `v++ -c --mode hls` → (`vitis-run --mode hls --cosim`) → `vitis-run --mode hls --package` → zip `build/hls/ip_repo/conv_engine`'e açılır.
- **Bit-exact testbench:** `tb_data/model.bin` `sim_ddr`'e yüklenir, `zc_model_validate` ve `zc_sched_run` (HLS backend) çağrılır. Her PL katmanının çıkışı `tb_data/vectors/<img>/<L1..S4>.bin` ile `memcmp` edilir; ilk farkta katman, düzlem ve kanal yazdırılır. Fuse sayımı `count.txt` ile ±0,01. Co-sim'de 1 görüntü (`__RTL_SIMULATION__`). Veri klasörü `ZC_TB_DATA` ortam değişkeniyle verilir.

### Paket: `zc_vivado_bd`

- **Ortam:** Vivado 2024.1, yalnızca batch Tcl
- **Dosya ağacı:** `tcl/build.tcl`, `tcl/bd_zycrowd.tcl`, `tcl/export_xsa.tcl`, `constraints/zycrowd_hdmi.xdc` (yalnızca Faz 7; pin numaraları Digilent ZYBO master XDC'den kopyalanır)
- **Yeniden üretilebilir akış:** `create_project zycrowd build/vivado -part xc7z010clg400-1` → `set_property board_part [lindex [lsort [get_board_parts -quiet digilentinc.com:zybo:*]] end] [current_project]` (Zybo rev. B, Zybo Z7 değil; sürüm sabit kodlanmaz) → `set_property ip_repo_paths build/hls/ip_repo; update_ip_catalog` → `source bd_zycrowd.tcl; zc_create_bd zycrowd_bd` → `make_wrapper` → `launch_runs impl_1 -to_step write_bitstream` → `timing.rpt`, `util.rpt`, WNS/WHS kontrolü → `write_hw_platform -fixed -include_bit -force build/vivado/zycrowd.xsa`.

```
 +--------------------- processing_system7_0 (ZYBO preset) ----------------------+
 | M_AXI_GP0      FCLK_CLK0=100MHz    IRQ_F2P[0]    S_AXI_HP0(64b)  S_AXI_HP1(64b)|
 +-----+------------------------------------^-------------^---------------^-------+
       v                                    |             |               |
 ps7_0_axi_periph (AXI Interconnect)        |   axi_mem_intercon_hp0  axi_mem_intercon_hp1
       | s_axi_control                      |             ^ m_axi_gmem0   ^ m_axi_gmem1
 +-----v------------------------------------+-------------+---------------+-------+
 |                       conv_engine_0 (zc_hls_conv)   interrupt -> IRQ_F2P[0]     |
 +--------------------------------------------------------------------------------+
 rst_ps7_0_100M (Processor System Reset) -> tum aresetn; tum saatler FCLK_CLK0
```

AXI Interconnect, `apply_bd_automation -rule xilinx.com:bd_rule:axi4 ... intc_ip {New AXI Interconnect}` ile eklenir (SmartConnect değil). `IRQ_F2P[0]` → GIC ID 61.

| Master | Slave | Base | Range |
| :--- | :--- | :--- | :--- |
| PS7 `M_AXI_GP0` | `conv_engine_0/s_axi_control` | `0x4000_0000` | 64K |
| `m_axi_gmem0` | `S_AXI_HP0` → `HP0_DDR_LOWOCM` | `0x0000_0000` | 512M |
| `m_axi_gmem1` | `S_AXI_HP1` → `HP1_DDR_LOWOCM` | `0x0000_0000` | 512M |

- **Faz 7 eki:** `dvi2rgb` + `v_vid_in_axi4s` + `axi_vdma` (S2MM) → `S_AXI_HP2`; VDMA kontrolü GP0 üzerinden; IRQ'lar `xlconcat` ile (In0 = conv_engine); HDMI pinleri için `zycrowd_hdmi.xdc`.

### Paket: `zc_ps_app`

- **Ortam:** Vitis Unified IDE 2024.1, standalone, `ps7_cortexa9_0`, SDT + CMake; workspace `build/vitis_ws` `create_ws.py` ile üretilir (uygulama kaynakları repodaki dosyalara sembolik bağlantıdır).

```
zc_ps_app/
|-- scripts/create_ws.py             vitis -s: platform(XSA)+BSP(xilffs)+app, src symlink
`-- app/
    |-- UserConfig.cmake             -O2, libm, zc_contract include + kaynaklar (@ZC_ROOT@)
    |-- lscript.ld                   ps7_ddr_0: 0x0010_0000, len 0x17F0_0000
    `-- src/
        |-- main.c                   dongu: kaynak -> x8 -> sched -> fuse -> log
        |-- hal/zc_conv_drv.c/.h     XConv_engine_LookupConfig(BaseAddress) sarmalayici
        |-- hal/zc_irq.c/.h          XScuGic, ID 61, seviye-yuksek (performans fazi)
        |-- mem/zc_memmap.h          MODEL_BASE, FM_SLOT(i), FRAME_ADDR(i), _Static_assert'ler
        |-- mem/zc_cache.c/.h        flush / invalidate kurallari + hizalama sayaci
        |-- storage/zc_sd.c/.h       xilffs: 0:/ZYCROWD/MODEL.BIN -> MODEL_BASE, CRC kontrolu
        |-- sched/zc_backend_pl.c/.h zc_backend_t PS uygulamasi (register + cache + CRC log)
        |-- cam/zc_src.h             goruntu kaynagi arayuzu (ops tablosu)
        |-- cam/zc_src_sdfile.c      0:/ZYCROWD/IMG*.PGM
        |-- cam/zc_src_pattern.c     sentetik test deseni
        |-- cam/zc_src_hdmi.c        Faz 7: dvi2rgb + VDMA, gri + 4x4 blok ortalama -> 160x120
        |-- cam/zc_x8.c/.h           gri -> x8 tamponu (pack.make_x8 ikizi)
        |-- post/zc_fuse.c/.h        1x1 fuse (float) + toplam -> kisi sayisi
        |-- util/zc_prof.c/.h        XTime_GetTime olcumleri
        |-- util/zc_log.c/.h         UART1 satir protokolu (ZC_CRC / ZC_CNT / ZC_PROF)
        `-- generated/model_params.h (git disi) SD oncesi gomulu model
```

- **Katmanlar (yukarıdan aşağıya):** `main.c` → `cam/`, `post/`, `util/` → `zc_contract/layer_scheduler.c` + `sched/zc_backend_pl.c` → `storage/`, `mem/`, `hal/` → BSP (standalone `xil_cache`, `xtime_l`, `xscugic`; `xilffs`; HLS'in ürettiği `xconv_engine` sürücüsü).
- **Bellek haritası:** `MODEL_BASE 0x1800_0000` (256 KB), `FM_SLOT(i) = 0x1810_0000 + i·0x8_0000` (8 slot), `FRAME_BASE 0x1900_0000` (3 × 4 MB, v0.7.0'da 720p için büyütüldü). Linker bölgesi `0x0010_0000–0x17FF_FFFF` ile çakışmaz (`_Static_assert` ile denetlenir); tüm tamponlar 64 B hizalı ve 32-bit adres alanında.
- **Sürücü (SDT):** `XConv_engine_LookupConfig(ZC_CONV_BASEADDR)` → `XConv_engine_CfgInitialize`. SDT akışında `DEVICE_ID` üretilmez; `ZC_CONV_BASEADDR`, `xparameters.h`'te `XPAR_CONV_ENGINE_0_BASEADDR` veya `XPAR_XCONV_ENGINE_0_BASEADDR`'dan seçilir, ikisi de yoksa derleme `#error` ile durur.
- **Cache kuralı (tek karar: önbellekli DDR + açık bakım, `NORM_NONCACHE` yok):** HP portları cache-coherent değildir. (1) `MODEL_BASE` ve x8 için PL başlamadan önce `Xil_DCacheFlushRange`. (2) Çıkış slotu başlatmadan **önce** `Xil_DCacheInvalidateRange`, böylece kirli satır tahliyesi PL verisini ezemez. (3) `ap_done` sonrası PS okumadan önce aynı aralık tekrar invalidate edilir. Cortex-A9 cache satırı 32 bayttır (UG585); 64 B hizalama bunun katıdır. Fuse katmanı 30 haritayı PS'te yoğun okuduğu için önbelleği kapatmak performansı düşürürdü.
- **SD yükleyici:** `f_mount("0:/")` → `f_open("0:/ZYCROWD/MODEL.BIN")` → `f_read` → `zc_model_validate` → flush. xilffs'in varsayılan 8.3 ad ayarı korunur.
- **UserConfig.cmake:** `-O2`, `m` kütüphanesi, `@ZC_ROOT@/zc_contract/include` ve `@ZC_ROOT@/zc_contract/src/*.c`; `create_ws.py` yer tutucuyu mutlak yolla değiştirir. Değişken adları 2024.1 şablonunun ürettiği dosyadaki adlarla karşılaştırılır.

### Paket: `zc_verify`

- **Ortam:** Antigravity IDE (+ UART1, pyserial)
- **Dosya ağacı:** `check_model.py` (magic/sürüm/CRC/hizalama + katman tablosu), `compare_dump.py` (kart katman CRC'leri ↔ golden), `bench_uart.py` (XTime → FPS, analitik çevrim tahminiyle oran), `report.py` (float/INT8/kart MAE-MSE), `tests/{conftest.py, test_contract_layout.py, test_requant.py, test_pack_roundtrip.py, test_golden_vs_torch.py}`
- **Zincir:** PyTorch float → fake-quant → NumPy int golden == HLS C-sim == co-sim == kart (bayt bayt). Kart tam tampon yerine katman başına CRC32 gönderir; bu, UART darboğazından kaçınmak için seçildi.

---

## 4. Python Kütüphaneleri ve Doğrulanmış Eğitici Proje Kaynakları

**Karar:** Python **3.10** ve **PyTorch 2.5.1 + torchvision 0.20.1, CUDA 12.1 wheel'leri**. Brevitas PyTorch ≥ 1.12 ve ≤ 2.8 aralığını destekler. cu121'in seçilme nedeni, PyTorch GitHub Issue #138324'ün ("2.5.0 stable + cuda 12.4 broken; unable to to find cuda libs") 2.5.0 + cu124 kombinasyonunda `OSError: libcudart.so.12` hatasını belgelemesi.

| Kütüphane | Sürüm aralığı | Paket | Kesin görevi |
| :--- | :--- | :--- | :--- |
| `torch` | `==2.5.1` (cu121) | zc_ml, zc_quant | Eğitim, fake-quant |
| `torchvision` | `==0.20.1` (cu121) | zc_ml | Görüntü yardımcıları |
| `brevitas` | `>=0.11,<0.13` | zc_quant | QAT: INT8 per-channel ağırlık, UINT8 ReLU |
| `numpy` | `>=1.26,<2.2` | tümü | Golden int64 model, paketleme |
| `scipy` | `>=1.11,<1.15` | zc_ml | `KDTree`, `ndimage.gaussian_filter`, `io.loadmat` |
| `opencv-python-headless` | `>=4.9,<5` | zc_ml, zc_quant | Gri dönüşüm, yeniden boyutlama |
| `pyyaml` | `>=6.0,<7` | zc_ml, zc_quant | `configs/*.yaml` → dataclass |
| `pandas` | `>=2.1,<2.3` | zc_verify | MAE/MSE/FPS CSV raporları |
| `matplotlib` | `>=3.8,<3.10` | zc_ml, zc_verify | Yoğunluk haritası görselleştirme |
| `tqdm` | `>=4.66` | zc_ml | İlerleme çubuğu |
| `tensorboard` | `>=2.15,<2.19` | zc_ml | Eğitim eğrileri |
| `pyserial` | `>=3.5` | zc_verify | UART1 log okuma |
| `pytest` | `>=8.0` | zc_verify | Sözleşme/requant/golden testleri |
| `struct`, `zlib`, `dataclasses` | stdlib | zc_quant | `model.bin`, CRC32, konfigürasyon |

`torch`, `torchvision` ve `brevitas` sürüm bilgisi resmî sayfalardan doğrulandı. Diğer satırlardaki aralıklar öneridir ve PyPI'de doğrulanmadı. `h5py`, `onnx` ve `pydantic` bilinçli olarak kullanılmıyor.

| Kaynak & doğrulanmış link | Neyi iyi öğretiyor |
| :--- | :--- |
| svishwa/crowdcount-mcnn — https://github.com/svishwa/crowdcount-mcnn | PyTorch MCNN sütun mimarisi, ShanghaiTech eğitim/test, MAE/MSE |
| IndigoPurple/CrowdCount-MCNN — https://github.com/IndigoPurple/CrowdCount-MCNN | Eski Python 2.7 MCNN kodunun Python 3'e taşınması |
| CSRNet `make_dataset.ipynb` — https://github.com/leeyeehoo/CSRNet-pytorch/blob/master/make_dataset.ipynb | SciPy `KDTree` ile geometry-adaptive σ ve Gauss yoğunluk haritası |
| CSRNet Issue #86 — https://github.com/leeyeehoo/CSRNet-pytorch/issues/86 | Çekirdeği normalize ederek sayım korunumu (`density.py` kararımız) |
| CommissarMa `dmap_for_MALL.py` — https://github.com/CommissarMa/CSRNet-pytorch/blob/master/data_preparation/dmap_for_MALL.py | Perspektif çekirdeği, toplamın nokta sayısına eşitlenmesi |
| abdumhmd/CSRNet — https://github.com/abdumhmd/CSRNet | Ayrı `density_map_generate.py` ile temiz veri hattı |
| Brevitas README — https://github.com/Xilinx/brevitas/blob/master/README.md?plain=1 | `QuantConv2d`/`QuantReLU`, PyTorch uyumluluğu, sürümler |
| Brevitas PTQ örneği — https://github.com/Xilinx/brevitas/tree/master/src/brevitas_examples/imagenet_classification/ptq | Per-channel, simetrik, kalibrasyon ayarları |
| Brevitas notebook 03 — https://github.com/Xilinx/brevitas/blob/master/notebooks/03_anatomy_of_a_quantizer.ipynb | Ölçek/zero-point iç yapısı; requant export için referans |
| brevitas-utils — https://github.com/V0XNIHILI/brevitas-utils | QAT modelinden kuantize ağırlık çıkarma, BN katlama |
| PyTorch Previous Versions — https://pytorch.org/get-started/previous-versions/ | `torch==2.5.1 ... --index-url .../whl/cu121` |
| PyTorch Issue #138324 — https://github.com/pytorch/pytorch/issues/138324 | 2.5.0 + cu124 sorunu ve cu121 tercihinin gerekçesi |
| Python `struct` / PyTorch quantization / OpenCV resmî dokümanları | **doğrulanamadı** (araştırma turunda açılmadı) |

---

## 5. Antigravity IDE + GitHub ↔ Vivado/Vitis Entegrasyon Akışı ve İlk Gün Kurulumu

### 5.1 Antigravity IDE

- Google'ın agent tabanlı IDE'si; macOS, Windows ve Linux'u destekler: https://antigravity.google/ , https://antigravity.google/product/antigravity-ide/ ; Codelab: https://codelabs.developers.google.com/getting-started-agy-ide
- Linux'ta belgelenmiş yol `.tar.gz` arşivini açıp çalıştırmaktır. Bazı üçüncü taraf kaynaklarda `.deb`/APT komutları geçer; resmî bir Google APT deposu doğrulanamadığı için resmî indirme sayfasındaki tarball kullanılır.
- Terminalden workspace açan CLI komutu **doğrulanamadı**. Workspace IDE'den **File → Open Folder → `~/work/zycrowd-mcnn-fpga`** ile açılır. Git işlemleri IDE'nin entegre terminalinde standart `git` komutlarıyla yapılır.

### 5.2 Branch, commit ve sürümleme stratejisi

- **Dallar:** `main` korumalı ve her zaman derlenebilir durumda. Geliştirme kısa ömürlü `feat/<paket>-<konu>` dallarında yapılır (ör. `feat/zc_hls_conv-requant`, `fix/zc_ps_app-cache`); birleştirme PR ile squash-merge.
- **Commit biçimi:** Conventional Commits, scope = paket adı: `feat(zc_quant): x8 paketleme`, `fix(zc_contract): desc hizalama`.
- **Sözleşme kuralı:** `model_format.h` değişirse aynı PR'da `ZC_FORMAT_VERSION`, `zc_quant/fmt.py`, `docs/MODEL_FORMAT.md`, `docs/VARIABLES_REFERENCE.md` ve `test_contract_layout.py` birlikte güncellenir; biri eksikse `pytest` kırılır.
- **Etiketler:** `v0.<faz>.<n>` (ör. `v0.3.0` = HLS tek katman bit-exact, `v0.5.0` = kart bit-exact). Her etikete Releases'te `zycrowd.xsa`, `zycrowd.bit`, `BOOT.BIN`, `MODEL.BIN` ve `manifest.sha256` eklenir.
- **Vivado/Vitis disiplini:** Araçlar yalnızca repo betikleriyle çalıştırılır ve çıktılar `build/` altına düşer. GUI'de yapılan bir değişiklik kalıcı olacaksa önce Tcl veya Python betiğine geri yazılır.

### 5.3 Otomatik aktarım akışı

```
 make export | make export-random --> artifacts/model/{model.bin, model_params.h}
 make vectors --> artifacts/vectors/<img>/{x8.bin, L1..S4.bin, F.bin, count.txt, input.pgm}
 make sync    --> scripts/zc_sync.sh
                  |- python -m zc_verify.check_model (magic/version/CRC) -- hata -> dur
                  |- zc_hls_conv/tb/tb_data/        <- model.bin + vectors/ + vectors/list.txt
                  |- zc_ps_app/app/src/generated/   <- model_params.h
                  |- artifacts/sdcard/ZYCROWD/      <- MODEL.BIN + IMG0001.PGM ...
                  |- $ZC_SD_MOUNT/ZYCROWD/ (varsa)  <- rsync + sync
                  `- artifacts/manifest.sha256
 make hls     --> zc_hls_conv/run_hls.sh all  (csim + synth + package -> build/hls/ip_repo)
 make vivado  --> build/vivado/zycrowd.xsa
 make vitis   --> build/vitis_ws (zc_platform + zc_ps_app)
```

Betik repodaki `scripts/zc_sync.sh` dosyasıdır. `create_ws.py`, XSA'dan `zc_platform` (standalone, `ps7_cortexa9_0`, FSBL) ve BSP'ye `xilffs` ekleyerek platformu, ardından repodaki `app/` dosyalarını kullanan `zc_ps_app` bileşenini oluşturur. Vitis-Tutorials 2024.1 Getting_Started'a göre Unified IDE GUI işlemlerini `logs/builder.py` dosyasına kaydeder ve bu betik `vitis -s` ile yeniden oynatılabilir; API çağrı adları bu dosyayla karşılaştırılıp sabitlenir.

### 5.4 İlk gün kurulum komutları (Ubuntu 22.04)

Repo iskeleti bu zip ile hazır geldiği için ilk gün komutları `README.md` Bölüm "İlk gün"de tek blok hâlinde verilmiştir (`unzip` → `git init` → `bash scripts/zc_setup.sh` → `make export-random vectors sync test` → GitHub push → Xilinx ortamı).

---

## 6. Vivado 2024.1, Vitis Unified IDE 2024.1 ve Vitis HLS Eğitici Video & Kaynaklar

**Kritik sürüm notu:** Digilent'in kurulum rehberi, 2024.1 ve sonrası sürümlerde Digilent'in **yalnızca Vitis Classic Mode**'u desteklediğini söylüyor; 2025.1 ve sonrası için ayrı bir "Vitis Unified" rehberi yayımlanmış. Bu yüzden Digilent'ten yalnızca board dosyaları ve IP'ler alınıyor; yazılım akışı AMD Vitis-Tutorials 2024.1 Unified akışına göre kuruluyor.

### 6.1 Vivado Block Design, ZYNQ7 PS preset, AXI Interconnect, HP0/HP1

| Sıra | Kaynak & doğrulanmış link | Odak konu | Sürüm / 2024.1 notu |
| :--- | :--- | :--- | :--- |
| 1 | Digilent — Installing Vivado, Vitis Classic, and Digilent Board Files: https://digilent.com/reference/programmable-logic/guides/installing-vivado-and-vitis | Kurulum, board dosyaları | 2024.1+ için Digilent yalnızca Classic'i destekliyor; Vivado kısmı ve board dosyaları bizim için geçerli |
| 2 | Digilent — Install Digilent's Board Files: https://digilent.com/reference/programmable-logic/guides/install-board-files | `git clone vivado-boards`, `Vivado_init.tcl` | Sürümden bağımsız; Linux'ta `$HOME/.Xilinx/Vivado/` |
| 3 | Digilent vivado-boards (orijinal Zybo): https://github.com/Digilent/vivado-boards/tree/master/old/board_parts/zynq/zybo/1.0 | ZYBO `ps7.tcl` preset | Zybo Z7 değil; Tcl'de `get_board_parts` ile seçiliyor |
| 4 | The Zynq Book Tutorials (Zybo/ZedBoard): https://www.zynqbook.com/downloads/The_Zynq_Book_Tutorials_Aug_15.pdf | PS7, Block Automation, AXI Interconnect, custom IP | 2015 dönemi; BD kavramları aynı, SDK adımları 2024.1'de Unified bileşenlerine dönüştü |
| 5 | Oakland Univ. Zynq dersleri (ZYBO / Z7-10 videoları): https://www.secs.oakland.edu/~llamocca/EmbSysZynq.html | AXI4-Full peripheral, PL interrupt, SD kart | Vivado/SDK 2019.1; yazılım kısmı Unified'a çevrilmeli |
| 6 | YouTube — ZYNQ Training Session 04, Designing with AXI: https://www.youtube.com/watch?v=HyluUU2DGi8 | AXI temelleri, PS-PL | 2014 Vivado; arayüz isimleri aynı |
| 7 | YouTube — Simple AXI Slave Adder with Zynq: https://www.youtube.com/watch?v=XtvVfjIm9Xw | GP0 üzerinden AXI-Lite slave | Eski sürüm; `s_axi_control` mantığı için |
| 8 | YouTube — AXI DMA PS+PL Loopback, Vivado + Vitis Unified IDE, Zybo Z7: https://www.youtube.com/watch?v=I4SIcfa_igA | HP portu + DMA + Unified | Açıklama metni çelişkili (Zybo Z7 ile birlikte "Zynq UltraScale+ XCZU2CG" yazıyor) |
| 9 | AMD UG585 Zynq-7000 TRM (Japonca v1.10): https://docs.amd.com/v/u/ja-JP/ug585-Zynq-7000-TRM | HP/GP, cache, GIC | İngilizce güncel link **doğrulanamadı** |
| 10 | AMD UG994 (IP Integrator) | BD, Address Editor | **doğrulanamadı** |

### 6.2 Vitis HLS: C++ → IP, `m_axi`/`s_axilite`, pragmalar, C-sim/Co-sim

| Sıra | Kaynak & doğrulanmış link | Odak konu | Sürüm / 2024.1 notu |
| :--- | :--- | :--- | :--- |
| 1 | UG1399 — Creating an AXI4 Interface with 32-bit Address: https://docs.amd.com/r/en-US/ug1399-vitis-hls/Creating-an-AXI4-Interface-with-32-bit-Address | Zynq 7000 için `syn.interface.m_axi_addr64` | 2026.1 sayfası; aynı cfg anahtarı 2024.1'de de var |
| 2 | UG1399 — Interface Configuration: https://docs.amd.com/r/en-US/ug1399-vitis-hls/Interface-Configuration | `syn.interface.*` varsayılanları | 64-bit adres varsayılan olarak açık; bizim cfg'de `false` |
| 3 | UG1399 — Defining the HLS Config File: https://docs.amd.com/r/en-US/ug1399-vitis-hls/Defining-the-HLS-Config-File | `hls_config.cfg` yapısı | 2026.1; kavram 2024.1 ile aynı |
| 4 | UG1399 — pragma HLS interface: https://docs.amd.com/r/2025.1-English/ug1399-vitis-hls/pragma-HLS-interface | `m_axi`, `s_axilite`, burst | 2025.1 |
| 5 | UG1399 — config_interface: https://docs.amd.com/r/2025.1-English/ug1399-vitis-hls/config_interface | Vivado akışı hizalama/latency | Tcl `config_interface` = cfg'de `syn.interface.*` |
| 6 | UG1702 — Interface Configuration: https://docs.amd.com/r/2025.1-English/ug1702-vitis-accelerated-reference/Interface-Configuration | CLI/cfg referansı | 2025.1 |
| 7 | Vitis-HLS-Introductory-Examples README: https://github.com/Xilinx/Vitis-HLS-Introductory-Examples/blob/37102fa43ce2e18e9e5648a622a7459eac5e0d96/README.md | Interface/Pipelining/Dataflow örnekleri | Eski commit; `master` güncel ve `vitis-run --mode hls` kullanıyor. 2024.1 dalı **doğrulanamadı** |
| 8 | YouTube — AMD Vitis™ HLS Overview: https://www.youtube.com/watch?v=xU9WsqcICR0 | Unified IDE HLS akışı | Arama sonucuyla doğrulandı, açılamadı; içerik detayı **doğrulanamadı** |
| 9 | YouTube — Migrating to AMD Vitis™ Unified IDE for HLS: https://www.youtube.com/watch?v=PdTpFUpG9Ag | Classic → Unified HLS | Arama sonucuyla doğrulandı, açılamadı |
| 10 | YouTube — AXI DMA with Vitis HLS: https://www.youtube.com/watch?v=m_6ysA5TF1w | PS↔PL veri aktarımı | Sürüm belirtilmemiş; AXI-Stream odaklı |
| 11 | YouTube — IIITD AELD Lab8_P1, HLS IP with AXI Stream: https://www.youtube.com/watch?v=i4I4UPwUE0Y | HLS IP → Vivado → Zynq | Sürüm belirtilmemiş |
| 12 | AMD XUP HLS Design Flow Lab: https://xilinx.github.io/xup_high_level_synthesis_design_flow/Lab4.html | HLS IP → IP Integrator → Vitis | PYNQ-ZU; akış aynı, cihaz farklı |
| 13 | AMD AXI Basics 6, AXI4-Lite in Vitis HLS: https://adaptivesupport.amd.com/s/question/0D52E00007IPgXOSA1/axi-basics-6-introduction-to-axi4lite-in-vitis-hls?language=en_US | `s_axilite` bundle | Classic dönemi; pragma sözdizimi aynı |

### 6.3 Vitis Unified IDE 2024.1 (SDT + CMake) bare-metal, `xilffs`, cache, JTAG

| Sıra | Kaynak & doğrulanmış link | Odak konu | Sürüm / 2024.1 notu |
| :--- | :--- | :--- | :--- |
| 1 | Vitis-Tutorials 2024.1 Getting_Started: https://github.com/Xilinx/Vitis-Tutorials/tree/2024.1/Embedded_Software/Getting_Started | Platform → SDT → Lopper → BSP; Target Connections; Python ile workspace yeniden kurma | **2024.1 ile birebir** |
| 2 | Vitis-Tutorials 2024.1 CHANGELOG: https://github.com/Xilinx/Vitis-Tutorials/blob/2024.1/CHANGELOG.md | 02-Debugging, 03 migration, 04 scripting flows | 2024.1 dalında mevcut |
| 3 | Vitis-Tutorials Embedded_Software (2023.2): https://github.com/Xilinx/Vitis-Tutorials/blob/2023.2/Embedded_Software | UG1400/UG1647 referansları | İlk Unified sürüm; kavramlar 2024.1 ile aynı |
| 4 | Embedded-Design-Tutorials Zynq7000-EDT: https://github.com/Xilinx/Embedded-Design-Tutorials/blob/master/docs/Getting_Started/Zynq7000-EDT/2-using-zynq.rst | Unified platform, `ps7_cortexa9_0`, FSBL, JTAG Hello World | `master` (2024.2 metni); akış 2024.1 ile aynı |
| 5 | UG1165 Zynq 7000 EDT: https://docs.amd.com/r/en-US/ug1165-zynq-embedded-design-tutorial/Vitis-Unified-Software-Platform | Zynq 7000 Vitis platformu | Arama sonucuyla doğrulandı (2025.1); 2024.1 sayfası **doğrulanamadı** |
| 6 | UG1647 — Src Folder in Drivers: https://docs.amd.com/r/en-US/ug1647-porting-embeddedsw-components/Src-Folder-in-Drivers | `DeviceId` → `BaseAddress`, `#ifndef SDT` | `XConv_engine_LookupConfig(BaseAddress)` kararımızın dayanağı |
| 7 | YouTube — 'Hello World' With the Vitis Unified IDE (Zynq 7000): https://www.youtube.com/watch?v=a-jD66901-I ; yazılı: https://elaborateddesigns.com/posts/004_hello_world_with_the_vitis_unified_ide_and_the_zynq_700/ | Workspace, platform, app, debug | Unified, Zedboard; ZYBO'da XSA kendi tasarımımızdan gelir |
| 8 | Hackster — Arty Z7 in Vitis Unified IDE 2023.2: https://www.hackster.io/whitney-knitter/getting-started-with-the-arty-z7-in-vitis-unified-ide-2023-2-1a8ee5 | Zynq-7000 standalone platform + app | 2023.2; 2024.1'de menüler küçük farklarla aynı |
| 9 | YouTube — Hello World on Zynq SoC, Vivado and Vitis 2025: https://www.youtube.com/watch?v=rO2N6W0YuyY | XSA → Vitis uçtan uca | 2025; SDT akışı aynı |
| 10 | Oakland Unit 5 SD card (ZYBO Z7-10): https://www.secs.oakland.edu/~llamocca/EmbSysZynq.html | xilffs ile SD okuma/yazma | SDK dönemi; `f_mount/f_open/f_read` API'si aynı, BSP'ye ekleme Unified IDE'den |
| 11 | Vitis-Tutorials 03-vitis_classic_to_unified_migration (2024.1) | Classic → Unified göç | 2024.1 URL'si **doğrulanamadı** (CHANGELOG'a göre 2024.1 dalında var; 2025.2 dalı: https://github.com/Xilinx/Vitis-Tutorials/tree/2025.2/Embedded_Software/Feature_Tutorials/03-vitis_classic_to_unified_migration) |
| 12 | UG1400 2024.1 xilffs / cache API sayfaları | `Xil_DCacheFlushRange/InvalidateRange` | **doğrulanamadı** |

**Önceki adımdan gelen ama araştırma turunda yeniden açılamayan linkler:** `fcaspe/BNN-PYNQ-ZYBO`, UG1399 2025.1 `X-DUT-_LookupConfig`, xilinx-wiki 2743468485, UG1702 2024.2 "Creating HLS Components from the Command Line", UG1400 2024.1 kökü, Hackster 2024.1 Ubuntu kurulum yazısı ve Digilent forum 23389. Hepsi **doğrulanamadı** olarak işaretlendi; kullanmadan önce açıp kontrol edin.

---

## 7. Dondurulmuş sürüm farkları ve doğrulama durumu (v0.0.1)

Araştırma raporundan repo üretimine geçerken yapılan kesinleştirmeler (Bölüm 1–6'ya işlenmiştir):

| Konu | Rapordaki taslak | Kesin karar (bu repo) | Neden |
| :--- | :--- | :--- | :--- |
| Doküman adları | `docs/architecture.md`, `model_format.md`, `phases.md` | `docs/ARCHITECTURE.md`, `MODEL_FORMAT.md`, `PHASES.md`, `VARIABLES_REFERENCE.md` + kökte `CLAUDE.md` | Kullanıcı isteği; tek adlandırma |
| `conv_engine` imzası | `wq` + `q_off_words` | Ayrı `qp` işaretçisi + `pad_in`, `pad_out` argümanları | Scheduler'ın `q_addr` hesabıyla birebir; düzlem boyu motor içinde türetilir |
| Çıkış dolgusu | Belirtilmemiş | Motor çıkış düzleminin tamamını (sıfır dolgu dahil) yazar | Slot yeniden kullanımında eski veri dolgu olarak okunurdu |
| x8 üretimi | Belirtilmemiş | `cam/zc_x8.c` (PS) = `pack.make_x8` (Python), `ZC_X8_PAD = 4` | Üç ilk katman tek x8 tamponunu ofsetle paylaşır |
| `.gitignore` | `data/`, `artifacts/`, `**/build/` | `/data/**` + yeniden dahil etme desenleri | `.gitkeep`'lerin Git'e girmesi için |
| Testbench veri yolu | `csim.argv=tb/tb_data` | `ZC_TB_DATA` ortam değişkeni (`run_hls.sh` ayarlar) + `vectors/list.txt` | csim çalışma dizininden bağımsız; dizin listeleme gerekmez |
| Rastgele bring-up modeli | Yok | `zc_quant.export --random` | Faz 3–5 donanım işi eğitim bitmeden başlayabilir |

Bu ortamda yapılan doğrulamalar (Xilinx araçları olmadan):

- `pytest zc_verify/tests`: 21 test geçti, 1 test (torch gerektiren `test_golden_vs_torch`) atlandı. Kapsam: C/Python sabit ve `struct` düzeni (gcc `offsetof`), C `zc_model_validate`'in Python `model.bin`'ini kabul etmesi ve bozuk CRC'yi reddetmesi, requant'ın C ikiziyle 2000 rastgele örnekte bit-exact olması, golden'ın paketlemeden bağımsız doğrudan konvolüsyona eşitliği, C `zc_x8_build` = Python `make_x8`.
- `conv_engine.cpp` + `tb_conv_engine.cpp` + `zc_contract`, `ap_int`'in küçük bir g++ taklidiyle derlenip `scripts/zc_sync.sh`'in hazırladığı iki sentetik vektörde koşturuldu: 12 PL katmanının tamamı golden ile bayt bayt aynı, fuse sayımı ±0,01 içinde (**PASS**). Gerçek Vitis HLS C-sim ve sentez Faz 3'te yapılacaktır.
- `zc_ps_app/app/src/**/*.c`, BSP başlıklarının stub'larına karşı `gcc -Wall -Wextra -fsyntax-only` ile uyarısız derlendi. Gerçek BSP ile derleme Faz 5'te yapılacaktır.
- Henüz araç üzerinde doğrulanmamış noktalar: `hls_config.cfg` anahtarlarının 2024.1 IDE'nin ürettiği biçimle aynılığı, `UserConfig.cmake` değişken adları, `create_ws.py` Vitis Python API çağrıları, `bd_zycrowd.tcl` otomasyon parametreleri ve HLS IP VLNV'si, `xparameters.h` makro adları.

## 8. Faz 7 ve inceleme sonrası değişiklikler (v0.7.0)

Bu bölüm dondurulmuş v0.0.1 mimarisinin üzerine yapılan değişiklikleri kaydeder; Bölüm 1–7 tarihsel kayıt olarak bırakılmıştır.

| Konu | v0.0.1 | v0.7.0 | Neden |
| :--- | :--- | :--- | :--- |
| Fuse çıkışı | ReLU yok | Piksel başına ReLU; F tanımlayıcısında `ZC_FLAG_RELU`, `model.fuse_relu` (varsayılan açık) | Orijinal MCNN'de var; kartta negatif sayımları önler. Bayrak dosyada taşındığı için eski `model.bin` aynen çalışır |
| HDMI girişi | 640×480, `kClkRange=5` | 1280×720@60, `kClkRange=2`, XDC 13,468 ns, orta 960×720 → 6×6 ortalama | Digilent `dgl_720p_cea` EDID'i kaynağa 720p'yi tercihli kip olarak ilan eder; 640×480 ayarı kilitlenmezdi |
| HDMI okuma | Son tamamlanan kare, koruma yok | Okuma sırasında VDMA yazdığı tampona park edilir | Dönüşüm 1–2 kare süresini aşarsa yırtılma |
| `FRAME_BYTES` | 1 MB | 4 MB | 720p kare 2,64 MB |
| HDMI anahtarı | Vivado ortam değişkeni + UserConfig ayrı ayrı; `#ifdef` | Tek `make ... ZC_ENABLE_HDMI=1`; `#if`, varsayılan 0; kaynak=HDMI ama anahtar kapalıysa `#error` | `=0` yazmak HDMI'yi kapatmıyordu; iki taraf ayrışabiliyordu |
| Temiz klon | Gömülü model yoksa derleme hatası | `create_ws.py` erken ve açıklayıcı hata verir | Yeni kullanıcı için anlaşılır akış |
| INT8 doğruluk | Betik yok | `zc_quant/evaluate_int8.py`, `make eval-int8` | `PHASE1_2_RESULTS.md` sonucunun tekrar üretilebilmesi |
| Kanıt | Elle kopyalanmış, kırpılmış raporlar | `run_hls.sh` adım log'ları, `make evidence` (tam raporlar + SHA-256 listesi) | Doğrulanabilirlik |
| Doğrulama | `q_off` sınırı kontrol edilmiyordu | C ve Python doğrulayıcıları aynı kuralları uygular (bias/mq bloğu dahil) | Bozuk dosyada sınır dışı okuma |
| HLS | `istr << 3` (TH = 8 varsayımı) | `istr << TH_LOG2` + `static_assert` | TH değişirse sessiz hata yerine derleme hatası |
